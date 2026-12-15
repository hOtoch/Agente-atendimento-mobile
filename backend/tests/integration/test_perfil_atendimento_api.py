"""API do perfil de atendimento (spec 045): app real + Postgres isolado, sem fila nem teste."""

from __future__ import annotations

from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Any
from uuid import UUID

import httpx
import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.adapters.outbound.db.models import UsuarioRow
from app.adapters.outbound.db.perfil_atendimento import RepositorioPerfisSql
from app.application.auth.modelos import SessaoAtual
from app.domain.perfil_atendimento import TEXTO_ACEITE, SituacaoPerfil
from app.infra.dependencias import get_session, loja_autorizada_admin_altera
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
    "cumprimentos": ["Opa, tudo certo? Aqui é da Loja X"],
    "despedidas": ["Qualquer coisa chama aqui, tamo junto!"],
    "frases": ["Esse aqui tá saindo muito, quer que eu separe pra você?"],
    "rapport": False,
}


@dataclass
class Amb:
    client: httpx.AsyncClient
    factory: async_sessionmaker[AsyncSession]
    usuario_id: UUID

    async def loja(self, nome: str = "Loja Perfil") -> str:
        return await criar_loja_no_banco(nome)

    def url(self, loja: str, sufixo: str = "") -> str:
        return f"/lojas/{loja}/perfil-atendimento{sufixo}"

    async def enviar(
        self, loja: str, respostas: dict[str, Any] | None = None, aceite: bool = True
    ) -> httpx.Response:
        corpo = {**(RESPOSTAS if respostas is None else respostas), "aceite": aceite}
        return await self.client.post(self.url(loja, "/versoes"), json=corpo)

    async def versoes(self, loja: str) -> list[Any]:
        async with self.factory() as s:
            return await RepositorioPerfisSql(s).versoes(UUID(loja))


@pytest.fixture
async def amb(db_url: str) -> AsyncIterator[Amb]:
    await aplicar_migrations(db_url)
    engine = create_async_engine(db_url)
    factory = async_sessionmaker(engine, expire_on_commit=False)

    async def _sessao() -> AsyncIterator[AsyncSession]:
        async with factory() as s:
            yield s

    app.dependency_overrides[get_session] = _sessao
    loja_do_login = await criar_loja_no_banco("Loja do login")
    async with factory() as s:
        login = UsuarioRow(loja_id=UUID(loja_do_login), email="dono@loja.com", senha_hash="x")
        s.add(login)
        await s.commit()
        usuario_id = login.id
    # a autorizacao e liberada nos testes, mas a rota precisa saber quem esta logado
    app.dependency_overrides[loja_autorizada_admin_altera] = lambda: SessaoAtual(
        usuario_id=usuario_id, loja_id=None, token="t"
    )
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as c:
        yield Amb(c, factory, usuario_id)
    app.dependency_overrides.clear()
    await engine.dispose()


def _campos(r: httpx.Response) -> list[str]:
    return [e["caminho"] for e in r.json()["erros"]]


# --- GET --------------------------------------------------------------------------------------


async def test_loja_sem_perfil_devolve_estado_vazio_com_o_texto_do_aceite(amb: Amb) -> None:
    loja = await amb.loja()
    r = await amb.client.get(amb.url(loja))
    assert r.status_code == 200
    assert r.json() == {
        "ativo": True,
        "vigente": None,
        "recusada": None,
        "texto_aceite": TEXTO_ACEITE,
    }


# --- envio -------------------------------------------------------------------------------------


async def test_envio_vale_na_hora(amb: Amb) -> None:
    loja = await amb.loja()
    r = await amb.enviar(loja)
    assert r.status_code == 201, r.text
    corpo = r.json()
    vigente = corpo["vigente"]
    assert vigente["situacao"] == "aprovado"
    assert vigente["numero"] == 1
    assert vigente["enviado_por_email"] == "dono@loja.com"
    assert vigente["aceite_em"] is not None and vigente["aprovado_em"] is not None
    assert vigente["aceite_texto"] == TEXTO_ACEITE
    assert corpo["recusada"] is None
    assert "em_andamento" not in corpo
    resp = vigente["respostas"]
    assert resp["cumprimentos"] == RESPOSTAS["cumprimentos"]
    assert resp["despedidas"] == RESPOSTAS["despedidas"]
    assert resp["frases"] == RESPOSTAS["frases"]
    assert resp["rapport"] is False
    assert "# Voz da loja" in vigente["texto_prompt"]
    (versao,) = await amb.versoes(loja)
    assert versao.situacao is SituacaoPerfil.APROVADO
    assert versao.enviado_por == amb.usuario_id
    assert versao.aceite_texto == TEXTO_ACEITE
    # vale na hora: a leitura seguinte ja traz a versao em uso
    estado = (await amb.client.get(amb.url(loja))).json()
    assert estado["vigente"]["numero"] == 1


async def test_envio_sem_aceite_422(amb: Amb) -> None:
    loja = await amb.loja()
    r = await amb.enviar(loja, aceite=False)
    assert r.status_code == 422
    assert r.json() == {
        "erros": [{"caminho": "aceite", "mensagem": "Marque o aceite para enviar."}]
    }
    assert await amb.versoes(loja) == []  # nada gravado


async def test_envio_sem_o_campo_aceite_tambem_e_422(amb: Amb) -> None:
    loja = await amb.loja()
    r = await amb.client.post(amb.url(loja, "/versoes"), json=RESPOSTAS)
    assert r.status_code == 422
    assert _campos(r) == ["aceite"]
    assert await amb.versoes(loja) == []


async def test_envio_sem_os_campos_novos_usa_os_padroes(amb: Amb) -> None:
    loja = await amb.loja()
    basico = {k: RESPOSTAS[k] for k in ("tom", "emoji", "ritmo")}
    r = await amb.enviar(loja, basico)
    assert r.status_code == 201, r.text
    resp = r.json()["vigente"]["respostas"]
    assert resp["cumprimentos"] == [] and resp["frases"] == [] and resp["rapport"] is True


async def test_nova_versao_substitui_a_anterior(amb: Amb) -> None:
    loja = await amb.loja()
    await amb.enviar(loja)
    r = await amb.enviar(loja, {**RESPOSTAS, "tom": "formal"})
    assert r.json()["vigente"]["numero"] == 2
    versoes = await amb.versoes(loja)
    assert [(v.numero, v.situacao) for v in versoes] == [
        (2, SituacaoPerfil.APROVADO),
        (1, SituacaoPerfil.SUBSTITUIDO),
    ]


async def test_sem_limite_diario_nem_429(amb: Amb) -> None:
    loja = await amb.loja()
    for esperado in range(1, 5):
        r = await amb.enviar(loja)
        assert r.status_code == 201
        assert r.json()["vigente"]["numero"] == esperado
    assert len(await amb.versoes(loja)) == 4


# --- 422 ----------------------------------------------------------------------------------------


async def test_422_com_caminho(amb: Amb) -> None:
    loja = await amb.loja()
    r = await amb.enviar(loja, {**RESPOSTAS, "frases": ["Tudo certo", "Seu merda, some daqui"]})
    assert r.status_code == 422
    assert _campos(r) == ["frases.1"]
    assert await amb.versoes(loja) == []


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


# --- ativar / desativar ---------------------------------------------------------------------------


async def test_desativar_e_ativar(amb: Amb) -> None:
    loja = await amb.loja()
    r = await amb.client.post(amb.url(loja, "/desativar"))
    assert r.status_code == 200 and r.json()["ativo"] is False
    assert (await amb.client.get(amb.url(loja))).json()["ativo"] is False
    r = await amb.client.post(amb.url(loja, "/ativar"))
    assert r.status_code == 200 and r.json()["ativo"] is True


# --- nada de teste automatico -----------------------------------------------------------------


async def test_o_estado_depois_de_derrubar_mostra_a_recusada_com_o_motivo(amb: Amb) -> None:
    loja = await amb.loja()
    await amb.enviar(loja)
    async with amb.factory() as s:
        await s.execute(
            text(
                "UPDATE perfis_atendimento SET situacao = 'recusado',"
                " motivo_recusa = 'Tom errado' WHERE loja_id = :l"
            ),
            {"l": loja},
        )
        await s.commit()
    estado = (await amb.client.get(amb.url(loja))).json()
    assert estado["vigente"] is None
    assert estado["recusada"]["motivo_recusa"] == "Tom errado"
    assert estado["recusada"]["situacao"] == "recusado"
