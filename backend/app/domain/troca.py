"""Avaliação de troca do usado (context.md §3.1).

O código decide o valor; o LLM só conversa. Tudo aqui é puro (sem IO).

Ordem de precedência das checagens em `avaliar_troca` (a primeira que falhar vence):

1. peça já trocada                      -> PECA_TROCADA
2. câmera com defeito / outros defeitos -> OUTRO_DEFEITO
3. sem linha do modelo na tabela        -> OUTRA_MARCA (marca != Apple)
                                           ou MODELO_FORA_DA_TABELA (Apple)
4. capacidade menor que todas da tabela -> CAPACIDADE_ABAIXO_DA_TABELA
5. desconto SEM em problema relatado    -> SEM_VALOR_WHATSAPP
6. valor final <= 0                     -> VALOR_NAO_POSITIVO

Defeitos vêm antes da busca na tabela porque, com eles, a resposta é "avaliação na loja"
independentemente do modelo. SEM em problema que o cliente não tem é ignorado.

Câmera, outros defeitos e peça trocada não são perguntados ao cliente; só contam se ele contar
(o padrão é "sem esse problema"). Os itens 3 e 4 (`motivo_fora_da_tabela`) são checados já ao
registrar o modelo do usado, para não perguntar o estado de um aparelho que a tabela não avalia.
"""

from __future__ import annotations

import enum
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Final

from app.domain.ficha import UsadoInformado
from app.domain.valores import Capacidade, Dinheiro, ModeloAparelho

_MARCA_APPLE: Final = "Apple"


class _Sem(enum.Enum):
    SEM = "SEM"

    def __repr__(self) -> str:
        return "SEM"


SEM: Final = _Sem.SEM
"""Sentinela: a loja não dá valor pelo WhatsApp para aquele problema."""

DescontoTroca = Dinheiro | _Sem


class MotivoLoja(enum.Enum):
    SEM_VALOR_WHATSAPP = "sem_valor_whatsapp"
    OUTRO_DEFEITO = "outro_defeito"
    PECA_TROCADA = "peca_trocada"
    OUTRA_MARCA = "outra_marca"
    MODELO_FORA_DA_TABELA = "modelo_fora_da_tabela"
    VALOR_NAO_POSITIVO = "valor_nao_positivo"
    CAPACIDADE_ABAIXO_DA_TABELA = "capacidade_abaixo_da_tabela"


@dataclass(frozen=True, slots=True)
class LinhaTroca:
    """Uma linha da tabela: modelo + capacidade."""

    modelo: ModeloAparelho
    capacidade: Capacidade
    valor_sem_detalhes: Dinheiro
    desconto_tela: DescontoTroca
    desconto_traseira: DescontoTroca
    desconto_carcaca: DescontoTroca
    desconto_bateria: DescontoTroca
    limite_bateria_pct: int


@dataclass(frozen=True, slots=True)
class TabelaTroca:
    """Linhas Apple e, opcionalmente, de outras marcas ("Outras marcas")."""

    linhas_apple: tuple[LinhaTroca, ...] = ()
    linhas_outras_marcas: tuple[LinhaTroca, ...] = ()
    mostrar_valor_troca: bool = False
    """Opcao da loja: a IA diz ao cliente quanto vale o aparelho da troca. Padrao: desmarcada."""

    def _linhas_do_modelo(self, modelo: ModeloAparelho) -> list[LinhaTroca]:
        pool = self.linhas_apple if modelo.marca == _MARCA_APPLE else self.linhas_outras_marcas
        return [
            linha
            for linha in pool
            if linha.modelo.marca == modelo.marca and linha.modelo.nome == modelo.nome
        ]

    def buscar(self, modelo: ModeloAparelho, capacidade: Capacidade) -> LinhaTroca | None:
        """Linha do modelo com a capacidade pedida ou a menor mais próxima (maior que seja <=).

        None se o modelo não tem linha ou se a capacidade é menor que todas as da tabela.
        """
        candidatas = [x for x in self._linhas_do_modelo(modelo) if x.capacidade <= capacidade]
        return max(candidatas, key=lambda x: x.capacidade, default=None)


@dataclass(frozen=True, slots=True)
class CondicaoUsado:
    """Estado completo do aparelho usado (só se avalia com todos os dados)."""

    tela_danificada: bool
    traseira_danificada: bool
    carcaca_marcada: bool
    bateria_pct: int
    camera_ok: bool = True
    outros_defeitos: tuple[str, ...] = ()
    peca_trocada: bool = False

    def __post_init__(self) -> None:
        if not 0 <= self.bateria_pct <= 100:
            raise ValueError(f"bateria_pct fora de 0-100: {self.bateria_pct}")


@dataclass(frozen=True, slots=True)
class CondicaoParcial:
    """Estado do aparelho usado como a conversa tem ate agora (`None` = ainda nao informado)."""

    tela_danificada: bool | None = None
    traseira_danificada: bool | None = None
    carcaca_marcada: bool | None = None
    bateria_pct: int | None = None
    camera_ok: bool | None = None
    outros_defeitos: tuple[str, ...] | None = None
    peca_trocada: bool | None = None

    def __post_init__(self) -> None:
        if self.bateria_pct is not None and not 0 <= self.bateria_pct <= 100:
            raise ValueError(f"bateria_pct fora de 0-100: {self.bateria_pct}")

    @property
    def completa(self) -> bool:
        """Tela, traseira, carcaca e bateria informados (o que a ficha pergunta)."""
        return None not in (
            self.tela_danificada,
            self.traseira_danificada,
            self.carcaca_marcada,
            self.bateria_pct,
        )


@dataclass(frozen=True, slots=True)
class EstimativaTroca:
    valor: Dinheiro
    completa: bool
    """False = "ate R$ X": o que falta informar conta como sem detalhe."""
    descontos_aplicados: tuple[tuple[str, Dinheiro], ...]


@dataclass(frozen=True, slots=True)
class ValorTroca:
    valor: Dinheiro
    descontos_aplicados: tuple[tuple[str, Dinheiro], ...]


@dataclass(frozen=True, slots=True)
class AvaliacaoNaLoja:
    motivo: MotivoLoja


def _problemas_relatados(
    linha: LinhaTroca, condicao: CondicaoUsado | CondicaoParcial
) -> list[tuple[str, DescontoTroca]]:
    """Problemas informados; campo `None` (condicao parcial) nao conta como problema."""
    problemas: list[tuple[str, DescontoTroca]] = []
    if condicao.tela_danificada:
        problemas.append(("tela", linha.desconto_tela))
    if condicao.traseira_danificada:
        problemas.append(("traseira", linha.desconto_traseira))
    if condicao.carcaca_marcada:
        problemas.append(("carcaca", linha.desconto_carcaca))
    if condicao.bateria_pct is not None and condicao.bateria_pct < linha.limite_bateria_pct:
        problemas.append(("bateria", linha.desconto_bateria))
    return problemas


def motivo_fora_da_tabela(
    tabela: TabelaTroca, modelo: ModeloAparelho, capacidade: Capacidade | None
) -> MotivoLoja | None:
    """Por que a tabela não dá valor a esse usado (sem olhar o estado); None se dá.

    Sem capacidade informada, só confere se o modelo tem alguma linha.
    """
    if not tabela._linhas_do_modelo(modelo):
        return (
            MotivoLoja.MODELO_FORA_DA_TABELA
            if modelo.marca == _MARCA_APPLE
            else MotivoLoja.OUTRA_MARCA
        )
    if capacidade is not None and tabela.buscar(modelo, capacidade) is None:
        return MotivoLoja.CAPACIDADE_ABAIXO_DA_TABELA
    return None


def _valor_da_linha(
    tabela: TabelaTroca,
    modelo: ModeloAparelho,
    capacidade: Capacidade,
    condicao: CondicaoUsado | CondicaoParcial,
) -> tuple[Dinheiro, tuple[tuple[str, Dinheiro], ...]] | AvaliacaoNaLoja:
    if condicao.peca_trocada:
        return AvaliacaoNaLoja(MotivoLoja.PECA_TROCADA)
    if condicao.camera_ok is False or condicao.outros_defeitos:
        return AvaliacaoNaLoja(MotivoLoja.OUTRO_DEFEITO)
    fora = motivo_fora_da_tabela(tabela, modelo, capacidade)
    if fora is not None:
        return AvaliacaoNaLoja(fora)
    linha = tabela.buscar(modelo, capacidade)
    assert linha is not None

    aplicados: list[tuple[str, Dinheiro]] = []
    for motivo, desconto in _problemas_relatados(linha, condicao):
        if desconto is SEM:
            return AvaliacaoNaLoja(MotivoLoja.SEM_VALOR_WHATSAPP)
        assert isinstance(desconto, Dinheiro)
        if not desconto.zerado:
            aplicados.append((motivo, desconto))

    valor = linha.valor_sem_detalhes - Dinheiro.somar(d for _, d in aplicados)
    if not valor > Dinheiro.zero():
        return AvaliacaoNaLoja(MotivoLoja.VALOR_NAO_POSITIVO)
    return valor, tuple(aplicados)


def avaliar_troca(
    tabela: TabelaTroca,
    modelo: ModeloAparelho,
    capacidade: Capacidade,
    condicao: CondicaoUsado,
) -> ValorTroca | AvaliacaoNaLoja:
    """Valor da troca ou avaliação na loja (precedência: docstring do módulo)."""
    res = _valor_da_linha(tabela, modelo, capacidade, condicao)
    if isinstance(res, AvaliacaoNaLoja):
        return res
    valor, aplicados = res
    return ValorTroca(valor=valor, descontos_aplicados=aplicados)


def estimar_troca(
    tabela: TabelaTroca,
    modelo: ModeloAparelho,
    capacidade: Capacidade,
    condicao: CondicaoParcial,
) -> EstimativaTroca | AvaliacaoNaLoja:
    """Estimativa com o que se sabe do estado: "até R$ X" (parcial) ou o valor (completo).

    Mesma precedência de `avaliar_troca`. Só desconta o que foi informado como problema; o que
    falta (inclusive bateria `None`) conta como sem detalhe. Com a condição completa o valor é
    igual ao de `avaliar_troca`.
    """
    res = _valor_da_linha(tabela, modelo, capacidade, condicao)
    if isinstance(res, AvaliacaoNaLoja):
        return res
    valor, aplicados = res
    return EstimativaTroca(valor=valor, completa=condicao.completa, descontos_aplicados=aplicados)


def avaliacao_fechada(usado: UsadoInformado) -> bool:
    """A troca ja tem tudo o que a ficha pergunta: modelo, capacidade, tela, traseira, carcaca e
    bateria. So entao o valor da troca e dito ao cliente (uma vez); antes e so "ate R$ X"."""
    return None not in (
        usado.modelo,
        usado.capacidade,
        usado.tela_danificada,
        usado.traseira_danificada,
        usado.carcaca_marcada,
        usado.bateria_pct,
    )


def maximo_sem_avarias(
    tabela: TabelaTroca, modelo: ModeloAparelho, capacidade: Capacidade
) -> Dinheiro | None:
    """O "ate R$ X" da tabela com o aparelho perfeito (nenhum problema); None se a tabela nao da
    valor (modelo, marca ou capacidade fora dela). E o de `estimar_troca` sem nada informado."""
    res = estimar_troca(tabela, modelo, capacidade, CondicaoParcial())
    return None if isinstance(res, AvaliacaoNaLoja) else res.valor


def limitar_troca(
    valor: Dinheiro,
    menor_preco_do_usado: Dinheiro | Iterable[Dinheiro] | None,
    preco_desejado: Dinheiro | None = None,
) -> Dinheiro:
    """A troca nunca passa do menor entre os tetos: valor da tabela, menor preco de venda do
    modelo do usado e preco do aparelho desejado (None = sem aquele teto).

    `menor_preco_do_usado` tambem aceita os precos de venda do modelo (o chamador antigo,
    spec 024): vale o menor deles; vazio = sem teto.
    """
    tetos: list[Dinheiro] = [valor]
    if isinstance(menor_preco_do_usado, Dinheiro):
        tetos.append(menor_preco_do_usado)
    elif menor_preco_do_usado is not None:
        tetos.extend(menor_preco_do_usado)
    if preco_desejado is not None:
        tetos.append(preco_desejado)
    return min(tetos)
