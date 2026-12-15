"""perfil de atendimento vale na hora, sem teste (spec 045)

- `perfis_atendimento`: entram `enviado_por` (FK `usuarios`, SET NULL), `aceite_em` e `aceite_texto`
  (a prova do aceite do dono); saem `tentativas_teste` e `conta_no_limite`. A coluna `teste`
  (jsonb) fica como historico, sem uso.
- Promocao das pendentes, por loja: a versao de maior `numero` entre as `em_teste`, as
  `em_revisao` e as `recusado` recusadas pelo teste automatico (sem `aprovado_em` e com caso
  quebrado no resultado), se for mais nova que a aprovada mais recente, vira `aprovado`; a
  aprovada anterior vira `substituido`. As recusas da equipe (aprovada derrubada, ou em revisao
  recusada a mao) nao sao promovidas. As `em_teste` e `em_revisao` que sobrarem viram
  `substituido`.
- A CHECK de `situacao` fica so com `aprovado`, `recusado` e `substituido`.
- `mensagens.perfil_versao_id` (FK `perfis_atendimento`, SET NULL, sem indice): a versao do perfil
  que valia em cada resposta da IA. NULL = sem perfil ou mensagem anterior a esta migration.

Os jobs `testar_perfil_atendimento` que ainda estiverem na fila do Redis no deploy sao descartados
pelo arq (funcao desconhecida): a versao dessas lojas ja foi promovida aqui.

`downgrade`: recria `tentativas_teste` (0) e `conta_no_limite` (true), volta a CHECK com as 5
situacoes e remove as colunas novas. A promocao nao e desfeita (as versoes ficam aprovadas).

Revision ID: 0030
Revises: 0029
Create Date: 2026-12-15 18:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0030"
down_revision: str | None = "0029"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SITUACOES_NOVAS = ("aprovado", "recusado", "substituido")
SITUACOES_ANTIGAS = ("em_teste", "em_revisao", "aprovado", "recusado", "substituido")
CHECK = "ck_perfis_atendimento_situacao_valida"

# Uma so instrucao: as CTEs veem o estado de antes, entao a aprovada anterior (a unica que o
# UPDATE final enxerga como `aprovado`) nunca e a que acabou de ser promovida.
PROMOVER_PENDENTES = """
WITH pendentes AS (
    SELECT DISTINCT ON (loja_id) id, loja_id, numero
    FROM perfis_atendimento
    WHERE situacao IN ('em_teste', 'em_revisao')
       OR (
            situacao = 'recusado'
            AND aprovado_em IS NULL
            AND jsonb_array_length(coalesce(teste -> 'quebrados', '[]'::jsonb)) > 0
       )
    ORDER BY loja_id, numero DESC
),
alvo AS (
    SELECT p.id, p.loja_id
    FROM pendentes p
    WHERE p.numero > coalesce(
        (
            SELECT max(a.numero) FROM perfis_atendimento a
            WHERE a.loja_id = p.loja_id AND a.situacao = 'aprovado'
        ),
        0
    )
),
promovidas AS (
    UPDATE perfis_atendimento v
    SET situacao = 'aprovado', aprovado_em = now(), decidido_em = now(), motivo_recusa = NULL
    FROM alvo
    WHERE v.id = alvo.id
    RETURNING v.id
)
UPDATE perfis_atendimento v
SET situacao = 'substituido'
WHERE v.situacao = 'aprovado' AND v.loja_id IN (SELECT loja_id FROM alvo)
"""


def _check(situacoes: Sequence[str]) -> str:
    return "situacao IN (" + ", ".join(f"'{s}'" for s in situacoes) + ")"


def upgrade() -> None:
    op.add_column(
        "perfis_atendimento",
        sa.Column("enviado_por", sa.Uuid(), nullable=True),
    )
    op.create_foreign_key(
        op.f("fk_perfis_atendimento_enviado_por_usuarios"),
        "perfis_atendimento",
        "usuarios",
        ["enviado_por"],
        ["id"],
        ondelete="SET NULL",
    )
    op.add_column(
        "perfis_atendimento", sa.Column("aceite_em", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column("perfis_atendimento", sa.Column("aceite_texto", sa.Text(), nullable=True))

    op.execute(PROMOVER_PENDENTES)
    op.execute(
        "UPDATE perfis_atendimento SET situacao = 'substituido'"
        " WHERE situacao IN ('em_teste', 'em_revisao')"
    )
    op.drop_constraint(op.f(CHECK), "perfis_atendimento", type_="check")
    op.create_check_constraint(op.f(CHECK), "perfis_atendimento", _check(SITUACOES_NOVAS))
    op.drop_column("perfis_atendimento", "tentativas_teste")
    op.drop_column("perfis_atendimento", "conta_no_limite")

    op.add_column("mensagens", sa.Column("perfil_versao_id", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        op.f("fk_mensagens_perfil_versao_id_perfis_atendimento"),
        "mensagens",
        "perfis_atendimento",
        ["perfil_versao_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade() -> None:
    op.drop_constraint(
        op.f("fk_mensagens_perfil_versao_id_perfis_atendimento"), "mensagens", type_="foreignkey"
    )
    op.drop_column("mensagens", "perfil_versao_id")

    op.add_column(
        "perfis_atendimento",
        sa.Column("tentativas_teste", sa.Integer(), server_default="0", nullable=False),
    )
    op.add_column(
        "perfis_atendimento",
        sa.Column("conta_no_limite", sa.Boolean(), server_default=sa.text("true"), nullable=False),
    )
    op.drop_constraint(op.f(CHECK), "perfis_atendimento", type_="check")
    op.create_check_constraint(op.f(CHECK), "perfis_atendimento", _check(SITUACOES_ANTIGAS))

    op.drop_column("perfis_atendimento", "aceite_texto")
    op.drop_column("perfis_atendimento", "aceite_em")
    op.drop_constraint(
        op.f("fk_perfis_atendimento_enviado_por_usuarios"), "perfis_atendimento", type_="foreignkey"
    )
    op.drop_column("perfis_atendimento", "enviado_por")
