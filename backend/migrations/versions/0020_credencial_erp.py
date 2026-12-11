"""chave do Mercado Phone por loja (spec 025)

Tabela `credencial_erp` (uma linha por loja): a chave/token do Mercado Phone cifrada com Fernet
(`valor_cifrado`; a chave mestra fica no `.env`, nunca no banco). Fica separada de `conexao_erp`
porque a chave chega antes da unidade. Migration so aditiva (rollback do CD: o codigo antigo
ignora a tabela). Nao copia nada do `.env`: a chave das lojas atuais entra pelo comando de
transicao. `downgrade` derruba a tabela.

Revision ID: 0020
Revises: 0019
Create Date: 2026-12-11 10:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0020"
down_revision: str | None = "0019"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "credencial_erp",
        sa.Column("loja_id", sa.Uuid(), nullable=False),
        sa.Column(
            "provedor",
            sa.String(length=32),
            server_default=sa.text("'mercadophone'"),
            nullable=False,
        ),
        sa.Column("tipo", sa.String(length=16), nullable=False),
        sa.Column("valor_cifrado", sa.LargeBinary(), nullable=False),
        sa.Column(
            "atualizada_em",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "provedor IN ('mercadophone')", name=op.f("ck_credencial_erp_provedor_valido")
        ),
        sa.CheckConstraint(
            "tipo IN ('token_link', 'chave')", name=op.f("ck_credencial_erp_tipo_valido")
        ),
        sa.ForeignKeyConstraint(
            ["loja_id"],
            ["lojas.id"],
            name=op.f("fk_credencial_erp_loja_id_lojas"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("loja_id", name=op.f("pk_credencial_erp")),
    )


def downgrade() -> None:
    op.drop_table("credencial_erp")
