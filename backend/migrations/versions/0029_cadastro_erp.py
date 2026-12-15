"""cadastro do ERP do jeito de cada loja (spec 042)

- `cadastro_erp_regras`: uma linha por loja com as regras de cadastro (jsonb), o que se viu na
  ultima leitura do ERP (tipos e disponibilidades) e o contador diario de sugestoes da IA. Loja
  sem linha usa as regras padrao do dominio (nada a migrar);
- `cadastro_erp_pendentes`: fila de itens do ERP que a loja precisa confirmar, com a sugestao
  da IA e a assinatura do item (sugestao e correcao deixam de valer se o item mudar);
- `conexao_erp.ultimo_bom_importados` e `ultimo_bom_em`: quantos aparelhos a ultima
  sincronizacao boa importou (base do alerta de queda forte). Preenchidos a partir do relatorio
  de quem esta com `ultimo_status = 'ok'`.

As colunas novas aceitam nulo (o codigo antigo as ignora: rollback do CD seguro). `downgrade`
remove as duas tabelas e as duas colunas.

Revision ID: 0029
Revises: 0028
Create Date: 2026-12-15 16:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0029"
down_revision: str | None = "0028"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

STATUS_SUGESTAO = ("sugerida", "invalida", "erro", "teto")


def _lista(valores: tuple[str, ...]) -> str:
    return ", ".join(f"'{v}'" for v in valores)


def upgrade() -> None:
    op.create_table(
        "cadastro_erp_regras",
        sa.Column("loja_id", sa.Uuid(), nullable=False),
        sa.Column("regras", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("vistos", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("vistos_em", sa.DateTime(timezone=True), nullable=True),
        sa.Column("sugestoes_dia", sa.Date(), nullable=True),
        sa.Column("sugestoes_qtd", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("atualizado_em", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["loja_id"],
            ["lojas.id"],
            name=op.f("fk_cadastro_erp_regras_loja_id_lojas"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("loja_id", name=op.f("pk_cadastro_erp_regras")),
    )

    op.create_table(
        "cadastro_erp_pendentes",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("loja_id", sa.Uuid(), nullable=False),
        sa.Column("erp_produto_id", sa.BigInteger(), nullable=False),
        sa.Column("sku", sa.String(length=100), nullable=False),
        sa.Column("assinatura", sa.CHAR(length=64), nullable=False),
        sa.Column("item", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("motivos", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("parcial", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("sugestao", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("status_sugestao", sa.String(length=16), nullable=True),
        sa.Column("criado_em", sa.DateTime(timezone=True), nullable=False),
        sa.Column("sugerido_em", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            f"status_sugestao IN ({_lista(STATUS_SUGESTAO)})",
            name=op.f("ck_cadastro_erp_pendentes_status_valido"),
        ),
        sa.ForeignKeyConstraint(
            ["loja_id"],
            ["lojas.id"],
            name=op.f("fk_cadastro_erp_pendentes_loja_id_lojas"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_cadastro_erp_pendentes")),
        sa.UniqueConstraint("loja_id", "erp_produto_id", name="loja_produto"),
    )
    op.create_index("ix_cadastro_erp_pendentes_loja_id", "cadastro_erp_pendentes", ["loja_id"])

    op.add_column("conexao_erp", sa.Column("ultimo_bom_importados", sa.Integer(), nullable=True))
    op.add_column(
        "conexao_erp", sa.Column("ultimo_bom_em", sa.DateTime(timezone=True), nullable=True)
    )
    op.execute(
        "UPDATE conexao_erp "
        "SET ultimo_bom_importados = (ultimo_relatorio->>'importados')::int, "
        "ultimo_bom_em = ultima_sincronizacao_em "
        "WHERE ultimo_status = 'ok' "
        "AND ultimo_relatorio->>'importados' ~ '^[0-9]+$'"
    )


def downgrade() -> None:
    op.drop_column("conexao_erp", "ultimo_bom_em")
    op.drop_column("conexao_erp", "ultimo_bom_importados")
    op.drop_index("ix_cadastro_erp_pendentes_loja_id", table_name="cadastro_erp_pendentes")
    op.drop_table("cadastro_erp_pendentes")
    op.drop_table("cadastro_erp_regras")
