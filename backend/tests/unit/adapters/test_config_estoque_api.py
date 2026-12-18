"""`/config/estoque` com o estoque vindo do ERP (spec 058): `origem` no GET e 409 no PUT.

Casos de uso em memoria, sem banco nem rede.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Any
from uuid import UUID

import httpx
import pytest

from app.application.config.memoria import MemoriaConexaoErp, criar_casos_em_memoria
from app.domain.conexao_erp import ConexaoErp
from app.infra.dependencias import get_casos_config, get_session
from app.main import app

LINHA = {
    "sku": "IP16-128-PT",
    "marca": "Apple",
    "modelo": "iPhone 16",
    "capacidade_gb": 128,
    "cor": "Preto",
    "condicao": "novo",
    "preco_pix": "4500",
    "quantidade": 3,
    "bateria_pct": None,
}
CORPO = {"estoque": [LINHA]}
MENSAGEM_409 = "O estoque desta loja vem do ERP. Para mudar um aparelho, use a tela Estoque."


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
        return f"/lojas/{self.loja}/config/estoque"

    async def conectar_erp(self, **campos: Any) -> None:
        await self.conexoes.salvar(ConexaoErp(loja_id=self.loja, system_unit_id=4, **campos))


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


async def test_get_sem_conexao_traz_origem_loja(amb: Ambiente) -> None:
    r = await amb.client.get(amb.url())
    assert r.status_code == 200
    assert r.json() == {"estoque": [], "origem": "loja"}


@pytest.mark.parametrize("ativo", [True, False])
async def test_get_com_conexao_salva_traz_origem_erp(amb: Ambiente, ativo: bool) -> None:
    await amb.conectar_erp(ativo=ativo)
    r = await amb.client.get(amb.url())
    assert r.status_code == 200
    assert r.json()["origem"] == "erp"


async def test_put_sem_erp_grava_e_ignora_origem_no_corpo(amb: Ambiente) -> None:
    r = await amb.client.put(amb.url(), json={**CORPO, "origem": "erp"})
    assert r.status_code == 200
    assert r.json()["origem"] == "loja"
    assert [x["sku"] for x in r.json()["estoque"]] == ["IP16-128-PT"]
    assert amb.sessao.commits == 1


async def test_put_com_erp_devolve_409_e_nao_muda_o_estoque(amb: Ambiente) -> None:
    await amb.client.put(amb.url(), json=CORPO)
    await amb.conectar_erp()
    novo = {"estoque": [{**LINHA, "sku": "OUTRO"}]}
    r = await amb.client.put(amb.url(), json=novo)
    assert r.status_code == 409
    corpo = r.json()
    assert corpo["codigo"] == "estoque_do_erp"
    assert corpo["mensagem"] == MENSAGEM_409
    assert corpo["erros"] == [{"caminho": "estoque", "mensagem": MENSAGEM_409}]
    lido = (await amb.client.get(amb.url())).json()
    assert [x["sku"] for x in lido["estoque"]] == ["IP16-128-PT"]
    assert amb.sessao.commits == 1  # so o PUT de antes


def test_corpo_do_put_nao_tem_origem() -> None:
    """O cliente TS exige campo com padrao: `origem` so na saida (CI de 2026-12-17)."""
    esquema = app.openapi()
    corpo = esquema["paths"]["/lojas/{loja_id}/config/estoque"]["put"]["requestBody"]
    ref = corpo["content"]["application/json"]["schema"]["$ref"].split("/")[-1]
    assert "origem" not in esquema["components"]["schemas"][ref]["properties"]
