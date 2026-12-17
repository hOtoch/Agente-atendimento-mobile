"""Repositorio do cadastro do ERP em memoria (testes de aplicacao; sem IO).

Mesmo comportamento do `RepositorioCadastroErpSql`: ambos passam na suite de contrato em
`tests/contract/contrato_repositorio_cadastro_erp.py`.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import date, datetime
from uuid import UUID
from zoneinfo import ZoneInfo

from app.domain.cadastro_erp import (
    Pendente,
    PendenteGuardado,
    RegrasCadastroErp,
    StatusSugestao,
    SugestaoCadastro,
    VistosErp,
)

_FUSO = ZoneInfo("America/Sao_Paulo")
_REPETIR = (None, StatusSugestao.TETO)
_GASTAM = (StatusSugestao.SUGERIDA, StatusSugestao.INVALIDA)


@dataclass(slots=True)
class _Loja:
    regras: RegrasCadastroErp
    vistos: VistosErp | None = None
    dia: date | None = None
    qtd: int = 0


class RepositorioCadastroErpMemoria:
    def __init__(self) -> None:
        self._lojas: dict[UUID, _Loja] = {}
        self._fila: dict[tuple[UUID, int], PendenteGuardado] = {}

    def _loja(self, loja_id: UUID) -> _Loja:
        return self._lojas.setdefault(loja_id, _Loja(regras=RegrasCadastroErp.padrao()))

    async def obter_regras(self, loja_id: UUID) -> RegrasCadastroErp:
        loja = self._lojas.get(loja_id)
        return RegrasCadastroErp.padrao() if loja is None else loja.regras

    async def salvar_regras(
        self, loja_id: UUID, regras: RegrasCadastroErp, *, em: datetime
    ) -> None:
        self._loja(loja_id).regras = regras

    async def registrar_leitura(
        self, loja_id: UUID, pendentes: Sequence[Pendente], vistos: VistosErp, *, em: datetime
    ) -> None:
        self._loja(loja_id).vistos = vistos
        novos = {p.item.erp_produto_id: p for p in pendentes}
        for chave in [k for k in self._fila if k[0] == loja_id and k[1] not in novos]:
            del self._fila[chave]
        for erp_id, p in novos.items():
            atual = self._fila.get((loja_id, erp_id))
            if atual is None:
                self._fila[(loja_id, erp_id)] = PendenteGuardado(
                    pendente=p, sugestao=None, status_sugestao=None, criado_em=em, sugerido_em=None
                )
            elif atual.pendente.assinatura == p.assinatura:
                self._fila[(loja_id, erp_id)] = replace(atual, pendente=p)
            else:
                self._fila[(loja_id, erp_id)] = PendenteGuardado(
                    pendente=p,
                    sugestao=None,
                    status_sugestao=None,
                    criado_em=atual.criado_em,
                    sugerido_em=None,
                )

    async def obter_vistos(self, loja_id: UUID) -> VistosErp | None:
        loja = self._lojas.get(loja_id)
        return None if loja is None else loja.vistos

    async def listar_pendentes(self, loja_id: UUID) -> list[PendenteGuardado]:
        return sorted(
            (g for (loja, _), g in self._fila.items() if loja == loja_id),
            key=lambda g: (g.criado_em, g.pendente.item.erp_produto_id),
        )

    async def obter_pendente(self, loja_id: UUID, erp_produto_id: int) -> PendenteGuardado | None:
        return self._fila.get((loja_id, erp_produto_id))

    async def remover_pendente(self, loja_id: UUID, erp_produto_id: int) -> bool:
        return self._fila.pop((loja_id, erp_produto_id), None) is not None

    async def pendentes_para_sugerir(
        self, limite: int, *, hoje: date, teto: int
    ) -> list[tuple[UUID, PendenteGuardado]]:
        no_teto = {
            loja_id
            for loja_id, loja in self._lojas.items()
            if loja.dia == hoje and loja.qtd >= teto
        }

        def volta(g: PendenteGuardado) -> bool:
            if g.status_sugestao in _REPETIR:
                return True
            return (
                g.status_sugestao is StatusSugestao.ERRO
                and g.sugerido_em is not None
                and g.sugerido_em.astimezone(_FUSO).date() < hoje
            )

        candidatos = [
            (loja, g) for (loja, _), g in self._fila.items() if loja not in no_teto and volta(g)
        ]
        candidatos.sort(key=lambda c: (c[1].criado_em, c[0], c[1].pendente.item.erp_produto_id))
        return candidatos[: max(limite, 0)]

    async def gravar_sugestao(
        self,
        loja_id: UUID,
        erp_produto_id: int,
        assinatura: str,
        sugestao: SugestaoCadastro | None,
        status: StatusSugestao,
        *,
        em: datetime,
    ) -> None:
        atual = self._fila.get((loja_id, erp_produto_id))
        if atual is None or atual.pendente.assinatura != assinatura:
            return
        self._fila[(loja_id, erp_produto_id)] = replace(
            atual, sugestao=sugestao, status_sugestao=status, sugerido_em=em
        )
        if status in _GASTAM:
            loja = self._loja(loja_id)
            dia = em.astimezone(_FUSO).date()
            loja.qtd = loja.qtd + 1 if loja.dia == dia else 1
            loja.dia = dia

    async def sugestoes_no_dia(self, loja_id: UUID, dia: date) -> int:
        loja = self._lojas.get(loja_id)
        return loja.qtd if loja is not None and loja.dia == dia else 0

    async def pendente_mais_antigo(self, loja_id: UUID) -> datetime | None:
        return min(
            (g.criado_em for (loja, _), g in self._fila.items() if loja == loja_id), default=None
        )
