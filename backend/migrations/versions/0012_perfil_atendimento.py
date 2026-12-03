"""perfil de atendimento da loja: versoes do perfil e o liga/desliga por loja

Lojas que ja existem ficam com o perfil ligado e sem nenhuma versao, ou seja, com o padrao:
o prompt continua igual. O arquivo bruto das conversas nunca e gravado; `conversas` guarda so
o texto anonimizado ate a leitura terminar.

Revision ID: 0012
Revises: 0011
Create Date: 2026-12-03 10:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0012"
down_revision: str | None = "0011"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SITUACOES = ("em_leitura", "falha_leitura", "em_revisao", "aprovado", "recusado", "substituido")


def upgrade() -> None:
    op.add_column(
        "lojas",
        sa.Column(
            "perfil_atendimento_ativo",
            sa.Boolean(),
            server_default=sa.text("true"),
            nullable=False,
        ),
    )
    op.create_table(
        "perfis_atendimento",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("loja_id", sa.Uuid(), nullable=False),
        sa.Column("numero", sa.Integer(), nullable=False),
        sa.Column("situacao", sa.String(length=30), nullable=False),
        sa.Column("respostas", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("voz", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column(
            "divergencias",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column("conversas", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("motivo_recusa", sa.Text(), nullable=True),
        sa.Column("teste", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column(
            "criado_em", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("decidido_em", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "situacao IN (" + ", ".join(f"'{s}'" for s in SITUACOES) + ")",
            name=op.f("ck_perfis_atendimento_situacao_valida"),
        ),
        sa.ForeignKeyConstraint(
            ["loja_id"],
            ["lojas.id"],
            name=op.f("fk_perfis_atendimento_loja_id_lojas"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_perfis_atendimento")),
        sa.UniqueConstraint("loja_id", "numero", name=op.f("uq_perfis_atendimento_loja_id")),
    )
    op.create_index(
        "ix_perfis_atendimento_loja_id_numero",
        "perfis_atendimento",
        ["loja_id", sa.text("numero DESC")],
    )
    op.create_index("ix_perfis_atendimento_situacao", "perfis_atendimento", ["situacao"])


def downgrade() -> None:
    op.drop_index("ix_perfis_atendimento_situacao", table_name="perfis_atendimento")
    op.drop_index("ix_perfis_atendimento_loja_id_numero", table_name="perfis_atendimento")
    op.drop_table("perfis_atendimento")
    op.drop_column("lojas", "perfil_atendimento_ativo")
