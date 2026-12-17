"""Cadastro do ERP do jeito de cada loja: tipos e o padrao (spec 042).

So contratos, sem logica de traducao (essa vive em `cadastro_erp_traducao`). Cada loja cadastra
o estoque de um jeito (tipo "ANDROID" em vez de "CELULAR", "DISPONIVEL." em vez de "disponivel para
venda"...); as `RegrasCadastroErp` guardam o que a loja confirmou e a traducao devolve aparelho,
pendente (alguem precisa confirmar) ou descarte. O `ItemCadastro` e neutro: nao carrega nomes de
campo de nenhum ERP.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from types import MappingProxyType

from app.domain.estoque import Condicao
from app.domain.oferta import MotivoDescarte
from app.domain.valores import Capacidade, Dinheiro, ModeloAparelho


class MotivoPendencia(StrEnum):
    """Por que um item nao entrou no estoque e espera confirmacao da loja."""

    TIPO_NAO_CLASSIFICADO = "tipo_nao_classificado"
    DISPONIBILIDADE_NAO_CLASSIFICADA = "disponibilidade_nao_classificada"
    MODELO_INCERTO = "modelo_incerto"
    MARCA_INCERTA = "marca_incerta"
    CAPACIDADE_INCERTA = "capacidade_incerta"
    ESTADO_INCERTO = "estado_incerto"
    MODELO_COM_IMEI = "modelo_com_imei"
    """Vai no fim: a ordem dos motivos na tela segue o enum."""


@dataclass(frozen=True, slots=True)
class ItemCadastro:
    """Item do ERP ja sem nomes de campo do Mercado Phone."""

    erp_produto_id: int
    sku: str
    tipo: str | None
    acessorio: bool
    peca: bool
    servico: bool
    disponibilidade: str | None
    quantidade: int
    preco: Dinheiro | None
    modelo_texto: str | None
    """Descricao do aparelho (`aparelhoDescricao`)."""
    descricao: str | None
    """Texto livre do produto."""
    marca: str | None
    """Ja resolvida pela lista de marcas do ERP, se houver."""
    estado_texto: str | None
    estado_id: int | None
    capacidade_texto: str | None
    capacidade_id: int | None
    cor_texto: str | None
    bateria_pct: int | None
    tem_imei: bool


@dataclass(frozen=True, slots=True)
class ModeloDaLoja:
    modelo: str
    marca: str


@dataclass(frozen=True, slots=True)
class CorrecaoItem:
    """Correcao de um item (campos ausentes = "nao corrige")."""

    modelo: str | None = None
    marca: str | None = None
    capacidade: Capacidade | None = None
    condicao: Condicao | None = None
    cor: str | None = None
    assinatura: str | None = None
    """So vale enquanto o item do ERP nao mudar."""


@dataclass(frozen=True, slots=True)
class RegrasCadastroErp:
    """O que a loja ensinou sobre o cadastro dela (textos normalizados: minusculas, sem acento)."""

    tipos_celular: frozenset[str]
    tipos_fora: frozenset[str]
    disponiveis: frozenset[str]
    indisponiveis: frozenset[str]
    estados: Mapping[int, Condicao]
    """`estadoProdutoId` -> condicao."""
    capacidades: Mapping[int, Capacidade]
    """`gbId` -> capacidade."""
    modelos: Mapping[str, ModeloDaLoja]
    """`chave_modelo(texto)` -> modelo e marca confirmados."""
    correcoes: Mapping[int, CorrecaoItem]
    """`erp_produto_id` -> correcao."""
    ignorados: frozenset[int]
    """`erp_produto_id` marcados "nao e celular"."""
    nomes_ignorados: Mapping[int, str] = field(default_factory=lambda: MappingProxyType({}))
    """`erp_produto_id` -> descricao (sem numeros de 8+ digitos) dos ignorados, para a loja
    reconhecer o item na lista. Jsonb antigo nao tem: le como vazio."""

    @classmethod
    def padrao(cls) -> RegrasCadastroErp:
        """O comportamento de antes das regras por loja (tipo "celular", disponivel para venda)."""
        return cls(
            tipos_celular=frozenset({"celular"}),
            tipos_fora=frozenset(),
            disponiveis=frozenset({"disponivel para venda"}),
            indisponiveis=frozenset(),
            estados=MappingProxyType({}),
            capacidades=MappingProxyType({}),
            modelos=MappingProxyType({}),
            correcoes=MappingProxyType({}),
            ignorados=frozenset(),
            nomes_ignorados=MappingProxyType({}),
        )


@dataclass(frozen=True, slots=True)
class AparelhoTraduzido:
    sku: str
    erp_produto_id: int
    modelo: ModeloAparelho
    capacidade: Capacidade
    cor: str
    condicao: Condicao
    preco: Dinheiro
    quantidade: int
    bateria_pct: int | None


@dataclass(frozen=True, slots=True)
class Pendente:
    item: ItemCadastro
    motivos: tuple[MotivoPendencia, ...]
    """Ordenados, sem repeticao."""
    parcial: CorrecaoItem
    """O que ja foi resolvido (modelo, marca, capacidade, condicao, cor)."""
    assinatura: str
    """sha256 dos campos que a traducao le."""


@dataclass(frozen=True, slots=True)
class Descartado:
    sku: str
    motivo: MotivoDescarte
    erp_produto_id: int | None


Traducao = AparelhoTraduzido | Pendente | Descartado


@dataclass(frozen=True, slots=True)
class Confirmar:
    erp_produto_id: int
    modelo: str
    marca: str
    capacidade: Capacidade
    condicao: Condicao
    cor: str | None


@dataclass(frozen=True, slots=True)
class NaoECelular:
    erp_produto_id: int


@dataclass(frozen=True, slots=True)
class VoltarParaFila:
    erp_produto_id: int


@dataclass(frozen=True, slots=True)
class ClassificarTipo:
    tipo: str
    celular: bool


@dataclass(frozen=True, slots=True)
class ClassificarDisponibilidade:
    texto: str
    a_venda: bool


@dataclass(frozen=True, slots=True)
class Corrigir:
    erp_produto_id: int
    correcao: CorrecaoItem
    chave_modelo: str | None = None
    """Chave do modelo do item, para ensinar o modelo quando nao ha o item em maos (importado
    ja no estoque): vem dos `vistos.importados` da ultima sincronizacao."""


Decisao = (
    Confirmar
    | NaoECelular
    | VoltarParaFila
    | ClassificarTipo
    | ClassificarDisponibilidade
    | Corrigir
)


@dataclass(frozen=True, slots=True)
class SugestaoCadastro:
    """Sugestao da IA para um pendente (so vira regra depois de validada e confirmada)."""

    modelo: str
    marca: str | None
    capacidade: Capacidade | None
    condicao: Condicao | None
    cor: str | None


class StatusSugestao(StrEnum):
    SUGERIDA = "sugerida"
    INVALIDA = "invalida"
    ERRO = "erro"
    TETO = "teto"


class AlertaErp(StrEnum):
    NADA_IMPORTADO = "nada_importado"
    QUEDA_FORTE = "queda_forte"
    PENDENTES_ANTIGOS = "pendentes_antigos"


@dataclass(frozen=True, slots=True)
class TextoVisto:
    """Um tipo ou texto de disponibilidade visto na ultima leitura."""

    texto: str
    """Como veio do ERP (para mostrar)."""
    quantidade: int
    parecem_celular: int
    exemplos: tuple[str, ...]
    """Ate 3 descricoes, sem IMEI."""


@dataclass(frozen=True, slots=True)
class ImportadoVisto:
    """O que a ultima sincronizacao sabe de um aparelho importado (para corrigi-lo depois)."""

    assinatura: str
    """Assinatura do item do ERP: a correcao so vale enquanto ela nao mudar."""
    chave_modelo: str | None
    """`chave_modelo` do texto do modelo (`None` se o item nao traz texto)."""


@dataclass(frozen=True, slots=True)
class VistosErp:
    tipos: tuple[TextoVisto, ...]
    disponibilidades: tuple[TextoVisto, ...]
    importados: Mapping[int, ImportadoVisto] = field(default_factory=lambda: MappingProxyType({}))
    """`erp_produto_id` -> assinatura e chave do modelo, dos aparelhos que entraram no estoque.
    Jsonb antigo nao tem: le como vazio."""


@dataclass(frozen=True, slots=True)
class PendenteGuardado:
    pendente: Pendente
    sugestao: SugestaoCadastro | None
    status_sugestao: StatusSugestao | None
    criado_em: datetime
    sugerido_em: datetime | None
