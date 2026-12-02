"""onboarding guiado e liberacao do agente: situacao por loja e respostas do onboarding

Lojas que ja existem ficam `liberado` (o default da criacao da coluna); depois o default passa
a `aguardando_onboarding`, que e o estado das lojas novas.

Revision ID: 0011
Revises: 0010
Create Date: 2026-12-02 10:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0011"
down_revision: str | None = "0010"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SITUACOES = ("aguardando_onboarding", "aguardando_liberacao", "liberado", "suspenso")


def upgrade() -> None:
    # Default 'liberado' so na criacao: as lojas existentes continuam atendendo no deploy.
    op.add_column(
        "lojas",
        sa.Column(
            "situacao_agente",
            sa.String(length=30),
            server_default=sa.text("'liberado'"),
            nullable=False,
        ),
    )
    op.alter_column("lojas", "situacao_agente", server_default=sa.text("'aguardando_onboarding'"))
    op.create_check_constraint(
        op.f("ck_lojas_situacao_agente_valida"),
        "lojas",
        "situacao_agente IN (" + ", ".join(f"'{s}'" for s in SITUACOES) + ")",
    )
    op.add_column("lojas", sa.Column("onboarding_enviado_em", sa.DateTime(timezone=True)))

    op.create_table(
        "onboarding_lojas",
        sa.Column("loja_id", sa.Uuid(), nullable=False),
        sa.Column(
            "respostas_negocio",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "abas_adiadas",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "atualizado_em",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["loja_id"],
            ["lojas.id"],
            name=op.f("fk_onboarding_lojas_loja_id_lojas"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("loja_id", name=op.f("pk_onboarding_lojas")),
    )


def downgrade() -> None:
    op.drop_table("onboarding_lojas")
    op.drop_column("lojas", "onboarding_enviado_em")
    op.drop_constraint(op.f("ck_lojas_situacao_agente_valida"), "lojas", type_="check")
    op.drop_column("lojas", "situacao_agente")
