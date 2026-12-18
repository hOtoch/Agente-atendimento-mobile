"""Caso de uso `PuxarTaxasErp` (spec 061): o botao "Puxar taxas do ERP agora" da aba Taxas.

Fontes e repositorios em memoria, sem rede nem banco. O caso de uso so reaproveita o
`SincronizarTaxasErp`: o estoque nunca e lido.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID, uuid4

import pytest

from app.application.config.credencial_erp import EstadoCredencial
from app.application.config.memoria import MemoriaConexaoErp, MemoriaConfigLoja
from app.application.estoque_erp import ConexaoErpNaoConfigurada, LojaSemChaveErp
from app.application.taxas_erp import (
    AVISO_SEM_TAXAS,
    FonteTaxasErp,
    PuxarTaxasErp,
    SincronizarTaxasErp,
)
from app.domain.conexao_erp import ConexaoErp
from app.domain.credencial_erp import TipoCredencial
from app.domain.pagamento import TabelaTaxas
from app.domain.taxas_erp import FormaPagamentoErp
from app.domain.valores import Bandeira

AGORA = datetime(2026, 12, 18, 12, 0, tzinfo=UTC)
TABELA_ANTIGA = TabelaTaxas({(1, Bandeira.MASTERCARD): Decimal("9.99")})


def forma(nome: str, taxas: dict[int, str]) -> FormaPagamentoErp:
    return FormaPagamentoErp(nome, True, tuple((p, Decimal(v)) for p, v in taxas.items()))


CREDITO = forma("Cartão de crédito", {n: str(2 + n) for n in range(1, 13)})
DEBITO = forma("Cartão de débito", {1: "1.5"})


class FonteFalsa:
    """Fonte do ERP da loja. `ler_estoque` existe so para provar que ninguem a chama."""

    def __init__(self, formas: list[FormaPagamentoErp]) -> None:
        self.formas = formas
        self.falha: Exception | None = None
        self.lidas: list[int] = []
        self.estoque_lido = 0

    async def ler_formas_pagamento(self, system_unit_id: int) -> list[FormaPagamentoErp]:
        self.lidas.append(system_unit_id)
        if self.falha is not None:
            raise self.falha
        return self.formas

    async def ler_estoque(self, system_unit_id: int) -> list[object]:
        self.estoque_lido += 1
        return []


class FontesFalsas:
    def __init__(self, fonte: FonteTaxasErp | None) -> None:
        self.fonte = fonte

    async def para_loja(self, loja_id: UUID) -> FonteTaxasErp | None:
        return self.fonte


class CredenciaisFalsas:
    """So o `estado` (sem decifrar) e usado pelo caso de uso."""

    def __init__(self) -> None:
        self.chaves: set[UUID] = set()

    async def estado(self, loja_id: UUID) -> EstadoCredencial:
        if loja_id in self.chaves:
            return EstadoCredencial(True, TipoCredencial.CHAVE, AGORA)
        return EstadoCredencial(False, None, None)


@dataclass
class Cenario:
    caso: PuxarTaxasErp
    fonte: FonteFalsa
    conexoes: MemoriaConexaoErp
    config: MemoriaConfigLoja
    credenciais: CredenciaisFalsas
    transacoes: list[str] = field(default_factory=list)

    async def loja(self, *, chave: bool = True, conexao: bool = True, **campos: object) -> UUID:
        loja_id = uuid4()
        if conexao:
            await self.conexoes.salvar(
                ConexaoErp(**{"loja_id": loja_id, "system_unit_id": 4, **campos})  # type: ignore[arg-type]
            )
        if chave:
            self.credenciais.chaves.add(loja_id)
        return loja_id

    async def conexao(self, loja_id: UUID) -> ConexaoErp:
        atual = await self.conexoes.obter(loja_id)
        assert atual is not None
        return atual


def montar(formas: list[FormaPagamentoErp] | None = None) -> Cenario:
    fonte = FonteFalsa(formas if formas is not None else [CREDITO, DEBITO])
    conexoes, config, credenciais = MemoriaConexaoErp(), MemoriaConfigLoja(), CredenciaisFalsas()
    transacoes: list[str] = []

    async def commit() -> None:
        transacoes.append("commit")

    async def rollback() -> None:
        transacoes.append("rollback")

    sincronizar = SincronizarTaxasErp(
        conexoes,
        config,
        FontesFalsas(fonte),
        agora=lambda: AGORA,
        commit=commit,
        rollback=rollback,
    )
    caso = PuxarTaxasErp(conexoes, credenciais, sincronizar, commit=commit)
    return Cenario(caso, fonte, conexoes, config, credenciais, transacoes)


async def test_disponivel_com_conexao_e_chave() -> None:
    c = montar()
    loja = await c.loja()
    assert await c.caso.disponivel(loja) is True


async def test_disponivel_sem_chave_ou_sem_conexao_e_falso() -> None:
    c = montar()
    assert await c.caso.disponivel(await c.loja(chave=False)) is False
    assert await c.caso.disponivel(await c.loja(conexao=False)) is False
    assert await c.caso.disponivel(await c.loja(chave=False, conexao=False)) is False


async def test_puxar_aplica() -> None:
    c = montar()
    loja = await c.loja()

    r = await c.caso.puxar(loja)

    assert r.status == "aplicado"
    assert c.fonte.lidas == [4]
    tabela = await c.config.obter_taxas(loja)
    assert tabela.taxas[(1, Bandeira.VISA)] == Decimal("3")
    assert (await c.conexao(loja)).taxas_do_erp is True


async def test_puxar_religa_opcao_desligada() -> None:
    c = montar()
    loja = await c.loja(usar_taxas_erp=False)

    r = await c.caso.puxar(loja)

    assert r.status == "aplicado"
    conexao = await c.conexao(loja)
    assert conexao.usar_taxas_erp is True
    assert conexao.taxas_do_erp is True
    assert (await c.config.obter_taxas(loja)).taxas[(12, Bandeira.VISA)] == Decimal("14")
    assert c.transacoes[0] == "commit"  # a opcao ligada e confirmada antes de ler o ERP


async def test_puxar_com_a_opcao_ligada_nao_regrava_a_conexao() -> None:
    c = montar()
    loja = await c.loja()

    await c.caso.puxar(loja)

    assert c.transacoes == ["commit"]  # so o commit da sincronizacao


async def test_puxar_sem_taxas_nao_mexe_na_tabela() -> None:
    c = montar([forma("Pix", {}), forma("Dinheiro", {})])
    loja = await c.loja()
    await c.config.salvar_taxas(loja, TABELA_ANTIGA)

    r = await c.caso.puxar(loja)

    assert r.status == "sem_taxas"
    assert AVISO_SEM_TAXAS in r.avisos
    assert await c.config.obter_taxas(loja) == TABELA_ANTIGA
    assert (await c.conexao(loja)).taxas_do_erp is False


async def test_puxar_erro_mantem_tudo() -> None:
    c = montar()
    loja = await c.loja()
    await c.config.salvar_taxas(loja, TABELA_ANTIGA)
    c.fonte.falha = RuntimeError("Mercado Phone respondeu HTTP 503")

    r = await c.caso.puxar(loja)

    assert r.status == "erro"
    assert r.avisos == ("Não foi possível ler as taxas do ERP: Mercado Phone respondeu HTTP 503",)
    assert await c.config.obter_taxas(loja) == TABELA_ANTIGA
    assert (await c.conexao(loja)).taxas_do_erp is False


async def test_puxar_nao_toca_no_estoque() -> None:
    c = montar()
    loja = await c.loja()

    await c.caso.puxar(loja)

    assert c.fonte.estoque_lido == 0
    assert c.fonte.lidas == [4]  # so as formas de pagamento


async def test_puxar_sem_conexao() -> None:
    c = montar()
    loja = await c.loja(conexao=False)

    with pytest.raises(ConexaoErpNaoConfigurada):
        await c.caso.puxar(loja)
    assert c.fonte.lidas == []


async def test_puxar_sem_chave_nao_religa_nem_le() -> None:
    c = montar()
    loja = await c.loja(chave=False, usar_taxas_erp=False)

    with pytest.raises(LojaSemChaveErp):
        await c.caso.puxar(loja)

    assert c.fonte.lidas == []
    assert (await c.conexao(loja)).usar_taxas_erp is False
    assert c.transacoes == []
