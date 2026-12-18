"""Casos de uso da configuracao da loja (lida a cada turno: mudanca vale na proxima mensagem)."""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass, replace
from datetime import datetime
from decimal import Decimal
from typing import Literal, NamedTuple
from uuid import UUID

from app.application.config import validacao
from app.application.config.entradas import (
    EntradaLinhaEstoque,
    EntradaLinhaMapeamento,
    EntradaLinhaTroca,
    EntradaPagamento,
    EntradaPreco,
    EntradaTaxa,
    EntradaVendedor,
)
from app.application.config.modelos import (
    ConfigPagamento,
    ConfigPreco,
    ErroCampo,
    ErrosDeValidacao,
    ItemChecklist,
    LinhaEstoqueLocal,
    LinhaMapeamentoSku,
    LojaNaoEncontrada,
    PagamentoLoja,
    PerfilLoja,
    VendedorLoja,
)
from app.application.config.portas import (
    IntegracaoEstoque,
    RepositorioConexaoErp,
    RepositorioConfigLoja,
    RepositorioEstoqueLocal,
    RepositorioLojas,
    RepositorioMapeamentoSku,
    RepositorioVendedores,
)
from app.domain.bandeira import Bandeira
from app.domain.formas_pagamento import FormasAceitas
from app.domain.pagamento import PARCELAS_MIN, ExemploPreco, TabelaTaxas, exemplo_preco
from app.domain.troca import TabelaTroca
from app.domain.valores import Dinheiro

_CEM = Decimal(100)

AoDesativarVendedores = Callable[[UUID, Sequence[UUID]], Awaitable[None]]
"""Gancho dos acessos: recebe a loja e os vendedores desativados (spec 046)."""

MENSAGEM_TAXAS_DO_ERP = (
    "As taxas vêm do ERP. Para editar, desligue 'Usar as taxas do cartão do ERP' em Ajustes."
)


class TaxasVemDoErp(Exception):
    """A tabela de taxas da loja vem do ERP (spec 038): a grade e a planilha ficam so leitura."""

    def __init__(self) -> None:
        super().__init__(MENSAGEM_TAXAS_DO_ERP)


MENSAGEM_ESTOQUE_DO_ERP = (
    "O estoque desta loja vem do ERP. Para mudar um aparelho, use a tela Estoque."
)


class EstoqueVemDoErp(Exception):
    """A loja tem conexao com o ERP salva (spec 058): a sincronizacao regrava o estoque.

    A grade e a planilha ficam recusadas; os aparelhos se ajustam pela tela Estoque.
    """

    def __init__(self) -> None:
        super().__init__(MENSAGEM_ESTOQUE_DO_ERP)


class EstoqueDaLoja(NamedTuple):
    """As linhas do estoque local e de onde elas vem."""

    linhas: list[LinhaEstoqueLocal]
    origem: Literal["erp", "loja"]


@dataclass(frozen=True, slots=True)
class EstadoTaxas:
    """De onde vem a tabela de taxas da loja e o que a ultima leitura do ERP avisou."""

    origem: Literal["erp", "planilha"]
    sincronizadas_em: datetime | None
    avisos: tuple[str, ...]


class CasosDeUsoConfig:
    def __init__(
        self,
        *,
        lojas: RepositorioLojas,
        config: RepositorioConfigLoja,
        estoque: RepositorioEstoqueLocal,
        mapeamento: RepositorioMapeamentoSku,
        vendedores: RepositorioVendedores,
        integracao: IntegracaoEstoque,
        conexoes_erp: RepositorioConexaoErp | None = None,
        ao_desativar_vendedores: AoDesativarVendedores | None = None,
    ) -> None:
        self.conexoes_erp = conexoes_erp
        self.ao_desativar_vendedores = ao_desativar_vendedores
        self.lojas = lojas
        self.config = config
        self.estoque = estoque
        self.mapeamento = mapeamento
        self.vendedores = vendedores
        self.integracao = integracao

    async def _loja(self, loja_id: UUID) -> None:
        if not await self.lojas.existe(loja_id):
            raise LojaNaoEncontrada(loja_id)

    async def criar_loja(self, nome: str) -> UUID:
        if not nome.strip():
            raise ErrosDeValidacao([ErroCampo("nome", "Informe o nome da loja.")])
        return await self.lojas.criar(nome.strip())

    # --- perfil -------------------------------------------------------------------------------

    async def obter_perfil(self, loja_id: UUID) -> PerfilLoja | None:
        await self._loja(loja_id)
        return await self.config.obter_perfil(loja_id)

    async def atualizar_perfil(self, loja_id: UUID, perfil: PerfilLoja) -> PerfilLoja:
        await self._loja(loja_id)
        validacao.validar_perfil(perfil)
        perfil = validacao.normalizar_perfil(perfil)
        await self.config.salvar_perfil(loja_id, perfil)
        return perfil

    async def atualizar_perfil_sem_horario(self, loja_id: UUID, perfil: PerfilLoja) -> PerfilLoja:
        """O PUT do perfil pelo painel: o horario so muda pelo `ConfigurarHorarioLoja` (spec 053).

        Preserva o `horarios` e a `horario_observacao` salvos; o seed e o eval gravam o perfil
        inteiro por `atualizar_perfil`.
        """
        atual = await self.config.obter_perfil(loja_id)
        return await self.atualizar_perfil(
            loja_id,
            replace(
                perfil,
                horarios=atual.horarios if atual else {},
                horario_observacao=atual.horario_observacao if atual else "",
            ),
        )

    # --- preco --------------------------------------------------------------------------------

    async def obter_preco(self, loja_id: UUID) -> ConfigPreco | None:
        await self._loja(loja_id)
        return await self.config.obter_config_preco(loja_id)

    async def atualizar_preco(self, loja_id: UUID, entrada: EntradaPreco) -> ConfigPreco:
        await self._loja(loja_id)
        config = validacao.montar_config_preco(entrada)
        await self.config.salvar_config_preco(loja_id, config)
        return config

    async def exemplo_preco(
        self, loja_id: UUID, entrada: EntradaPreco, preco_exemplo: Decimal
    ) -> ExemploPreco:
        """ "Como o cliente vai ver" com as regras da tela, ainda nao salvas (nao grava nada).

        Valida como `atualizar_preco` (erros por campo, mais `preco_exemplo` > 0) e usa as taxas
        e as formas de pagamento ja salvas da loja.
        """
        await self._loja(loja_id)
        erros: list[ErroCampo] = []
        config: ConfigPreco | None = None
        try:
            config = validacao.montar_config_preco(entrada)
        except ErrosDeValidacao as exc:
            erros.extend(exc.erros)
        if not preco_exemplo.is_finite() or preco_exemplo <= 0:
            erros.append(ErroCampo("preco_exemplo", "O preço de exemplo deve ser maior que zero."))
        if erros or config is None:
            raise ErrosDeValidacao(erros)
        preco = Dinheiro.de(preco_exemplo)
        if preco.zerado:
            raise ErrosDeValidacao(
                [ErroCampo("preco_exemplo", "O preço de exemplo deve ser de ao menos R$ 0,01.")]
            )
        taxas = await self.config.obter_taxas(loja_id)
        pagamento = await self.config.obter_config_pagamento(loja_id)
        return exemplo_preco(preco, config.regras, taxas, aceita_debito=pagamento.aceita_debito)

    # --- pagamento ----------------------------------------------------------------------------

    async def obter_pagamento(self, loja_id: UUID) -> PagamentoLoja:
        """Formas aceitas e chave Pix da loja (lido a cada turno; sem config, o padrao).

        E o leitor da ferramenta que entrega a chave Pix ao cliente: `.chave_pix` (None se a loja
        ainda nao cadastrou) e `.formas.aceita(tipo)`. A chave nunca vai no prompt de sistema.
        """
        await self._loja(loja_id)
        return await self._pagamento(loja_id)

    async def atualizar_pagamento(self, loja_id: UUID, entrada: EntradaPagamento) -> PagamentoLoja:
        await self._loja(loja_id)
        config = validacao.montar_config_pagamento(entrada)
        await self.config.salvar_config_pagamento(loja_id, config)
        return await self._pagamento(loja_id)

    async def _pagamento(self, loja_id: UUID) -> PagamentoLoja:
        config = await self.config.obter_config_pagamento(loja_id)
        preco = await self.config.obter_config_preco(loja_id)
        return _montar_pagamento(config, preco)

    # --- taxas --------------------------------------------------------------------------------

    async def obter_taxas(self, loja_id: UUID) -> TabelaTaxas:
        await self._loja(loja_id)
        return await self.config.obter_taxas(loja_id)

    async def estado_taxas(self, loja_id: UUID) -> EstadoTaxas:
        """Origem da tabela (ERP ou planilha), data da ultima leitura e avisos dela.

        Com a opcao "Usar as taxas do cartao do ERP" desligada (ou sem conexao) a origem e a
        planilha e os avisos velhos do ERP nao aparecem.
        """
        await self._loja(loja_id)
        conexao = None if self.conexoes_erp is None else await self.conexoes_erp.obter(loja_id)
        if conexao is None or not conexao.usar_taxas_erp:
            return EstadoTaxas("planilha", None, ())
        origem: Literal["erp", "planilha"] = "erp" if conexao.taxas_do_erp else "planilha"
        return EstadoTaxas(origem, conexao.taxas_sincronizadas_em, conexao.taxas_avisos)

    async def taxas_vem_do_erp(self, loja_id: UUID) -> bool:
        """A tabela atual foi gravada pelo ERP e a loja aceita isso (a grade esta travada)?"""
        if self.conexoes_erp is None:
            return False
        conexao = await self.conexoes_erp.obter(loja_id)
        return conexao is not None and conexao.usar_taxas_erp and conexao.taxas_do_erp

    async def atualizar_taxas(self, loja_id: UUID, entradas: Sequence[EntradaTaxa]) -> TabelaTaxas:
        """`TaxasVemDoErp` enquanto a tabela vier do ERP (nada e validado nem gravado)."""
        await self._loja(loja_id)
        if await self.taxas_vem_do_erp(loja_id):
            raise TaxasVemDoErp
        taxas = validacao.montar_taxas(entradas)
        await self.config.salvar_taxas(loja_id, taxas)
        return taxas

    # --- troca --------------------------------------------------------------------------------

    async def obter_troca(self, loja_id: UUID) -> TabelaTroca:
        await self._loja(loja_id)
        return await self.config.obter_tabela_troca(loja_id)

    async def atualizar_troca(
        self,
        loja_id: UUID,
        entradas: Sequence[EntradaLinhaTroca],
        mostrar_valor_troca: bool | None = None,
    ) -> TabelaTroca:
        """`mostrar_valor_troca=None` mantem a opcao gravada (a planilha so troca as linhas)."""
        await self._loja(loja_id)
        tabela = validacao.montar_tabela_troca(entradas)
        if mostrar_valor_troca is None:
            mostrar_valor_troca = (
                await self.config.obter_tabela_troca(loja_id)
            ).mostrar_valor_troca
        tabela = replace(tabela, mostrar_valor_troca=mostrar_valor_troca)
        await self.config.salvar_tabela_troca(loja_id, tabela)
        return tabela

    # --- estoque local ------------------------------------------------------------------------

    async def obter_estoque(self, loja_id: UUID) -> list[LinhaEstoqueLocal]:
        await self._loja(loja_id)
        return await self.estoque.listar(loja_id)

    async def estoque_vem_do_erp(self, loja_id: UUID) -> bool:
        """Ha conexao com o ERP salva (ativa ou nao): a sincronizacao regrava o estoque."""
        if self.conexoes_erp is None:
            return False
        return await self.conexoes_erp.obter(loja_id) is not None

    async def obter_estoque_da_loja(self, loja_id: UUID) -> EstoqueDaLoja:
        """As linhas e a origem (`erp` com conexao salva, senao `loja`), para a tela."""
        linhas = await self.obter_estoque(loja_id)
        origem: Literal["erp", "loja"] = "erp" if await self.estoque_vem_do_erp(loja_id) else "loja"
        return EstoqueDaLoja(linhas, origem)

    async def atualizar_estoque(
        self, loja_id: UUID, entradas: Sequence[EntradaLinhaEstoque]
    ) -> list[LinhaEstoqueLocal]:
        """`EstoqueVemDoErp` com conexao ERP salva (nada e validado nem gravado)."""
        await self._loja(loja_id)
        if await self.estoque_vem_do_erp(loja_id):
            raise EstoqueVemDoErp
        linhas = validacao.montar_estoque(entradas)
        await self.estoque.substituir(loja_id, linhas)
        return linhas

    # --- mapeamento de SKU --------------------------------------------------------------------

    async def obter_mapeamento(self, loja_id: UUID) -> list[LinhaMapeamentoSku]:
        await self._loja(loja_id)
        return await self.mapeamento.listar(loja_id)

    async def atualizar_mapeamento(
        self, loja_id: UUID, entradas: Sequence[EntradaLinhaMapeamento]
    ) -> list[LinhaMapeamentoSku]:
        await self._loja(loja_id)
        linhas = validacao.montar_mapeamento(entradas)
        await self.mapeamento.substituir(loja_id, linhas)
        return linhas

    # --- vendedores ---------------------------------------------------------------------------

    async def obter_vendedores(self, loja_id: UUID) -> list[VendedorLoja]:
        await self._loja(loja_id)
        return await self.vendedores.listar(loja_id)

    async def atualizar_vendedores(
        self, loja_id: UUID, entradas: Sequence[EntradaVendedor]
    ) -> list[VendedorLoja]:
        """Substitui a lista: mantem ids, cria novos e desativa (nunca apaga) os ausentes."""
        await self._loja(loja_id)
        existentes = {v.id for v in await self.vendedores.listar(loja_id)}
        erros = validacao.validar_vendedores(entradas, existentes)
        if erros:
            raise ErrosDeValidacao(erros)
        salvos = await self.vendedores.substituir(loja_id, entradas)
        if self.ao_desativar_vendedores is not None:
            # quem saiu da lista perde o login de vendedor ligado a ele (spec 046)
            desativados = [v.id for v in salvos if not v.ativo]
            if desativados:
                await self.ao_desativar_vendedores(loja_id, desativados)
        return salvos

    # --- checklist ----------------------------------------------------------------------------

    async def checklist(self, loja_id: UUID) -> list[ItemChecklist]:
        await self._loja(loja_id)
        perfil = await self.config.obter_perfil(loja_id)
        preco = await self.config.obter_config_preco(loja_id)
        pagamento = _montar_pagamento(await self.config.obter_config_pagamento(loja_id), preco)
        taxas = await self.config.obter_taxas(loja_id)
        troca = await self.config.obter_tabela_troca(loja_id)
        estoque = await self.estoque.listar(loja_id)
        pesos = await self.vendedores.pesos_ativos(loja_id)
        erp = await self.estoque_vem_do_erp(loja_id)
        pendentes = await self.integracao.skus_externos_sem_mapeamento(loja_id)
        return [
            _item_perfil(perfil),
            _item_vendedores(pesos),
            _item_preco(preco),
            _item_pagamento(pagamento),
            _item_taxas(preco, taxas),
            _item_troca(troca),
            _item_estoque(len(estoque), erp),
            _item_mapeamento(pendentes),
        ]


def _montar_pagamento(config: ConfigPagamento, preco: ConfigPreco | None) -> PagamentoLoja:
    entrada_mais_cartao = preco is not None and preco.regras.aceita_entrada_mais_cartao
    formas = FormasAceitas.de(
        pix=config.aceita_pix,
        debito=config.aceita_debito,
        credito=config.aceita_credito,
        entrada_mais_cartao=entrada_mais_cartao,
    )
    return PagamentoLoja(formas, config.chave_pix, config.moedas)


def _item_perfil(perfil: PerfilLoja | None) -> ItemChecklist:
    rotulo = "Perfil da loja"
    if perfil is None:
        return ItemChecklist("perfil", rotulo, False, "Perfil ainda não preenchido.")
    faltam = [
        nome
        for nome, valor in (
            ("nome", perfil.nome_exibicao),
            ("endereço", perfil.endereco),
            ("WhatsApp de contato", perfil.whatsapp_contato),
        )
        if not valor.strip()
    ]
    if faltam:
        return ItemChecklist("perfil", rotulo, False, "Falta preencher: " + ", ".join(faltam) + ".")
    return ItemChecklist("perfil", rotulo, True, "Perfil preenchido.")


def _item_vendedores(pesos: list[Decimal]) -> ItemChecklist:
    rotulo = "Vendedores e distribuição"
    if not pesos:
        return ItemChecklist("vendedores", rotulo, False, "Nenhum vendedor ativo cadastrado.")
    soma = sum(pesos, Decimal(0))
    if soma != _CEM:
        return ItemChecklist(
            "vendedores", rotulo, False, f"Os pesos somam {soma.normalize():f}%, devem somar 100%."
        )
    return ItemChecklist(
        "vendedores", rotulo, True, f"{len(pesos)} vendedor(es), pesos somam 100%."
    )


def _item_preco(preco: ConfigPreco | None) -> ItemChecklist:
    rotulo = "Regras de preço"
    if preco is None:
        return ItemChecklist("regras_preco", rotulo, False, "Regras de preço ainda não definidas.")
    return ItemChecklist(
        "regras_preco", rotulo, True, f"Até {preco.regras.max_parcelas}x no cartão."
    )


def _item_pagamento(pagamento: PagamentoLoja) -> ItemChecklist:
    rotulo = "Formas de pagamento"
    formas = pagamento.formas
    if not formas.tipos():
        return ItemChecklist("pagamento", rotulo, False, "Nenhuma forma de pagamento aceita.")
    if formas.pix and pagamento.chave_pix is None:
        return ItemChecklist(
            "pagamento", rotulo, False, "O Pix está aceito, mas falta cadastrar a chave Pix."
        )
    return ItemChecklist("pagamento", rotulo, True, f"{len(formas.tipos())} forma(s) aceita(s).")


def _item_taxas(preco: ConfigPreco | None, taxas: TabelaTaxas) -> ItemChecklist:
    rotulo = "Taxas da maquininha"
    if preco is None:
        return ItemChecklist(
            "taxas", rotulo, False, "Defina as regras de preço (máximo de parcelas) primeiro."
        )
    maximo = preco.regras.max_parcelas
    faltam = [
        n
        for n in range(PARCELAS_MIN, maximo + 1)
        if taxas.taxas.get((n, Bandeira.MASTERCARD)) is None
    ]
    if faltam:
        return ItemChecklist(
            "taxas",
            rotulo,
            False,
            f"Faltam taxas da Mastercard em {len(faltam)} de {maximo} parcelas (1x a {maximo}x).",
        )
    return ItemChecklist("taxas", rotulo, True, f"Mastercard preenchida de 1x a {maximo}x.")


def _item_troca(troca: TabelaTroca) -> ItemChecklist:
    rotulo = "Tabela de troca"
    total = len(troca.linhas_apple) + len(troca.linhas_outras_marcas)
    if total == 0:
        return ItemChecklist("tabela_troca", rotulo, False, "Nenhuma linha na tabela de troca.")
    return ItemChecklist("tabela_troca", rotulo, True, f"{total} linha(s) cadastrada(s).")


def _item_estoque(itens: int, erp: bool) -> ItemChecklist:
    rotulo = "Estoque"
    if erp:
        if itens == 0:
            return ItemChecklist(
                "estoque", rotulo, False, "confirme os aparelhos pendentes na tela Estoque"
            )
        return ItemChecklist("estoque", rotulo, True, f"{itens} aparelho(s) vindos do ERP.")
    if itens == 0:
        return ItemChecklist(
            "estoque", rotulo, False, "Nenhum item no estoque e nenhum ERP configurado."
        )
    return ItemChecklist("estoque", rotulo, True, f"{itens} item(ns) no estoque.")


def _item_mapeamento(pendentes: list[str]) -> ItemChecklist:
    rotulo = "Mapeamento de SKU"
    if pendentes:
        return ItemChecklist(
            "mapeamento_sku",
            rotulo,
            False,
            f"{len(pendentes)} SKU(s) externo(s) sem mapeamento.",
        )
    return ItemChecklist("mapeamento_sku", rotulo, True, "Nenhum SKU externo pendente.")
