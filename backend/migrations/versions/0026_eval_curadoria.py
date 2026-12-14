"""curadoria do eval da IA (spec 036)

Quatro tabelas novas, sem tocar nos dados existentes (o codigo antigo as ignora: rollback do CD
seguro):
- `eval_rodadas`: uma rodada do eval de passo disparada pelo admin. O indice unico parcial
  `uq_eval_rodadas_em_andamento` (so sobre linhas `na_fila`/`rodando`) garante uma rodada por vez
  mesmo com dois cliques simultaneos;
- `eval_itens`: cada caso (ou conversa da fumaca) ja executado, com o caso congelado e as
  tentativas em JSON;
- `eval_marcacoes`: Concordo/Discordo do admin em cada criterio do juiz e checagem de codigo;
- `eval_decisoes_caso`: a decisao do admin por caso (aprovado, ajustar, arquivado).

`downgrade` apaga as quatro.

Revision ID: 0026
Revises: 0025
Create Date: 2026-12-14 15:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0026"
down_revision: str | None = "0025"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SITUACOES_RODADA = ("na_fila", "rodando", "concluida", "parcial", "falhou")
SITUACOES_CASO = ("aprovado", "ajustar", "arquivado")
GRAVIDADES = ("critico", "desejavel")
TIPOS_ITEM = ("caso", "fumaca")
ALVOS = ("criterio", "checagem")


def _lista(valores: Sequence[str]) -> str:
    return ", ".join(f"'{v}'" for v in valores)


def upgrade() -> None:
    op.create_table(
        "eval_rodadas",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("situacao", sa.String(length=10), nullable=False),
        sa.Column("motivo", sa.Text(), nullable=True),
        sa.Column("disparada_por", sa.Uuid(), nullable=True),
        sa.Column(
            "modelos",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column("total_itens", sa.Integer(), nullable=True),
        sa.Column("itens_concluidos", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("aprovados", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("custo_usd", sa.Numeric(10, 6), server_default=sa.text("0"), nullable=False),
        sa.Column("conta_no_limite", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column(
            "avisos",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "criada_em", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("iniciada_em", sa.DateTime(timezone=True), nullable=True),
        sa.Column("concluida_em", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            f"situacao IN ({_lista(SITUACOES_RODADA)})",
            name=op.f("ck_eval_rodadas_situacao_valida"),
        ),
        sa.ForeignKeyConstraint(
            ["disparada_por"],
            ["usuarios.id"],
            name=op.f("fk_eval_rodadas_disparada_por_usuarios"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_eval_rodadas")),
    )
    op.create_index("ix_eval_rodadas_criada_em", "eval_rodadas", ["criada_em"])
    op.create_index(
        "uq_eval_rodadas_em_andamento",
        "eval_rodadas",
        [sa.text("(1)")],
        unique=True,
        postgresql_where=sa.text("situacao IN ('na_fila', 'rodando')"),
    )

    op.create_table(
        "eval_itens",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("rodada_id", sa.Uuid(), nullable=False),
        sa.Column("item_id", sa.String(length=120), nullable=False),
        sa.Column("tipo", sa.String(length=6), nullable=False),
        sa.Column("titulo", sa.Text(), nullable=False),
        sa.Column("caso_hash", sa.String(length=80), nullable=False),
        sa.Column("gravidade", sa.String(length=10), nullable=False),
        sa.Column("situacao", sa.String(length=16), nullable=False),
        sa.Column("taxa", sa.Numeric(4, 3), nullable=True),
        sa.Column("aprovado", sa.Boolean(), nullable=False),
        sa.Column("caso", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("tentativas", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.CheckConstraint(
            f"tipo IN ({_lista(TIPOS_ITEM)})", name=op.f("ck_eval_itens_tipo_valido")
        ),
        sa.ForeignKeyConstraint(
            ["rodada_id"],
            ["eval_rodadas.id"],
            name=op.f("fk_eval_itens_rodada_id_eval_rodadas"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_eval_itens")),
        sa.UniqueConstraint("rodada_id", "item_id", name="rodada_item"),
    )

    op.create_table(
        "eval_marcacoes",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("rodada_id", sa.Uuid(), nullable=False),
        sa.Column("item_id", sa.String(length=120), nullable=False),
        sa.Column("tentativa", sa.SmallInteger(), nullable=False),
        sa.Column("alvo", sa.String(length=9), nullable=False),
        sa.Column("alvo_id", sa.String(length=120), nullable=False),
        sa.Column("concorda", sa.Boolean(), nullable=False),
        sa.Column("comentario", sa.Text(), nullable=True),
        sa.Column("admin_id", sa.Uuid(), nullable=False),
        sa.Column(
            "marcada_em", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint(
            f"alvo IN ({_lista(ALVOS)})", name=op.f("ck_eval_marcacoes_alvo_valido")
        ),
        sa.ForeignKeyConstraint(
            ["rodada_id"],
            ["eval_rodadas.id"],
            name=op.f("fk_eval_marcacoes_rodada_id_eval_rodadas"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["admin_id"], ["usuarios.id"], name=op.f("fk_eval_marcacoes_admin_id_usuarios")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_eval_marcacoes")),
        sa.UniqueConstraint(
            "rodada_id", "item_id", "tentativa", "alvo", "alvo_id", name="rodada_item_alvo"
        ),
    )

    op.create_table(
        "eval_decisoes_caso",
        sa.Column("caso_id", sa.String(length=120), nullable=False),
        sa.Column("caso_hash", sa.String(length=80), nullable=False),
        sa.Column("situacao", sa.String(length=9), nullable=False),
        sa.Column("gravidade", sa.String(length=10), nullable=False),
        sa.Column("rubrica", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("comentario", sa.Text(), nullable=True),
        sa.Column("admin_id", sa.Uuid(), nullable=False),
        sa.Column(
            "atualizada_em",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(
            f"situacao IN ({_lista(SITUACOES_CASO)})",
            name=op.f("ck_eval_decisoes_caso_situacao_valida"),
        ),
        sa.CheckConstraint(
            f"gravidade IN ({_lista(GRAVIDADES)})",
            name=op.f("ck_eval_decisoes_caso_gravidade_valida"),
        ),
        sa.ForeignKeyConstraint(
            ["admin_id"], ["usuarios.id"], name=op.f("fk_eval_decisoes_caso_admin_id_usuarios")
        ),
        sa.PrimaryKeyConstraint("caso_id", name=op.f("pk_eval_decisoes_caso")),
    )


def downgrade() -> None:
    op.drop_table("eval_decisoes_caso")
    op.drop_table("eval_marcacoes")
    op.drop_table("eval_itens")
    op.drop_index("uq_eval_rodadas_em_andamento", table_name="eval_rodadas")
    op.drop_index("ix_eval_rodadas_criada_em", table_name="eval_rodadas")
    op.drop_table("eval_rodadas")
