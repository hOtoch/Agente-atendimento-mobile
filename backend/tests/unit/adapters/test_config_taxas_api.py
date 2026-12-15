"""`/config/taxas` com taxas do ERP (spec 038): origem no GET e 409 `taxas_do_erp` no PUT.

Casos de uso em memoria, sem banco nem rede.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

import httpx
import pytest

from app.application.config.memoria import MemoriaConexaoErp, criar_casos_em_memoria
from app.domain.conexao_erp import ConexaoErp
from app.infra.dependencias import get_casos_config, get_session
from app.main import app

EM = datetime(2026, 12, 15, 12, 0, tzinfo=UTC)
CORPO = {"taxas": [{"chave": 1, "bandeira": "mastercard", "taxa_pct": "2.5"}]}
MENSAGEM_409 = (
    "As taxas vêm do ERP. Para editar, desligue 'Usar as taxas do cartão do ERP' em Ajustes."
)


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

    def url(self) -> str:
        return f"/lojas/{self.loja}/config/taxas"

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

    async def _sessao() -> AsyncIterator[SessaoFalsa]:
        yield sessao

    app.dependency_overrides[get_session] = _sessao
    app.dependency_overrides[get_casos_config] = lambda: casos
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as c:
        yield Ambiente(c, loja, conexoes, sessao)
    app.dependency_overrides.clear()


async def test_get_sem_conexao_e_planilha(amb: Ambiente) -> None:
    r = await amb.client.get(amb.url())
    assert r.status_code == 200
    assert r.json() == {"taxas": [], "origem": "planilha", "sincronizadas_em": None, "avisos": []}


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
