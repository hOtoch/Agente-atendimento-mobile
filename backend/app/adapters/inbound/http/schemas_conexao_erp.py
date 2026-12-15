"""Schemas da API da conexao da loja com o ERP.

A chave do ERP so ENTRA por `ChaveErpEntrada` (corpo do `PUT .../chave`) e nunca sai: nenhuma
saida a traz, so `configurada`/`atualizada_em`. O corpo da conexao recusa qualquer campo
desconhecido (a chave nao viaja ali), e o status da ultima sincronizacao e so de saida.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class ConexaoErpEntrada(BaseModel):
    model_config = ConfigDict(extra="forbid")

    system_unit_id: int
    """Unidade do Mercado Phone a que a loja aponta (> 0)."""
    filtro_loja: str | None = None
    """Filtro de loja, quando duas lojas dividem a mesma unidade."""
    ativo: bool = False
    intervalo_min: int = 15
    """Intervalo da sincronizacao em minutos (5 a 1440)."""
    exportar_handoff: bool = False
    usar_taxas_erp: bool | None = None
    """Usar as taxas do cartao do ERP (padrao: ligado). Ausente = mantem o valor atual; desligar
    libera a grade de taxas para edicao (as taxas ja gravadas ficam)."""


class ConexaoErpSaida(BaseModel):
    configurada: bool
    """False quando a loja nunca configurou o ERP (os demais campos vem com os padroes)."""
    provedor: str
    system_unit_id: int | None
    filtro_loja: str | None
    ativo: bool
    intervalo_min: int
    exportar_handoff: bool
    usar_taxas_erp: bool
    """A loja aceita que as taxas da maquininha venham do ERP."""
    taxas_do_erp: bool
    """So resposta: a tabela de taxas atual foi gravada pela leitura do ERP (grade so leitura)."""
    chave_configurada: bool
    """A loja ja colou a chave do Mercado Phone (a chave em si nunca e devolvida)."""
    chave_atualizada_em: datetime | None
    ultima_sincronizacao_em: datetime | None
    ultimo_status: str | None
    ultimo_relatorio: dict[str, Any] | None


class ChaveErpEntrada(BaseModel):
    model_config = ConfigDict(extra="forbid")

    chave: str = Field(min_length=1, max_length=2000)
    """Link MCP, token `mpl_...` ou chave `mpk_...` do Mercado Phone (so escrita)."""


class ChaveErpSaida(BaseModel):
    configurada: bool
    atualizada_em: datetime | None


class UnidadeErpSaida(BaseModel):
    system_unit_id: int
    nome: str


class TesteConexaoErpSaida(BaseModel):
    ok: bool
    """True quando a chave funciona (e, se ha unidade salva, ela esta entre as da chave)."""
    mensagem: str
    codigo: str | None = None
    """None se ok; senao `chave_recusada`, `erp_indisponivel`, `sem_unidades` ou
    `unidade_ausente` (`sem_chave` e 409)."""
    unidades: list[UnidadeErpSaida] = []
    """As lojas a que a chave tem acesso, por nome (a tela deixa escolher uma)."""
    unidade_salva_presente: bool | None = None
    """A unidade salva esta entre as da chave? None se a loja ainda nao salvou a conexao."""
