"""perfil so por formulario: sai a leitura de conversas, entra o teste automatico

- `respostas` ganha `cumprimentos`, `despedidas`, `frases` e `rapport`; o que a leitura tinha
  extraido (voz) vira exemplo do formulario: cumprimento e despedida o primeiro de cada um,
  ate 5 frases, e as expressoes somadas as do formulario (ate 5, sem repetir). `rapport` fica
  ligado. So ha dados de teste e demo (nenhuma loja real tinha perfil).
- `em_leitura` e `falha_leitura` viram `substituido`; `em_teste` entra na check de `situacao`.
- Saem as colunas `voz`, `conversas` e `divergencias`; entram `tentativas_teste`,
  `conta_no_limite` e `aprovado_em` (preenchida com `decidido_em` nas aprovadas).
- `downgrade`: recria as tres colunas (`voz` e `conversas` nulas, `divergencias` vazia), `em_teste`
  volta a `em_revisao` e a check antiga volta. Os textos novos ficam em `respostas`, onde o codigo
  antigo os ignora.

Revision ID: 0013
Revises: 0012
Create Date: 2026-12-04 15:00:00.000000
"""

import json
from collections.abc import Sequence
from typing import Any

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0013"
down_revision: str | None = "0012"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SITUACOES_NOVAS = ("em_teste", "em_revisao", "aprovado", "recusado", "substituido")
SITUACOES_ANTIGAS = (
    "em_leitura",
    "falha_leitura",
    "em_revisao",
    "aprovado",
    "recusado",
    "substituido",
)
CHECK = "ck_perfis_atendimento_situacao_valida"


def _check(situacoes: Sequence[str]) -> str:
    return "situacao IN (" + ", ".join(f"'{s}'" for s in situacoes) + ")"


def _sem_repetir(itens: Sequence[str], maximo: int) -> list[str]:
    vistos: set[str] = set()
    saida: list[str] = []
    for item in itens:
        chave = item.strip().casefold()
        if chave and chave not in vistos:
            vistos.add(chave)
            saida.append(item.strip())
    return saida[:maximo]


def _converter(respostas: dict[str, Any], voz: dict[str, Any] | None) -> dict[str, Any]:
    voz = voz or {}
    novas = dict(respostas)
    novas["cumprimentos"] = [voz["cumprimento"]] if voz.get("cumprimento") else []
    novas["despedidas"] = [voz["despedida"]] if voz.get("despedida") else []
    novas["frases"] = list(voz.get("frases_exemplo") or [])[:5]
    novas["expressoes"] = _sem_repetir(
        [*(respostas.get("expressoes") or []), *(voz.get("expressoes") or [])], 5
    )
    novas["rapport"] = True
    return novas


def upgrade() -> None:
    op.add_column(
        "perfis_atendimento",
        sa.Column("tentativas_teste", sa.Integer(), server_default="0", nullable=False),
    )
    op.add_column(
        "perfis_atendimento",
        sa.Column("conta_no_limite", sa.Boolean(), server_default=sa.text("true"), nullable=False),
    )
    op.add_column(
        "perfis_atendimento", sa.Column("aprovado_em", sa.DateTime(timezone=True), nullable=True)
    )
    op.execute(
        "UPDATE perfis_atendimento SET aprovado_em = decidido_em WHERE situacao = 'aprovado'"
    )

    conexao = op.get_bind()
    for id_, respostas, voz in conexao.execute(
        sa.text("SELECT id, respostas, voz FROM perfis_atendimento")
    ).all():
        conexao.execute(
            sa.text("UPDATE perfis_atendimento SET respostas = CAST(:r AS jsonb) WHERE id = :id"),
            {"r": json.dumps(_converter(respostas, voz)), "id": id_},
        )

    op.drop_constraint(op.f(CHECK), "perfis_atendimento", type_="check")
    op.execute(
        "UPDATE perfis_atendimento SET situacao = 'substituido'"
        " WHERE situacao IN ('em_leitura', 'falha_leitura')"
    )
    op.create_check_constraint(op.f(CHECK), "perfis_atendimento", _check(SITUACOES_NOVAS))
    op.drop_column("perfis_atendimento", "voz")
    op.drop_column("perfis_atendimento", "conversas")
    op.drop_column("perfis_atendimento", "divergencias")


def downgrade() -> None:
    op.add_column(
        "perfis_atendimento",
        sa.Column("voz", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )
    op.add_column(
        "perfis_atendimento",
        sa.Column("conversas", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )
    op.add_column(
        "perfis_atendimento",
        sa.Column(
            "divergencias",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
    )
    op.drop_constraint(op.f(CHECK), "perfis_atendimento", type_="check")
    op.execute("UPDATE perfis_atendimento SET situacao = 'em_revisao' WHERE situacao = 'em_teste'")
    op.create_check_constraint(op.f(CHECK), "perfis_atendimento", _check(SITUACOES_ANTIGAS))
    op.drop_column("perfis_atendimento", "aprovado_em")
    op.drop_column("perfis_atendimento", "conta_no_limite")
    op.drop_column("perfis_atendimento", "tentativas_teste")
