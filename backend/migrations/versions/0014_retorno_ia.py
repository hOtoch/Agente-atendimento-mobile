"""prazo para a IA voltar a atender depois do vendedor: `config_followup.retorno_ia_minutos`

Minutos de silencio do vendedor ate a IA retomar a conversa (2 a 60, padrao 5); nulo = a IA
nunca volta sozinha. Lojas que ja tinham configuracao ficam com 5. `downgrade` remove a coluna.

Revision ID: 0014
Revises: 0013
Create Date: 2026-12-04 18:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0014"
down_revision: str | None = "0013"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "config_followup",
        sa.Column("retorno_ia_minutos", sa.Integer(), nullable=True, server_default=sa.text("5")),
    )
    op.create_check_constraint(
        op.f("ck_config_followup_retorno_ia_ok"),
        "config_followup",
        "retorno_ia_minutos IS NULL OR (retorno_ia_minutos BETWEEN 2 AND 60)",
    )


def downgrade() -> None:
    op.drop_constraint(op.f("ck_config_followup_retorno_ia_ok"), "config_followup", type_="check")
    op.drop_column("config_followup", "retorno_ia_minutos")
