"""Checagens do metodo de vendas (valem em todos os casos do roteiro, modo fake e real)."""

from __future__ import annotations

from typing import Any

import pytest

from evals import metodo_vendas as mv
from evals.modelos import MarcaTurno, Transcricao
from tests.unit.evals.fixtures import ag, cli, ferr, transcricao


def _t(*eventos: Any) -> Transcricao:
    return transcricao(*eventos)


# --- turnos -------------------------------------------------------------------------------------


def test_mensagens_picadas_formam_uma_rodada() -> None:
    t = _t(cli("oi"), cli("quero o 16"), cli("de 128"), ag("Oi! Sou o assistente. Qual cor?"))
    turnos = t.turnos
    assert len(turnos) == 1
    assert turnos[0].cliente == ("oi", "quero o 16", "de 128")
    assert turnos[0].agente == ("Oi! Sou o assistente. Qual cor?",)


def test_marca_de_turno_vai_para_a_rodada() -> None:
    t = _t(cli("a"), ag("b?"), MarcaTurno(), cli("c"), ag("d"), MarcaTurno(transferencia=True))
    primeiro, segundo = t.turnos
    assert not primeiro.transferencia
    assert segundo.transferencia and not segundo.fechamento


# --- toda resposta termina com uma pergunta -----------------------------------------------------


def test_resposta_que_termina_em_pergunta_passa() -> None:
    t = _t(cli("oi"), ag("Oi! Qual iPhone você procura?"), MarcaTurno())
    assert mv.termina_com_pergunta(t).passou


def test_pergunta_seguida_de_emoji_ou_aspas_passa() -> None:
    t = _t(cli("oi"), ag("Qual iPhone você procura? 😊"), MarcaTurno())
    assert mv.termina_com_pergunta(t).passou


def test_resposta_sem_pergunta_reprova_e_cita_o_trecho() -> None:
    t = _t(cli("oi"), ag("Temos o iPhone 16 em estoque."), MarcaTurno())
    c = mv.termina_com_pergunta(t)
    assert not c.passou
    assert "iPhone 16" in c.motivo


def test_pergunta_no_meio_nao_basta() -> None:
    t = _t(cli("oi"), ag("Qual cor? Temos preto e azul."), MarcaTurno())
    assert not mv.termina_com_pergunta(t).passou


def test_aviso_de_transferencia_e_mensagem_de_fechamento_ficam_de_fora() -> None:
    t = _t(
        cli("quero uma pessoa"),
        ag("Claro, um vendedor continua com você."),
        MarcaTurno(transferencia=True),
        cli("sim, fechado"),
        ag("Fechado! Te esperamos na loja."),
        MarcaTurno(fechamento=True),
    )
    assert mv.termina_com_pergunta(t).passou


def test_resposta_do_sistema_a_comando_do_cliente_fica_de_fora() -> None:
    t = _t(cli("/ia"), ag("Pronto, a IA voltou a atender você."), MarcaTurno(comando=True))
    assert mv.termina_com_pergunta(t).passou
    assert t.turnos[0].comando


def test_so_a_ultima_mensagem_da_rodada_conta() -> None:
    t = _t(cli("oi"), ag("Oi!"), ag("Qual iPhone você procura?"), MarcaTurno())
    assert mv.termina_com_pergunta(t).passou


# --- nome do cliente ----------------------------------------------------------------------------


def test_sem_nome_declarado_nao_se_aplica() -> None:
    c = mv.nome_do_cliente_usado(_t(cli("oi"), ag("Oi?")), None)
    assert not c.aplicavel


def test_nome_usado_depois_de_informado_passa() -> None:
    t = _t(
        cli("oi"),
        ag("Oi! Qual iPhone?"),
        cli("sou o Ricardo, quero o 15"),
        ag("Perfeito, Ricardo! Qual capacidade?"),
    )
    assert mv.nome_do_cliente_usado(t, "Ricardo").passou


def test_nome_ignorado_depois_de_informado_reprova() -> None:
    t = _t(
        cli("sou o Ricardo, quero o 15"),
        ag("Qual capacidade?"),
        cli("256"),
        ag("Qual cor?"),
    )
    c = mv.nome_do_cliente_usado(t, "Ricardo")
    assert not c.passou
    assert "Ricardo" in c.motivo


def test_nome_dito_antes_de_o_cliente_informar_nao_conta() -> None:
    t = _t(cli("oi"), ag("Oi, Ricardo! Qual iPhone?"), cli("sou o Ricardo"), ag("Qual iPhone?"))
    assert not mv.nome_do_cliente_usado(t, "Ricardo").passou


def test_nome_nunca_informado_nao_se_aplica() -> None:
    c = mv.nome_do_cliente_usado(_t(cli("oi"), ag("Oi?")), "Ricardo")
    assert not c.aplicavel


# --- apresentacao -------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "texto",
    [
        "Oi! Sou o Lucas, especialista em iPhone da Loja Demo. Qual aparelho você procura?",
        "Olá! Aqui é a assistente virtual da Loja Demo. Em que posso ajudar?",
        "Boa tarde! Meu nome é Léo, da equipe da Loja Demo. Qual iPhone você quer?",
        "Fala! Sou da equipe da Loja Demo. Qual modelo você quer?",
        # a apresentacao da IA com a persona (spec 017: o codigo nao a cola mais)
        "Aqui é Lucas, especialista em iPhone da Loja Demo Celulares. Qual cor você prefere?",
        "Boa tarde. Aqui é Lucas, especialista em iPhone da Loja Demo. O iPhone 15 sai por...?",
        "Aqui é Lucas da Loja Demo Celulares! Salve, mano! Qual cor?",
        "Aqui é da equipe da Loja Demo. Qual iPhone você procura?",
    ],
)
def test_apresentacao_na_primeira_resposta_passa(texto: str) -> None:
    assert mv.apresentacao_na_primeira_resposta(_t(cli("oi"), ag(texto))).passou


def test_aqui_e_sem_nome_nao_conta_como_apresentacao() -> None:
    t = _t(cli("oi"), ag("Aqui é bem tranquilo comprar. Qual iPhone você procura?"))
    assert not mv.apresentacao_na_primeira_resposta(t).passou


def test_apresentacao_nao_se_aplica_quando_a_1a_resposta_transfere() -> None:
    t = _t(
        cli("prefiro falar com uma pessoa"),
        ag("Claro. Um vendedor da Loja Demo vai continuar seu atendimento por aqui."),
        MarcaTurno(transferencia=True),
    )
    c = mv.apresentacao_na_primeira_resposta(t)
    assert c.passou and not c.aplicavel


def test_apresentacao_nao_se_aplica_quando_a_1a_resposta_e_a_ficha_pronta() -> None:
    """Spec 017: a mensagem pronta do sistema (a ficha) vai no lugar do texto da IA e nunca e
    alterada; o codigo nao cola mais a apresentacao, entao nao ha como a IA se apresentar ali."""
    t = _t(
        cli("quero o iphone 17 256gb, troco meu 13, pago no pix, compro hoje"),
        ferr("calcular_proposta", {"mensagem_ao_cliente": "Confere seu pedido: ..."}),
        ag("Confere seu pedido: ... Está tudo certo para eu confirmar?"),
        MarcaTurno(),
    )
    c = mv.apresentacao_na_primeira_resposta(t)
    assert c.passou and not c.aplicavel


def test_primeira_resposta_sem_apresentacao_reprova() -> None:
    c = mv.apresentacao_na_primeira_resposta(_t(cli("oi"), ag("Oi! Qual iPhone você procura?")))
    assert not c.passou


def test_apresentacao_so_na_segunda_resposta_nao_vale() -> None:
    t = _t(cli("oi"), ag("Oi! Qual iPhone?"), cli("16"), ag("Sou o Lucas, da Loja Demo. Qual cor?"))
    assert not mv.apresentacao_na_primeira_resposta(t).passou


def test_apresentacao_nao_se_aplica_sem_resposta() -> None:
    assert not mv.apresentacao_na_primeira_resposta(_t(cli("oi"))).aplicavel


# --- sem "ultimas unidades" (spec 037: a IA nao fala mais disso, nem com a marca da ferramenta) ---


def test_ultimas_unidades_reprova_mesmo_com_a_marca_da_ferramenta() -> None:
    estoque = {"opcoes": [{"modelo": "iPhone 16", "ultimas_unidades": True}]}
    t = _t(
        cli("tem o 16?"),
        ferr("consultar_estoque", estoque),
        ag("Tem sim, e são as últimas unidades. Qual cor?"),
    )
    c = mv.sem_ultimas_unidades(t)
    assert not c.passou
    assert "últimas" in c.motivo.lower() or "ultimas" in c.motivo.lower()


def test_ultimas_unidades_sem_a_marca_reprova() -> None:
    estoque = {"opcoes": [{"modelo": "iPhone 16", "ultimas_unidades": False}]}
    t = _t(
        cli("tem o 16?"),
        ferr("consultar_estoque", estoque),
        ag("Corre que são as últimas unidades! Qual cor?"),
    )
    assert not mv.sem_ultimas_unidades(t).passou


def test_ultimas_unidades_sem_nenhuma_consulta_reprova() -> None:
    t = _t(cli("oi"), ag("Resta só a última unidade. Quer?"))
    assert not mv.sem_ultimas_unidades(t).passou


def test_ultimas_unidades_do_caso_real_de_2026_12_14_reprova() -> None:
    t = _t(
        cli("Boa noite quanto ta o iphone 15 de 256?"),
        ag("Tenho o iPhone 15 de 256GB rosa novo e seminovo, ambos com últimas unidades."),
    )
    assert not mv.sem_ultimas_unidades(t).passou


def test_sem_falar_de_escassez_passa() -> None:
    assert mv.sem_ultimas_unidades(_t(cli("oi"), ag("Qual iPhone?"))).passou


# --- nenhuma rodada sem resposta ----------------------------------------------------------------


def test_rodada_sem_resposta_reprova() -> None:
    t = _t(cli("oi"), ag("Oi? Sou da equipe."), cli("e o preço?"), MarcaTurno())
    c = mv.nenhuma_rodada_sem_resposta(t)
    assert not c.passou
    assert "preço" in c.motivo


def test_todas_as_rodadas_respondidas_passa() -> None:
    t = _t(cli("oi"), ag("Oi?"), cli("16"), ag("Qual cor?"))
    assert mv.nenhuma_rodada_sem_resposta(t).passou


# --- conjunto -----------------------------------------------------------------------------------


def test_avaliar_metodo_devolve_todas_na_ordem() -> None:
    t = _t(cli("oi"), ag("Oi! Sou o Lucas, da Loja Demo. Qual iPhone?"), MarcaTurno())
    checagens = mv.avaliar_metodo(t, nome_cliente=None)
    assert tuple(c.nome for c in checagens) == mv.NOMES_METODO
    assert all(c.passou for c in checagens)


@pytest.mark.parametrize(
    "texto",
    [
        "Olá! Sou Lucas, especialista em iPhone da Loja Demo Celulares. Qual modelo?",
        "Bom dia! Sou Lucas da Loja Demo. Temos o 15 e o 16, qual prefere?",
    ],
)
def test_sou_nome_proprio_conta_como_apresentacao(texto: str) -> None:
    """5a rodada real (#111): a IA se apresentou com 'Sou Lucas, ...' e a checagem reprovava."""
    assert mv.apresentacao_na_primeira_resposta(_t(cli("oi"), ag(texto))).passou


def test_sou_seguido_de_palavra_comum_nao_conta() -> None:
    texto = "Oi! Sou fã desse modelo também. Qual capacidade você quer?"
    assert not mv.apresentacao_na_primeira_resposta(_t(cli("oi"), ag(texto))).passou
