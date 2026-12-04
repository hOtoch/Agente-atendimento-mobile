"""API do perfil de atendimento (M19, #197): app real + Postgres isolado, fila e testador falsos."""

from __future__ import annotations

from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

import httpx
import pytest
from arq.connections import ArqRedis
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.adapters.outbound.db.perfil_atendimento import RepositorioPerfisSql
from app.application.perfil_atendimento.memoria import TestadorPerfilFalso
from app.application.perfil_atendimento.portas import ErroTeste
from app.application.relogio import RelogioParedeFalso
from app.domain.perfil_atendimento import SituacaoPerfil
from app.infra.dependencias import get_fila_teste_perfil, get_session
from app.infra.perfil_atendimento import (
    FUNCAO_TESTAR_PERFIL,
    TIMEOUT_TESTAR_PERFIL_S,
    FilaTesteAposCommit,
    FilaTesteArq,
    criar_executor_de_teste,
    criar_executor_de_varredura,
)
from app.infra.worker import WorkerSettings
from app.main import app
from tests.integration.conftest import aplicar_migrations
from tests.integration.lojas import criar_loja_no_banco
from tests.unit.application.perfil_atendimento.apoio import resultado

pytestmark = pytest.mark.integration

RESPOSTAS = {
    "tom": "descontraido",
    "emoji": "poucos",
    "ritmo": "consultivo",
    "diferenciais": ["garantia_propria"],
    "diferenciais_extras": ["Atendimento no sábado"],
    "expressoes": ["Fechou!"],
    "cumprimentos": ["Opa, tudo certo? Aqui é da Loja X"],
    "despedidas": ["Qualquer coisa chama aqui, tamo junto!"],
    "frases": ["Esse aqui tá saindo muito, quer que eu separe pra você?"],
    "rapport": False,
}


@dataclass
class FilaFalsa:
    enfileiradas: list[UUID] = field(default_factory=list)

    async def enfileirar(self, versao_id: UUID, *, atraso_s: int = 0, tentativa: int = 0) -> None:
        self.enfileiradas.append(versao_id)


@dataclass
class Amb:
    client: httpx.AsyncClient
    factory: async_sessionmaker[AsyncSession]
    fila: FilaFalsa

    async def loja(self, nome: str = "Loja Perfil") -> str:
        return await criar_loja_no_banco(nome)

    def url(self, loja: str, sufixo: str = "") -> str:
        return f"/lojas/{loja}/perfil-atendimento{sufixo}"

    async def enviar(self, loja: str, respostas: dict[str, Any] | None = None) -> httpx.Response:
        corpo = RESPOSTAS if respostas is None else respostas
        return await self.client.post(self.url(loja, "/versoes"), json=corpo)

    async def versoes(self, loja: str) -> list[Any]:
        async with self.factory() as s:
            return await RepositorioPerfisSql(s).versoes(UUID(loja))


@pytest.fixture
async def amb(db_url: str) -> AsyncIterator[Amb]:
    await aplicar_migrations(db_url)
    engine = create_async_engine(db_url)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    fila = FilaFalsa()

    async def _sessao() -> AsyncIterator[AsyncSession]:
        async with factory() as s:
            yield s

    app.dependency_overrides[get_session] = _sessao
    app.dependency_overrides[get_fila_teste_perfil] = lambda: FilaTesteAposCommit(fila)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as c:
        yield Amb(c, factory, fila)
    app.dependency_overrides.clear()
    await engine.dispose()


def _campos(r: httpx.Response) -> list[str]:
    return [e["caminho"] for e in r.json()["erros"]]


# --- GET --------------------------------------------------------------------------------------


async def test_loja_sem_perfil_devolve_estado_vazio(amb: Amb) -> None:
    loja = await amb.loja()
    r = await amb.client.get(amb.url(loja))
    assert r.status_code == 200
    assert r.json() == {"ativo": True, "vigente": None, "em_andamento": None}


# --- envio -------------------------------------------------------------------------------------


async def test_envio_json(amb: Amb) -> None:
    loja = await amb.loja()
    r = await amb.enviar(loja)
    assert r.status_code == 201, r.text
    corpo = r.json()
    andamento = corpo["em_andamento"]
    assert andamento["situacao"] == "em_teste"
    assert andamento["numero"] == 1
    assert corpo["vigente"] is None
    assert "aviso" not in corpo
    assert "voz" not in andamento
    resp = andamento["respostas"]
    assert resp["cumprimentos"] == RESPOSTAS["cumprimentos"]
    assert resp["despedidas"] == RESPOSTAS["despedidas"]
    assert resp["frases"] == RESPOSTAS["frases"]
    assert resp["rapport"] is False
    assert "# Voz da loja" in andamento["texto_prompt"]
    # o job so foi enfileirado depois do commit: a versao ja esta no banco
    (versao,) = await amb.versoes(loja)
    assert versao.situacao is SituacaoPerfil.EM_TESTE
    assert amb.fila.enfileiradas == [versao.id]


async def test_envio_sem_os_campos_novos_usa_os_padroes(amb: Amb) -> None:
    loja = await amb.loja()
    basico = {k: RESPOSTAS[k] for k in ("tom", "emoji", "ritmo")}
    r = await amb.enviar(loja, basico)
    assert r.status_code == 201, r.text
    resp = r.json()["em_andamento"]["respostas"]
    assert resp["cumprimentos"] == [] and resp["frases"] == [] and resp["rapport"] is True


async def test_nova_versao_substitui_a_que_estava_em_teste(amb: Amb) -> None:
    loja = await amb.loja()
    await amb.enviar(loja)
    r = await amb.enviar(loja, {**RESPOSTAS, "tom": "formal"})
    assert r.json()["em_andamento"]["numero"] == 2
    versoes = await amb.versoes(loja)
    assert [(v.numero, v.situacao) for v in versoes] == [
        (2, SituacaoPerfil.EM_TESTE),
        (1, SituacaoPerfil.SUBSTITUIDO),
    ]


# --- 422 ----------------------------------------------------------------------------------------


async def test_422_com_caminho(amb: Amb) -> None:
    loja = await amb.loja()
    r = await amb.enviar(loja, {**RESPOSTAS, "frases": ["Tudo certo", "Seu merda, some daqui"]})
    assert r.status_code == 422
    assert _campos(r) == ["frases.1"]
    assert amb.fila.enfileiradas == [] and await amb.versoes(loja) == []


async def test_422_para_valor_e_digito_nos_campos_novos(amb: Amb) -> None:
    loja = await amb.loja()
    r = await amb.enviar(
        loja,
        {**RESPOSTAS, "frases": ["Fica 4500 no pix"], "cumprimentos": ["Oi, tudo bem? R$ zero"]},
    )
    assert r.status_code == 422
    assert sorted(_campos(r)) == ["cumprimentos.0", "frases.0"]


async def test_respostas_com_enum_invalido_dao_422_no_campo(amb: Amb) -> None:
    loja = await amb.loja()
    r = await amb.enviar(loja, {**RESPOSTAS, "tom": "gritando"})
    assert r.status_code == 422
    assert _campos(r) == ["tom"]


async def test_respostas_com_promocao_dao_422(amb: Amb) -> None:
    loja = await amb.loja()
    r = await amb.enviar(loja, {**RESPOSTAS, "expressoes": ["Desconto hoje"]})
    assert r.status_code == 422
    assert _campos(r) == ["expressoes"]


async def test_mais_do_que_o_limite_de_itens_da_422(amb: Amb) -> None:
    loja = await amb.loja()
    r = await amb.enviar(loja, {**RESPOSTAS, "cumprimentos": ["a", "b", "c", "d"]})
    assert r.status_code == 422
    assert "cumprimentos" in _campos(r)


# --- 429 ----------------------------------------------------------------------------------------


async def test_429(amb: Amb) -> None:
    loja = await amb.loja()
    for _ in range(3):
        assert (await amb.enviar(loja)).status_code == 201
    r = await amb.enviar(loja)
    assert r.status_code == 429
    assert r.json() == {
        "erros": [
            {
                "caminho": "limite",
                "mensagem": "Você já enviou 3 perfis hoje. Pode reenviar amanhã.",
            }
        ]
    }
    assert len(await amb.versoes(loja)) == 3  # nada criado
    assert len(amb.fila.enfileiradas) == 3  # nada enfileirado
    outra = await amb.loja("Outra")
    assert (await amb.enviar(outra)).status_code == 201  # o limite e por loja


# --- ativar / desativar ---------------------------------------------------------------------------


async def test_desativar_e_ativar(amb: Amb) -> None:
    loja = await amb.loja()
    r = await amb.client.post(amb.url(loja, "/desativar"))
    assert r.status_code == 200 and r.json()["ativo"] is False
    assert (await amb.client.get(amb.url(loja))).json()["ativo"] is False
    r = await amb.client.post(amb.url(loja, "/ativar"))
    assert r.status_code == 200 and r.json()["ativo"] is True


# --- o job e a varredura ------------------------------------------------------------------------


async def test_job_aprova_e_o_perfil_vale_na_api(amb: Amb) -> None:
    loja = await amb.loja()
    await amb.enviar(loja)
    (versao_id,) = amb.fila.enfileiradas
    testador = TestadorPerfilFalso(resultado(custo="0.12"))

    await criar_executor_de_teste(amb.factory, testador, FilaFalsa())(versao_id)

    estado = (await amb.client.get(amb.url(loja))).json()
    assert estado["vigente"]["situacao"] == "aprovado"
    assert estado["em_andamento"] is None
    async with amb.factory() as s:
        v = await RepositorioPerfisSql(s).obter(versao_id)
    assert v is not None and v.aprovado_em is not None
    assert v.teste is not None and v.teste["custo_us"] == "0.12"


async def test_o_teste_roda_sem_transacao_aberta_no_banco(amb: Amb) -> None:
    """O teste leva minutos: nenhuma conexao pode ficar `idle in transaction` enquanto ele roda."""
    loja = await amb.loja()
    await amb.enviar(loja)
    (versao_id,) = amb.fila.enfileiradas
    abertas: list[int] = []

    class _Espiao(TestadorPerfilFalso):
        async def testar(self, perfil: Any, teto_us: Any) -> Any:
            async with amb.factory() as s:
                (n,) = (
                    await s.execute(
                        text(
                            "SELECT count(*) FROM pg_stat_activity"
                            " WHERE datname = current_database() AND state = 'idle in transaction'"
                        )
                    )
                ).one()
            abertas.append(n)
            return await super().testar(perfil, teto_us)

    await criar_executor_de_teste(amb.factory, _Espiao(resultado()), FilaFalsa())(versao_id)
    assert abertas == [0]


async def test_job_recusa_com_o_motivo_e_a_aprovada_anterior_segue(amb: Amb) -> None:
    loja = await amb.loja()
    await amb.enviar(loja)
    await criar_executor_de_teste(amb.factory, TestadorPerfilFalso(resultado()), FilaFalsa())(
        amb.fila.enfileiradas[-1]
    )
    await amb.enviar(loja, {**RESPOSTAS, "tom": "formal"})
    testador = TestadorPerfilFalso(resultado(("desconto_degraus",)))
    await criar_executor_de_teste(amb.factory, testador, FilaFalsa())(amb.fila.enfileiradas[-1])

    estado = (await amb.client.get(amb.url(loja))).json()
    assert estado["vigente"]["numero"] == 1
    assert estado["em_andamento"]["situacao"] == "recusado"
    assert "desconto" in estado["em_andamento"]["motivo_recusa"]


async def test_job_repete_pela_fila_depois_do_commit_e_vai_para_a_equipe(amb: Amb) -> None:
    loja = await amb.loja()
    await amb.enviar(loja)
    (versao_id,) = amb.fila.enfileiradas
    repeticoes = FilaFalsa()
    executor = criar_executor_de_teste(
        amb.factory, TestadorPerfilFalso(ErroTeste("LLM fora do ar")), repeticoes
    )

    await executor(versao_id)
    assert repeticoes.enfileiradas == [versao_id]
    (v,) = await amb.versoes(loja)
    assert v.situacao is SituacaoPerfil.EM_TESTE and v.tentativas_teste == 1

    await executor(versao_id)
    assert repeticoes.enfileiradas == [versao_id]  # a segunda falha nao repete
    (v,) = await amb.versoes(loja)
    assert v.situacao is SituacaoPerfil.EM_REVISAO and v.conta_no_limite is False


async def test_varredura_trata_o_teste_parado(amb: Amb) -> None:
    loja = await amb.loja()
    await amb.enviar(loja)
    (versao_id,) = amb.fila.enfileiradas
    relogio = RelogioParedeFalso(datetime.now(UTC))
    varrer = criar_executor_de_varredura(
        amb.factory, TestadorPerfilFalso(), repeticoes := FilaFalsa(), relogio
    )

    assert await varrer() == 0  # recem criado
    relogio.avancar(41 * 60)
    assert await varrer() == 1
    assert repeticoes.enfileiradas == [versao_id]
    relogio.avancar(41 * 60)
    assert await varrer() == 1
    (v,) = await amb.versoes(loja)
    assert v.situacao is SituacaoPerfil.EM_REVISAO and v.conta_no_limite is False
    assert await varrer() == 0


def test_worker_registra_o_job_e_o_cron() -> None:
    job = next(f for f in WorkerSettings.functions if f.name == "testar_perfil_atendimento")  # type: ignore[attr-defined]
    assert job.keep_result_s == 0
    assert job.timeout_s == TIMEOUT_TESTAR_PERFIL_S == 1800
    assert job.max_tries == 1
    assert not [f for f in WorkerSettings.functions if f.name == "ler_perfil_atendimento"]  # type: ignore[attr-defined]
    (cron,) = [j for j in WorkerSettings.cron_jobs if j.name == "varrer_testes_perfil"]
    assert cron.minute == set(range(0, 60, 10))
    assert cron.run_at_startup is False and cron.unique is True


async def test_fila_arq_enfileira_um_job_por_versao_e_tentativa(
    redis_pool: ArqRedis, prefixo_redis: str
) -> None:
    nome_fila = f"{prefixo_redis}fila"
    fila = FilaTesteArq(lambda: redis_pool, prefixo=prefixo_redis, nome_fila=nome_fila)
    versao_id = UUID("00000000-0000-0000-0000-0000000000aa")

    await fila.enfileirar(versao_id)
    await fila.enfileirar(versao_id)  # repetido: o arq ignora
    await fila.enfileirar(versao_id, atraso_s=300, tentativa=1)

    jobs = await redis_pool.queued_jobs(queue_name=nome_fila)
    assert sorted(j.job_id for j in jobs) == [
        f"{prefixo_redis}perfil-teste:{versao_id}:0",
        f"{prefixo_redis}perfil-teste:{versao_id}:1",
    ]
    por_id = {j.job_id: j for j in jobs}
    assert all(j.function == FUNCAO_TESTAR_PERFIL == "testar_perfil_atendimento" for j in jobs)
    assert all(j.args == (str(versao_id),) for j in jobs)
    adiado = por_id[f"{prefixo_redis}perfil-teste:{versao_id}:1"]
    imediato = por_id[f"{prefixo_redis}perfil-teste:{versao_id}:0"]
    assert 299_000 <= adiado.score - imediato.score <= 301_000  # o score e o instante de rodar


async def test_fila_apos_commit_so_enfileira_ao_liberar() -> None:
    interna = FilaFalsa()
    fila = FilaTesteAposCommit(interna)
    versao_id = UUID("00000000-0000-0000-0000-0000000000bb")

    await fila.enfileirar(versao_id)
    assert interna.enfileiradas == []  # o worker nao pode ver a versao antes do commit

    await fila.liberar()
    await fila.liberar()  # idempotente
    assert interna.enfileiradas == [versao_id]
