"""logins da loja com papel: gerente e vendedor (spec 046)

- `usuarios.papel`: `gerente` ou `vendedor`; nulo no admin geral. Um CHECK garante os valores
  (nulo passa). Nulo num login de loja vale `gerente` na leitura (o codigo antigo, no rollback do
  CD, cria login sem papel). O backfill poe `gerente` em todo login de loja (o dono de hoje
  continua podendo tudo);
- `usuarios.vendedor_id`: vendedor cadastrado ligado ao login (FK `vendedores.id`, `ON DELETE SET
  NULL`), com indice unico parcial: um login por vendedor;
- `usuarios.nome`: nome do login (o gerente que ainda nao e vendedor).

So aditiva (rollback do CD seguro: o codigo antigo ignora as colunas e ainda cria login de loja
e admin, sem papel). `downgrade` remove as tres colunas.

Revision ID: 0031
Revises: 0030
Create Date: 2026-12-15 20:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0031"
down_revision: str | None = "0030"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("usuarios", sa.Column("papel", sa.Text(), nullable=True))
    op.add_column("usuarios", sa.Column("vendedor_id", sa.Uuid(), nullable=True))
    op.add_column("usuarios", sa.Column("nome", sa.Text(), nullable=True))
    op.create_foreign_key(
        op.f("fk_usuarios_vendedor_id_vendedores"),
        "usuarios",
        "vendedores",
        ["vendedor_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index(
        "uq_usuarios_vendedor_id",
        "usuarios",
        ["vendedor_id"],
        unique=True,
        postgresql_where=sa.text("vendedor_id IS NOT NULL"),
    )
    op.execute("UPDATE usuarios SET papel = 'gerente' WHERE NOT admin")
    op.create_check_constraint(
        op.f("ck_usuarios_papel_valido"),
        "usuarios",
        "papel IS NULL OR papel IN ('gerente', 'vendedor')",
    )


def downgrade() -> None:
    op.drop_constraint(op.f("ck_usuarios_papel_valido"), "usuarios", type_="check")
    op.drop_index("uq_usuarios_vendedor_id", table_name="usuarios")
    op.drop_constraint(op.f("fk_usuarios_vendedor_id_vendedores"), "usuarios", type_="foreignkey")
    op.drop_column("usuarios", "nome")
    op.drop_column("usuarios", "vendedor_id")
    op.drop_column("usuarios", "papel")
