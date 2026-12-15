"""Conexao da loja com o ERP (Mercado Phone): a que unidade a loja aponta e como sincroniza.

A chave de acesso NAO faz parte da conexao (fica cifrada, por loja, em outra tabela; uma chave
pode cobrir varias unidades). O status da ultima sincronizacao e escrito pelo job de sincronizacao.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any
from uuid import UUID

PROVEDOR_MERCADOPHONE = "mercadophone"
INTERVALO_MIN_PADRAO = 15
INTERVALO_MIN_MINIMO = 5
INTERVALO_MIN_MAXIMO = 1440
TOLERANCIA_CRON_S = 60
"""Folga na conta do vencimento: o cron roda de 5 em 5 min e a rodada anterior demora segundos."""


class ConexaoErpInvalida(ValueError):
    """Conexao que o dominio nao aceita (`campo` = nome no painel/API)."""

    def __init__(self, campo: str, mensagem: str) -> None:
        super().__init__(f"{campo}: {mensagem}")
        self.campo = campo
        self.mensagem = mensagem


@dataclass(frozen=True, slots=True)
class UnidadeErp:
    """Unidade (loja do ERP) a que uma chave tem acesso, para o dono escolher no painel."""

    system_unit_id: int
    nome: str
    """"Unidade <id>" quando o ERP nao manda nome."""


@dataclass(frozen=True, slots=True)
class ConexaoErp:
    loja_id: UUID
    system_unit_id: int
    """Unidade do Mercado Phone a que a loja aponta."""
    filtro_loja: str | None = None
    """Filtro de loja, quando duas lojas nossas dividem a mesma unidade."""
    ativo: bool = False
    intervalo_min: int = INTERVALO_MIN_PADRAO
    exportar_handoff: bool = False
    provedor: str = PROVEDOR_MERCADOPHONE
    ultima_sincronizacao_em: datetime | None = None
    ultimo_status: str | None = None
    ultimo_relatorio: Mapping[str, Any] | None = None
    usar_taxas_erp: bool = True
    """A loja aceita que as taxas da maquininha venham do ERP (desligar libera a grade)."""
    taxas_do_erp: bool = False
    """A tabela de taxas atual foi gravada pela leitura do ERP, e nao pela planilha."""
    taxas_sincronizadas_em: datetime | None = None
    taxas_avisos: tuple[str, ...] = ()
    """Avisos da ultima leitura das taxas."""
    ultimo_bom_importados: int | None = None
    """Quantos aparelhos a ultima sincronizacao com status ok importou (base do alerta de queda)."""
    ultimo_bom_em: datetime | None = None
    """Quando foi essa ultima sincronizacao boa."""

    def __post_init__(self) -> None:
        if self.provedor != PROVEDOR_MERCADOPHONE:
            raise ConexaoErpInvalida("provedor", f"provedor não suportado: {self.provedor}")
        if self.system_unit_id <= 0:
            raise ConexaoErpInvalida("system_unit_id", "deve ser maior que zero")
        if not INTERVALO_MIN_MINIMO <= self.intervalo_min <= INTERVALO_MIN_MAXIMO:
            raise ConexaoErpInvalida(
                "intervalo_min",
                f"deve estar entre {INTERVALO_MIN_MINIMO} e {INTERVALO_MIN_MAXIMO} minutos",
            )
        filtro = (self.filtro_loja or "").strip() or None
        object.__setattr__(self, "filtro_loja", filtro)
        object.__setattr__(self, "taxas_avisos", tuple(self.taxas_avisos))


def sincronizacao_vencida(
    conexao: ConexaoErp, agora: datetime, tolerancia_s: int = TOLERANCIA_CRON_S
) -> bool:
    """Passou o intervalo desde a ultima sincronizacao (ou ela nunca aconteceu)?

    A tolerancia evita que a deriva da rodada (segundos de leitura) faca o proximo tick do cron
    cair antes do vencimento e adiar a sincronizacao por mais 5 minutos.
    """
    ultima = conexao.ultima_sincronizacao_em
    if ultima is None:
        return True
    return agora - ultima >= timedelta(minutes=conexao.intervalo_min, seconds=-tolerancia_s)
