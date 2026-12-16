"""Regras da equipe da loja (spec 046): quem ve cada conversa e quem pode sair.

Puro, sem IO. O gerente ve tudo; o vendedor so as conversas dele e as que ainda nao tem vendedor.
"""

from collections.abc import Collection
from uuid import UUID

from app.domain.acesso import Papel

DONO_IA = "ia"
DONO_VENDEDOR = "vendedor"


def pode_ver_lead(
    *,
    papel: Papel,
    vendedor_do_login: UUID | None,
    dono: str,
    vendedor_do_lead: UUID | None,
) -> bool:
    """Gerente: sempre. Vendedor: as dele, as da IA sem vendedor e as aguardando sem vendedor."""
    if papel is Papel.GERENTE:
        return True
    if vendedor_do_lead is not None:
        return vendedor_do_lead == vendedor_do_login
    return dono in (DONO_IA, DONO_VENDEDOR)


def pode_remover_gerente(gerentes_ativos: Collection[UUID], alvo: UUID) -> bool:
    """A loja nunca fica sem gerente: o ultimo gerente ativo nao sai."""
    return not (alvo in gerentes_ativos and len(set(gerentes_ativos)) == 1)
