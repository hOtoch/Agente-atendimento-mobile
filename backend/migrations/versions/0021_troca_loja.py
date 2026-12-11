"""opcao da loja: mostrar o valor do aparelho da troca (spec 028)

Tabela `troca_loja` (uma linha por loja) com `mostrar_valor_troca boolean not null default false`.
Sem linha = desmarcada, entao as lojas que ja existem seguem sem mostrar o valor do usado ate o
dono marcar a opcao no painel. Migration so aditiva (rollback do CD: o codigo antigo ignora a
tabela). `downgrade` derruba a tabela.

Revision ID: 0021
Revises: 0020
Create Date: 2026-12-11 12:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0021"
down_revision: str | None = "0020"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "troca_loja",
        sa.Column("loja_id", sa.Uuid(), nullable=False),
        sa.Column(
            "mostrar_valor_troca", sa.Boolean(), server_default=sa.text("false"), nullable=False
        ),
        sa.ForeignKeyConstraint(
            ["loja_id"],
            ["lojas.id"],
            name=op.f("fk_troca_loja_loja_id_lojas"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("loja_id", name=op.f("pk_troca_loja")),
    )


def downgrade() -> None:
    op.drop_table("troca_loja")
