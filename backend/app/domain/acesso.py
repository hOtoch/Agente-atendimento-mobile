"""Regra de acesso as rotas de uma loja (`/lojas/{loja_id}/...`).

Pura, sem IO: a dependencia do FastAPI busca os dados (sessao e admin ativo no banco) e chama aqui.
"""

from enum import StrEnum
from uuid import UUID

METODOS_DE_LEITURA = frozenset({"GET", "HEAD"})


class Escrita(StrEnum):
    """O que a rota permite ao admin geral quando o metodo nao e de leitura."""

    SO_LOJA = "so_loja"  # conversas/kanban, WhatsApp: so quem e da loja escreve
    ADMIN_ALTERA = "admin_altera"  # config, ERP, follow-up, perfil, onboarding, estoque, simulador


def decidir_acesso_loja(
    *,
    loja_da_url: UUID,
    loja_da_sessao: UUID | None,
    admin_ativo: bool,
    metodo: str,
    escrita: Escrita,
) -> bool:
    """Dono da loja: so a propria. Admin (sessao sem loja e admin ativo): le sempre, altera so
    onde a rota e `ADMIN_ALTERA`. Sessao sem loja que nao e admin ativo: recusada."""
    if loja_da_sessao is not None:
        return loja_da_sessao == loja_da_url
    if not admin_ativo:
        return False
    if metodo.upper() in METODOS_DE_LEITURA:
        return True
    return escrita is Escrita.ADMIN_ALTERA
