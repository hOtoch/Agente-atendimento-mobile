"""Portas do cadastro do ERP por loja (spec 042): persistencia das regras/fila e sugestao da IA."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date, datetime
from typing import Protocol
from uuid import UUID

from app.domain.cadastro_erp import (
    ItemCadastro,
    Pendente,
    PendenteGuardado,
    RegrasCadastroErp,
    StatusSugestao,
    SugestaoCadastro,
    VistosErp,
)


class RepositorioCadastroErp(Protocol):
    async def obter_regras(self, loja_id: UUID) -> RegrasCadastroErp:
        """Sem linha para a loja, devolve `RegrasCadastroErp.padrao()`."""
        ...

    async def salvar_regras(
        self, loja_id: UUID, regras: RegrasCadastroErp, *, em: datetime
    ) -> None: ...

    async def registrar_leitura(
        self, loja_id: UUID, pendentes: Sequence[Pendente], vistos: VistosErp, *, em: datetime
    ) -> None:
        """Substitui a fila: mesmo produto e mesma assinatura mantem `criado_em` e a sugestao;
        assinatura diferente zera a sugestao (mantem `criado_em`); quem nao veio sai da fila."""
        ...

    async def obter_vistos(self, loja_id: UUID) -> VistosErp | None: ...

    async def listar_pendentes(self, loja_id: UUID) -> list[PendenteGuardado]: ...

    async def obter_pendente(
        self, loja_id: UUID, erp_produto_id: int
    ) -> PendenteGuardado | None: ...

    async def remover_pendente(self, loja_id: UUID, erp_produto_id: int) -> bool:
        """False = ja resolvido (nao havia o que remover)."""
        ...

    async def pendentes_para_sugerir(
        self, limite: int, *, hoje: date, teto: int
    ) -> list[tuple[UUID, PendenteGuardado]]:
        """Sem sugestao (`None`), `TETO`, ou `ERRO` com `sugerido_em` antes de `hoje` (dia de
        Brasilia: o erro so e repetido no dia seguinte); os mais antigos primeiro.

        Fora as lojas que ja gastaram o `teto` de `hoje` (senao ocupariam a rodada inteira)."""
        ...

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
        """Ignora se a assinatura ja mudou; `SUGERIDA` e `INVALIDA` somam 1 no contador do dia
        (Brasilia)."""
        ...

    async def sugestoes_no_dia(self, loja_id: UUID, dia: date) -> int: ...

    async def pendente_mais_antigo(self, loja_id: UUID) -> datetime | None: ...


class SugeridorCadastro(Protocol):
    async def sugerir(self, item: ItemCadastro, marcas: Sequence[str]) -> SugestaoCadastro | None:
        """Sugestao crua (sem validar); `None` = a IA nao soube; `ErroLLM` sobe."""
        ...
