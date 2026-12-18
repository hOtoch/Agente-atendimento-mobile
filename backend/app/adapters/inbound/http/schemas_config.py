"""Schemas Pydantic da API de configuracao (separados do dominio).

Dinheiro e percentuais trafegam como Decimal (JSON: string `"3100.00"`; a entrada aceita
numero ou string). Os campos sao tipados de forma frouxa de proposito: as regras de negocio
(e as mensagens por campo) ficam nos casos de uso.
"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, Field

Num = Annotated[Decimal, Field(allow_inf_nan=False)]


class LojaIn(BaseModel):
    nome: str


class LojaOut(BaseModel):
    id: UUID
    nome: str


class PerfilSchema(BaseModel):
    nome_exibicao: str
    tom_de_voz: str = ""
    endereco: str = ""
    horarios: dict[str, str] = Field(default_factory=dict)
    whatsapp_contato: str = ""
    responder_em_audio: bool = True
    garantia: str | None = None
    entrega_motoboy: bool = False
    entrega_observacao: str | None = None
    nome_atendente: str | None = None
    papel_atendente: str | None = None
    comandos_cliente_ativos: bool = True
    programa_indicacao: str | None = None
    nota_fiscal: bool | None = None
    nota_fiscal_observacao: str | None = None
    garantia_novo: str | None = None
    garantia_seminovo: str | None = None
    outras_informacoes: str | None = None


class PrecoSchema(BaseModel):
    max_parcelas: int
    repassa_taxa: bool
    desconto_pix_tipo: str
    desconto_pix_valor: Num | None = None
    aceita_entrada_mais_cartao: bool
    desconto_teto: Num
    desconto_degrau: Num
    oportunidade_ativa: bool
    oportunidade_dias_minimos: int
    oportunidade_valor: Num
    oportunidade_conta_no_teto: bool = False
    regra_debito: str = "com_taxa"
    """`normal`, `com_taxa` ou `desconto`."""
    desconto_debito_pct: Num = Decimal(0)
    """So com `regra_debito="desconto"` (0 < pct < 100); nas outras regras precisa ser 0."""
    sem_juros_ate: int = 1
    """Parcelas sem juros ate N (1 a `max_parcelas`); so vale se a loja repassa a taxa."""
    desconto_teto_pct: Num | None = None
    """Teto de desconto em % do preco (0 < pct <= 100); nulo = vale `desconto_teto` em reais."""


class ExemploPrecoIn(PrecoSchema):
    """O formulario de preco como esta na tela (ainda nao salvo) + o preco do exemplo."""

    preco_exemplo: Num = Decimal(3000)
    """Preco do aparelho no exemplo; precisa ser maior que zero."""


class ParcelaExemploSchema(BaseModel):
    parcelas: int
    valor_parcela: Num


class ExemploPrecoSchema(BaseModel):
    preco: Num
    pix: Num
    debito: Num | None = None
    parcela_maxima: ParcelaExemploSchema | None = None
    sem_juros: ParcelaExemploSchema | None = None
    depende_de_taxas: bool


class PagamentoIn(BaseModel):
    aceita_pix: bool = True
    aceita_debito: bool = True
    aceita_credito: bool = True
    chave_pix_tipo: str | None = None
    """cpf, cnpj, email, telefone ou aleatoria. Os tres campos da chave vazios = sem chave."""
    chave_pix: str | None = None
    chave_pix_favorecido: str | None = None
    moedas: list[str] = Field(default_factory=list)
    """Moedas extras aceitas alem do real: `dolar`, `guarani`, `peso`."""


class PagamentoSchema(PagamentoIn):
    aceita_entrada_mais_credito: bool = False
    """Somente leitura: vem das regras de preco (`aceita_entrada_mais_cartao`) e exige credito."""


class TaxaSchema(BaseModel):
    chave: int | str
    bandeira: str
    taxa_pct: Num | None = None
    """null = "igual" (usa a Mastercard)."""


class TaxasSchema(BaseModel):
    taxas: list[TaxaSchema]
    origem: Literal["erp", "planilha"] = "planilha"
    """Somente leitura. `erp` = a tabela vem do ERP, a grade fica so leitura (o PUT da 409)."""
    sincronizadas_em: datetime | None = None
    """Somente leitura. Quando as taxas do ERP foram lidas pela ultima vez."""
    avisos: list[str] = Field(default_factory=list)
    """Somente leitura. Avisos da ultima leitura (ex.: "O ERP não tem taxa de débito")."""
    erp_conectado: bool = False
    """Somente leitura. Conexao com o ERP salva e chave colada: o botao "Puxar taxas do ERP agora"
    aparece. O PUT ignora o campo."""


class LinhaTrocaSchema(BaseModel):
    marca: str = "Apple"
    modelo: str
    capacidade_gb: int
    valor_sem_detalhes: Num
    desconto_tela: Num | None = None
    desconto_tela_sem: bool = False
    desconto_traseira: Num | None = None
    desconto_traseira_sem: bool = False
    desconto_carcaca: Num | None = None
    desconto_carcaca_sem: bool = False
    desconto_bateria: Num | None = None
    desconto_bateria_sem: bool = False
    limite_bateria_pct: int


class TrocaSchema(BaseModel):
    tabela_troca: list[LinhaTrocaSchema]
    mostrar_valor_troca: bool | None = None
    """Opcao da loja: mostrar ao cliente quanto vale o aparelho da troca (padrao: desmarcada).

    No GET vem sempre preenchida. No PUT, ausente/null = mantem a opcao gravada (a grade da
    tabela salva so as linhas)."""


class LinhaEstoqueSchema(BaseModel):
    sku: str
    marca: str = "Apple"
    modelo: str
    capacidade_gb: int
    cor: str
    condicao: str
    preco_pix: Num
    quantidade: int
    bateria_pct: int | None = None


class EstoqueSchema(BaseModel):
    estoque: list[LinhaEstoqueSchema]


class EstoqueSaidaSchema(EstoqueSchema):
    origem: Literal["erp", "loja"] = "loja"
    """Spec 058: `erp` com conexao salva. Fora do corpo do PUT (o cliente TS o exigiria)."""


class LinhaMapeamentoSchema(BaseModel):
    sku_externo: str
    marca: str = "Apple"
    modelo: str
    capacidade_gb: int
    cor: str
    condicao: str


class MapeamentoSchema(BaseModel):
    mapeamento_sku: list[LinhaMapeamentoSchema]


class ItemChecklistSchema(BaseModel):
    chave: str
    rotulo_ptbr: str
    completo: bool
    detalhe: str


class ChecklistSchema(BaseModel):
    itens: list[ItemChecklistSchema]


class VendedorIn(BaseModel):
    id: UUID | None = None
    """Ausente = vendedor novo; com id = atualiza o existente da loja."""
    nome: str
    telefone: str | None = None
    peso_percentual: Num
    ativo: bool = True


class VendedoresIn(BaseModel):
    vendedores: list[VendedorIn]


class VendedorSchema(BaseModel):
    id: UUID
    nome: str
    telefone: str | None
    peso_percentual: Num
    ativo: bool
    codigo_erp: str | None = None
    """Id no ERP (Mercado Phone); ausente = vendedor criado a mao."""


class VendedoresSchema(BaseModel):
    vendedores: list[VendedorSchema]
