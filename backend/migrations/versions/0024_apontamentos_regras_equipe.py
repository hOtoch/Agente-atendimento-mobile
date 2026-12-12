"""apontamentos de erro da IA e regras da equipe por loja (spec 033)

- `apontamentos`: a loja marca uma mensagem da IA com a resposta certa; a equipe decide
  (`virou_regra`, `nao_e_erro`, `resolvido`) com uma nota. Guarda copia do texto original, entao
  o apontamento sobrevive a conversa, a mensagem e aos usuarios (FKs SET NULL); so a loja leva os
  apontamentos junto (CASCADE);
- `regras_equipe`: textos por loja (1 a 300 caracteres) que a IA da loja segue; o limite de 30 por
  loja fica no dominio. Ligada (opcionalmente) ao apontamento que a originou.

Tabelas novas, nada em tabela existente: o codigo antigo ignora (rollback do CD seguro).
`downgrade` apaga as duas tabelas.

Revision ID: 0024
Revises: 0023
Create Date: 2026-12-12 18:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0024"
down_revision: str | None = "0023"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SITUACOES = ("pendente", "virou_regra", "nao_e_erro", "resolvido")
ORIGENS = ("conversa", "simulador")


def _lista(valores: Sequence[str]) -> str:
    return ", ".join(f"'{v}'" for v in valores)


def upgrade() -> None:
    op.create_table(
        "apontamentos",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("loja_id", sa.Uuid(), nullable=False),
        sa.Column("conversa_id", sa.Uuid(), nullable=True),
        sa.Column("mensagem_id", sa.Uuid(), nullable=True),
        sa.Column("usuario_id", sa.Uuid(), nullable=True),
        sa.Column("origem", sa.String(length=16), nullable=False),
        sa.Column("texto_original", sa.Text(), nullable=False),
        sa.Column("correcao", sa.Text(), nullable=False),
        sa.Column("motivo", sa.Text(), nullable=True),
        sa.Column(
            "situacao", sa.String(length=16), server_default=sa.text("'pendente'"), nullable=False
        ),
        sa.Column("nota_equipe", sa.Text(), nullable=True),
        sa.Column("decidido_por", sa.Uuid(), nullable=True),
        sa.Column("decidido_em", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "criado_em", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "atualizado_em",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(
            f"origem IN ({_lista(ORIGENS)})", name=op.f("ck_apontamentos_origem_valida")
        ),
        sa.CheckConstraint(
            f"situacao IN ({_lista(SITUACOES)})", name=op.f("ck_apontamentos_situacao_valida")
        ),
        sa.ForeignKeyConstraint(
            ["loja_id"],
            ["lojas.id"],
            name=op.f("fk_apontamentos_loja_id_lojas"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["conversa_id"],
            ["conversas.id"],
            name=op.f("fk_apontamentos_conversa_id_conversas"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["mensagem_id"],
            ["mensagens.id"],
            name=op.f("fk_apontamentos_mensagem_id_mensagens"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["usuario_id"],
            ["usuarios.id"],
            name=op.f("fk_apontamentos_usuario_id_usuarios"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["decidido_por"],
            ["usuarios.id"],
            name=op.f("fk_apontamentos_decidido_por_usuarios"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_apontamentos")),
    )
    op.create_index(
        "ix_apontamentos_loja_id_situacao_criado_em",
        "apontamentos",
        ["loja_id", "situacao", "criado_em"],
    )
    op.create_index("ix_apontamentos_situacao_criado_em", "apontamentos", ["situacao", "criado_em"])

    op.create_table(
        "regras_equipe",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("loja_id", sa.Uuid(), nullable=False),
        sa.Column("texto", sa.Text(), nullable=False),
        sa.Column("apontamento_id", sa.Uuid(), nullable=True),
        sa.Column("criado_por", sa.Uuid(), nullable=True),
        sa.Column(
            "criado_em", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "atualizado_em",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "char_length(texto) BETWEEN 1 AND 300", name=op.f("ck_regras_equipe_texto_tamanho")
        ),
        sa.ForeignKeyConstraint(
            ["loja_id"],
            ["lojas.id"],
            name=op.f("fk_regras_equipe_loja_id_lojas"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["apontamento_id"],
            ["apontamentos.id"],
            name=op.f("fk_regras_equipe_apontamento_id_apontamentos"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["criado_por"],
            ["usuarios.id"],
            name=op.f("fk_regras_equipe_criado_por_usuarios"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_regras_equipe")),
    )
    op.create_index("ix_regras_equipe_loja_id", "regras_equipe", ["loja_id"])


def downgrade() -> None:
    op.drop_index("ix_regras_equipe_loja_id", table_name="regras_equipe")
    op.drop_table("regras_equipe")
    op.drop_index("ix_apontamentos_situacao_criado_em", table_name="apontamentos")
    op.drop_index("ix_apontamentos_loja_id_situacao_criado_em", table_name="apontamentos")
    op.drop_table("apontamentos")
