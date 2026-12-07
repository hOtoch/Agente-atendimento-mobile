"""parcelas sem juros ate N (spec 015)

`regras_preco.sem_juros_ate INTEGER NOT NULL DEFAULT 1` (1 = a loja nao tem parcelamento sem
juros, o comportamento de antes) com CHECK `>= 1`. O teto (`<= max_parcelas`) e do dominio.
Migration so aditiva: o codigo antigo ignora a coluna (rollback do CD).

Revision ID: 0018
Revises: 0017
Create Date: 2026-12-07 20:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0018"
down_revision: str | None = "0017"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "regras_preco",
        sa.Column("sem_juros_ate", sa.Integer(), server_default=sa.text("1"), nullable=False),
    )
    op.create_check_constraint(
        op.f("ck_regras_preco_sem_juros_ate_valido"), "regras_preco", "sem_juros_ate >= 1"
    )


def downgrade() -> None:
    op.drop_constraint(op.f("ck_regras_preco_sem_juros_ate_valido"), "regras_preco", type_="check")
    op.drop_column("regras_preco", "sem_juros_ate")
