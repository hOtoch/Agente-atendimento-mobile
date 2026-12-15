"""estado das taxas do ERP na conexao (spec 038)

Quatro colunas novas em `conexao_erp`, todas com padrao (o codigo antigo as ignora: rollback do
CD seguro):
- `usar_taxas_erp`: a loja aceita que as taxas da maquininha venham do ERP (padrao: sim);
- `taxas_do_erp`: a tabela de taxas atual foi gravada pela leitura do ERP (e nao pela planilha);
- `taxas_sincronizadas_em`: quando a leitura das taxas rodou pela ultima vez;
- `taxas_avisos`: avisos da ultima leitura (lista de textos).

`downgrade` remove as quatro.

Revision ID: 0027
Revises: 0026
Create Date: 2026-12-15 10:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0027"
down_revision: str | None = "0026"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "conexao_erp",
        sa.Column("usar_taxas_erp", sa.Boolean(), nullable=False, server_default=sa.text("true")),
    )
    op.add_column(
        "conexao_erp",
        sa.Column("taxas_do_erp", sa.Boolean(), nullable=False, server_default=sa.text("false")),
    )
    op.add_column(
        "conexao_erp",
        sa.Column("taxas_sincronizadas_em", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "conexao_erp",
        sa.Column(
            "taxas_avisos",
            postgresql.JSONB(),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
    )


def downgrade() -> None:
    op.drop_column("conexao_erp", "taxas_avisos")
    op.drop_column("conexao_erp", "taxas_sincronizadas_em")
    op.drop_column("conexao_erp", "taxas_do_erp")
    op.drop_column("conexao_erp", "usar_taxas_erp")
