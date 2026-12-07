"""`scripts/qualidade.py --analisar` contra o Postgres real: dia sem conversa e dia analisado."""

from __future__ import annotations

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.outbound.db.models import QualidadeDiaRow
from tests.unit.scripts.test_qualidade import carregar_qualidade

pytestmark = pytest.mark.integration

script = carregar_qualidade()


async def test_analisar_dia_sem_conversa_registra_o_dia(
    session: AsyncSession, db_url: str, capsys: pytest.CaptureFixture[str]
) -> None:
    codigo = await script.executar(["--analisar", "--dia", "2026-01-10"], database_url=db_url)

    assert codigo == 0
    assert "0 conversa(s)" in capsys.readouterr().out
    dia = (await session.execute(select(QualidadeDiaRow))).scalar_one()
    assert str(dia.dia) == "2026-01-10" and dia.conversas == 0
