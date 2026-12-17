"""Ganho fora do horario: o que a IA fez com a loja fechada (funcoes puras, sem IO).

Grade dos testes: seg-sex 09:00-18:00, sab 09:00-13:00, dom fechado. Os instantes chegam em UTC
e a grade e lida em hora local (UTC-3): terca 21h10 local = quarta 00:10 UTC.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from app.domain.fora_do_horario import (
    HandoffIa,
    RespostaIa,
    espera_ate_abrir,
    fora_do_horario,
    resumir_fora_do_horario,
)
from app.domain.retirada import HorarioFuncionamento

GRADE = HorarioFuncionamento.de_mapa(
    {
        "seg": "09:00-18:00",
        "ter": "09:00-18:00",
        "qua": "09:00-18:00",
        "qui": "09:00-18:00",
        "sex": "09:00-18:00",
        "sab": "09:00-13:00",
    }
)
SEM_GRADE = HorarioFuncionamento.de_mapa({})


def local(ano: int, mes: int, dia: int, hora: int, minuto: int = 0) -> datetime:
    """Hora local de Sao Paulo (UTC-3) expressa em UTC, como vem do banco."""
    return datetime(ano, mes, dia, hora, minuto, tzinfo=UTC) + timedelta(hours=3)


# 2026-11-10 = terca; 2026-11-14 = sabado; 2026-11-15 = domingo
TERCA = (2026, 11, 10)
SABADO = (2026, 11, 14)
DOMINGO = (2026, 11, 15)


def resposta(
    quando: datetime,
    conversa: UUID | None = None,
    lead: UUID | None = None,
    cliente_em: datetime | None = None,
) -> RespostaIa:
    return RespostaIa(conversa or uuid4(), lead or uuid4(), quando, cliente_em)


def test_fora_do_horario_limites() -> None:
    assert fora_do_horario(GRADE, local(*TERCA, 9, 0)) is False  # abrir conta como aberta
    assert fora_do_horario(GRADE, local(*TERCA, 17, 59)) is False
    assert fora_do_horario(GRADE, local(*TERCA, 18, 0)) is True  # fechar ja e fora
    assert fora_do_horario(GRADE, local(*TERCA, 8, 59)) is True
    assert fora_do_horario(GRADE, local(*SABADO, 15)) is True
    assert fora_do_horario(GRADE, local(*DOMINGO, 11)) is True


def test_fora_do_horario_usa_a_hora_local_e_nao_a_utc() -> None:
    # 12:00 UTC = 09:00 local (aberta); 11:59 UTC = 08:59 local (fechada)
    assert fora_do_horario(GRADE, datetime(2026, 11, 10, 12, 0, tzinfo=UTC)) is False
    assert fora_do_horario(GRADE, datetime(2026, 11, 10, 11, 59, tzinfo=UTC)) is True


def test_espera_ate_abrir() -> None:
    assert espera_ate_abrir(GRADE, local(*TERCA, 21)) == timedelta(hours=12)
    assert espera_ate_abrir(GRADE, local(*SABADO, 14)) == timedelta(hours=43)  # ate segunda 9h
    assert espera_ate_abrir(GRADE, local(*TERCA, 7, 30)) == timedelta(hours=1, minutes=30)


def test_espera_ate_abrir_sem_grade_e_none() -> None:
    assert espera_ate_abrir(SEM_GRADE, local(*TERCA, 21)) is None


def test_conversas_fora_do_horario() -> None:
    respostas = [
        resposta(local(*TERCA, 21, 10)),
        resposta(local(*TERCA, 17, 59)),
        resposta(local(*SABADO, 15)),
    ]
    r = resumir_fora_do_horario(GRADE, respostas, frozenset(), [])
    assert r.conversas == 2


def test_duas_respostas_fora_na_mesma_conversa_contam_uma() -> None:
    conversa = uuid4()
    respostas = [
        resposta(local(*TERCA, 21), conversa),
        resposta(local(*TERCA, 22), conversa),
    ]
    assert resumir_fora_do_horario(GRADE, respostas, frozenset(), []).conversas == 1


def test_conversa_com_uma_resposta_dentro_e_uma_fora_conta() -> None:
    conversa = uuid4()
    respostas = [resposta(local(*TERCA, 10), conversa), resposta(local(*TERCA, 19), conversa)]
    assert resumir_fora_do_horario(GRADE, respostas, frozenset(), []).conversas == 1


def test_sem_respostas_nao_ha_medias() -> None:
    r = resumir_fora_do_horario(GRADE, [], frozenset(), [])
    assert (r.conversas, r.acordos, r.prontos_vendedor) == (0, 0, 0)
    assert r.espera_media is None
    assert r.tempo_resposta_medio is None


def test_espera_media_da_primeira_resposta_fora_ate_a_abertura() -> None:
    respostas = [resposta(local(*TERCA, 21)), resposta(local(*SABADO, 14))]
    r = resumir_fora_do_horario(GRADE, respostas, frozenset(), [])
    assert r.espera_media == timedelta(hours=27, minutes=30)  # (12 h + 43 h) / 2


def test_espera_usa_a_primeira_resposta_fora_da_conversa() -> None:
    conversa = uuid4()
    respostas = [
        resposta(local(*TERCA, 23), conversa),  # a segunda, mais tarde: nao muda a espera
        resposta(local(*TERCA, 21), conversa),
    ]
    r = resumir_fora_do_horario(GRADE, respostas, frozenset(), [])
    assert r.espera_media == timedelta(hours=12)


def test_tempo_de_resposta_da_primeira_resposta_fora() -> None:
    a, b, c = uuid4(), uuid4(), uuid4()
    respostas = [
        resposta(local(*TERCA, 21, 0), a, cliente_em=local(*TERCA, 20, 59)),  # 1 min
        resposta(local(*TERCA, 22, 0), b, cliente_em=local(*TERCA, 21, 57)),  # 3 min
        resposta(local(*TERCA, 22, 30), c, cliente_em=None),  # ignorada na media
    ]
    r = resumir_fora_do_horario(GRADE, respostas, frozenset(), [])
    assert r.tempo_resposta_medio == timedelta(minutes=2)


def test_tempo_de_resposta_sem_nenhuma_amostra_e_none() -> None:
    r = resumir_fora_do_horario(GRADE, [resposta(local(*TERCA, 21))], frozenset(), [])
    assert r.tempo_resposta_medio is None


def test_acordos_so_de_leads_das_conversas_fora() -> None:
    fora1, fora2, dentro = uuid4(), uuid4(), uuid4()
    respostas = [
        resposta(local(*TERCA, 21), lead=fora1),
        resposta(local(*TERCA, 22), lead=fora2),
        resposta(local(*TERCA, 10), lead=dentro),
    ]
    r = resumir_fora_do_horario(GRADE, respostas, frozenset({fora1, dentro, uuid4()}), [])
    assert r.acordos == 1


def test_acordo_conta_o_lead_uma_vez_mesmo_com_duas_conversas() -> None:
    lead = uuid4()
    respostas = [resposta(local(*TERCA, 21), lead=lead), resposta(local(*TERCA, 22), lead=lead)]
    r = resumir_fora_do_horario(GRADE, respostas, frozenset({lead}), [])
    assert (r.conversas, r.acordos) == (2, 1)


def test_prontos_vendedor_conta_o_lead_uma_vez() -> None:
    lead = uuid4()
    conversa = uuid4()
    respostas = [resposta(local(*TERCA, 21), conversa, lead)]
    handoffs = [HandoffIa(lead, local(*TERCA, 23)), HandoffIa(lead, local(*TERCA, 23, 30))]
    r = resumir_fora_do_horario(GRADE, respostas, frozenset(), handoffs)
    assert r.prontos_vendedor == 1


def test_prontos_ignora_handoff_dentro_do_horario_ou_de_outro_lead() -> None:
    lead = uuid4()
    respostas = [resposta(local(*TERCA, 21), lead=lead)]
    handoffs = [
        HandoffIa(lead, local(*TERCA, 10)),
        HandoffIa(uuid4(), local(*TERCA, 23)),
        HandoffIa(None, local(*TERCA, 23)),
    ]
    r = resumir_fora_do_horario(GRADE, respostas, frozenset(), handoffs)
    assert r.prontos_vendedor == 0


def test_resposta_sem_lead_conta_conversa_mas_nao_acordo_nem_pronto() -> None:
    r = resumir_fora_do_horario(
        GRADE,
        [RespostaIa(uuid4(), None, local(*TERCA, 21), None)],
        frozenset(),
        [HandoffIa(None, local(*TERCA, 22))],
    )
    assert (r.conversas, r.acordos, r.prontos_vendedor) == (1, 0, 0)
