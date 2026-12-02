"""Rotas do onboarding com fakes em memoria (sem banco nem Redis)."""

from collections.abc import AsyncIterator
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

import httpx
import pytest

from app.application.onboarding import (
    CasosOnboarding,
    ChecklistFalso,
    ConexaoWhatsappFalsa,
    RepositorioOnboardingEmMemoria,
    SituacaoLojasEmMemoria,
)
from app.application.relogio import RelogioParedeFalso
from app.domain.onboarding import SituacaoAgente
from app.infra.dependencias import get_casos_onboarding, get_session
from app.main import app

CHAVES = (
    "perfil",
    "vendedores",
    "regras_preco",
    "pagamento",
    "taxas",
    "tabela_troca",
    "estoque",
    "mapeamento_sku",
)
AGORA = datetime(2026, 12, 2, 12, 0, tzinfo=UTC)
NEGOCIO_COMPLETO: dict[str, Any] = {
    "atendimentos_mes": "de_100_a_500",
    "vendedores": "de_2_a_5",
    "condicao": "ambos",
    "marcas": ["apple", "samsung"],
    "aceita_troca": True,
    "ticket_medio": "de_1500_a_3000",
    "erp": "nenhum",
    "canais": ["whatsapp"],
    "objetivos": ["responder_rapido"],
}


class SessaoFalsa:
    def __init__(self) -> None:
        self.commits = 0

    async def commit(self) -> None:
        self.commits += 1


class Ambiente:
    def __init__(self, client: httpx.AsyncClient, loja: UUID) -> None:
        self.client = client
        self.loja = loja
        self.situacoes = SituacaoLojasEmMemoria()
        self.checklist = ChecklistFalso({c: True for c in CHAVES})
        self.whatsapp = ConexaoWhatsappFalsa(True)
        self.sessao = SessaoFalsa()

    def url(self, sufixo: str = "") -> str:
        return f"/lojas/{self.loja}/onboarding{sufixo}"


@pytest.fixture
async def amb() -> AsyncIterator[Ambiente]:
    loja = uuid4()
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://t") as c:
        a = Ambiente(c, loja)
        a.situacoes.adicionar(loja, "Loja", "dono@loja.com")
        casos = CasosOnboarding(
            RepositorioOnboardingEmMemoria(),
            a.situacoes,
            a.checklist,
            a.whatsapp,
            RelogioParedeFalso(AGORA),
        )

        async def _sessao() -> AsyncIterator[SessaoFalsa]:
            yield a.sessao

        app.dependency_overrides[get_session] = _sessao
        app.dependency_overrides[get_casos_onboarding] = lambda: casos
        yield a
    app.dependency_overrides.clear()


async def test_estado_inicial(amb: Ambiente) -> None:
    r = await amb.client.get(amb.url())
    assert r.status_code == 200
    corpo = r.json()
    assert corpo["situacao"] == "aguardando_onboarding"
    assert corpo["enviado_em"] is None
    assert corpo["total"] == 10 and corpo["negocio_editavel"] is True
    assert corpo["pode_enviar"] is False
    assert [a["aba"] for a in corpo["abas"]][:2] == ["negocio", "loja"]
    negocio = next(a for a in corpo["abas"] if a["aba"] == "negocio")
    assert negocio["completa"] is False and negocio["pendencias"]
    assert corpo["negocio"]["marcas"] == []


async def test_loja_inexistente_404(amb: Ambiente) -> None:
    r = await amb.client.get(f"/lojas/{uuid4()}/onboarding")
    assert r.status_code == 404


async def test_salvar_negocio_devolve_o_estado_e_comita(amb: Ambiente) -> None:
    r = await amb.client.put(amb.url("/negocio"), json=NEGOCIO_COMPLETO)
    assert r.status_code == 200
    corpo = r.json()
    assert corpo["negocio"]["atendimentos_mes"] == "de_100_a_500"
    assert sorted(corpo["negocio"]["marcas"]) == ["apple", "samsung"]
    assert next(a for a in corpo["abas"] if a["aba"] == "negocio")["completa"] is True
    assert amb.sessao.commits == 1
    assert (await amb.client.get(amb.url())).json()["negocio"] == corpo["negocio"]


async def test_salvar_parcial_e_permitido(amb: Ambiente) -> None:
    r = await amb.client.put(amb.url("/negocio"), json={"condicao": "novos"})
    assert r.status_code == 200
    assert r.json()["negocio"]["condicao"] == "novos"


async def test_erp_outro_sem_nome_422(amb: Ambiente) -> None:
    r = await amb.client.put(amb.url("/negocio"), json={"erp": "outro"})
    assert r.status_code == 422
    assert r.json()["erros"][0]["caminho"] == "erp_outro"
    assert amb.sessao.commits == 0


async def test_valor_fora_das_opcoes_422(amb: Ambiente) -> None:
    r = await amb.client.put(amb.url("/negocio"), json={"condicao": "bagunca"})
    assert r.status_code == 422
    assert r.json()["erros"][0]["caminho"] == "condicao"


async def test_negocio_409_liberado(amb: Ambiente) -> None:
    amb.situacoes.adicionar(amb.loja, "Loja", "dono@loja.com", SituacaoAgente.LIBERADO)
    r = await amb.client.put(amb.url("/negocio"), json={"condicao": "novos"})
    assert r.status_code == 409
    erros = r.json()["erros"]
    assert len(erros) == 1 and erros[0]["caminho"] == "onboarding"
    assert (
        erros[0]["mensagem"]
        == "A loja já foi liberada: as respostas do negócio ficam só para consulta."
    )
    assert amb.sessao.commits == 0


async def test_adiar_abas_guarda_o_conjunto_inteiro(amb: Ambiente) -> None:
    amb.checklist.itens["taxas"] = False  # aba ja preenchida pelos dados nao conta como adiada
    amb.checklist.itens["tabela_troca"] = False
    r = await amb.client.put(amb.url("/adiadas"), json={"abas": ["taxas", "troca"]})
    assert r.status_code == 200
    adiadas = {a["aba"] for a in r.json()["abas"] if a["adiada"]}
    assert adiadas == {"taxas", "troca"}
    r = await amb.client.put(amb.url("/adiadas"), json={"abas": []})
    assert not any(a["adiada"] for a in r.json()["abas"])
    assert amb.sessao.commits == 2


async def test_adiar_negocio_422(amb: Ambiente) -> None:
    r = await amb.client.put(amb.url("/adiadas"), json={"abas": ["negocio"]})
    assert r.status_code == 422
    assert r.json()["erros"][0]["caminho"] == "abas"


async def test_enviar_incompleto_409(amb: Ambiente) -> None:
    amb.checklist.itens["perfil"] = False
    amb.checklist.itens["taxas"] = False
    r = await amb.client.post(amb.url("/enviar"))
    assert r.status_code == 409
    erros = r.json()["erros"]
    assert len(erros) >= 3  # negocio, perfil e taxas
    assert {e["caminho"] for e in erros} == {"onboarding"}
    assert any("Taxas" in e["mensagem"] for e in erros)
    assert amb.sessao.commits == 0


async def test_enviar_completo_200_aguardando_liberacao(amb: Ambiente) -> None:
    await amb.client.put(amb.url("/negocio"), json=NEGOCIO_COMPLETO)
    r = await amb.client.post(amb.url("/enviar"))
    assert r.status_code == 200
    corpo = r.json()
    assert corpo["situacao"] == "aguardando_liberacao"
    assert corpo["enviado_em"].startswith("2026-12-02T12:00:00")
    assert corpo["negocio_editavel"] is True and corpo["pode_enviar"] is False
    assert amb.sessao.commits == 2


async def test_enviar_de_novo_409_ja_enviado(amb: Ambiente) -> None:
    await amb.client.put(amb.url("/negocio"), json=NEGOCIO_COMPLETO)
    await amb.client.post(amb.url("/enviar"))
    r = await amb.client.post(amb.url("/enviar"))
    assert r.status_code == 409
    assert r.json()["erros"] == [{"caminho": "onboarding", "mensagem": "Onboarding já enviado."}]


async def test_whatsapp_fora_conta_como_pendencia(amb: Ambiente) -> None:
    amb.whatsapp.estado = None
    await amb.client.put(amb.url("/negocio"), json=NEGOCIO_COMPLETO)
    r = await amb.client.post(amb.url("/enviar"))
    assert r.status_code == 409
    assert any("WhatsApp" in e["mensagem"] for e in r.json()["erros"])
