"""pausa da IA pelo dono da loja (spec 044)

`lojas.ia_pausada` (padrao `false`): o dono (e o admin, ao abrir a loja) desliga e religa a IA
em Ajustes. Fica separada de `situacao_agente`: a equipe libera e suspende sem apagar a escolha
dele. O codigo antigo ignora a coluna (rollback do CD seguro). `downgrade` remove a coluna.

Revision ID: 0028
Revises: 0027
Create Date: 2026-12-15 12:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0028"
down_revision: str | None = "0027"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "lojas",
        sa.Column("ia_pausada", sa.Boolean(), nullable=False, server_default=sa.text("false")),
    )


def downgrade() -> None:
    op.drop_column("lojas", "ia_pausada")
