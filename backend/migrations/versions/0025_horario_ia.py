"""horario de atendimento da IA por loja (spec 034)

`horario_ia`: uma linha por loja que escolheu horario proprio (`dias`: 7 itens, segunda a domingo,
`{"inicio": "HH:MM", "fim": "HH:MM"}` ou `null` = fechado). Sem linha = 24h (toda loja existente
continua como esta); o PUT em 24h apaga a linha.

Tabela nova, nada em tabela existente: o codigo antigo a ignora (rollback do CD seguro).
`downgrade` apaga a tabela.

Revision ID: 0025
Revises: 0024
Create Date: 2026-12-14 12:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0025"
down_revision: str | None = "0024"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "horario_ia",
        sa.Column("loja_id", sa.Uuid(), nullable=False),
        sa.Column("dias", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "atualizado_em",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["loja_id"],
            ["lojas.id"],
            name=op.f("fk_horario_ia_loja_id_lojas"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("loja_id", name=op.f("pk_horario_ia")),
    )


def downgrade() -> None:
    op.drop_table("horario_ia")
