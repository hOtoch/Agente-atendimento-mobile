"""Caso de uso `SincronizarTaxasErp` (spec 038): os 4 status, sem rede (fonte falsa da porta)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID, uuid4

from app.application.config.memoria import MemoriaConexaoErp, MemoriaConfigLoja
from app.application.taxas_erp import (
    AVISO_SEM_TAXAS,
    FonteTaxasErp,
    SincronizarTaxasErp,
)
from app.domain.conexao_erp import ConexaoErp
from app.domain.pagamento import (
    DEBITO,
    DescontoPixNenhum,
    RegrasPreco,
    TabelaTaxas,
    parcela_ate,
)
from app.domain.taxas_erp import FormaPagamentoErp
from app.domain.valores import Bandeira, Dinheiro

AGORA = datetime(2026, 12, 15, 12, 0, tzinfo=UTC)


def D(texto: str) -> Decimal:  # noqa: N802
    return Decimal(texto)


def forma(nome: str, taxas: dict[int, str], *, ativa: bool = True) -> FormaPagamentoErp:
    return FormaPagamentoErp(nome, ativa, tuple((p, D(v)) for p, v in taxas.items()))


CREDITO_1_A_12 = forma("Cartão de crédito", {n: str(2 + n) for n in range(1, 13)})
DEBITO_FORMA = forma("Cartão de débito", {1: "1.5"})


class FonteFalsa:
    def __init__(self, formas: list[FormaPagamentoErp]) -> None:
        self.formas = formas
        self.falha: Exception | None = None
        self.lidas: list[int] = []

    async def ler_formas_pagamento(self, system_unit_id: int) -> list[FormaPagamentoErp]:
        self.lidas.append(system_unit_id)
        if self.falha is not None:
            raise self.falha
        return self.formas


class FontesFalsas:
    def __init__(self, fonte: FonteTaxasErp | None) -> None:
        self.fonte = fonte
        self.pedidas: list[UUID] = []

    async def para_loja(self, loja_id: UUID) -> FonteTaxasErp | None:
        self.pedidas.append(loja_id)
        return self.fonte


@dataclass
class Cenario:
    caso: SincronizarTaxasErp
    fonte: FonteFalsa
    fontes: FontesFalsas
    conexoes: MemoriaConexaoErp
    config: MemoriaConfigLoja
    transacoes: list[str] = field(default_factory=list)

    async def ligar(self, **campos: object) -> ConexaoErp:
        conexao = ConexaoErp(**{"loja_id": uuid4(), "system_unit_id": 4, **campos})  # type: ignore[arg-type]
        await self.conexoes.salvar(conexao)
        return conexao

    async def estado(self, conexao: ConexaoErp) -> ConexaoErp:
        atual = await self.conexoes.obter(conexao.loja_id)
        assert atual is not None
        return atual


def montar(formas: list[FormaPagamentoErp] | None = None) -> Cenario:
    fonte = FonteFalsa(formas if formas is not None else [CREDITO_1_A_12, DEBITO_FORMA])
    fontes = FontesFalsas(fonte)
    conexoes, config = MemoriaConexaoErp(), MemoriaConfigLoja()
    transacoes: list[str] = []

    async def commit() -> None:
        transacoes.append("commit")

    async def rollback() -> None:
        transacoes.append("rollback")

    caso = SincronizarTaxasErp(
        conexoes, config, fontes, agora=lambda: AGORA, commit=commit, rollback=rollback
    )
    return Cenario(caso, fonte, fontes, conexoes, config, transacoes)


TABELA_ANTIGA = TabelaTaxas({(1, Bandeira.MASTERCARD): D("9.99")})


async def test_aplica_tabela_do_erp() -> None:
    c = montar()
    conexao = await c.ligar()

    r = await c.caso.sincronizar(conexao)

    assert r.status == "aplicado"
    assert r.loja_id == conexao.loja_id
    assert c.fonte.lidas == [4]
    tabela = await c.config.obter_taxas(conexao.loja_id)
    for b in Bandeira:
        assert tabela.taxas[(1, b)] == D("3")
        assert tabela.taxas[(12, b)] == D("14")
        assert tabela.taxas[(DEBITO, b)] == D("1.5")
    estado = await c.estado(conexao)
    assert estado.taxas_do_erp is True
    assert estado.taxas_sincronizadas_em == AGORA
    assert estado.taxas_avisos == r.avisos
    assert c.transacoes == ["commit"]


async def test_aplicado_devolve_os_avisos_do_dominio() -> None:
    c = montar([forma("Cartão de crédito", {1: "3", 3: "5"})])  # sem débito e sem a parcela 2
    conexao = await c.ligar()

    r = await c.caso.sincronizar(conexao)

    assert r.status == "aplicado"
    assert "O ERP não tem taxa de débito" in r.avisos
    assert (await c.estado(conexao)).taxas_avisos == r.avisos


async def test_falha_mantem_tabela() -> None:
    c = montar()
    conexao = await c.ligar()
    await c.config.salvar_taxas(conexao.loja_id, TABELA_ANTIGA)
    c.fonte.falha = RuntimeError("Mercado Phone respondeu HTTP 503")

    r = await c.caso.sincronizar(conexao)  # nunca propaga

    assert r.status == "erro"
    assert r.avisos == ("Não foi possível ler as taxas do ERP: Mercado Phone respondeu HTTP 503",)
    assert await c.config.obter_taxas(conexao.loja_id) == TABELA_ANTIGA
    estado = await c.estado(conexao)
    assert estado.taxas_do_erp is False
    assert estado.taxas_avisos == r.avisos
    assert c.transacoes == ["rollback", "commit"]


async def test_falha_nao_muda_a_flag_de_quem_ja_vinha_do_erp() -> None:
    c = montar()
    conexao = await c.ligar()
    await c.caso.sincronizar(conexao)
    c.fonte.falha = RuntimeError("fora do ar")

    r = await c.caso.sincronizar(conexao)

    assert r.status == "erro"
    estado = await c.estado(conexao)
    assert estado.taxas_do_erp is True
    assert (await c.config.obter_taxas(conexao.loja_id)).taxas[(12, Bandeira.VISA)] == D("14")


async def test_falha_ao_gravar_tambem_vira_erro_e_nao_muda_a_tabela() -> None:
    c = montar()
    conexao = await c.ligar()
    await c.config.salvar_taxas(conexao.loja_id, TABELA_ANTIGA)

    async def quebrar(loja_id: UUID, taxas: TabelaTaxas) -> None:
        raise RuntimeError("banco caiu")

    c.config.salvar_taxas = quebrar  # type: ignore[method-assign]

    r = await c.caso.sincronizar(conexao)

    assert r.status == "erro"
    assert await c.config.obter_taxas(conexao.loja_id) == TABELA_ANTIGA
    assert (await c.estado(conexao)).taxas_do_erp is False


async def test_loja_sem_chave_e_erro_sem_propagar() -> None:
    c = montar()
    c.fontes.fonte = None
    conexao = await c.ligar()

    r = await c.caso.sincronizar(conexao)

    assert r.status == "erro"
    assert r.avisos[0].startswith("Não foi possível ler as taxas do ERP:")


async def test_sem_taxas_nao_toca_a_tabela() -> None:
    c = montar([forma("Pix", {}), forma("Dinheiro", {})])
    conexao = await c.ligar()
    await c.config.salvar_taxas(conexao.loja_id, TABELA_ANTIGA)

    r = await c.caso.sincronizar(conexao)

    assert r.status == "sem_taxas"
    assert AVISO_SEM_TAXAS in r.avisos
    assert r.avisos[-1] == "O ERP não tem taxas de cartão; vale a grade/planilha"
    assert await c.config.obter_taxas(conexao.loja_id) == TABELA_ANTIGA
    estado = await c.estado(conexao)
    assert estado.taxas_do_erp is False
    assert estado.taxas_avisos == r.avisos
    assert estado.taxas_sincronizadas_em == AGORA


async def test_sem_taxas_depois_de_vir_do_erp_libera_a_grade_com_os_ultimos_valores() -> None:
    c = montar()
    conexao = await c.ligar()
    await c.caso.sincronizar(conexao)
    do_erp = await c.config.obter_taxas(conexao.loja_id)
    assert (await c.estado(conexao)).taxas_do_erp is True
    c.fonte.formas = []

    r = await c.caso.sincronizar(conexao)

    assert r.status == "sem_taxas"
    assert (await c.estado(conexao)).taxas_do_erp is False
    assert await c.config.obter_taxas(conexao.loja_id) == do_erp


async def test_desligado_nao_le_nem_grava() -> None:
    c = montar()
    conexao = await c.ligar(usar_taxas_erp=False)
    await c.config.salvar_taxas(conexao.loja_id, TABELA_ANTIGA)

    r = await c.caso.sincronizar(conexao)

    assert r.status == "desligado"
    assert r.avisos == ()
    assert c.fonte.lidas == []
    assert c.fontes.pedidas == []
    assert await c.config.obter_taxas(conexao.loja_id) == TABELA_ANTIGA
    estado = await c.estado(conexao)
    assert (estado.taxas_do_erp, estado.taxas_sincronizadas_em, estado.taxas_avisos) == (
        False,
        None,
        (),
    )
    assert c.transacoes == []


async def test_parcela_12x_usa_taxa_do_erp() -> None:
    c = montar([forma("Cartão de crédito", {n: str(n) for n in range(1, 13)} | {12: "12.9"})])
    conexao = await c.ligar()
    await c.caso.sincronizar(conexao)
    taxas = await c.config.obter_taxas(conexao.loja_id)
    regras = RegrasPreco(
        max_parcelas=12,
        repassa_taxa=True,
        desconto_pix=DescontoPixNenhum(),
        aceita_entrada_mais_cartao=False,
    )

    resultado = parcela_ate(Dinheiro.de(D("1200")), regras, taxas, 12)

    assert resultado is not None
    assert resultado.parcelas == 12
    assert resultado.valor_parcela == Dinheiro(D("1200") * (1 + D("12.9") / 100) / 12)
