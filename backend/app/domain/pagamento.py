"""Calculo de pagamento: Pix, debito, credito parcelado e entrada + cartao.

Debito: a loja escolhe a regra (`RegraDebito`): preco normal, com a taxa da maquininha ou com
desconto de X%. A entrada do pagamento misto ("metade no Pix, metade no cartao") sai de
`entrada_do_misto`, sem o desconto do Pix.

Regras (context.md 3.2 e 3.3): `parcela = base * (1 + taxa/100) / n`, onde
`base = preco - desconto - troca - entrada` (nunca negativa). Sem repasse de taxa,
`parcela = base / n`. Dominio puro: sem IO.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
from typing import Final, Literal

from app.domain.valores import Bandeira, Dinheiro

DEBITO: Final = "debito"
"""Chave da taxa de debito na tabela (no lugar do numero de parcelas)."""

type ChaveTaxa = int | Literal["debito"]

PARCELAS_MIN: Final = 1
PARCELAS_MAX: Final = 21
_CEM: Final = Decimal(100)


class PagamentoError(Exception):
    """Base dos erros de dominio do calculo de pagamento."""


class ParcelasInvalidas(PagamentoError):
    def __init__(self, parcelas: object) -> None:
        super().__init__(
            f"parcelas invalidas: {parcelas!r} (esperado {PARCELAS_MIN}..{PARCELAS_MAX})"
        )
        self.parcelas = parcelas


class ParcelasAcimaDoMaximo(PagamentoError):
    def __init__(self, parcelas: int, maximo: int) -> None:
        super().__init__(f"{parcelas}x excede o maximo da loja ({maximo}x)")
        self.parcelas = parcelas
        self.maximo = maximo


class EntradaNaoAceita(PagamentoError):
    def __init__(self) -> None:
        super().__init__("a loja nao aceita entrada + parcelas no cartao")


class EntradaInvalida(PagamentoError):
    def __init__(self, entrada: Dinheiro) -> None:
        super().__init__(f"entrada invalida: {entrada}")
        self.entrada = entrada


class DescontoDebitoInvalido(PagamentoError):
    def __init__(self, regra: RegraDebito, percentual: Decimal) -> None:
        if regra is RegraDebito.DESCONTO:
            detalhe = f"percentual do desconto no debito fora de 0..100 (exclusivo): {percentual}"
        else:
            detalhe = f"percentual do debito so vale com a regra desconto (regra {regra.value})"
        super().__init__(detalhe)
        self.regra = regra
        self.percentual = percentual


class SemJurosAcimaDoMaximo(PagamentoError, ValueError):
    def __init__(self, sem_juros_ate: int, maximo: int) -> None:
        super().__init__(
            f"parcelas sem juros ({sem_juros_ate}) devem ir de 1 ate o maximo ({maximo})"
        )
        self.sem_juros_ate = sem_juros_ate
        self.maximo = maximo


class EntradaDoMistoInvalida(PagamentoError):
    def __init__(self, motivo: str) -> None:
        super().__init__(f"entrada do pagamento misto invalida: {motivo}")


class TaxaNaoCadastrada(PagamentoError):
    def __init__(self, chave: ChaveTaxa, bandeira: Bandeira) -> None:
        super().__init__(f"taxa nao cadastrada para {chave} / {bandeira.value}")
        self.chave = chave
        self.bandeira = bandeira


@dataclass(frozen=True, slots=True)
class TabelaTaxas:
    """Taxa percentual por (parcelas 1..21 | DEBITO) x bandeira.

    Ausencia da entrada ou valor `None` significa "igual": usa a taxa da MASTERCARD.
    """

    taxas: Mapping[tuple[ChaveTaxa, Bandeira], Decimal | None]

    def taxa(self, parcelas_ou_debito: ChaveTaxa, bandeira: Bandeira) -> Decimal:
        proprio = self.taxas.get((parcelas_ou_debito, bandeira))
        if proprio is not None:
            return proprio
        referencia = self.taxas.get((parcelas_ou_debito, Bandeira.MASTERCARD))
        if referencia is None:
            raise TaxaNaoCadastrada(parcelas_ou_debito, bandeira)
        return referencia

    def maior_taxa(self, chave: ChaveTaxa) -> Decimal:
        """Maior taxa entre as 5 bandeiras para a chave.

        Bandeira ausente ou `None` = "igual" = a da MASTERCARD. `TaxaNaoCadastrada` se nao ha
        nenhuma referencia.
        """
        return max(self.taxa(chave, bandeira) for bandeira in Bandeira)


@dataclass(frozen=True, slots=True)
class DescontoPixNenhum:
    """O preco a vista ja e o do Pix."""


@dataclass(frozen=True, slots=True)
class DescontoPixPercentual:
    percentual: Decimal

    def __post_init__(self) -> None:
        if not Decimal(0) <= self.percentual <= _CEM:
            raise ValueError(f"percentual de desconto Pix fora de 0..100: {self.percentual}")


@dataclass(frozen=True, slots=True)
class DescontoPixValor:
    valor: Dinheiro

    def __post_init__(self) -> None:
        if self.valor.negativo:
            raise ValueError(f"desconto Pix negativo: {self.valor}")


type DescontoPix = DescontoPixNenhum | DescontoPixPercentual | DescontoPixValor


class RegraDebito(StrEnum):
    NORMAL = "normal"
    """Preco normal, sem taxa (a loja absorve a taxa da maquininha)."""
    COM_TAXA = "com_taxa"
    """Taxa do debito da maquininha, se a loja repassa a taxa (comportamento anterior)."""
    DESCONTO = "desconto"
    """Desconto de `desconto_debito_pct`% sobre o preco."""


@dataclass(frozen=True, slots=True)
class RegrasPreco:
    max_parcelas: int
    repassa_taxa: bool
    desconto_pix: DescontoPix
    aceita_entrada_mais_cartao: bool
    regra_debito: RegraDebito = RegraDebito.COM_TAXA
    desconto_debito_pct: Decimal = Decimal(0)
    """So com `RegraDebito.DESCONTO` (0 < pct < 100); nas outras regras fica em 0."""
    sem_juros_ate: int = 1
    """Credito em ate N parcelas sai sem taxa (1..max_parcelas); so muda algo com `repassa_taxa`.

    1 (padrao) = a loja nao tem parcelamento sem juros: o 1x segue com a taxa de 1x.
    """

    def __post_init__(self) -> None:
        if not 1 <= self.sem_juros_ate <= max(self.max_parcelas, 1):
            raise SemJurosAcimaDoMaximo(self.sem_juros_ate, self.max_parcelas)
        pct = self.desconto_debito_pct
        com_desconto = self.regra_debito is RegraDebito.DESCONTO
        if not (Decimal(0) < pct < _CEM if com_desconto else pct == 0):
            raise DescontoDebitoInvalido(self.regra_debito, pct)


@dataclass(frozen=True, slots=True)
class PixDinheiro:
    """Pagamento a vista (Pix ou dinheiro)."""


@dataclass(frozen=True, slots=True)
class Debito:
    bandeira: Bandeira | None = None
    """None = a maior taxa entre as bandeiras (a IA nao pergunta a bandeira)."""


@dataclass(frozen=True, slots=True)
class Credito:
    parcelas: int
    bandeira: Bandeira | None = None


@dataclass(frozen=True, slots=True)
class EntradaMaisCredito:
    entrada: Dinheiro
    parcelas: int
    bandeira: Bandeira | None = None


type FormaPagamento = PixDinheiro | Debito | Credito | EntradaMaisCredito


class AvisoProposta(StrEnum):
    TROCA_COBRE_O_VALOR = "troca_cobre_o_valor"


@dataclass(frozen=True, slots=True)
class Proposta:
    forma: FormaPagamento
    base: Dinheiro
    """preco - desconto - troca - entrada (>= 0), antes do desconto Pix e da taxa."""
    entrada: Dinheiro
    total_pago: Dinheiro
    """entrada + valor_parcela * parcelas (o que o cliente de fato desembolsa)."""
    parcelas: int
    valor_parcela: Dinheiro
    taxa_aplicada_pct: Decimal
    aviso: AvisoProposta | None = None


def _validar_parcelas(parcelas: int, regras: RegrasPreco) -> None:
    if isinstance(parcelas, bool) or not isinstance(parcelas, int):
        raise ParcelasInvalidas(parcelas)
    if not PARCELAS_MIN <= parcelas <= PARCELAS_MAX:
        raise ParcelasInvalidas(parcelas)
    if parcelas > regras.max_parcelas:
        raise ParcelasAcimaDoMaximo(parcelas, regras.max_parcelas)


def _desconto_pix(base: Dinheiro, desconto: DescontoPix) -> Dinheiro:
    match desconto:
        case DescontoPixNenhum():
            return Dinheiro.zero()
        case DescontoPixPercentual(percentual=pct):
            return Dinheiro(base.valor * pct / _CEM)
        case DescontoPixValor(valor=valor):
            return min(valor, base)


def _parcelar(base: Dinheiro, taxa_pct: Decimal, parcelas: int) -> Dinheiro:
    # um unico arredondamento, no fim
    return Dinheiro(base.valor * (1 + taxa_pct / _CEM) / parcelas)


def calcular_pagamento(
    preco: Dinheiro,
    desconto: Dinheiro,
    troca: Dinheiro,
    forma: FormaPagamento,
    regras: RegrasPreco,
    taxas: TabelaTaxas,
) -> Proposta:
    """Calcula a proposta para uma forma de pagamento COMPLETA.

    Levanta `PagamentoError` (subclasses tipadas) para parcelas invalidas ou acima do
    maximo, entrada nao aceita/invalida e taxa nao cadastrada.
    """
    entrada = Dinheiro.zero()
    if isinstance(forma, EntradaMaisCredito):
        if not regras.aceita_entrada_mais_cartao:
            raise EntradaNaoAceita
        if forma.entrada.negativo:
            raise EntradaInvalida(forma.entrada)
        entrada = forma.entrada

    bruto = preco - desconto - troca - entrada
    aviso = AvisoProposta.TROCA_COBRE_O_VALOR if bruto.negativo else None
    base = bruto.nao_negativo()

    match forma:
        case PixDinheiro():
            total = base - _desconto_pix(base, regras.desconto_pix)
            return Proposta(forma, base, entrada, total, 1, total, Decimal(0), aviso)
        case Debito(bandeira=bandeira):
            match regras.regra_debito:
                case RegraDebito.NORMAL:
                    return Proposta(forma, base, entrada, base, 1, base, Decimal(0), aviso)
                case RegraDebito.DESCONTO:
                    total = Dinheiro(base.valor * (1 - regras.desconto_debito_pct / _CEM))
                    return Proposta(forma, base, entrada, total, 1, total, Decimal(0), aviso)
                case RegraDebito.COM_TAXA:
                    pass
            parcelas = 1
            chave: ChaveTaxa = DEBITO
        case Credito(parcelas=parcelas, bandeira=bandeira):
            _validar_parcelas(parcelas, regras)
            chave = parcelas
        case EntradaMaisCredito(parcelas=parcelas, bandeira=bandeira):
            _validar_parcelas(parcelas, regras)
            chave = parcelas

    # 1 = sem parcelamento sem juros (o 1x do credito segue com a taxa de hoje)
    sem_juros = (
        not isinstance(chave, str)
        and regras.sem_juros_ate >= 2
        and parcelas <= regras.sem_juros_ate
    )
    if not regras.repassa_taxa or sem_juros:
        taxa = Decimal(0)
    elif bandeira is None:
        taxa = taxas.maior_taxa(chave)
    else:
        taxa = taxas.taxa(chave, bandeira)
    valor_parcela = _parcelar(base, taxa, parcelas)
    total = entrada + valor_parcela * parcelas
    return Proposta(forma, base, entrada, total, parcelas, valor_parcela, taxa, aviso)


def entrada_do_misto(
    preco: Dinheiro, *, pct: int | None = None, valor: Dinheiro | None = None
) -> Dinheiro:
    """Entrada (no Pix, sem o desconto do Pix) do pagamento misto, limitada a [0, preco].

    "Metade no Pix" = `pct=50`; "R$ 1.000 no Pix" = `valor`. Exatamente um dos dois:
    `EntradaDoMistoInvalida` com os dois ou com nenhum.
    """
    if (pct is None) == (valor is None):  # os dois ou nenhum
        raise EntradaDoMistoInvalida("informe o percentual ou o valor, um dos dois")
    if valor is not None:
        entrada = valor
    else:
        if isinstance(pct, bool) or not isinstance(pct, int):
            raise EntradaDoMistoInvalida(f"percentual invalido: {pct!r}")
        entrada = Dinheiro(preco.valor * pct / _CEM)
    return min(max(entrada, Dinheiro.zero()), preco.nao_negativo())


def simular_opcoes(
    preco: Dinheiro,
    desconto: Dinheiro,
    troca: Dinheiro,
    regras: RegrasPreco,
    taxas: TabelaTaxas,
    bandeira: Bandeira | None = None,
) -> list[Proposta]:
    """Pix + credito em 1x, 10x, 12x e `max_parcelas` (sem duplicatas, ate o maximo).

    Sem bandeira, a taxa e a maior entre as bandeiras.
    """
    quantidades = sorted({n for n in (1, 10, 12, regras.max_parcelas) if n <= regras.max_parcelas})
    formas: list[FormaPagamento] = [PixDinheiro()]
    formas += [Credito(n, bandeira) for n in quantidades]
    return [calcular_pagamento(preco, desconto, troca, f, regras, taxas) for f in formas]


@dataclass(frozen=True, slots=True)
class ParcelaAte:
    """Parcela pela maior taxa ("ate Nx de R$ X"), sem depender da bandeira."""

    parcelas: int
    valor_parcela: Dinheiro
    limitada_ao_maximo: bool
    """O cliente pediu mais parcelas do que a loja parcela."""


def parcela_ate(
    base: Dinheiro,
    regras: RegrasPreco,
    taxas: TabelaTaxas,
    parcelas: int | None = None,
) -> ParcelaAte | None:
    """Parcela pela maior taxa: `parcelas` (limitada a `max_parcelas`) ou o maximo.

    None se a loja nao parcela (`max_parcelas <= 1`) ou se nao ha taxa cadastrada.
    `ParcelasInvalidas` se o numero pedido e menor que 1.
    """
    if regras.max_parcelas <= PARCELAS_MIN:
        return None
    limitada = False
    if parcelas is None:
        n = regras.max_parcelas
    else:
        if isinstance(parcelas, bool) or not isinstance(parcelas, int) or parcelas < PARCELAS_MIN:
            raise ParcelasInvalidas(parcelas)
        n = min(parcelas, regras.max_parcelas)
        limitada = parcelas > regras.max_parcelas
    try:
        proposta = calcular_pagamento(
            base, Dinheiro.zero(), Dinheiro.zero(), Credito(n), regras, taxas
        )
    except TaxaNaoCadastrada:
        return None
    return ParcelaAte(n, proposta.valor_parcela, limitada)


@dataclass(frozen=True, slots=True)
class ValorNegociado:
    """O que o cliente paga com desconto e troca: a vista e o parcelamento maximo."""

    a_vista: Dinheiro
    """Pix/dinheiro (com o desconto do Pix da loja)."""
    parcelas: int
    valor_parcela: Dinheiro
    """Credito em `parcelas`, pela maior taxa (sem bandeira)."""
    troca_cobre: bool
    """A troca e maior ou igual a preco menos desconto: nada a pagar."""


def valor_negociado(
    preco: Dinheiro,
    desconto: Dinheiro,
    troca: Dinheiro,
    regras: RegrasPreco,
    taxas: TabelaTaxas,
    parcelas_max: int,
) -> ValorNegociado:
    """A vista e parcelamento maximo com desconto e troca (a mesma conta de `calcular_pagamento`).

    O parcelamento vai ate `parcelas_max`, limitado ao maximo da loja (minimo 1).
    `TaxaNaoCadastrada` se faltar a taxa do credito.
    """
    parcelas = max(min(parcelas_max, regras.max_parcelas), PARCELAS_MIN)
    pix = calcular_pagamento(preco, desconto, troca, PixDinheiro(), regras, taxas)
    credito = calcular_pagamento(preco, desconto, troca, Credito(parcelas), regras, taxas)
    return ValorNegociado(
        a_vista=pix.total_pago,
        parcelas=parcelas,
        valor_parcela=credito.valor_parcela,
        troca_cobre=pix.base == Dinheiro.zero(),
    )


@dataclass(frozen=True, slots=True)
class ExemploPreco:
    """ "Como o cliente vai ver": o preco de exemplo nas formas de pagamento da loja."""

    preco: Dinheiro
    pix: Dinheiro
    debito: Dinheiro | None
    """None se a loja nao aceita debito ou se o debito com taxa ainda nao tem taxa cadastrada."""
    parcela_maxima: ParcelaAte | None
    """None se a loja nao parcela ou se faltam taxas (ver `depende_de_taxas`)."""
    sem_juros: ParcelaAte | None
    """So com repasse de taxa e `sem_juros_ate >= 2`: N parcelas de preco/N."""
    depende_de_taxas: bool
    """Repassa a taxa e falta taxa para o credito (ou para o debito com taxa)."""


def exemplo_preco(
    preco: Dinheiro, regras: RegrasPreco, taxas: TabelaTaxas, *, aceita_debito: bool
) -> ExemploPreco:
    """Exemplo das regras de preco: a mesma conta da IA, sem desconto nem troca, sem bandeira.

    Nunca levanta `TaxaNaoCadastrada`: taxa faltando vira `None` e `depende_de_taxas`.
    """
    zero = Dinheiro.zero()
    pix = calcular_pagamento(preco, zero, zero, PixDinheiro(), regras, taxas).total_pago

    debito: Dinheiro | None = None
    depende = False
    if aceita_debito:
        try:
            debito = calcular_pagamento(preco, zero, zero, Debito(), regras, taxas).total_pago
        except TaxaNaoCadastrada:
            depende = True

    parcela_maxima = parcela_ate(preco, regras, taxas)
    if parcela_maxima is None and regras.max_parcelas > PARCELAS_MIN and regras.repassa_taxa:
        depende = True

    sem_juros: ParcelaAte | None = None
    if regras.repassa_taxa and regras.sem_juros_ate >= 2:
        n = regras.sem_juros_ate
        proposta = calcular_pagamento(preco, zero, zero, Credito(n), regras, taxas)
        sem_juros = ParcelaAte(n, proposta.valor_parcela, False)

    return ExemploPreco(preco, pix, debito, parcela_maxima, sem_juros, depende)
