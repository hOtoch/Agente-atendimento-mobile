"""Recontato pelo metodo: data da compra, sequencia de remarketing e guarda de valores."""

from __future__ import annotations

from datetime import UTC, date, datetime, time, timedelta

import pytest

from app.domain.followup import (
    ConfigFollowup,
    Decisor,
    FatosFollowup,
    MotivoEspera,
    MotivoRetorno,
    agendar_recontato,
    data_do_recontato,
    decidir_followup,
    decidir_recontato,
    etapa_da_sequencia,
    texto_tem_valor,
)
from app.domain.kanban import Etapa

# sexta 2026-11-20, 12:00 em Sao Paulo (UTC-3)
MEIO_DIA = datetime(2026, 11, 20, 15, 0, tzinfo=UTC)
HOJE = date(2026, 11, 20)


def config(**campos: object) -> ConfigFollowup:
    base: dict[str, object] = {
        "ligado": True,
        "horas_por_etapa": {Etapa.INTERESSE_QUALIFICADO: 2},
        "max_tentativas": 3,
        "intervalo_horas": 48,
        "hora_inicio": time(9, 0),
        "hora_fim": time(18, 0),
        "max_dias_parado": 7,
    }
    base.update(campos)
    return ConfigFollowup(**base)  # type: ignore[arg-type]


def fatos(**campos: object) -> FatosFollowup:
    base: dict[str, object] = {
        "etapa": Etapa.INTERESSE_QUALIFICADO,
        "dono_e_ia": True,
        "ultima_mensagem_em": MEIO_DIA - timedelta(hours=20),
        "ultima_mensagem_do_cliente": False,
        "tentativas": 0,
        "ultimo_followup_em": None,
    }
    base.update(campos)
    return FatosFollowup(**base)  # type: ignore[arg-type]


# --- agendar_recontato ------------------------------------------------------------------------


def test_compra_em_30_dias_agenda_recontato_2_dias_antes() -> None:
    compra = HOJE + timedelta(days=30)
    assert agendar_recontato(compra, HOJE) == compra - timedelta(days=2)


def test_compra_em_5_dias_nao_agenda() -> None:
    assert agendar_recontato(HOJE + timedelta(days=5), HOJE) is None


def test_limite_de_7_dias_nao_agenda_e_8_dias_agenda() -> None:
    assert agendar_recontato(HOJE + timedelta(days=7), HOJE) is None
    assert agendar_recontato(HOJE + timedelta(days=8), HOJE) == HOJE + timedelta(days=6)


def test_antecedencia_vem_do_parametro() -> None:
    compra = HOJE + timedelta(days=30)
    assert agendar_recontato(compra, HOJE, antecedencia_dias=5) == compra - timedelta(days=5)
    assert agendar_recontato(compra, HOJE, antecedencia_dias=0) == compra


def test_antecedencia_grande_demais_nao_agenda_no_passado() -> None:
    # compra em 8 dias com 10 de antecedencia: o recontato cai amanha, nunca antes de hoje
    assert agendar_recontato(HOJE + timedelta(days=8), HOJE, antecedencia_dias=10) == (
        HOJE + timedelta(days=1)
    )


# --- sequencia ---------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("tentativa", "maximo", "esperada"),
    [
        (1, 3, "reabordagem"),
        (2, 3, "preocupacao"),
        (3, 3, "encerramento"),
        (1, 2, "reabordagem"),
        (2, 2, "encerramento"),
        (1, 1, "reabordagem"),
        (2, 5, "preocupacao"),
        (4, 5, "preocupacao"),
        (5, 5, "encerramento"),
    ],
)
def test_etapa_da_sequencia_por_tentativa(tentativa: int, maximo: int, esperada: str) -> None:
    assert etapa_da_sequencia(tentativa, maximo) == esperada


def test_depois_do_encerramento_nao_ha_mais_mensagem() -> None:
    cfg = config(max_tentativas=3)
    d = decidir_followup(cfg, fatos(tentativas=3), MEIO_DIA)
    assert (d.enviar, d.motivo) == (False, MotivoEspera.MAXIMO_DE_TENTATIVAS)


def test_padroes_do_metodo_sao_48h_e_3_tentativas() -> None:
    padrao = ConfigFollowup()
    assert (padrao.intervalo_horas, padrao.max_tentativas) == (48, 3)


# --- guarda de valores -------------------------------------------------------------------------


@pytest.mark.parametrize(
    "texto",
    [
        "O iPhone está por R$ 4.500",
        "sai por 4.500,00 à vista",
        "fica 10x sem juros",
        "tenho 5% de desconto",
        "custa 3000 reais",
    ],
)
def test_texto_com_valor_e_detectado(texto: str) -> None:
    assert texto_tem_valor(texto) is True


@pytest.mark.parametrize(
    "texto",
    [
        "Oi! Ainda quer o iPhone 16 de 128GB? 👍",
        "Aconteceu alguma coisa? Estou por aqui.",
        "Vou deixar a porta aberta, é só chamar.",
    ],
)
def test_texto_sem_valor_passa(texto: str) -> None:
    assert texto_tem_valor(texto) is False


# --- recontato agendado ------------------------------------------------------------------------


def test_data_do_recontato_prefere_a_data_combinada() -> None:
    f = fatos(data_retorno=date(2026, 12, 1), data_prevista_compra=date(2027, 1, 20))
    assert data_do_recontato(f, config()) == date(2026, 12, 1)


def test_data_do_recontato_deriva_da_compra_futura() -> None:
    f = fatos(data_prevista_compra=date(2026, 12, 20))  # 30 dias depois do ultimo contato
    assert data_do_recontato(f, config()) == date(2026, 12, 18)
    assert data_do_recontato(f, config(recontato_antecedencia_dias=5)) == date(2026, 12, 15)


def test_compra_proxima_nao_tem_recontato() -> None:
    f = fatos(data_prevista_compra=date(2026, 11, 25))
    assert data_do_recontato(f, config()) is None


def test_sem_data_nenhuma_nao_tem_recontato() -> None:
    assert data_do_recontato(fatos(), config()) is None


def test_recontato_no_dia_dentro_do_horario_envia() -> None:
    f = fatos(data_retorno=HOJE)
    d = decidir_recontato(config(), f, MEIO_DIA)
    assert d.enviar is True
    assert d.motivo is None


def test_recontato_antes_da_data_espera() -> None:
    d = decidir_recontato(config(), fatos(data_retorno=HOJE + timedelta(days=1)), MEIO_DIA)
    assert (d.enviar, d.motivo) == (False, MotivoEspera.RECONTATO_AGENDADO)


def test_recontato_de_dias_atras_ainda_envia_dentro_da_tolerancia() -> None:
    d = decidir_recontato(config(), fatos(data_retorno=HOJE - timedelta(days=2)), MEIO_DIA)
    assert d.enviar is True


def test_recontato_muito_atrasado_expira() -> None:
    d = decidir_recontato(config(), fatos(data_retorno=HOJE - timedelta(days=10)), MEIO_DIA)
    assert (d.enviar, d.motivo) == (False, MotivoEspera.RECONTATO_EXPIRADO)


def test_recontato_ja_enviado_nao_repete() -> None:
    f = fatos(data_retorno=HOJE, ultimo_recontato_em=MEIO_DIA - timedelta(hours=1))
    d = decidir_recontato(config(), f, MEIO_DIA)
    assert (d.enviar, d.motivo) == (False, MotivoEspera.RECONTATO_JA_ENVIADO)


def test_nova_data_combinada_depois_do_recontato_volta_a_valer() -> None:
    f = fatos(data_retorno=HOJE + timedelta(days=10), ultimo_recontato_em=MEIO_DIA)
    d = decidir_recontato(config(), f, MEIO_DIA + timedelta(days=10))
    assert d.enviar is True


def test_recontato_fora_do_horario_comercial_espera() -> None:
    noite = datetime(2026, 11, 20, 21, 30, tzinfo=UTC)  # 18:30 em Sao Paulo
    d = decidir_recontato(config(), fatos(data_retorno=HOJE), noite)
    assert (d.enviar, d.motivo) == (False, MotivoEspera.FORA_DO_HORARIO)


def test_recontato_nao_vale_para_dono_vendedor_nem_loja_desligada() -> None:
    vendedor = fatos(data_retorno=HOJE, dono_e_ia=False)
    assert decidir_recontato(config(), vendedor, MEIO_DIA).motivo == MotivoEspera.DONO_VENDEDOR
    desligada = decidir_recontato(config(ligado=False), fatos(data_retorno=HOJE), MEIO_DIA)
    assert desligada.motivo == MotivoEspera.DESLIGADO


def test_recontato_espera_a_ia_responder_o_cliente() -> None:
    f = fatos(data_retorno=HOJE, ultima_mensagem_do_cliente=True)
    assert decidir_recontato(config(), f, MEIO_DIA).motivo == MotivoEspera.AGUARDANDO_IA


def test_recontato_nao_interrompe_conversa_recente() -> None:
    f = fatos(data_retorno=HOJE, ultima_mensagem_em=MEIO_DIA - timedelta(hours=1))
    assert decidir_recontato(config(), f, MEIO_DIA).motivo == MotivoEspera.AINDA_NAO_PARADO


def test_recontato_vale_em_etapa_sem_horas_configuradas() -> None:
    f = fatos(data_retorno=HOJE, etapa=Etapa.NOVO_CONTATO)
    assert decidir_recontato(config(), f, MEIO_DIA).enviar is True


def test_recontato_sem_data_espera() -> None:
    assert decidir_recontato(config(), fatos(), MEIO_DIA).motivo == MotivoEspera.SEM_RECONTATO


# --- remarketing nao atropela o recontato combinado --------------------------------------------


def test_remarketing_espera_enquanto_ha_recontato_agendado() -> None:
    f = fatos(
        data_retorno=HOJE + timedelta(days=20),
        ultima_mensagem_em=MEIO_DIA - timedelta(hours=30),
    )
    d = decidir_followup(config(), f, MEIO_DIA)
    assert (d.enviar, d.motivo) == (False, MotivoEspera.RECONTATO_AGENDADO)


def test_remarketing_volta_depois_que_o_recontato_foi_enviado() -> None:
    f = fatos(
        data_retorno=HOJE - timedelta(days=1),
        ultimo_recontato_em=MEIO_DIA - timedelta(hours=26),
        ultima_mensagem_em=MEIO_DIA - timedelta(hours=26),
    )
    assert decidir_followup(config(), f, MEIO_DIA).enviar is True


def test_remarketing_volta_se_o_recontato_expirou() -> None:
    f = fatos(
        data_retorno=HOJE - timedelta(days=10),
        ultima_mensagem_em=MEIO_DIA - timedelta(hours=30),
    )
    assert decidir_followup(config(), f, MEIO_DIA).enviar is True


# --- vocabulario -------------------------------------------------------------------------------


def test_motivos_e_decisor_batem_com_o_contrato_da_ficha() -> None:
    assert {m.value for m in MotivoRetorno} == {
        "compra_futura",
        "pediu_para_falar_depois",
        "decisor_ausente",
    }
    assert {d.value for d in Decisor} == {"sim", "nao", "desconhecido"}
