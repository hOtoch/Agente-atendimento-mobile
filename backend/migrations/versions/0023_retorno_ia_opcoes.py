"""opcoes do retorno da IA (spec 032): `config_followup` ganha as opcoes A e B

- `retorno_apos_fala_vendedor` (A): a IA volta mesmo quando o vendedor falou antes, se o cliente
  escreveu depois e ficou sem resposta;
- `retorno_cliente_calado` (B): a IA retoma o cliente que nao escreveu depois da transferencia;
- `retorno_calado_minutos`: espera da opcao B (5 a 120 minutos).

As lojas que ja existem ganham as opcoes LIGADAS e 15 minutos (decisao do dono, 2026-12-12).
`downgrade` remove as colunas.

Revision ID: 0023
Revises: 0022
Create Date: 2026-12-12 14:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0023"
down_revision: str | None = "0022"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "config_followup",
        sa.Column(
            "retorno_apos_fala_vendedor",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("true"),
        ),
    )
    op.add_column(
        "config_followup",
        sa.Column(
            "retorno_cliente_calado", sa.Boolean(), nullable=False, server_default=sa.text("true")
        ),
    )
    op.add_column(
        "config_followup",
        sa.Column(
            "retorno_calado_minutos", sa.Integer(), nullable=False, server_default=sa.text("15")
        ),
    )
    op.create_check_constraint(
        op.f("ck_config_followup_retorno_calado_minutos_ok"),
        "config_followup",
        "retorno_calado_minutos BETWEEN 5 AND 120",
    )


def downgrade() -> None:
    op.drop_constraint(
        op.f("ck_config_followup_retorno_calado_minutos_ok"), "config_followup", type_="check"
    )
    op.drop_column("config_followup", "retorno_calado_minutos")
    op.drop_column("config_followup", "retorno_cliente_calado")
    op.drop_column("config_followup", "retorno_apos_fala_vendedor")
