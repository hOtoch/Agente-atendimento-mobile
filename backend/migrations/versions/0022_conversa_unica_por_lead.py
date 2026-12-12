"""uma conversa por lead (spec 031)

Hoje o codigo reaproveita a conversa mais recente do lead, mas nada no banco impede duas:
duas primeiras mensagens do mesmo cliente novo, no mesmo segundo, podiam criar duas conversas
(duas respostas, contexto partido). Esta migration:

1. para cada lead com mais de uma conversa, mantem a MAIS RECENTE (`criado_em`; empate: maior id);
2. move para ela as linhas filhas das outras. As FKs para `conversas` sao lidas do catalogo
   (`pg_constraint`), entao uma FK criada depois da 0021 tambem e coberta. Hoje: `mensagens` e
   `rastro_turno`. Nenhuma delas tem unicidade por conversa (a de `mensagens` e `canal` +
   `id_externo`), entao mover nao colide; uma filha futura com unicidade propria (ex.: 1:1 por
   conversa) precisa de tratamento proprio aqui (manter a linha da conversa mantida);
3. apaga as conversas duplicadas;
4. troca `ix_conversas_lead_id` por indice UNICO.

`qualidade_conversas.conversa_id` nao tem FK (o historico sobrevive a apagar conversa) e nao e
movido: o dia ja analisado fica apontando para a conversa apagada, sem efeito no painel.

`downgrade` volta o indice a nao unico. As conversas apagadas NAO voltam (a juncao e
irreversivel). Rollback do CD: o codigo antigo funciona com o indice unico.

Revision ID: 0022
Revises: 0021
Create Date: 2026-12-12 10:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0022"
down_revision: str | None = "0021"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_FKS_PARA_CONVERSAS = """
SELECT c.conrelid::regclass::text AS tabela, quote_ident(a.attname) AS coluna
FROM pg_constraint c
JOIN pg_attribute a ON a.attrelid = c.conrelid AND a.attnum = c.conkey[1]
WHERE c.contype = 'f' AND c.confrelid = 'conversas'::regclass
"""


def upgrade() -> None:
    conn = op.get_bind()
    conn.execute(
        sa.text(
            "CREATE TEMP TABLE _conversa_mantida ON COMMIT DROP AS "
            "SELECT id, FIRST_VALUE(id) OVER ("
            "PARTITION BY lead_id ORDER BY criado_em DESC, id DESC) AS mantida "
            "FROM conversas"
        )
    )
    for tabela, coluna in conn.execute(sa.text(_FKS_PARA_CONVERSAS)).all():
        conn.execute(
            sa.text(
                f"UPDATE {tabela} AS f SET {coluna} = m.mantida "  # noqa: S608
                f"FROM _conversa_mantida m WHERE f.{coluna} = m.id AND m.id <> m.mantida"
            )
        )
    conn.execute(
        sa.text(
            "DELETE FROM conversas WHERE id IN "
            "(SELECT id FROM _conversa_mantida WHERE id <> mantida)"
        )
    )
    op.drop_index(op.f("ix_conversas_lead_id"), table_name="conversas")
    op.create_index(op.f("ix_conversas_lead_id"), "conversas", ["lead_id"], unique=True)


def downgrade() -> None:
    op.drop_index(op.f("ix_conversas_lead_id"), table_name="conversas")
    op.create_index(op.f("ix_conversas_lead_id"), "conversas", ["lead_id"], unique=False)
