"""Ferramenta `agendar_retirada` e o fechamento que exige a retirada ou a entrega."""

from __future__ import annotations

import json
from dataclasses import replace
from datetime import UTC, date, datetime
from typing import Any

import pytest

from app.application.agente.estado import EstadoAtendimento
from app.application.agente.ferramentas import CatalogoFerramentas
from tests.unit.application.agente.apoio_ferramentas import (
    COMPRA_HOJE_12X,
    INTERESSE_16,
    USADO_EXEMPLO,
    Ambiente,
    confirmar,
    criar_ambiente,
    na_rodada,
)

# sexta 2026-11-20, 10:00 em Sao Paulo (UTC-3) = 13:00 UTC; amanha e sabado
AGORA_UTC = datetime(2026, 11, 20, 13, 0, tzinfo=UTC)
SABADO = "2026-11-21"
DOMINGO = "2026-11-22"
ENDERECO = "Rua das Flores, 45, apto 3, Bairro Azul"


def _com_relogio(amb: Ambiente) -> Ambiente:
    return replace(amb, ctx=replace(amb.ctx, agora=lambda: AGORA_UTC))


async def _confirmado(amb: Ambiente, *, motoboy: bool = False) -> EstadoAtendimento:
    if motoboy:
        perfil = await amb.casos.obter_perfil(amb.loja_id)
        assert perfil is not None
        await amb.casos.atualizar_perfil(amb.loja_id, replace(perfil, entrega_motoboy=True))
    estado, _ = await amb.seq(
        EstadoAtendimento(nome_cliente="Ana"),
        ("registrar_interesse", INTERESSE_16),
        ("consultar_estoque", INTERESSE_16),
        ("registrar_usado", USADO_EXEMPLO),
        ("registrar_compra", COMPRA_HOJE_12X),
        ("calcular_proposta", {}),
    )
    return await confirmar(amb, estado)


@pytest.fixture
async def amb() -> Ambiente:
    return _com_relogio(await criar_ambiente())


def _loja(**kw: Any) -> dict[str, Any]:
    base = {
        "modo": "loja",
        "data": SABADO,
        "hora": "10:00",
        "periodo": None,
        "endereco_entrega": None,
        "sem_data": False,
    }
    return {**base, **kw}


def _moto(**kw: Any) -> dict[str, Any]:
    base = {"modo": "motoboy", "hora": None, "periodo": "tarde", "endereco_entrega": ENDERECO}
    return _loja(**{**base, **kw})


# --- definicao ------------------------------------------------------------------------------


def test_definicao_nao_estrita_e_no_catalogo() -> None:
    d = {d.nome: d for d in CatalogoFerramentas().definicoes()}["agendar_retirada"]
    assert d.estrita is False
    props = d.esquema_json["properties"]
    assert set(props) == {"modo", "data", "hora", "periodo", "endereco_entrega", "sem_data"}
    assert set(d.esquema_json["required"]) <= set(props)


# --- retirada na loja -----------------------------------------------------------------------


async def test_so_depois_de_o_cliente_confirmar_o_pedido(amb: Ambiente) -> None:
    r = await amb.rodar("agendar_retirada", _loja(), EstadoAtendimento(nome_cliente="Ana"))
    assert r.erro and "confirmar_pedido" in r.conteudo["erro"]
    assert r.estado.retirada is None


async def test_agenda_a_retirada_no_horario_da_loja(amb: Ambiente) -> None:
    estado = await _confirmado(amb)
    r = await amb.rodar("agendar_retirada", _loja(), estado)
    assert not r.erro, r.conteudo
    assert r.estado.retirada == {
        "modo": "loja",
        "a_combinar": False,
        "data": SABADO,
        "hora": "10:00",
        "periodo": None,
        "endereco": None,
        "horario_a_confirmar": False,
    }
    assert "fechar_acordo" in r.conteudo["proximo_passo"]
    json.dumps(r.estado.retirada)  # vai para o banco
    # o resto do estado nao mexe
    assert replace(r.estado, retirada=None) == estado


async def test_domingo_com_a_loja_fechada_devolve_sugestoes(amb: Ambiente) -> None:
    estado = await _confirmado(amb)
    r = await amb.rodar("agendar_retirada", _loja(data=DOMINGO), estado)
    assert r.erro and r.estado.retirada is None
    assert "fechada" in r.conteudo["erro"].lower()
    sugestoes = r.conteudo["sugestoes"]
    assert 1 <= len(sugestoes) <= 3
    assert {"data": SABADO, "hora": "10:00"}.items() <= sugestoes[0].items()
    assert all(s["data"] != DOMINGO for s in sugestoes)


@pytest.mark.parametrize(
    ("data", "hora", "trecho"),
    [
        ("2026-11-19", "10:00", "passou"),
        ("2026-11-20", "10:10", "antecedência"),
        ("2026-11-21", "16:00", "fora do horário"),
        ("2027-02-01", "10:00", "30 dias"),
    ],
)
async def test_horario_invalido_e_recusado_com_o_motivo(
    amb: Ambiente, data: str, hora: str, trecho: str
) -> None:
    estado = await _confirmado(amb)
    r = await amb.rodar("agendar_retirada", _loja(data=data, hora=hora), estado)
    assert r.erro and trecho in r.conteudo["erro"].lower()
    assert r.estado.retirada is None


async def test_data_sem_hora_nem_periodo_pede_o_horario(amb: Ambiente) -> None:
    estado = await _confirmado(amb)
    r = await amb.rodar("agendar_retirada", _loja(hora=None), estado)
    # orientacao, nao falha: sem erro, status proprio e nada gravado
    assert not r.erro
    assert r.conteudo["status"] == "falta_horario"
    assert "horário" in r.conteudo["orientacao"].lower()
    assert (
        "sab" in r.conteudo["horarios_do_dia"].lower() or "09:00" in r.conteudo["horarios_do_dia"]
    )
    assert r.estado.retirada is None


async def test_data_com_periodo_deixa_o_horario_a_combinar(amb: Ambiente) -> None:
    estado = await _confirmado(amb)
    r = await amb.rodar("agendar_retirada", _loja(hora=None, periodo="manha"), estado)
    assert not r.erro, r.conteudo
    assert r.estado.retirada is not None
    assert (r.estado.retirada["periodo"], r.estado.retirada["hora"]) == ("manha", None)
    sab_noite = await amb.rodar("agendar_retirada", _loja(hora=None, periodo="noite"), estado)
    assert sab_noite.erro  # a loja fecha as 14h no sabado


async def test_loja_sem_horarios_cadastrados_o_vendedor_confirma(amb: Ambiente) -> None:
    perfil = await amb.casos.obter_perfil(amb.loja_id)
    assert perfil is not None
    await amb.casos.atualizar_perfil(amb.loja_id, replace(perfil, horarios={}))
    estado = await _confirmado(amb)
    r = await amb.rodar("agendar_retirada", _loja(data=DOMINGO, hora="20:00"), estado)
    assert not r.erro, r.conteudo
    assert r.estado.retirada is not None and r.estado.retirada["horario_a_confirmar"]
    assert "vendedor" in r.conteudo["aviso"].lower()


async def test_cliente_sem_data_fica_a_combinar_com_o_vendedor(amb: Ambiente) -> None:
    estado = await _confirmado(amb)
    r = await amb.rodar("agendar_retirada", _loja(data=None, hora=None, sem_data=True), estado)
    assert not r.erro, r.conteudo
    assert r.estado.retirada is not None
    assert r.estado.retirada["a_combinar"] is True
    assert r.estado.retirada["data"] is None


async def test_sem_data_junto_com_data_ignora_o_sem_data(amb: Ambiente) -> None:
    estado = await _confirmado(amb)
    r = await amb.rodar("agendar_retirada", _loja(sem_data=True), estado)
    assert not r.erro, r.conteudo
    assert r.estado.retirada is not None
    assert r.estado.retirada["a_combinar"] is False
    assert r.estado.retirada["data"] == SABADO and r.estado.retirada["hora"] == "10:00"


async def test_sem_data_junto_com_periodo_ignora_o_sem_data(amb: Ambiente) -> None:
    estado = await _confirmado(amb)
    r = await amb.rodar(
        "agendar_retirada", _loja(sem_data=True, hora=None, periodo="tarde"), estado
    )
    assert not r.erro, r.conteudo
    assert r.estado.retirada is not None and r.estado.retirada["periodo"] == "tarde"
    assert r.estado.retirada["a_combinar"] is False


@pytest.mark.parametrize(
    "entrada",
    [
        _loja(modo="correio"),
        _loja(data=None),  # sem data e sem sem_data
        _loja(data="sabado"),
        _loja(hora="25:00"),
        _loja(hora="dez da manhã"),
        _loja(periodo="madrugada", hora=None),
        _loja(sem_data="sim"),
    ],
)
async def test_entrada_invalida_e_erro_amigavel(amb: Ambiente, entrada: dict[str, Any]) -> None:
    estado = await _confirmado(amb)
    r = await amb.rodar("agendar_retirada", entrada, estado)
    assert r.erro and r.estado.retirada is None


# --- entrega por motoboy --------------------------------------------------------------------


async def test_motoboy_com_a_loja_sem_entrega_e_recusado(amb: Ambiente) -> None:
    estado = await _confirmado(amb)
    r = await amb.rodar("agendar_retirada", _moto(), estado)
    assert r.erro and r.estado.retirada is None
    assert "só retirada" in r.conteudo["erro"].lower()


async def test_motoboy_exige_endereco(amb: Ambiente) -> None:
    estado = await _confirmado(amb, motoboy=True)
    r = await amb.rodar("agendar_retirada", _moto(endereco_entrega=None), estado)
    assert r.erro and "endereço" in r.conteudo["erro"].lower()
    r = await amb.rodar("agendar_retirada", _moto(endereco_entrega="  "), estado)
    assert r.erro


async def test_motoboy_grava_dia_periodo_e_endereco_sem_inventar_taxa(amb: Ambiente) -> None:
    estado = await _confirmado(amb, motoboy=True)
    r = await amb.rodar("agendar_retirada", _moto(), estado)
    assert not r.erro, r.conteudo
    assert r.estado.retirada == {
        "modo": "motoboy",
        "a_combinar": False,
        "data": SABADO,
        "hora": None,
        "periodo": "tarde",
        "endereco": ENDERECO,
        "horario_a_confirmar": False,
    }
    aviso = r.conteudo["aviso"].lower()
    assert "taxa" in aviso and "horário" in aviso and "vendedor" in aviso
    assert "R$" not in json.dumps(r.conteudo, ensure_ascii=False)


async def test_motoboy_com_hora_vira_periodo(amb: Ambiente) -> None:
    estado = await _confirmado(amb, motoboy=True)
    r = await amb.rodar("agendar_retirada", _moto(hora="09:30", periodo=None), estado)
    assert not r.erro, r.conteudo
    assert r.estado.retirada is not None and r.estado.retirada["periodo"] == "manha"


async def test_motoboy_sem_hora_nem_periodo_pergunta_o_periodo(amb: Ambiente) -> None:
    estado = await _confirmado(amb, motoboy=True)
    r = await amb.rodar("agendar_retirada", _moto(periodo=None), estado)
    assert r.erro and "período" in r.conteudo["erro"].lower()


async def test_motoboy_em_dia_fechado_ou_periodo_sem_loja_devolve_sugestoes(
    amb: Ambiente,
) -> None:
    estado = await _confirmado(amb, motoboy=True)
    r = await amb.rodar("agendar_retirada", _moto(data=DOMINGO), estado)
    assert r.erro and r.conteudo["sugestoes"]
    assert all({"data", "periodo"} <= set(s) for s in r.conteudo["sugestoes"])
    r = await amb.rodar("agendar_retirada", _moto(periodo="noite"), estado)
    assert r.erro and r.estado.retirada is None


async def test_motoboy_sem_data_ainda_pede_endereco(amb: Ambiente) -> None:
    estado = await _confirmado(amb, motoboy=True)
    entrada = _moto(data=None, periodo=None, sem_data=True)
    r = await amb.rodar("agendar_retirada", {**entrada, "endereco_entrega": None}, estado)
    assert r.erro
    r = await amb.rodar("agendar_retirada", entrada, estado)
    assert not r.erro, r.conteudo
    assert r.estado.retirada is not None
    assert r.estado.retirada["a_combinar"] and r.estado.retirada["endereco"] == ENDERECO


# --- a retirada acompanha o pedido ----------------------------------------------------------


async def test_pedido_que_muda_zera_a_retirada(amb: Ambiente) -> None:
    estado = await _confirmado(amb)
    agendado = await amb.rodar("agendar_retirada", _loja(), estado)
    assert agendado.estado.retirada is not None
    mudou = await amb.rodar(
        "registrar_compra", {**COMPRA_HOJE_12X, "tipo_pagamento": "pix"}, agendado.estado
    )
    assert mudou.estado.retirada is None
    assert not mudou.estado.pedido_confirmado


async def test_reagendar_troca_a_retirada_e_derruba_o_acordo(amb: Ambiente) -> None:
    estado = await _confirmado(amb)
    estado, _ = await amb.seq(estado, ("agendar_retirada", _loja()))
    fechado = await amb.rodar("fechar_acordo", {}, estado)
    assert not fechado.erro, fechado.conteudo
    r = await amb.rodar("agendar_retirada", _loja(hora="11:00"), fechado.estado)
    assert not r.erro
    assert r.estado.acordo is None  # o acordo antigo tinha outra hora
    igual = await amb.rodar("agendar_retirada", _loja(), fechado.estado)
    assert igual.estado.acordo == fechado.estado.acordo  # mesma retirada: o acordo segue


# --- confirmar_pedido e fechar_acordo -------------------------------------------------------


async def test_confirmar_pedido_manda_combinar_a_retirada_antes_de_fechar(amb: Ambiente) -> None:
    estado, _ = await amb.seq(
        EstadoAtendimento(nome_cliente="Ana"),
        ("registrar_interesse", INTERESSE_16),
        ("consultar_estoque", INTERESSE_16),
        ("registrar_usado", USADO_EXEMPLO),
        ("registrar_compra", COMPRA_HOJE_12X),
        ("calcular_proposta", {}),
    )
    r = await na_rodada(amb, "r2", "sim, pode fechar").rodar("confirmar_pedido", {}, estado)
    assert not r.erro
    assert r.conteudo["opcoes_entrega"] == ["retirada na loja"]
    assert "agendar_retirada" in r.conteudo["mensagem"]
    assert "motoboy" not in r.conteudo["mensagem"].lower()


async def test_confirmar_pedido_oferece_motoboy_so_se_a_loja_entrega(amb: Ambiente) -> None:
    perfil = await amb.casos.obter_perfil(amb.loja_id)
    assert perfil is not None
    obs = "Entregamos até 10 km do centro."
    await amb.casos.atualizar_perfil(
        amb.loja_id, replace(perfil, entrega_motoboy=True, entrega_observacao=obs)
    )
    estado = await _confirmado(amb)  # ja confirmado: devolve a mesma mensagem
    r = await amb.rodar("confirmar_pedido", {}, estado)
    assert r.conteudo["opcoes_entrega"] == ["retirada na loja", "entrega por motoboy"]
    assert r.conteudo["observacao_da_loja"] == obs
    assert "motoboy" in r.conteudo["mensagem"].lower()


async def test_fechar_acordo_sem_retirada_e_recusado_e_diz_o_que_perguntar(
    amb: Ambiente,
) -> None:
    estado = await _confirmado(amb)
    r = await amb.rodar("fechar_acordo", {}, estado)
    assert r.erro and r.estado.acordo is None
    assert "agendar_retirada" in r.conteudo["erro"]
    assert "motoboy" not in r.conteudo["proxima_pergunta"].lower()
    assert "retirar" in r.conteudo["proxima_pergunta"].lower()


async def test_pergunta_da_retirada_oferece_motoboy_quando_a_loja_entrega(amb: Ambiente) -> None:
    estado = await _confirmado(amb, motoboy=True)
    r = await amb.rodar("fechar_acordo", {}, estado)
    assert r.erro and "motoboy" in r.conteudo["proxima_pergunta"].lower()


async def test_fechar_acordo_com_retirada_mostra_dia_e_horario(amb: Ambiente) -> None:
    estado = await _confirmado(amb)
    estado, _ = await amb.seq(estado, ("agendar_retirada", _loja()))
    r = await amb.rodar("fechar_acordo", {}, estado)
    assert not r.erro, r.conteudo
    msg = r.conteudo["mensagem_ao_cliente"]
    assert "📅 Retirada: sábado, 21/11, às 10h" in msg
    assert "Rua das Palmeiras, 123" in msg  # o endereco da loja continua na mensagem
    assert r.estado.acordo is not None
    assert r.estado.acordo["retirada"] == estado.retirada
    assert r.conteudo["retirada"] == "Retirada na loja: sábado, 21/11, às 10h"


async def test_fechar_acordo_com_entrega_por_motoboy(amb: Ambiente) -> None:
    estado = await _confirmado(amb, motoboy=True)
    estado, _ = await amb.seq(estado, ("agendar_retirada", _moto()))
    r = await amb.rodar("fechar_acordo", {}, estado)
    assert not r.erro, r.conteudo
    msg = r.conteudo["mensagem_ao_cliente"]
    assert f"🛵 Entrega por motoboy: sábado, 21/11, à tarde, em {ENDERECO}" in msg
    assert "taxa" in msg.lower() and "vendedor" in msg.lower()
    assert "Rua das Palmeiras" not in msg  # nao ha ida a loja
    assert r.conteudo["endereco"] is None
    assert "instrucao_endereco" not in r.conteudo


async def test_fechar_acordo_com_retirada_a_combinar(amb: Ambiente) -> None:
    estado = await _confirmado(amb)
    estado, _ = await amb.seq(
        estado, ("agendar_retirada", _loja(data=None, hora=None, sem_data=True))
    )
    r = await amb.rodar("fechar_acordo", {}, estado)
    assert not r.erro
    assert (
        "📅 Retirada: dia e horário a combinar com o vendedor" in r.conteudo["mensagem_ao_cliente"]
    )


async def test_loja_que_parou_de_entregar_nao_fecha_com_motoboy(amb: Ambiente) -> None:
    estado = await _confirmado(amb, motoboy=True)
    estado, _ = await amb.seq(estado, ("agendar_retirada", _moto()))
    perfil = await amb.casos.obter_perfil(amb.loja_id)
    assert perfil is not None
    await amb.casos.atualizar_perfil(amb.loja_id, replace(perfil, entrega_motoboy=False))
    r = await amb.rodar("fechar_acordo", {}, estado)
    assert r.erro and "motoboy" in r.conteudo["erro"].lower()


# --- a pergunta pronta da retirada (M20, #206) ------------------------------------------------

HOJE_SEXTA = "Que horas fica melhor para você retirar hoje na loja? Ela abre das 9h às 18h."
GENERICA = "Qual dia e horário fica bom para você retirar na loja?"
MOTOBOY_OU_LOJA = "Você prefere retirar na loja ou receber por motoboy?"


async def test_falta_horario_devolve_a_pergunta_pronta(amb: Ambiente) -> None:
    estado = await _confirmado(amb)
    r = await amb.rodar("agendar_retirada", _loja(hora=None), estado)
    assert r.conteudo["status"] == "falta_horario"
    assert r.conteudo["proxima_pergunta"] == (
        "Que horas fica melhor para você retirar amanhã na loja? Ela abre das 9h às 14h."
    )


async def test_falta_horario_com_tratamento(amb: Ambiente) -> None:
    estado = replace(await _confirmado(amb), tratamento="Sr.")
    r = await amb.rodar("agendar_retirada", _loja(hora=None, data="2026-11-20"), estado)
    assert r.conteudo["proxima_pergunta"] == HOJE_SEXTA.replace("você", "o senhor")


async def test_confirmar_pedido_devolve_a_pergunta_da_retirada(amb: Ambiente) -> None:
    estado = await _confirmado(amb)  # compra hoje (sexta), loja das 9h as 18h
    r = await amb.rodar("confirmar_pedido", {}, estado)
    assert r.conteudo["proxima_pergunta"] == HOJE_SEXTA
    mensagem = r.conteudo["mensagem"]
    assert "proxima_pergunta" in mensagem and "uma pergunta" in mensagem
    assert "o dia e o horário" not in mensagem


async def test_confirmar_pedido_com_tratamento_chama_de_senhor(amb: Ambiente) -> None:
    estado = replace(await _confirmado(amb), tratamento="o senhor")
    r = await amb.rodar("confirmar_pedido", {}, estado)
    assert r.conteudo["proxima_pergunta"].startswith(
        "Que horas fica melhor para o senhor retirar hoje"
    )


async def test_confirmar_pedido_com_data_passada_pergunta_dia_e_horario(amb: Ambiente) -> None:
    estado = await _confirmado(amb)
    ontem = replace(estado, ficha=estado.ficha.com(data_prevista_compra=date(2026, 11, 19)))
    r = await amb.rodar("confirmar_pedido", {}, ontem)
    assert r.conteudo["proxima_pergunta"] == GENERICA


async def test_confirmar_pedido_com_a_loja_ja_fechada_pergunta_dia_e_horario(
    amb: Ambiente,
) -> None:
    estado = await _confirmado(amb)
    noite = datetime(2026, 11, 20, 22, 0, tzinfo=UTC)  # 19h em Sao Paulo, loja fechou as 18h
    tarde = replace(amb, ctx=replace(amb.ctx, agora=lambda: noite))
    r = await tarde.rodar("confirmar_pedido", {}, estado)
    assert r.conteudo["proxima_pergunta"] == GENERICA


async def test_confirmar_pedido_com_motoboy_pergunta_a_forma_de_entrega(amb: Ambiente) -> None:
    estado = await _confirmado(amb, motoboy=True)
    r = await amb.rodar("confirmar_pedido", {}, estado)
    assert r.conteudo["proxima_pergunta"] == MOTOBOY_OU_LOJA
    assert "motoboy" in r.conteudo["mensagem"].lower()


async def test_fechar_acordo_sem_retirada_devolve_a_mesma_pergunta_pronta(amb: Ambiente) -> None:
    estado = await _confirmado(amb)
    r = await amb.rodar("fechar_acordo", {}, estado)
    assert r.erro
    assert r.conteudo["proxima_pergunta"] == HOJE_SEXTA
