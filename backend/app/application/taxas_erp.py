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

`PuxarTaxasErp` (spec 061) e o botao "Puxar taxas do ERP agora" da aba Taxas: confere a conexao e
a chave, religa a opcao se estiver desligada e chama o `SincronizarTaxasErp`, sem tocar no estoque.
"""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, replace
from datetime import datetime
from typing import Literal, Protocol
from uuid import UUID

from app.application.config.credencial_erp import EstadoCredencial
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


type StatusPuxar = Literal["aplicado", "sem_taxas", "erro"]


@dataclass(frozen=True, slots=True)
class ResultadoPuxar:
    status: StatusPuxar
    avisos: tuple[str, ...]


class CredenciaisDaLoja(Protocol):
    """So o estado da chave (sem decifrar): `RepositorioCredencialErp` satisfaz esta porta."""

    async def estado(self, loja_id: UUID) -> EstadoCredencial: ...


class PuxarTaxasErp:
    """O botao "Puxar taxas do ERP agora": le so as taxas, na hora, com a chave da loja.

    Reaproveita o `SincronizarTaxasErp` sem mudar o comportamento dele (o cron e o "Sincronizar
    agora" seguem iguais) e nunca le nem grava o estoque.
    """

    def __init__(
        self,
        conexoes: RepositorioConexaoErp,
        credenciais: CredenciaisDaLoja,
        sincronizar: SincronizarTaxasErp,
        *,
        commit: Acao | None = None,
    ) -> None:
        self._conexoes = conexoes
        self._credenciais = credenciais
        self._sincronizar = sincronizar
        self._commit = commit or _nada

    async def disponivel(self, loja_id: UUID) -> bool:
        """Conexao salva e chave colada: o botao aparece."""
        if await self._conexoes.obter(loja_id) is None:
            return False
        return (await self._credenciais.estado(loja_id)).configurada

    async def puxar(self, loja_id: UUID) -> ResultadoPuxar:
        """Levanta `ConexaoErpNaoConfigurada` (sem conexao) ou `LojaSemChaveErp` (sem chave).

        Com `usar_taxas_erp=False`, liga a opcao (e confirma) antes de sincronizar; por isso o
        status `desligado` do `SincronizarTaxasErp` nunca volta daqui. ERP fora ou chave recusada
        e o status `erro` (nao uma excecao).
        """
        # import local: `estoque_erp` importa este modulo (o sincronizador de taxas roda depois do
        # estoque), entao as excecoes dele nao podem ser importadas no topo daqui
        from app.application.estoque_erp import ConexaoErpNaoConfigurada, LojaSemChaveErp

        conexao = await self._conexoes.obter(loja_id)
        if conexao is None:
            raise ConexaoErpNaoConfigurada(loja_id)
        if not (await self._credenciais.estado(loja_id)).configurada:
            raise LojaSemChaveErp(loja_id)
        if not conexao.usar_taxas_erp:
            conexao = replace(conexao, usar_taxas_erp=True)
            await self._conexoes.salvar(conexao)
            await self._commit()
        resultado = await self._sincronizar.sincronizar(conexao)
        if resultado.status == "desligado":  # nao acontece: a opcao foi ligada acima
            return ResultadoPuxar("erro", resultado.avisos)
        return ResultadoPuxar(resultado.status, resultado.avisos)
