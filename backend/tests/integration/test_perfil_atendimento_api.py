"""API do perfil de atendimento (M18, #184): app real + Postgres isolado, fila e LLM falsas.

Os exports abaixo sao ficticios: nomes e telefones inventados.
"""

from __future__ import annotations

import json
from collections.abc import AsyncIterator, Sequence
from dataclasses import dataclass, field
from typing import Any
from uuid import UUID

import httpx
import pytest
from arq.connections import ArqRedis
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.adapters.outbound.db.perfil_atendimento import RepositorioPerfisSql
from app.application.llm import UsoTokens
from app.application.perfil_atendimento.portas import ConversaExtracao, ResultadoExtracao
from app.domain.perfil_atendimento import SituacaoPerfil, VozExtraida
from app.infra.dependencias import get_fila_leitura_perfil, get_session
from app.infra.perfil_atendimento import (
    FUNCAO_LER_PERFIL,
    FilaLeituraAposCommit,
    FilaLeituraArq,
    criar_leitor_perfil,
)
from app.infra.worker import WorkerSettings
from app.main import app
from tests.integration.conftest import aplicar_migrations
from tests.integration.lojas import criar_loja_no_banco

pytestmark = pytest.mark.integration

RESPOSTAS = {
    "tom": "descontraido",
    "emoji": "poucos",
    "ritmo": "consultivo",
    "diferenciais": ["garantia_propria"],
    "diferenciais_extras": ["Atendimento no sábado"],
    "expressoes": ["Fechou!"],
}


def _export(cliente: str, telefone: str) -> bytes:
    linhas = [
        f"12/05/2024 09:15 - {cliente}: Oi, aqui é o {cliente}, meu número é {telefone}",
        "12/05/2024 09:16 - Loja Exemplo: Olá! Tudo bem? Como posso ajudar?",
        f"12/05/2024 09:17 - {cliente}: Quanto custa o iPhone 15? Vi por R$ 4.299,00",
        "12/05/2024 09:18 - Loja Exemplo: Tenho sim! Fechou, qualquer coisa chama.",
    ]
    return ("\n".join(linhas) + "\n").encode("utf-8")


EXPORT_A = _export("Maria Souza", "(11) 91234-5678")
EXPORT_B = _export("Joana Lima", "(21) 99876-5432")


@dataclass
class FilaFalsa:
    enfileiradas: list[UUID] = field(default_factory=list)

    async def enfileirar(self, versao_id: UUID) -> None:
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

    async def enviar(
        self,
        loja: str,
        *,
        arquivos: Sequence[tuple[str, bytes]] = (),
        participantes: Sequence[str] | None = None,
        consentimento: bool | None = None,
        respostas: dict[str, Any] | str | None = None,
    ) -> httpx.Response:
        dados: dict[str, Any] = {
            "respostas": respostas
            if isinstance(respostas, str)
            else json.dumps(RESPOSTAS if respostas is None else respostas)
        }
        pessoas = participantes if participantes is not None else ["Loja Exemplo"] * len(arquivos)
        if pessoas:
            dados["participantes"] = list(pessoas)
        if consentimento is not None:
            dados["consentimento"] = "true" if consentimento else "false"
        files = [("arquivos", (nome, conteudo, "text/plain")) for nome, conteudo in arquivos]
        return await self.client.post(self.url(loja, "/versoes"), data=dados, files=files or None)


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
    app.dependency_overrides[get_fila_leitura_perfil] = lambda: FilaLeituraAposCommit(fila)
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


async def test_dois_exports_com_consentimento_ficam_em_leitura_e_enfileiram_o_job(
    amb: Amb,
) -> None:
    loja = await amb.loja()
    r = await amb.enviar(
        loja,
        arquivos=[("a.txt", EXPORT_A), ("b.txt", EXPORT_B)],
        consentimento=True,
    )
    assert r.status_code == 201, r.text
    corpo = r.json()
    andamento = corpo["em_andamento"]
    assert andamento["situacao"] == "em_leitura"
    assert andamento["numero"] == 1
    assert andamento["respostas"]["tom"] == "descontraido"
    assert corpo["vigente"] is None
    assert "# Voz da loja" in andamento["texto_prompt"]

    async with amb.factory() as s:
        versoes = await RepositorioPerfisSql(s).versoes(UUID(loja))
    assert [v.id for v in versoes] == amb.fila.enfileiradas


async def test_nada_bruto_no_banco(amb: Amb) -> None:
    loja = await amb.loja()
    r = await amb.enviar(
        loja, arquivos=[("a.txt", EXPORT_A), ("b.txt", EXPORT_B)], consentimento=True
    )
    assert r.status_code == 201, r.text
    async with amb.factory() as s:
        linhas = (await s.execute(text("select to_jsonb(p)::text from perfis_atendimento p"))).all()
    tudo = " ".join(linha[0] for linha in linhas)
    assert "conversas" in tudo
    for bruto in ("Maria", "Joana", "Souza", "Lima", "91234", "99876", "4.299", "R$"):
        assert bruto not in tudo
    # o que a loja disse continua la, anonimizado
    assert "Como posso ajudar" in tudo


async def test_so_questionario_vai_direto_para_revisao_sem_job(amb: Amb) -> None:
    loja = await amb.loja()
    r = await amb.enviar(loja)
    assert r.status_code == 201, r.text
    andamento = r.json()["em_andamento"]
    assert andamento["situacao"] == "em_revisao"
    assert "Fechou!" in andamento["texto_prompt"]
    assert amb.fila.enfileiradas == []


async def test_aviso_quando_a_conversa_tem_poucas_mensagens_da_loja(amb: Amb) -> None:
    loja = await amb.loja()
    r = await amb.enviar(loja, arquivos=[("a.txt", EXPORT_A)], consentimento=True)
    assert r.status_code == 201
    assert "menos de" in r.json()["aviso"]


async def test_arquivo_latin1_tambem_e_lido(amb: Amb) -> None:
    loja = await amb.loja()
    conteudo = EXPORT_A.decode("utf-8").replace("Olá", "Olá").encode("latin-1")
    r = await amb.enviar(loja, arquivos=[("a.txt", conteudo)], consentimento=True)
    assert r.status_code == 201, r.text


async def test_arquivo_com_bom_utf8_e_lido(amb: Amb) -> None:
    loja = await amb.loja()
    r = await amb.enviar(loja, arquivos=[("a.txt", b"\xef\xbb\xbf" + EXPORT_A)], consentimento=True)
    assert r.status_code == 201, r.text


# --- 422 ----------------------------------------------------------------------------------------


async def test_arquivo_de_2_mb_da_422_no_campo(amb: Amb) -> None:
    loja = await amb.loja()
    grande = b"x" * (2 * 1024 * 1024)
    r = await amb.enviar(
        loja, arquivos=[("a.txt", EXPORT_A), ("b.txt", grande)], consentimento=True
    )
    assert r.status_code == 422
    assert _campos(r) == ["arquivos[1]"]
    assert amb.fila.enfileiradas == []


async def test_seis_arquivos_dao_422_no_campo(amb: Amb) -> None:
    loja = await amb.loja()
    r = await amb.enviar(loja, arquivos=[("a.txt", EXPORT_A)] * 6, consentimento=True)
    assert r.status_code == 422
    assert "arquivos" in _campos(r)


async def test_arquivo_que_nao_e_txt_da_422(amb: Amb) -> None:
    loja = await amb.loja()
    r = await amb.enviar(loja, arquivos=[("a.pdf", EXPORT_A)], consentimento=True)
    assert r.status_code == 422
    assert _campos(r) == ["arquivos[0]"]


async def test_arquivo_que_nao_e_export_da_422_no_indice(amb: Amb) -> None:
    loja = await amb.loja()
    r = await amb.enviar(
        loja,
        arquivos=[("a.txt", EXPORT_A), ("b.txt", b"isto nao e uma conversa\n")],
        consentimento=True,
    )
    assert r.status_code == 422
    assert _campos(r) == ["arquivos[1]"]


async def test_participante_que_nao_esta_no_arquivo_da_422(amb: Amb) -> None:
    loja = await amb.loja()
    r = await amb.enviar(
        loja, arquivos=[("a.txt", EXPORT_A)], participantes=["Outra Loja"], consentimento=True
    )
    assert r.status_code == 422
    assert _campos(r) == ["arquivos[0]"]


async def test_participante_ausente_da_422(amb: Amb) -> None:
    loja = await amb.loja()
    r = await amb.enviar(
        loja,
        arquivos=[("a.txt", EXPORT_A), ("b.txt", EXPORT_B)],
        participantes=["Loja Exemplo"],
        consentimento=True,
    )
    assert r.status_code == 422
    assert _campos(r) == ["participantes[1]"]


async def test_arquivo_sem_consentimento_da_422(amb: Amb) -> None:
    loja = await amb.loja()
    r = await amb.enviar(loja, arquivos=[("a.txt", EXPORT_A)])
    assert r.status_code == 422
    assert _campos(r) == ["consentimento"]


async def test_respostas_que_nao_sao_json_dao_422(amb: Amb) -> None:
    loja = await amb.loja()
    r = await amb.enviar(loja, respostas="{nao e json")
    assert r.status_code == 422
    assert _campos(r) == ["respostas"]


async def test_respostas_com_enum_invalido_dao_422_no_campo(amb: Amb) -> None:
    loja = await amb.loja()
    r = await amb.enviar(loja, respostas={**RESPOSTAS, "tom": "gritando"})
    assert r.status_code == 422
    assert _campos(r) == ["respostas.tom"]


async def test_respostas_com_promocao_dao_422(amb: Amb) -> None:
    loja = await amb.loja()
    r = await amb.enviar(loja, respostas={**RESPOSTAS, "expressoes": ["Desconto hoje"]})
    assert r.status_code == 422
    assert _campos(r) == ["expressoes"]


# --- ativar / desativar ---------------------------------------------------------------------------


async def test_desativar_e_ativar(amb: Amb) -> None:
    loja = await amb.loja()
    r = await amb.client.post(amb.url(loja, "/desativar"))
    assert r.status_code == 200 and r.json()["ativo"] is False
    assert (await amb.client.get(amb.url(loja))).json()["ativo"] is False
    r = await amb.client.post(amb.url(loja, "/ativar"))
    assert r.status_code == 200 and r.json()["ativo"] is True


async def test_nova_versao_substitui_a_que_estava_em_revisao(amb: Amb) -> None:
    loja = await amb.loja()
    await amb.enviar(loja)
    r = await amb.enviar(loja, respostas={**RESPOSTAS, "tom": "formal"})
    assert r.json()["em_andamento"]["numero"] == 2
    async with amb.factory() as s:
        versoes = await RepositorioPerfisSql(s).versoes(UUID(loja))
    assert [(v.numero, v.situacao) for v in versoes] == [
        (2, SituacaoPerfil.EM_REVISAO),
        (1, SituacaoPerfil.SUBSTITUIDO),
    ]


# --- o job e o worker --------------------------------------------------------------------------


class ExtratorFalso:
    def __init__(self) -> None:
        self.chamadas = 0

    async def extrair(self, conversas: Sequence[ConversaExtracao]) -> ResultadoExtracao:
        self.chamadas += 1
        return ResultadoExtracao(
            VozExtraida(cumprimento="Olá! Tudo bem?", frases_exemplo=("Tenho sim!",)),
            UsoTokens("fake", 0, 0, 0, 0),
        )


async def test_job_le_as_conversas_e_leva_a_versao_para_revisao(amb: Amb) -> None:
    loja = await amb.loja()
    await amb.enviar(loja, arquivos=[("a.txt", EXPORT_A)], consentimento=True)
    (versao_id,) = amb.fila.enfileiradas
    extrator = ExtratorFalso()

    await criar_leitor_perfil(amb.factory, extrator)(versao_id)

    assert extrator.chamadas == 1
    estado = (await amb.client.get(amb.url(loja))).json()
    andamento = estado["em_andamento"]
    assert andamento["situacao"] == "em_revisao"
    assert andamento["voz"]["cumprimento"] == "Olá! Tudo bem?"
    assert "Tenho sim!" in andamento["texto_prompt"]
    async with amb.factory() as s:
        conversas = await s.scalar(text("select conversas from perfis_atendimento"))
    assert conversas is None  # as conversas anonimizadas somem ao fim da leitura


def test_worker_registra_o_job_de_leitura() -> None:
    job = next(f for f in WorkerSettings.functions if f.name == "ler_perfil_atendimento")  # type: ignore[attr-defined]
    assert job.keep_result_s == 0
    assert job.timeout_s == 120
    assert job.max_tries == 1


async def test_fila_arq_enfileira_um_job_por_versao(
    redis_pool: ArqRedis, prefixo_redis: str
) -> None:
    nome_fila = f"{prefixo_redis}fila"
    fila = FilaLeituraArq(lambda: redis_pool, prefixo=prefixo_redis, nome_fila=nome_fila)
    versao_id = UUID("00000000-0000-0000-0000-0000000000aa")

    await fila.enfileirar(versao_id)
    await fila.enfileirar(versao_id)  # repetido: o arq ignora

    (job,) = await redis_pool.queued_jobs(queue_name=nome_fila)
    assert job.function == FUNCAO_LER_PERFIL == "ler_perfil_atendimento"
    assert job.args == (str(versao_id),)


async def test_fila_apos_commit_so_enfileira_ao_liberar() -> None:
    interna = FilaFalsa()
    fila = FilaLeituraAposCommit(interna)
    versao_id = UUID("00000000-0000-0000-0000-0000000000bb")

    await fila.enfileirar(versao_id)
    assert interna.enfileiradas == []  # o worker nao pode ver a versao antes do commit

    await fila.liberar()
    await fila.liberar()  # idempotente
    assert interna.enfileiradas == [versao_id]
