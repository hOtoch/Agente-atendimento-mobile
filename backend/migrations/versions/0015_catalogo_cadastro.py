"""cadastro da loja: nota fiscal, garantia por tipo, outras informacoes, moedas e regra do debito

`perfil_loja` ganha `nota_fiscal` (nulo = nao informado), `nota_fiscal_observacao`,
`garantia_novo`, `garantia_seminovo` e `outras_informacoes`; `pagamento_loja` ganha `moedas`
(moedas extras alem do real; vazio por padrao); `regras_preco` ganha `regra_debito` (padrao
`com_taxa`, o comportamento de antes) e `desconto_debito_pct`. Nenhuma coluna tem backfill.
`downgrade` remove as colunas.

Revision ID: 0015
Revises: 0014
Create Date: 2026-12-05 12:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0015"
down_revision: str | None = "0014"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("perfil_loja", sa.Column("nota_fiscal", sa.Boolean(), nullable=True))
    op.add_column(
        "perfil_loja", sa.Column("nota_fiscal_observacao", sa.String(length=200), nullable=True)
    )
    op.add_column("perfil_loja", sa.Column("garantia_novo", sa.String(length=300), nullable=True))
    op.add_column(
        "perfil_loja", sa.Column("garantia_seminovo", sa.String(length=300), nullable=True)
    )
    op.add_column(
        "perfil_loja", sa.Column("outras_informacoes", sa.String(length=1000), nullable=True)
    )
    op.add_column(
        "pagamento_loja",
        sa.Column(
            "moedas",
            postgresql.ARRAY(sa.String(length=16)),
            nullable=False,
            server_default=sa.text("'{}'"),
        ),
    )
    op.add_column(
        "regras_preco",
        sa.Column(
            "regra_debito",
            sa.String(length=16),
            nullable=False,
            server_default=sa.text("'com_taxa'"),
        ),
    )
    op.add_column(
        "regras_preco",
        sa.Column(
            "desconto_debito_pct",
            sa.Numeric(5, 2),
            nullable=False,
            server_default=sa.text("0"),
        ),
    )
    op.create_check_constraint(
        op.f("ck_regras_preco_regra_debito_valida"),
        "regras_preco",
        "regra_debito IN ('normal', 'com_taxa', 'desconto')",
    )
    op.create_check_constraint(
        op.f("ck_regras_preco_desconto_debito_pct_valido"),
        "regras_preco",
        "desconto_debito_pct >= 0 AND desconto_debito_pct < 100",
    )


def downgrade() -> None:
    op.drop_constraint(op.f("ck_regras_preco_desconto_debito_pct_valido"), "regras_preco")
    op.drop_constraint(op.f("ck_regras_preco_regra_debito_valida"), "regras_preco")
    op.drop_column("regras_preco", "desconto_debito_pct")
    op.drop_column("regras_preco", "regra_debito")
    op.drop_column("pagamento_loja", "moedas")
    op.drop_column("perfil_loja", "outras_informacoes")
    op.drop_column("perfil_loja", "garantia_seminovo")
    op.drop_column("perfil_loja", "garantia_novo")
    op.drop_column("perfil_loja", "nota_fiscal_observacao")
    op.drop_column("perfil_loja", "nota_fiscal")
