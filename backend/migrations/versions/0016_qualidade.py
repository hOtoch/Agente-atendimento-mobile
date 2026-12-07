"""qualidade da IA (raio-x da producao): marca de equipe e tabelas da analise diaria

`usuarios.equipe` (padrao false) marca quem opera a plataforma e ve a tela "Qualidade da IA".
`qualidade_dias` guarda os dias analisados; `qualidade_conversas` o resultado por conversa
(`lead_id` e `conversa_id` sem FK: o lead pode ser apagado no painel e o historico fica);
`qualidade_violacoes` cada violacao, com o trecho anonimizado e a marca "nao e erro".
Dados existentes nao mudam. `downgrade` apaga as 3 tabelas e a coluna.

Revision ID: 0016
Revises: 0015
Create Date: 2026-12-07 12:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0016"
down_revision: str | None = "0015"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "usuarios",
        sa.Column("equipe", sa.Boolean(), server_default=sa.text("false"), nullable=False),
    )
    op.create_table(
        "qualidade_dias",
        sa.Column("dia", sa.Date(), nullable=False),
        sa.Column(
            "analisado_em",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("conversas", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.PrimaryKeyConstraint("dia", name=op.f("pk_qualidade_dias")),
    )
    op.create_table(
        "qualidade_conversas",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("dia", sa.Date(), nullable=False),
        sa.Column("loja_id", sa.Uuid(), nullable=False),
        sa.Column("lead_id", sa.Uuid(), nullable=True),
        sa.Column("conversa_id", sa.Uuid(), nullable=False),
        sa.Column("modelo", sa.Text(), nullable=True),
        sa.Column("custo_usd", sa.Numeric(precision=12, scale=6), nullable=True),
        sa.Column("custo_sem_base", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column(
            "analisado_em",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["loja_id"],
            ["lojas.id"],
            name=op.f("fk_qualidade_conversas_loja_id_lojas"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_qualidade_conversas")),
        sa.UniqueConstraint("dia", "conversa_id", name="uq_qualidade_conversas_dia_conversa_id"),
    )
    op.create_index("ix_qualidade_conversas_dia_loja_id", "qualidade_conversas", ["dia", "loja_id"])
    op.create_table(
        "qualidade_violacoes",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("resultado_id", sa.Uuid(), nullable=False),
        sa.Column("metrica", sa.Text(), nullable=False),
        sa.Column("checagem", sa.Text(), nullable=False),
        sa.Column("turno_indice", sa.Integer(), nullable=True),
        sa.Column("motivo", sa.Text(), nullable=False),
        sa.Column("trecho", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("nao_e_erro_por", sa.Uuid(), nullable=True),
        sa.Column("nao_e_erro_em", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["resultado_id"],
            ["qualidade_conversas.id"],
            name=op.f("fk_qualidade_violacoes_resultado_id_qualidade_conversas"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["nao_e_erro_por"],
            ["usuarios.id"],
            name=op.f("fk_qualidade_violacoes_nao_e_erro_por_usuarios"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_qualidade_violacoes")),
    )
    op.create_index("ix_qualidade_violacoes_resultado_id", "qualidade_violacoes", ["resultado_id"])
    op.create_index("ix_qualidade_violacoes_metrica", "qualidade_violacoes", ["metrica"])


def downgrade() -> None:
    op.drop_index("ix_qualidade_violacoes_metrica", table_name="qualidade_violacoes")
    op.drop_index("ix_qualidade_violacoes_resultado_id", table_name="qualidade_violacoes")
    op.drop_table("qualidade_violacoes")
    op.drop_index("ix_qualidade_conversas_dia_loja_id", table_name="qualidade_conversas")
    op.drop_table("qualidade_conversas")
    op.drop_table("qualidade_dias")
    op.drop_column("usuarios", "equipe")
