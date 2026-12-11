"""Politica de desconto por cliente e regra da oportunidade unica (funcoes puras)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from enum import StrEnum

from app.domain.valores import Dinheiro


@dataclass(frozen=True, slots=True)
class PoliticaDesconto:
    """Desconto maximo por cliente (`teto`) liberado em passos de `degrau`.

    Se o teto nao for multiplo do degrau, o ultimo degrau e parcial: libera so
    o que falta ate o teto (ex.: teto 120, degrau 50 -> 50, 100, 120).

    `teto_pct` (spec 024): se definido (0 < pct <= 100), o teto e esse percentual do preco
    do aparelho (`teto_para(preco)`); sem `teto_pct`, ou sem preco, vale `teto` em reais.
    """

    teto: Dinheiro
    degrau: Dinheiro
    teto_pct: Decimal | None = None

    def __post_init__(self) -> None:
        if self.degrau <= Dinheiro.zero():
            raise ValueError("degrau deve ser maior que zero")
        if self.teto < Dinheiro.zero():
            raise ValueError("teto nao pode ser negativo")
        if self.teto_pct is not None and not Decimal(0) < self.teto_pct <= Decimal(100):
            raise ValueError("teto_pct deve ficar entre 0 (exclusivo) e 100")

    def teto_para(self, preco: Dinheiro | None) -> Dinheiro:
        """Teto de desconto para o preco: pct do preco (ROUND_HALF_UP) ou o teto em reais."""
        if self.teto_pct is None or preco is None:
            return self.teto
        return Dinheiro(preco.valor * self.teto_pct / 100)


@dataclass(frozen=True, slots=True)
class EstadoDesconto:
    """Quanto ja foi liberado para um lead. Imutavel: cada liberacao gera novo estado."""

    liberado: Dinheiro = field(default_factory=Dinheiro.zero)


@dataclass(frozen=True, slots=True)
class TetoAtingido:
    """Resultado de `liberar_proximo` quando nao ha mais o que liberar."""

    total: Dinheiro


def liberar_proximo(
    politica: PoliticaDesconto, estado: EstadoDesconto, preco: Dinheiro | None = None
) -> tuple[EstadoDesconto, Dinheiro] | TetoAtingido:
    """Libera o proximo degrau. Retorna (novo estado, total liberado) ou `TetoAtingido`.

    `preco` (opcional) permite o teto em % do preco (`PoliticaDesconto.teto_para`).
    """
    teto = politica.teto_para(preco)
    if estado.liberado >= teto:
        return TetoAtingido(total=estado.liberado)
    total = min(estado.liberado + politica.degrau, teto)
    return EstadoDesconto(liberado=total), total


class PedidoCliente(StrEnum):
    """O que o cliente pediu na negociacao."""

    MAIS_DESCONTO = "mais_desconto"
    BRINDE_OU_BENEFICIO = "brinde_ou_beneficio"


class MotivoPassagem(StrEnum):
    """Por que a negociacao passa para o vendedor."""

    ACIMA_DO_TETO = "acima_do_teto"
    BRINDE_OU_BENEFICIO = "brinde_ou_beneficio"


@dataclass(frozen=True, slots=True)
class DescontoLiberado:
    """Degrau liberado: `total` e o desconto acumulado e `estado` o novo estado do lead."""

    estado: EstadoDesconto
    total: Dinheiro


@dataclass(frozen=True, slots=True)
class PassarAoVendedor:
    """A IA nao negocia mais: passa ao vendedor, com o que ja foi liberado ao cliente."""

    motivo: MotivoPassagem
    liberado: Dinheiro


@dataclass(frozen=True, slots=True)
class AnotarBrinde:
    """Brinde ou beneficio: a IA nao promete nem passa ao vendedor; anota o pedido para o resumo."""

    liberado: Dinheiro


def decidir_pedido_desconto(
    politica: PoliticaDesconto,
    estado: EstadoDesconto,
    pedido: PedidoCliente,
    preco: Dinheiro | None = None,
) -> DescontoLiberado | PassarAoVendedor | AnotarBrinde:
    """Escada de desconto: libera o proximo degrau ate o teto; alem disso, vendedor.

    Brinde ou beneficio so e anotado (o vendedor ve na hora de fechar).
    """
    if pedido is PedidoCliente.BRINDE_OU_BENEFICIO:
        return AnotarBrinde(estado.liberado)
    liberado = liberar_proximo(politica, estado, preco)
    if isinstance(liberado, TetoAtingido):
        return PassarAoVendedor(MotivoPassagem.ACIMA_DO_TETO, liberado.total)
    novo_estado, total = liberado
    return DescontoLiberado(estado=novo_estado, total=total)


@dataclass(frozen=True, slots=True)
class NossoJaEMenor:
    """O nosso preco ja e menor ou igual ao do concorrente: nao ha desconto a dar."""

    nosso: Dinheiro


@dataclass(frozen=True, slots=True)
class CobrirComDesconto:
    """Degraus liberados para cobrir o concorrente. `cobre=False`: acabou o teto e ainda falta
    (a IA oferece o que liberou e tambem chama o vendedor)."""

    estado: EstadoDesconto
    total: Dinheiro
    cobre: bool


@dataclass(frozen=True, slots=True)
class ConcorrenteAoVendedor:
    """A IA nao cobre: `valor_suspeito` (deles < 50% do nosso) ou `acima_do_teto` (teto ja dado)."""

    motivo: str


DecisaoConcorrente = NossoJaEMenor | CobrirComDesconto | ConcorrenteAoVendedor

_FRACAO_SUSPEITA = 2
"""Valor do concorrente abaixo de 1/2 do nosso e tratado como suspeito (erro ou golpe)."""


def decidir_concorrente(
    nosso: Dinheiro, deles: Dinheiro, politica: PoliticaDesconto, estado: EstadoDesconto
) -> DecisaoConcorrente:
    """Quanto liberar para cobrir o preco do concorrente, em degraus inteiros.

    Parte do que ja foi liberado e vai ate cobrir (`nosso - total <= deles`) ou ate o teto
    para o nosso preco, o que vier primeiro.
    """
    if nosso <= deles:
        return NossoJaEMenor(nosso=nosso)
    if deles * _FRACAO_SUSPEITA < nosso:
        return ConcorrenteAoVendedor(motivo="valor_suspeito")
    if nosso - estado.liberado <= deles:
        return CobrirComDesconto(estado=estado, total=estado.liberado, cobre=True)
    teto = politica.teto_para(nosso)
    if estado.liberado >= teto:
        return ConcorrenteAoVendedor(motivo="acima_do_teto")
    atual = estado
    while True:
        liberado = liberar_proximo(politica, atual, nosso)
        if isinstance(liberado, TetoAtingido):  # pragma: no cover - guardado acima
            return CobrirComDesconto(estado=atual, total=atual.liberado, cobre=False)
        atual, total = liberado
        if nosso - total <= deles:
            return CobrirComDesconto(estado=atual, total=total, cobre=True)
        if total >= teto:
            return CobrirComDesconto(estado=atual, total=total, cobre=False)


@dataclass(frozen=True, slots=True)
class RegraOportunidadeUnica:
    """Oferta para antecipar a compra quando a data prevista esta distante.

    `conta_no_teto=False` (default): o valor soma por fora do teto da politica.
    """

    ativa: bool
    dias_minimos: int
    valor: Dinheiro
    conta_no_teto: bool = False

    def __post_init__(self) -> None:
        if self.dias_minimos < 0:
            raise ValueError("dias_minimos nao pode ser negativo")
        if self.valor < Dinheiro.zero():
            raise ValueError("valor nao pode ser negativo")


def oportunidade_unica(
    data_prevista: date, hoje: date, regra: RegraOportunidadeUnica
) -> Dinheiro | None:
    """Valor da oportunidade se a regra esta ativa e a data esta a MAIS de N dias de hoje."""
    if not regra.ativa:
        return None
    if (data_prevista - hoje).days > regra.dias_minimos:
        return regra.valor
    return None


def negociado_no_teto(
    politica: PoliticaDesconto, estado: EstadoDesconto, preco: Dinheiro | None
) -> Dinheiro:
    """O desconto liberado na conversa, limitado ao teto do aparelho `preco`. Revisao do PR #410:
    os degraus liberados num aparelho caro nao valem inteiros num aparelho mais barato."""
    return min(estado.liberado, politica.teto_para(preco))


def desconto_total(
    politica: PoliticaDesconto,
    estado: EstadoDesconto,
    oportunidade: Dinheiro | None,
    regra: RegraOportunidadeUnica,
    preco: Dinheiro | None = None,
) -> Dinheiro:
    """Desconto negociado (limitado ao teto do aparelho, `negociado_no_teto`) + oportunidade;
    com `conta_no_teto` a soma e limitada ao teto (o teto em % do `preco`, se a loja usa %)."""
    extra = oportunidade if oportunidade is not None else Dinheiro.zero()
    soma = negociado_no_teto(politica, estado, preco) + extra
    if regra.conta_no_teto:
        return min(soma, politica.teto_para(preco))
    return soma
