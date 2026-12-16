"""Filtro do SSE do painel para o vendedor (spec 046): so o conteudo de conversa que ele ve."""

from __future__ import annotations

from collections.abc import AsyncIterator
from uuid import UUID, uuid4

from app.application.painel.filtro_eventos import (
    FiltroEventosVendedor,
    LeadDoEvento,
    decidir_entrega,
    filtrar_eventos,
)

EU = uuid4()
OUTRO = uuid4()


class Consulta:
    """Conta as consultas e devolve o `(dono, vendedor_id)` combinado de cada lead."""

    def __init__(self, leads: dict[UUID, LeadDoEvento | None]) -> None:
        self.leads = leads
        self.chamadas: list[UUID] = []

    async def __call__(self, lead_id: UUID) -> LeadDoEvento | None:
        self.chamadas.append(lead_id)
        return self.leads.get(lead_id)


class Relogio:
    def __init__(self) -> None:
        self.agora = 1000.0

    def __call__(self) -> float:
        return self.agora


def _msg(lead: UUID) -> dict[str, object]:
    return {"evento": "MensagemNova", "lead_id": str(lead), "texto": "oi"}


def _etapa(lead: UUID) -> dict[str, object]:
    return {"evento": "EtapaMudou", "lead_id": str(lead)}


def _dono(lead: UUID) -> dict[str, object]:
    return {"evento": "DonoMudou", "lead_id": str(lead), "dono": "ia", "vendedor_id": None}


def _remocao(lead: UUID) -> dict[str, object]:
    return {"evento": "LeadRemovido", "lead_id": str(lead)}


def _filtro(consulta: Consulta, relogio: Relogio | None = None) -> FiltroEventosVendedor:
    return FiltroEventosVendedor(
        vendedor_id=EU, consulta=consulta, agora=relogio or Relogio(), validade_s=30.0
    )


# --- decisao pura (sem IO) ---------------------------------------------------------------------


def test_dono_mudou_e_lead_removido_passam_sempre() -> None:
    assert decidir_entrega("DonoMudou", visivel=False)
    assert decidir_entrega("LeadRemovido", visivel=None)


def test_mensagem_e_etapa_dependem_da_visibilidade() -> None:
    assert decidir_entrega("MensagemNova", visivel=True)
    assert decidir_entrega("EtapaMudou", visivel=True)
    assert not decidir_entrega("MensagemNova", visivel=False)
    assert not decidir_entrega("EtapaMudou", visivel=None)


def test_evento_desconhecido_nao_passa() -> None:
    assert not decidir_entrega("OutraCoisa", visivel=True)


# --- filtro com cache --------------------------------------------------------------------------


async def test_vendedor_nao_recebe_mensagem_de_lead_alheio() -> None:
    alheio, meu = uuid4(), uuid4()
    consulta = Consulta({alheio: ("vendedor", OUTRO), meu: ("vendedor", EU)})
    filtro = _filtro(consulta)

    assert not await filtro.deixa_passar(_msg(alheio))
    assert not await filtro.deixa_passar(_etapa(alheio))
    assert await filtro.deixa_passar(_msg(meu))
    assert await filtro.deixa_passar(_etapa(meu))


async def test_lead_da_ia_sem_vendedor_e_aguardando_sem_vendedor_passam() -> None:
    ia, aguardando = uuid4(), uuid4()
    consulta = Consulta({ia: ("ia", None), aguardando: ("vendedor", None)})
    filtro = _filtro(consulta)

    assert await filtro.deixa_passar(_msg(ia))
    assert await filtro.deixa_passar(_msg(aguardando))


async def test_lead_apagado_ou_sem_payload_valido_nao_passa() -> None:
    sumido = uuid4()
    filtro = _filtro(Consulta({sumido: None}))

    assert not await filtro.deixa_passar(_msg(sumido))
    assert not await filtro.deixa_passar({"evento": "MensagemNova"})
    assert not await filtro.deixa_passar({"evento": "MensagemNova", "lead_id": "nao-e-uuid"})


async def test_dono_mudou_e_lead_removido_passam_sem_consultar() -> None:
    alheio = uuid4()
    consulta = Consulta({alheio: ("vendedor", OUTRO)})
    filtro = _filtro(consulta)

    assert await filtro.deixa_passar(_dono(alheio))
    assert await filtro.deixa_passar(_remocao(alheio))
    assert consulta.chamadas == []


async def test_consulta_o_lead_uma_vez_por_30s() -> None:
    lead = uuid4()
    consulta = Consulta({lead: ("vendedor", EU)})
    relogio = Relogio()
    filtro = _filtro(consulta, relogio)

    await filtro.deixa_passar(_msg(lead))
    await filtro.deixa_passar(_msg(lead))
    await filtro.deixa_passar(_etapa(lead))
    assert consulta.chamadas == [lead]

    relogio.agora += 31
    await filtro.deixa_passar(_msg(lead))
    assert consulta.chamadas == [lead, lead]


async def test_dono_mudou_invalida_o_cache_do_lead() -> None:
    lead = uuid4()
    consulta = Consulta({lead: ("vendedor", EU)})
    filtro = _filtro(consulta)
    assert await filtro.deixa_passar(_msg(lead))

    # outro vendedor assumiu: o proximo evento de mensagem ja nao passa
    consulta.leads[lead] = ("vendedor", OUTRO)
    assert await filtro.deixa_passar(_dono(lead))
    assert not await filtro.deixa_passar(_msg(lead))
    assert consulta.chamadas == [lead, lead]


# --- o stream filtrado -------------------------------------------------------------------------


async def test_filtrar_eventos_devolve_so_o_que_passa_e_fecha_a_origem() -> None:
    alheio, meu = uuid4(), uuid4()
    filtro = _filtro(Consulta({alheio: ("vendedor", OUTRO), meu: ("vendedor", EU)}))
    fechou: list[bool] = []

    async def origem() -> AsyncIterator[dict[str, object]]:
        try:
            for p in (_msg(alheio), _msg(meu), _dono(alheio), _remocao(alheio)):
                yield p
        finally:
            fechou.append(True)

    recebidos = [p async for p in filtrar_eventos(origem(), filtro)]

    assert [(p["evento"], p["lead_id"]) for p in recebidos] == [
        ("MensagemNova", str(meu)),
        ("DonoMudou", str(alheio)),
        ("LeadRemovido", str(alheio)),
    ]
    assert fechou == [True]
