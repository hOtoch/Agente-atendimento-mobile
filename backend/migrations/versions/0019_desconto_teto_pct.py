"""teto de desconto em % do preco (spec 024)

`regras_preco.desconto_teto_pct NUMERIC(5,2) NULL`: se preenchido (0 < x <= 100, validado no
dominio e na API), o teto de desconto e esse percentual do preco do aparelho; nulo = vale o
`desconto_teto` em reais (comportamento de antes). Migration so aditiva: o codigo antigo ignora a
coluna (rollback do CD).

Revision ID: 0019
Revises: 0018
Create Date: 2026-12-10 10:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0019"
down_revision: str | None = "0018"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("regras_preco", sa.Column("desconto_teto_pct", sa.Numeric(5, 2), nullable=True))


def downgrade() -> None:
    op.drop_column("regras_preco", "desconto_teto_pct")
