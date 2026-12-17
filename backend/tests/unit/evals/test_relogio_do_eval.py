"""O eval roda num instante fixo: data e hora (6a rodada real, 2026-12-01).

A data do eval era fixa (sexta, 20/11), mas as ferramentas usavam o relogio real: rodando depois
das 18h, "hoje as 17h" virava horario que ja passou e `agendar_retirada` recusava.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta, timezone

from app.adapters.outbound.llm.fake import FakeLLM, RespostaRoteirizada
from app.application.agente.estado import EstadoAtendimento
from app.application.llm import ChamadaFerramenta
from evals.ambiente import montar_ambiente
from evals.conversa import CanalColetor
from evals.modelos import AGORA, HOJE

BRASILIA = timezone(timedelta(hours=-3))  # como o codigo de producao, sem depender do tzdata


def test_agora_do_eval_e_hoje_as_10h_de_brasilia() -> None:
    local = AGORA.astimezone(BRASILIA)
    assert local.date() == HOJE and (local.hour, local.minute) == (10, 0)


async def test_ferramentas_do_eval_usam_o_relogio_fixo() -> None:
    """`agendar_retirada` para hoje as 17h passa, seja qual for a hora real da rodada."""
    hoje_17h = {"modo": "loja", "data": HOJE.isoformat(), "hora": "17:00"}
    llm = FakeLLM(
        [
            RespostaRoteirizada(chamadas=[ChamadaFerramenta("t1", "agendar_retirada", hoje_17h)]),
            RespostaRoteirizada(texto="ok"),
        ]
    )
    amb = await montar_ambiente(llm, CanalColetor(), HOJE)
    await amb.atendimento.salvar(
        amb.loja_id,
        amb.lead_id,
        EstadoAtendimento(pedido_confirmado=True, ultima_resposta_ia="Pedido confirmado!"),
    )
    await amb.cliente_fala("pode ser hoje às 17h")
    estado = await amb.atendimento.obter(amb.loja_id, amb.lead_id)
    assert estado.retirada is not None and estado.retirada["hora"] == "17:00"


def test_hora_real_nao_importa() -> None:
    assert datetime(2026, 11, 20, 13, 0, tzinfo=UTC) == AGORA
