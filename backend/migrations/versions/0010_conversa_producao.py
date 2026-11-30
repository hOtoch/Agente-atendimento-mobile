"""conversa pronta para producao (M13): perfil, follow-up, rastro do turno e fotos do estoque

Revision ID: 0010
Revises: 0009
Create Date: 2026-11-30 10:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0010"
down_revision: str | None = "0009"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # --- perfil da loja -------------------------------------------------------------------
    op.add_column("perfil_loja", sa.Column("garantia", sa.Text(), nullable=True))
    op.add_column(
        "perfil_loja",
        sa.Column("entrega_motoboy", sa.Boolean(), server_default=sa.text("false"), nullable=False),
    )
    op.add_column("perfil_loja", sa.Column("entrega_observacao", sa.Text(), nullable=True))
    op.add_column("perfil_loja", sa.Column("nome_atendente", sa.String(length=100), nullable=True))
    op.add_column("perfil_loja", sa.Column("papel_atendente", sa.String(length=100), nullable=True))
    op.add_column(
        "perfil_loja",
        sa.Column(
            "comandos_cliente_ativos", sa.Boolean(), server_default=sa.text("true"), nullable=False
        ),
    )
    op.add_column("perfil_loja", sa.Column("programa_indicacao", sa.Text(), nullable=True))

    # --- follow-up ------------------------------------------------------------------------
    op.add_column(
        "config_followup",
        sa.Column("textos_etapas", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )
    op.add_column(
        "config_followup",
        sa.Column(
            "recontato_antecedencia_dias",
            sa.Integer(),
            server_default=sa.text("2"),
            nullable=False,
        ),
    )
    op.create_check_constraint(
        op.f("ck_config_followup_recontato_antecedencia_ok"),
        "config_followup",
        "recontato_antecedencia_dias >= 0 AND recontato_antecedencia_dias <= 30",
    )
    # Padrao das lojas NOVAS (48 h, 3 tentativas). As linhas existentes ja guardam o proprio
    # valor e nao mudam.
    op.alter_column("config_followup", "intervalo_horas", server_default=sa.text("48"))
    op.alter_column("config_followup", "max_tentativas", server_default=sa.text("3"))

    # --- rastro de cada turno -------------------------------------------------------------
    op.create_table(
        "rastro_turno",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("loja_id", sa.Uuid(), nullable=False),
        sa.Column("lead_id", sa.Uuid(), nullable=False),
        sa.Column("conversa_id", sa.Uuid(), nullable=False),
        sa.Column("rodada", sa.Integer(), nullable=False),
        sa.Column(
            "criado_em", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "dados",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["loja_id"],
            ["lojas.id"],
            name=op.f("fk_rastro_turno_loja_id_lojas"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["lead_id"],
            ["leads.id"],
            name=op.f("fk_rastro_turno_lead_id_leads"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["conversa_id"],
            ["conversas.id"],
            name=op.f("fk_rastro_turno_conversa_id_conversas"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_rastro_turno")),
    )
    op.create_index("ix_rastro_turno_lead_id_criado_em", "rastro_turno", ["lead_id", "criado_em"])
    op.create_index("ix_rastro_turno_criado_em", "rastro_turno", ["criado_em"])

    # --- fotos do estoque -----------------------------------------------------------------
    op.create_table(
        "fotos_estoque",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("loja_id", sa.Uuid(), nullable=False),
        sa.Column("modelo", sa.String(length=200), nullable=False),
        sa.Column("cor", sa.String(length=100), nullable=True),
        sa.Column("sku", sa.String(length=100), nullable=True),
        sa.Column("midia_url", sa.Text(), nullable=False),
        sa.Column("ordem", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column(
            "criado_em", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(
            ["loja_id"],
            ["lojas.id"],
            name=op.f("fk_fotos_estoque_loja_id_lojas"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_fotos_estoque")),
    )
    op.create_index(
        "ix_fotos_estoque_loja_id_modelo_cor", "fotos_estoque", ["loja_id", "modelo", "cor"]
    )
    op.create_index("ix_fotos_estoque_loja_id_sku", "fotos_estoque", ["loja_id", "sku"])


def downgrade() -> None:
    op.drop_index("ix_fotos_estoque_loja_id_sku", table_name="fotos_estoque")
    op.drop_index("ix_fotos_estoque_loja_id_modelo_cor", table_name="fotos_estoque")
    op.drop_table("fotos_estoque")

    op.drop_index("ix_rastro_turno_criado_em", table_name="rastro_turno")
    op.drop_index("ix_rastro_turno_lead_id_criado_em", table_name="rastro_turno")
    op.drop_table("rastro_turno")

    op.alter_column("config_followup", "max_tentativas", server_default=sa.text("2"))
    op.alter_column("config_followup", "intervalo_horas", server_default=sa.text("24"))
    op.drop_constraint(
        op.f("ck_config_followup_recontato_antecedencia_ok"), "config_followup", type_="check"
    )
    op.drop_column("config_followup", "recontato_antecedencia_dias")
    op.drop_column("config_followup", "textos_etapas")

    op.drop_column("perfil_loja", "programa_indicacao")
    op.drop_column("perfil_loja", "comandos_cliente_ativos")
    op.drop_column("perfil_loja", "papel_atendente")
    op.drop_column("perfil_loja", "nome_atendente")
    op.drop_column("perfil_loja", "entrega_observacao")
    op.drop_column("perfil_loja", "entrega_motoboy")
    op.drop_column("perfil_loja", "garantia")
