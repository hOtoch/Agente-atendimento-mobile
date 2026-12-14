"""Follow-up nao sai com a IA fora do horario (spec 034, SCRUM-203)."""

from __future__ import annotations

from app.domain.onboarding import SituacaoAgente

from .apoio_horario_ia import DENTRO, FORA, SEGUNDA_A_SEXTA_9_18, Relogio, guarda_com_horario
from .test_followup import montar


async def test_followup_nao_sai_fora_do_horario_da_ia() -> None:
    c = montar()
    c.caso._guarda = guarda_com_horario(
        c.loja_id, SEGUNDA_A_SEXTA_9_18, Relogio(FORA), SituacaoAgente.LIBERADO
    )
    await c.configurar()
    lead = c.lead()

    assert await c.caso() == 0
    assert c.canal.enviadas == []
    assert not c.repo.followups_enviados(lead)


async def test_followup_sai_dentro_do_horario_da_ia() -> None:
    c = montar()
    c.caso._guarda = guarda_com_horario(
        c.loja_id, SEGUNDA_A_SEXTA_9_18, Relogio(DENTRO), SituacaoAgente.LIBERADO
    )
    await c.configurar()
    c.lead()

    assert await c.caso() == 1
