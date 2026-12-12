"""API da configuracao do follow-up, com o app real e um banco de teste isolado."""

from collections.abc import AsyncIterator
from typing import Any
from uuid import uuid4

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.infra.dependencias import get_session
from app.main import app
from tests.integration.conftest import aplicar_migrations
from tests.integration.lojas import criar_loja_no_banco

pytestmark = pytest.mark.integration

CORPO: dict[str, Any] = {
    "ligado": True,
    "horas_por_etapa": {"interesse_qualificado": 2, "interesse_identificado": 24},
    "max_tentativas": 3,
    "intervalo_horas": 12,
    "hora_inicio": "08:30",
    "hora_fim": "19:00",
    "max_dias_parado": 5,
    "textos_etapas": {
        "reabordagem": "Oi! Ainda posso ajudar?",
        "encerramento": "Fico à disposição.",
    },
    "recontato_antecedencia_dias": 3,
    "retorno_ia_minutos": 10,
    "retorno_apos_fala_vendedor": False,
    "retorno_cliente_calado": False,
    "retorno_calado_minutos": 30,
}


@pytest.fixture
async def client(db_url: str) -> AsyncIterator[httpx.AsyncClient]:
    await aplicar_migrations(db_url)
    engine = create_async_engine(db_url)
    factory = async_sessionmaker(engine, expire_on_commit=False)

    async def _sessao() -> AsyncIterator[AsyncSession]:
        async with factory() as s:
            try:
                yield s
            except BaseException:
                await s.rollback()
                raise

    app.dependency_overrides[get_session] = _sessao
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as c:
        yield c
    app.dependency_overrides.clear()
    await engine.dispose()


async def _loja(client: httpx.AsyncClient) -> str:
    return await criar_loja_no_banco("Loja")


async def test_loja_sem_configuracao_vem_desligada_com_padroes(client: httpx.AsyncClient) -> None:
    loja = await _loja(client)
    r = await client.get(f"/lojas/{loja}/config/followup")
    assert r.status_code == 200
    corpo = r.json()
    assert corpo["ligado"] is False
    assert corpo["horas_por_etapa"]["interesse_qualificado"] == 2
    assert (corpo["hora_inicio"], corpo["hora_fim"]) == ("09:00", "18:00")
    assert (corpo["intervalo_horas"], corpo["max_tentativas"]) == (48, 3)
    assert corpo["textos_etapas"] is None
    assert corpo["recontato_antecedencia_dias"] == 2
    assert corpo["retorno_ia_minutos"] == 5


async def test_salva_e_le_de_volta(client: httpx.AsyncClient) -> None:
    loja = await _loja(client)
    r = await client.put(f"/lojas/{loja}/config/followup", json=CORPO)
    assert r.status_code == 200, r.text
    assert r.json() == CORPO
    assert (await client.get(f"/lojas/{loja}/config/followup")).json() == CORPO
    # regravar atualiza (upsert)
    r2 = await client.put(
        f"/lojas/{loja}/config/followup", json={**CORPO, "ligado": False, "max_tentativas": 1}
    )
    assert r2.status_code == 200
    atual = (await client.get(f"/lojas/{loja}/config/followup")).json()
    assert (atual["ligado"], atual["max_tentativas"]) == (False, 1)


async def test_recusa_configuracao_invalida_com_erro_por_campo(client: httpx.AsyncClient) -> None:
    loja = await _loja(client)
    r = await client.put(f"/lojas/{loja}/config/followup", json={**CORPO, "max_tentativas": 0})
    assert r.status_code == 422
    assert r.json()["erros"][0]["caminho"] == "max_tentativas"
    r = await client.put(
        f"/lojas/{loja}/config/followup", json={**CORPO, "horas_por_etapa": {"venda_fechada": 1}}
    )
    assert r.status_code == 422
    assert r.json()["erros"][0]["caminho"] == "horas_por_etapa.venda_fechada"


async def test_loja_inexistente_da_404(client: httpx.AsyncClient) -> None:
    r = await client.get(f"/lojas/{uuid4()}/config/followup")
    assert r.status_code == 404


async def test_corpo_sem_campos_novos_assume_os_padroes(client: httpx.AsyncClient) -> None:
    loja = await _loja(client)
    antigo = {
        k: v for k, v in CORPO.items() if k not in ("textos_etapas", "recontato_antecedencia_dias")
    }
    r = await client.put(f"/lojas/{loja}/config/followup", json=antigo)
    assert r.status_code == 200, r.text
    assert r.json()["textos_etapas"] is None
    assert r.json()["recontato_antecedencia_dias"] == 2


async def test_antecedencia_negativa_da_422_no_campo(client: httpx.AsyncClient) -> None:
    loja = await _loja(client)
    r = await client.put(
        f"/lojas/{loja}/config/followup", json={**CORPO, "recontato_antecedencia_dias": -1}
    )
    assert r.status_code == 422
    assert r.json()["erros"][0]["caminho"] == "recontato_antecedencia_dias"


async def test_texto_de_etapa_invalido_da_422_no_campo(client: httpx.AsyncClient) -> None:
    loja = await _loja(client)
    r = await client.put(
        f"/lojas/{loja}/config/followup",
        json={**CORPO, "textos_etapas": {"reabordagem": "a" * 501}},
    )
    assert r.status_code == 422
    assert r.json()["erros"][0]["caminho"] == "textos_etapas.reabordagem"
    r = await client.put(
        f"/lojas/{loja}/config/followup", json={**CORPO, "textos_etapas": {"outra": "x"}}
    )
    assert r.status_code == 422
    assert r.json()["erros"][0]["caminho"] == "textos_etapas.outra"


async def test_prazo_nulo_significa_ia_nunca_volta(client: httpx.AsyncClient) -> None:
    loja = await _loja(client)
    r = await client.put(
        f"/lojas/{loja}/config/followup", json={**CORPO, "retorno_ia_minutos": None}
    )
    assert r.status_code == 200, r.text
    assert r.json()["retorno_ia_minutos"] is None
    assert (await client.get(f"/lojas/{loja}/config/followup")).json()["retorno_ia_minutos"] is None


async def test_corpo_sem_o_prazo_assume_5(client: httpx.AsyncClient) -> None:
    loja = await _loja(client)
    antigo = {k: v for k, v in CORPO.items() if k != "retorno_ia_minutos"}
    r = await client.put(f"/lojas/{loja}/config/followup", json=antigo)
    assert r.status_code == 200, r.text
    assert r.json()["retorno_ia_minutos"] == 5


@pytest.mark.parametrize("minutos", [1, 61, 70])
async def test_prazo_fora_de_2_a_60_da_422_no_campo(
    client: httpx.AsyncClient, minutos: int
) -> None:
    loja = await _loja(client)
    r = await client.put(
        f"/lojas/{loja}/config/followup", json={**CORPO, "retorno_ia_minutos": minutos}
    )
    assert r.status_code == 422
    assert r.json()["erros"][0]["caminho"] == "retorno_ia_minutos"


# --- opcoes do retorno da IA (spec 032) ----------------------------------------------------------


async def test_opcoes_do_retorno(client: httpx.AsyncClient) -> None:
    """Padrao ligado e 15 min; grava e le de volta; corpo antigo (sem os campos) assume o padrao."""
    loja = await _loja(client)
    padrao = (await client.get(f"/lojas/{loja}/config/followup")).json()
    assert padrao["retorno_apos_fala_vendedor"] is True
    assert padrao["retorno_cliente_calado"] is True
    assert padrao["retorno_calado_minutos"] == 15

    r = await client.put(f"/lojas/{loja}/config/followup", json=CORPO)
    assert r.status_code == 200, r.text
    assert r.json()["retorno_apos_fala_vendedor"] is False
    assert r.json()["retorno_cliente_calado"] is False
    assert r.json()["retorno_calado_minutos"] == 30
    lido = (await client.get(f"/lojas/{loja}/config/followup")).json()
    assert (lido["retorno_apos_fala_vendedor"], lido["retorno_calado_minutos"]) == (False, 30)

    antigo = {
        k: v
        for k, v in CORPO.items()
        if k
        not in ("retorno_apos_fala_vendedor", "retorno_cliente_calado", "retorno_calado_minutos")
    }
    r = await client.put(f"/lojas/{loja}/config/followup", json=antigo)
    assert r.status_code == 200, r.text
    assert r.json()["retorno_apos_fala_vendedor"] is True
    assert r.json()["retorno_cliente_calado"] is True
    assert r.json()["retorno_calado_minutos"] == 15


@pytest.mark.parametrize("minutos", [0, 4, 121])
async def test_retorno_calado_fora_de_5_a_120_da_422_no_campo(
    client: httpx.AsyncClient, minutos: int
) -> None:
    loja = await _loja(client)
    r = await client.put(
        f"/lojas/{loja}/config/followup", json={**CORPO, "retorno_calado_minutos": minutos}
    )
    assert r.status_code == 422
    assert r.json()["erros"][0]["caminho"] == "retorno_calado_minutos"
