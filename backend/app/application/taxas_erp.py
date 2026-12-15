"""Sincronizacao das taxas da maquininha a partir das formas de pagamento do ERP (spec 038).

`SincronizarTaxasErp` roda logo depois do estoque (`SincronizarEstoqueErp` o chama a cada
conexao, no botao e no cron) e tem falha isolada: nunca propaga excecao e nunca mexe no estoque.

Status do resultado:
- `aplicado`: a tabela do ERP substituiu a da loja e `taxas_do_erp` fica ligado;
- `sem_taxas`: o ERP nao tem taxa de cartao utilizavel; a tabela nao muda e, se vinha do ERP, a
  grade volta a ser editavel com os ultimos valores;
- `desligado`: a loja desligou "Usar as taxas do cartao do ERP"; nada e lido nem gravado;
- `erro`: o ERP falhou ou recusou a chave; tabela e `taxas_do_erp` ficam como estavam, so o aviso
  e gravado.
"""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Literal, Protocol
from uuid import UUID

from app.application.config.portas import RepositorioConexaoErp, RepositorioConfigLoja
from app.domain.conexao_erp import ConexaoErp
from app.domain.taxas_erp import FormaPagamentoErp, montar_taxas_erp

log = logging.getLogger(__name__)

AVISO_SEM_TAXAS = "O ERP não tem taxas de cartão; vale a grade/planilha"
PREFIXO_ERRO = "Não foi possível ler as taxas do ERP"
_MOTIVO_MAX = 300

type StatusTaxas = Literal["aplicado", "sem_taxas", "desligado", "erro"]


class FonteTaxasErp(Protocol):
    async def ler_formas_pagamento(self, system_unit_id: int) -> list[FormaPagamentoErp]:
        """As formas de pagamento da unidade. Levanta se o ERP falhar ou recusar a chave."""
        ...


class FontesTaxasPorLoja(Protocol):
    """Uma fonte de taxas por loja, com a chave DA LOJA."""

    async def para_loja(self, loja_id: UUID) -> FonteTaxasErp | None:
        """A fonte da loja, ou None se ela ainda nao colou a chave."""
        ...


@dataclass(frozen=True, slots=True)
class ResultadoTaxasErp:
    loja_id: UUID
    status: StatusTaxas
    avisos: tuple[str, ...]


Acao = Callable[[], Awaitable[None]]


async def _nada() -> None:
    return None


class _SemChave(Exception):
    """A loja nao tem a chave do ERP: nao ha de onde ler as taxas."""


def _motivo(exc: Exception) -> str:
    texto = " ".join((str(exc) or type(exc).__name__).split())
    return texto[:_MOTIVO_MAX]


class SincronizarTaxasErp:
    """Le as formas de pagamento do ERP e grava a tabela de taxas da loja (uma loja por vez).

    `commit`/`rollback` fecham a transacao: a tabela nova e o estado da conexao entram juntos;
    na falha, desfaz a tentativa e confirma so o aviso.
    """

    def __init__(
        self,
        conexoes: RepositorioConexaoErp,
        config: RepositorioConfigLoja,
        fontes: FontesTaxasPorLoja,
        *,
        agora: Callable[[], datetime],
        commit: Acao | None = None,
        rollback: Acao | None = None,
    ) -> None:
        self._conexoes = conexoes
        self._config = config
        self._fontes = fontes
        self._agora = agora
        self._commit = commit or _nada
        self._rollback = rollback or _nada

    async def sincronizar(self, conexao: ConexaoErp) -> ResultadoTaxasErp:
        """Nunca levanta: qualquer falha vira `erro` (e o motivo vai para `taxas_avisos`)."""
        loja_id = conexao.loja_id
        if not conexao.usar_taxas_erp:
            return ResultadoTaxasErp(loja_id, "desligado", ())
        em = self._agora()
        try:
            fonte = await self._fontes.para_loja(loja_id)
            if fonte is None:
                raise _SemChave("a loja ainda não colou a chave do ERP")
            formas = await fonte.ler_formas_pagamento(conexao.system_unit_id)
            taxas = montar_taxas_erp(formas)
            if taxas.tabela is None:
                avisos = (*taxas.avisos, AVISO_SEM_TAXAS)
                await self._conexoes.registrar_taxas(loja_id, do_erp=False, em=em, avisos=avisos)
                status: StatusTaxas = "sem_taxas"
            else:
                avisos = taxas.avisos
                await self._config.salvar_taxas(loja_id, taxas.tabela)
                await self._conexoes.registrar_taxas(loja_id, do_erp=True, em=em, avisos=avisos)
                status = "aplicado"
            await self._commit()
        except Exception as exc:
            return await self._falhar(conexao, exc, em)
        return ResultadoTaxasErp(loja_id, status, tuple(avisos))

    async def _falhar(self, conexao: ConexaoErp, exc: Exception, em: datetime) -> ResultadoTaxasErp:
        aviso = f"{PREFIXO_ERRO}: {_motivo(exc)}"
        log.warning("taxas do ERP da loja %s: %s", conexao.loja_id, aviso)
        try:
            # desfaz o que a tentativa tenha feito e confirma so o aviso
            await self._rollback()
            # a data da ultima leitura boa nao anda: so o aviso muda (e a flag fica como estava)
            atual = await self._conexoes.obter(conexao.loja_id)
            ultima = atual.taxas_sincronizadas_em if atual is not None else None
            await self._conexoes.registrar_taxas(
                conexao.loja_id, do_erp=None, em=ultima or em, avisos=(aviso,)
            )
            await self._commit()
        except Exception:
            log.exception("nao foi possivel gravar o aviso das taxas da loja %s", conexao.loja_id)
        return ResultadoTaxasErp(conexao.loja_id, "erro", (aviso,))
