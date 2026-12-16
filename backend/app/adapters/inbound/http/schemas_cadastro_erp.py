"""Schemas da API do cadastro do ERP da loja (spec 049).

Nada de regra de negocio aqui: motivos, alertas e situacoes vao como codigos (o texto em
portugues fica no painel) e a completude da sugestao vem pronta do dominio. O corpo da correcao
de um importado recusa campo desconhecido: preco e quantidade vem sempre do ERP.
"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from app.domain.cadastro_erp import AlertaErp, MotivoPendencia, StatusSugestao
from app.domain.estoque import Condicao

Texto = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
SituacaoTexto = Literal["celular", "fora", "a_venda", "fora_de_venda", "nao_classificado"]
Num = Annotated[Decimal, Field(allow_inf_nan=False)]


class CorrecaoSaida(BaseModel):
    modelo: str | None
    marca: str | None
    capacidade_gb: int | None
    condicao: Condicao | None
    cor: str | None


class SugestaoSaida(CorrecaoSaida):
    """Mesmo formato da parte ja resolvida: o que a IA sugeriu para o item."""


class IgnoradoSaida(BaseModel):
    erp_produto_id: int
    descricao: str
    """Vazia nos ignorados antigos (anteriores ao guardar o nome)."""


class RegrasSaida(BaseModel):
    tipos_celular: list[str]
    tipos_fora: list[str]
    disponiveis: list[str]
    indisponiveis: list[str]
    ignorados: list[IgnoradoSaida]


class TextoVistoSaida(BaseModel):
    texto: str
    quantidade: int
    parecem_celular: int
    exemplos: list[str]
    situacao: SituacaoTexto


class VistosSaida(BaseModel):
    tipos: list[TextoVistoSaida]
    disponibilidades: list[TextoVistoSaida]


class PendenteSaida(BaseModel):
    erp_produto_id: int
    sku: str
    descricao: str
    """Descricao do item sem numeros longos (IMEI, serie)."""
    tipo: str | None
    disponibilidade: str | None
    preco: Num | None
    quantidade: int
    motivos: list[MotivoPendencia]
    parcial: CorrecaoSaida
    sugestao: SugestaoSaida | None
    status_sugestao: StatusSugestao | None
    sugestao_completa: bool
    """A sugestao permite "Confirmar" sem digitar nada (decidido pelo dominio)."""
    criado_em: datetime


class ResumoCadastroSaida(BaseModel):
    ultima_sincronizacao_em: datetime | None
    ultimo_status: str | None
    regras: RegrasSaida
    vistos: VistosSaida | None
    pendentes: list[PendenteSaida]
    alertas: list[AlertaErp]
    marcas: list[str]
    capacidades_gb: list[int]
    modelos_conhecidos: list[str]


class AlertasCadastroSaida(BaseModel):
    alertas: list[AlertaErp]
    pendentes: int


class ClassificarEntrada(BaseModel):
    model_config = ConfigDict(extra="forbid")

    campo: Literal["tipo", "disponibilidade"]
    texto: Texto
    valor: bool
    """`tipo`: e celular. `disponibilidade`: esta a venda."""


class ConfirmarEntrada(BaseModel):
    model_config = ConfigDict(extra="forbid")

    modelo: Texto
    marca: Texto
    capacidade_gb: Annotated[int, Field(gt=0)]
    condicao: Condicao
    cor: Annotated[str | None, StringConstraints(strip_whitespace=True, max_length=80)] = None


class ConfirmarSugestoesEntrada(BaseModel):
    model_config = ConfigDict(extra="forbid")

    erp_ids: list[int] = Field(max_length=500)


class ResultadoCadastroSaida(BaseModel):
    entraram: int
    descartados: int
    pendentes: int


class ResultadoLoteSaida(BaseModel):
    entraram: int
    ignorados: list[int]
    """Sem sugestao completa, ja resolvidos ou que ainda ficariam pendentes."""


class ImportadoSaida(BaseModel):
    sku: str
    erp_produto_id: int
    modelo: str
    marca: str
    capacidade_gb: int
    cor: str
    condicao: Condicao
    preco_pix: Num
    quantidade: int
    bateria_pct: int | None
    corrigido: bool


class CorrigirImportadoEntrada(BaseModel):
    """Preco e quantidade nao entram: campo extra (ou corpo vazio) e 422."""

    model_config = ConfigDict(extra="forbid")

    modelo: Annotated[str | None, StringConstraints(strip_whitespace=True, min_length=1)] = None
    marca: Annotated[str | None, StringConstraints(strip_whitespace=True, min_length=1)] = None
    capacidade_gb: Annotated[int | None, Field(gt=0)] = None
    cor: Annotated[str | None, StringConstraints(strip_whitespace=True, min_length=1)] = None
    condicao: Condicao | None = None

    @model_validator(mode="after")
    def _algo_para_corrigir(self) -> CorrigirImportadoEntrada:
        campos = (self.modelo, self.marca, self.capacidade_gb, self.cor, self.condicao)
        if all(c is None for c in campos):
            raise ValueError("Informe ao menos um campo para corrigir.")
        return self
