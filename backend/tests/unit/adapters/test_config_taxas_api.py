"""`/config/taxas` com taxas do ERP (spec 038): origem no GET e 409 `taxas_do_erp` no PUT.

Casos de uso em memoria, sem banco nem rede.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

import httpx
import pytest

from app.application.config.conexao_erp import ConfigurarConexaoErp
from app.application.config.credencial_erp import EstadoCredencial
from app.application.config.memoria import MemoriaConexaoErp, criar_casos_em_memoria
from app.application.taxas_erp import FonteTaxasErp, PuxarTaxasErp, SincronizarTaxasErp
from app.domain.conexao_erp import ConexaoErp
from app.domain.credencial_erp import TipoCredencial
from app.domain.taxas_erp import FormaPagamentoErp
from app.infra.dependencias import (
    get_casos_config,
    get_configurar_conexao_erp,
    get_puxar_taxas_erp,
    get_session,
)
from app.main import app

EM = datetime(2026, 12, 15, 12, 0, tzinfo=UTC)
CORPO = {"taxas": [{"chave": 1, "bandeira": "mastercard", "taxa_pct": "2.5"}]}
MENSAGEM_409 = (
    "As taxas vêm do ERP. Para editar, desligue 'Usar as taxas do cartão do ERP' em Ajustes."
)


CREDITO = FormaPagamentoErp(
    "Cartão de crédito", True, tuple((n, Decimal(str(2 + n))) for n in range(1, 13))
)


class FonteFalsa:
    def __init__(self) -> None:
        self.formas = [CREDITO]
        self.falha: Exception | None = None

    async def ler_formas_pagamento(self, system_unit_id: int) -> list[FormaPagamentoErp]:
        if self.falha is not None:
            raise self.falha
        return self.formas


class FontesFalsas:
    def __init__(self, fonte: FonteTaxasErp) -> None:
        self.fonte = fonte

    async def para_loja(self, loja_id: UUID) -> FonteTaxasErp | None:
        return self.fonte


class CredenciaisFalsas:
    def __init__(self) -> None:
        self.chaves: set[UUID] = set()

    async def estado(self, loja_id: UUID) -> EstadoCredencial:
        if loja_id in self.chaves:
            return EstadoCredencial(True, TipoCredencial.CHAVE, EM)
        return EstadoCredencial(False, None, None)


class SessaoFalsa:
    def __init__(self) -> None:
        self.commits = 0

    async def commit(self) -> None:
        self.commits += 1

    async def rollback(self) -> None:
        return None


@dataclass
class Ambiente:
    client: httpx.AsyncClient
    loja: UUID
    conexoes: MemoriaConexaoErp
    sessao: SessaoFalsa
    fonte: FonteFalsa
    credenciais: CredenciaisFalsas

    def url(self) -> str:
        return f"/lojas/{self.loja}/config/taxas"

    def url_puxar(self) -> str:
        return f"{self.url()}/puxar-erp"

    async def conectar(self, **campos: Any) -> None:
        """Conexao salva e chave colada: o ERP esta pronto para o botao."""
        await self.conexoes.salvar(ConexaoErp(loja_id=self.loja, system_unit_id=4, **campos))
        self.credenciais.chaves.add(self.loja)

    async def do_erp(self, **campos: Any) -> None:
        await self.conexoes.salvar(ConexaoErp(loja_id=self.loja, system_unit_id=4, **campos))
        await self.conexoes.registrar_taxas(
            self.loja, do_erp=True, em=EM, avisos=["O ERP não tem taxa de débito"]
        )


@pytest.fixture
async def amb() -> AsyncIterator[Ambiente]:
    conexoes = MemoriaConexaoErp()
    casos = criar_casos_em_memoria(conexoes_erp=conexoes)
    loja = await casos.criar_loja("Loja")
    sessao = SessaoFalsa()
    fonte, credenciais = FonteFalsa(), CredenciaisFalsas()
    sincronizar = SincronizarTaxasErp(
        conexoes,
        casos.config,
        FontesFalsas(fonte),
        agora=lambda: EM,
        commit=sessao.commit,
        rollback=sessao.rollback,
    )

    async def _sessao() -> AsyncIterator[SessaoFalsa]:
        yield sessao

    app.dependency_overrides[get_session] = _sessao
    app.dependency_overrides[get_casos_config] = lambda: casos
    app.dependency_overrides[get_configurar_conexao_erp] = lambda: ConfigurarConexaoErp(
        casos.lojas, conexoes
    )
    app.dependency_overrides[get_puxar_taxas_erp] = lambda: PuxarTaxasErp(
        conexoes, credenciais, sincronizar, commit=sessao.commit
    )
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as c:
        yield Ambiente(c, loja, conexoes, sessao, fonte, credenciais)
    app.dependency_overrides.clear()


async def test_get_sem_conexao_e_planilha(amb: Ambiente) -> None:
    r = await amb.client.get(amb.url())
    assert r.status_code == 200
    assert r.json() == {
        "taxas": [],
        "origem": "planilha",
        "sincronizadas_em": None,
        "avisos": [],
        "erp_conectado": False,
    }


async def test_get_com_taxas_do_erp_traz_origem_data_e_avisos(amb: Ambiente) -> None:
    await amb.do_erp()
    r = await amb.client.get(amb.url())
    corpo = r.json()
    assert corpo["origem"] == "erp"
    assert corpo["sincronizadas_em"] == "2026-12-15T12:00:00Z"
    assert corpo["avisos"] == ["O ERP não tem taxa de débito"]


async def test_get_com_a_opcao_desligada_volta_a_planilha_sem_avisos_velhos(
    amb: Ambiente,
) -> None:
    await amb.do_erp(usar_taxas_erp=False)
    corpo = (await amb.client.get(amb.url())).json()
    assert (corpo["origem"], corpo["sincronizadas_em"], corpo["avisos"]) == ("planilha", None, [])


async def test_put_taxas_409_quando_do_erp(amb: Ambiente) -> None:
    await amb.do_erp()
    r = await amb.client.put(amb.url(), json=CORPO)
    assert r.status_code == 409
    corpo = r.json()
    assert corpo["codigo"] == "taxas_do_erp"
    assert corpo["erros"] == [{"caminho": "taxas", "mensagem": MENSAGEM_409}]
    assert corpo["mensagem"] == MENSAGEM_409
    assert amb.sessao.commits == 0
    assert (await amb.client.get(amb.url())).json()["taxas"] == []


async def test_put_taxas_funciona_sem_conexao_ou_com_taxas_da_planilha(amb: Ambiente) -> None:
    assert (await amb.client.put(amb.url(), json=CORPO)).status_code == 200
    # com a conexao, mas a tabela vem da planilha (ou a opcao esta desligada)
    await amb.conexoes.salvar(ConexaoErp(loja_id=amb.loja, system_unit_id=4))
    assert (await amb.client.put(amb.url(), json=CORPO)).status_code == 200
    await amb.do_erp(usar_taxas_erp=False)
    assert (await amb.client.put(amb.url(), json=CORPO)).status_code == 200
    assert amb.sessao.commits == 3


# --- puxar as taxas do ERP (spec 061) ---------------------------------------------------------


async def test_get_taxas_erp_conectado(amb: Ambiente) -> None:
    assert (await amb.client.get(amb.url())).json()["erp_conectado"] is False

    await amb.conexoes.salvar(ConexaoErp(loja_id=amb.loja, system_unit_id=4))  # sem chave
    assert (await amb.client.get(amb.url())).json()["erp_conectado"] is False

    amb.credenciais.chaves.add(amb.loja)  # conexao salva e chave colada
    assert (await amb.client.get(amb.url())).json()["erp_conectado"] is True


async def test_get_taxas_sem_conexao_com_chave_nao_esta_conectado(amb: Ambiente) -> None:
    amb.credenciais.chaves.add(amb.loja)
    assert (await amb.client.get(amb.url())).json()["erp_conectado"] is False


async def test_put_ignora_erp_conectado_do_corpo(amb: Ambiente) -> None:
    r = await amb.client.put(amb.url(), json={**CORPO, "erp_conectado": True})
    assert r.status_code == 200
    assert r.json()["erp_conectado"] is False


async def test_puxar_erp_rota(amb: Ambiente) -> None:
    await amb.conectar()

    r = await amb.client.post(amb.url_puxar())

    assert r.status_code == 200, r.text
    corpo = r.json()
    assert corpo["status"] == "aplicado"
    assert corpo["avisos"] == ["O ERP não tem taxa de débito"]
    assert corpo["taxas"]["origem"] == "erp"
    assert corpo["taxas"]["sincronizadas_em"] == "2026-12-15T12:00:00Z"
    assert corpo["taxas"]["erp_conectado"] is True
    credito_1x = [t for t in corpo["taxas"]["taxas"] if t["chave"] == 1]
    assert credito_1x and all(Decimal(t["taxa_pct"]) == Decimal("3") for t in credito_1x)
    # o GET seguinte ja ve a grade do ERP
    assert (await amb.client.get(amb.url())).json()["origem"] == "erp"
    assert amb.sessao.commits >= 1


async def test_puxar_erp_religa_a_opcao_desligada(amb: Ambiente) -> None:
    await amb.conectar(usar_taxas_erp=False)

    r = await amb.client.post(amb.url_puxar())

    assert r.json()["status"] == "aplicado"
    conexao = await amb.conexoes.obter(amb.loja)
    assert conexao is not None and conexao.usar_taxas_erp is True


async def test_puxar_erp_fora_e_200_com_status_erro(amb: Ambiente) -> None:
    await amb.conectar()
    amb.fonte.falha = RuntimeError("Mercado Phone respondeu HTTP 503")

    r = await amb.client.post(amb.url_puxar())

    assert r.status_code == 200
    corpo = r.json()
    assert corpo["status"] == "erro"
    assert corpo["avisos"] == [
        "Não foi possível ler as taxas do ERP: Mercado Phone respondeu HTTP 503"
    ]
    assert corpo["taxas"]["origem"] == "planilha"
    assert corpo["taxas"]["taxas"] == []


async def test_puxar_erp_409(amb: Ambiente) -> None:
    r = await amb.client.post(amb.url_puxar())  # sem conexao salva
    assert r.status_code == 409
    assert r.json()["erros"][0]["caminho"] == "conexao"

    await amb.conexoes.salvar(ConexaoErp(loja_id=amb.loja, system_unit_id=4))  # sem chave
    r = await amb.client.post(amb.url_puxar())
    assert r.status_code == 409
    assert r.json()["codigo"] == "sem_chave"
    assert r.json()["erros"][0]["mensagem"] == "Cole a chave do Mercado Phone em Ajustes."


async def test_puxar_erp_loja_inexistente_404(amb: Ambiente) -> None:
    r = await amb.client.post(f"/lojas/{UUID(int=99)}/config/taxas/puxar-erp")
    assert r.status_code == 404
