"""visto por login, hora da atribuicao e gatilho da atribuicao (spec 047)

- `leads_vistos (lead_id, usuario_id, visto_em)`: a ultima vez que cada login abriu a conversa
  (FKs `ON DELETE CASCADE`; PK composta). Alimenta o selo Nova e o contador de nao vistas;
- `leads.vendedor_atribuido_em`: quando o vendedor do lead mudou (nulo = atribuicao anterior a
  esta migration, que conta como vista; sem backfill);
- gatilho `BEFORE UPDATE OF vendedor_id ON leads`: quando `vendedor_id` muda para um vendedor,
  grava `vendedor_atribuido_em = now()`. Pega todos os caminhos que atribuem (distribuicao,
  assumir, avisar sem transferir, celular da loja) sem mexer em cada um.

So aditiva (rollback do CD seguro: o codigo antigo ignora a tabela e a coluna; o gatilho segue
gravando a hora). `downgrade` remove o gatilho, a funcao, a coluna e a tabela.

Revision ID: 0032
Revises: 0031
Create Date: 2026-12-16 09:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0032"
down_revision: str | None = "0031"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "leads_vistos",
        sa.Column("lead_id", sa.Uuid(), nullable=False),
        sa.Column("usuario_id", sa.Uuid(), nullable=False),
        sa.Column("visto_em", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["lead_id"],
            ["leads.id"],
            name=op.f("fk_leads_vistos_lead_id_leads"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["usuario_id"],
            ["usuarios.id"],
            name=op.f("fk_leads_vistos_usuario_id_usuarios"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("lead_id", "usuario_id", name=op.f("pk_leads_vistos")),
    )
    op.create_index("ix_leads_vistos_usuario_id", "leads_vistos", ["usuario_id"])
    op.add_column(
        "leads", sa.Column("vendedor_atribuido_em", sa.DateTime(timezone=True), nullable=True)
    )
    op.execute(
        """
        CREATE FUNCTION leads_grava_atribuicao() RETURNS trigger AS $$
        BEGIN
            IF NEW.vendedor_id IS NOT NULL AND NEW.vendedor_id IS DISTINCT FROM OLD.vendedor_id THEN
                NEW.vendedor_atribuido_em = now();
            END IF;
            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql
        """
    )
    op.execute(
        """
        CREATE TRIGGER leads_atribuicao
        BEFORE UPDATE OF vendedor_id ON leads
        FOR EACH ROW EXECUTE FUNCTION leads_grava_atribuicao()
        """
    )


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS leads_atribuicao ON leads")
    op.execute("DROP FUNCTION IF EXISTS leads_grava_atribuicao()")
    op.drop_column("leads", "vendedor_atribuido_em")
    op.drop_index("ix_leads_vistos_usuario_id", table_name="leads_vistos")
    op.drop_table("leads_vistos")
