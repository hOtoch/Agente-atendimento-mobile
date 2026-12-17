"""Sugestao da IA para os pendentes do cadastro do ERP, com teto diario por loja (spec 042).

Roda no worker, separado da sincronizacao (a leitura do ERP nao espera a IA). Para cada pendente
sem sugestao (ou com `TETO`, ou `ERRO` de um dia anterior), pede uma sugestao ao
`SugeridorCadastro`, confere campo a campo com `validar_sugestao` e grava o resultado a parte: o
pendente em si (preco, quantidade, disponibilidade) nunca e tocado. Commit por item: uma falha nao
perde as outras. A fila ja vem sem as lojas que gastaram o teto do dia.
"""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable
from zoneinfo import ZoneInfo

from app.application.cadastro_erp_portas import RepositorioCadastroErp, SugeridorCadastro
from app.application.llm import ErroLLM
from app.application.relogio import RelogioParedePort
from app.domain.cadastro_erp import StatusSugestao
from app.domain.cadastro_erp_traducao import NOMES_MARCAS_CELULAR
from app.domain.cadastro_erp_validacao import pode_sugerir, validar_sugestao

_FUSO = ZoneInfo("America/Sao_Paulo")
logger = logging.getLogger(__name__)
LIMITE_POR_RODADA = 50


class SugerirPendentes:
    def __init__(
        self,
        repositorio: RepositorioCadastroErp,
        sugeridor: SugeridorCadastro,
        *,
        teto_diario: int,
        relogio: RelogioParedePort,
        commit: Callable[[], Awaitable[None]],
    ) -> None:
        self._repo = repositorio
        self._sugeridor = sugeridor
        self._teto = teto_diario
        self._relogio = relogio
        self._commit = commit

    async def executar(self, limite: int = LIMITE_POR_RODADA) -> int:
        """Devolve quantas sugestoes validas gravou nesta rodada."""
        sugeridas = 0
        hoje_da_fila = self._relogio.agora().astimezone(_FUSO).date()
        fila = await self._repo.pendentes_para_sugerir(limite, hoje=hoje_da_fila, teto=self._teto)
        for loja_id, guardado in fila:
            pendente = guardado.pendente
            item = pendente.item
            agora = self._relogio.agora()
            hoje = agora.astimezone(_FUSO).date()
            erp_id, assinatura = item.erp_produto_id, pendente.assinatura

            if not pode_sugerir(await self._repo.sugestoes_no_dia(loja_id, hoje), self._teto):
                await self._repo.gravar_sugestao(
                    loja_id, erp_id, assinatura, None, StatusSugestao.TETO, em=agora
                )
                await self._commit()
                continue

            marcas = sorted(NOMES_MARCAS_CELULAR | ({item.marca} if item.marca else set()))
            try:
                bruta = await self._sugeridor.sugerir(item, marcas)
            except ErroLLM as erro:
                # sem chave nem texto do item: so quem, qual item e por que falhou
                logger.warning(
                    "sugestao do cadastro falhou",
                    extra={
                        "loja_id": str(loja_id),
                        "erp_produto_id": erp_id,
                        "status": erro.status,
                        "modelo": erro.modelo,
                        "motivo": str(erro),
                    },
                )
                await self._repo.gravar_sugestao(
                    loja_id, erp_id, assinatura, None, StatusSugestao.ERRO, em=agora
                )
                await self._commit()
                continue

            valida = None if bruta is None else validar_sugestao(bruta, marcas)
            if valida is None:
                await self._repo.gravar_sugestao(
                    loja_id, erp_id, assinatura, None, StatusSugestao.INVALIDA, em=agora
                )
            else:
                await self._repo.gravar_sugestao(
                    loja_id, erp_id, assinatura, valida, StatusSugestao.SUGERIDA, em=agora
                )
                sugeridas += 1
            await self._commit()
        return sugeridas
