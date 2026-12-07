"""admin geral da plataforma: login sem loja

`usuarios.loja_id` passa a aceitar nulo e ganha a coluna `admin` (padrao false); o CHECK
`ck_usuarios_admin_sem_loja` garante admin <=> sem loja. Migration so aditiva: a coluna
`usuarios.equipe` (M25) continua no banco, sem uso no codigo, para o rollback do CD (o codigo
antigo ainda a le). Usuarios de loja nao mudam.
`downgrade` apaga os admins, remove o CHECK e a coluna e volta `loja_id` a NOT NULL.

Revision ID: 0017
Revises: 0016
Create Date: 2026-12-07 18:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0017"
down_revision: str | None = "0016"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "usuarios",
        sa.Column("admin", sa.Boolean(), server_default=sa.text("false"), nullable=False),
    )
    op.alter_column("usuarios", "loja_id", existing_type=sa.Uuid(), nullable=True)
    op.create_check_constraint(
        op.f("ck_usuarios_admin_sem_loja"),
        "usuarios",
        "(admin AND loja_id IS NULL) OR (NOT admin AND loja_id IS NOT NULL)",
    )


def downgrade() -> None:
    op.drop_constraint(op.f("ck_usuarios_admin_sem_loja"), "usuarios", type_="check")
    # as FKs que apontam para usuarios.id (ex.: marca "nao e erro") sao SET NULL
    op.execute("DELETE FROM usuarios WHERE admin")
    op.alter_column("usuarios", "loja_id", existing_type=sa.Uuid(), nullable=False)
    op.drop_column("usuarios", "admin")
