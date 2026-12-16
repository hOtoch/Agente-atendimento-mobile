"""Regra de acesso as rotas de uma loja (`/lojas/{loja_id}/...`).

Pura, sem IO: a dependencia do FastAPI busca os dados (sessao e admin ativo no banco) e chama aqui.
"""

from enum import StrEnum
from uuid import UUID

METODOS_DE_LEITURA = frozenset({"GET", "HEAD"})


class Papel(StrEnum):
    """O que um login de loja pode fazer: o gerente gere a loja, o vendedor so atende."""

    GERENTE = "gerente"
    VENDEDOR = "vendedor"


class Area(StrEnum):
    """A qual area da loja a rota pertence."""

    GERENTE = "gerente"  # padrao: config, desempenho, onboarding, simulador, perfil, ERP, IA...
    EQUIPE = "equipe"  # gerente e vendedor: conversas, eventos e aviso de erro da IA


class Escrita(StrEnum):
    """O que a rota permite ao admin geral quando o metodo nao e de leitura."""

    SO_LOJA = "so_loja"  # conversas/kanban, WhatsApp: so quem e da loja escreve
    ADMIN_ALTERA = "admin_altera"  # config, ERP, follow-up, perfil, onboarding, estoque, simulador


def decidir_acesso_loja(
    *,
    loja_da_url: UUID,
    loja_da_sessao: UUID | None,
    papel: Papel | None,
    admin_ativo: bool,
    metodo: str,
    escrita: Escrita,
    area: Area,
) -> bool:
    """Login da loja: so a propria; o gerente em toda area, o vendedor so na `EQUIPE`. Sessao de
    loja sem papel e anterior a migration 0030 (era o dono): vale como gerente. Admin (sessao sem
    loja e admin ativo): le sempre, altera so onde a rota e `ADMIN_ALTERA`. Sessao sem loja que
    nao e admin ativo: recusada."""
    if loja_da_sessao is not None:
        if loja_da_sessao != loja_da_url:
            return False
        return papel is not Papel.VENDEDOR or area is Area.EQUIPE
    if not admin_ativo:
        return False
    if metodo.upper() in METODOS_DE_LEITURA:
        return True
    return escrita is Escrita.ADMIN_ALTERA
