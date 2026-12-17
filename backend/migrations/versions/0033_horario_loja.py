"""horario da loja em grade: observacao e conversao do texto antigo (spec 053)

- `perfil_loja.horario_observacao TEXT NOT NULL DEFAULT ''`: a observacao do horario
  (ex. `Feriados: fechado`);
- converte, linha a linha, o texto livre antigo de `perfil_loja.horarios` para o formato canonico
  (`{"seg": "09:00-18:00", ...}`) quando `domain.horario_loja.converter_texto_livre` entende
  tudo; o que for ilegivel, ou ja estiver canonico, fica intacto. Feriado vira a observacao.

Aditiva (rollback do CD seguro: o codigo antigo ignora a coluna e le o mapa canonico). O
`downgrade` so remove a coluna: a conversao NAO e desfeita (o canonico continua valendo para o
codigo antigo, que ja o entende).

Revision ID: 0033
Revises: 0032
Create Date: 2026-12-17 09:00:00.000000
"""

import json
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from app.domain.horario_loja import GradeLoja, converter_texto_livre

revision: str = "0033"
down_revision: str | None = "0032"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "perfil_loja",
        sa.Column("horario_observacao", sa.Text(), nullable=False, server_default=sa.text("''")),
    )
    conn = op.get_bind()
    linhas = conn.execute(
        sa.text("SELECT loja_id, horarios FROM perfil_loja WHERE horarios <> '{}'::jsonb")
    ).fetchall()
    for loja_id, horarios in linhas:
        mapa = {str(k): str(v) for k, v in (horarios or {}).items()}
        if GradeLoja.de_mapa(mapa) is not None:
            continue  # ja e canonico
        grade = converter_texto_livre(mapa)
        if grade is None:
            continue  # ilegivel: fica como esta e a loja refaz na tela
        conn.execute(
            sa.text(
                "UPDATE perfil_loja SET horarios = CAST(:h AS jsonb), horario_observacao = :o "
                "WHERE loja_id = :id"
            ),
            {"h": json.dumps(grade.para_mapa()), "o": grade.observacao, "id": loja_id},
        )


def downgrade() -> None:
    op.drop_column("perfil_loja", "horario_observacao")
