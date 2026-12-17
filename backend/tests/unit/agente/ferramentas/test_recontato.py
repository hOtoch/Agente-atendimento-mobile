"""Ferramentas `registrar_retorno` e `registrar_indicacao`."""

from __future__ import annotations

from dataclasses import replace
from datetime import date

import pytest

from app.application.agente.estado import EstadoAtendimento
from app.application.agente.ferramentas import ContextoFerramentas
from app.application.agente.ferramentas.recontato import FERRAMENTAS
from app.domain.proximo_passo import Passo
from tests.unit.application.agente.apoio_ferramentas import HOJE, Ambiente, criar_ambiente

PROGRAMA = "Indique um amigo e ganhe uma capinha quando ele comprar."


async def _com_programa(amb: Ambiente, texto: str | None = PROGRAMA) -> None:
    perfil = await amb.casos.obter_perfil(amb.loja_id)
    assert perfil is not None
    await amb.casos.atualizar_perfil(amb.loja_id, replace(perfil, programa_indicacao=texto))


def test_modulo_declara_as_duas_ferramentas_sem_modo_estrito() -> None:
    assert [f.definicao.nome for f in FERRAMENTAS] == ["registrar_retorno", "registrar_indicacao"]
    assert all(not f.definicao.estrita for f in FERRAMENTAS)


# --- registrar_retorno ---------------------------------------------------------------------


async def test_registra_data_motivo_e_decisor() -> None:
    amb = await criar_ambiente()
    r = await amb.rodar(
        "registrar_retorno",
        {"data": "2026-12-05", "motivo": "pediu_para_falar_depois", "decisor": "sim"},
        EstadoAtendimento(),
    )
    assert not r.erro, r.conteudo
    assert r.estado.data_retorno == date(2026, 12, 5)
    assert r.estado.motivo_retorno == "pediu_para_falar_depois"
    assert r.estado.decisor == "sim"
    assert r.conteudo["status"] == "ok"
    assert r.conteudo["data_retorno"] == "2026-12-05"


async def test_decisor_sozinho_nao_mexe_na_data() -> None:
    amb = await criar_ambiente()
    antes = EstadoAtendimento(data_retorno=date(2026, 12, 1), motivo_retorno="compra_futura")
    r = await amb.rodar("registrar_retorno", {"decisor": "nao"}, antes)
    assert not r.erro, r.conteudo
    assert r.estado.decisor == "nao"
    assert (r.estado.data_retorno, r.estado.motivo_retorno) == (date(2026, 12, 1), "compra_futura")


async def test_decisor_que_decide_sem_data_falta_a_melhor_data() -> None:
    amb = await criar_ambiente()
    r = await amb.rodar("registrar_retorno", {"decisor": "sim"}, EstadoAtendimento())
    assert "data" in r.conteudo["situacao"].lower()
    assert r.passo is not None and r.passo.passo is Passo.DATA_RETORNO


async def test_nao_decisor_com_programa_entrega_o_texto_da_loja() -> None:
    amb = await criar_ambiente()
    await _com_programa(amb)
    r = await amb.rodar("registrar_retorno", {"decisor": "nao"}, EstadoAtendimento())
    assert r.conteudo["programa_indicacao"] == PROGRAMA
    assert "indic" in r.conteudo["situacao"].lower()
    assert r.passo is not None and r.passo.passo is Passo.INDICAR


async def test_nao_decisor_sem_programa_nao_oferece_indicacao() -> None:
    amb = await criar_ambiente()
    r = await amb.rodar("registrar_retorno", {"decisor": "nao"}, EstadoAtendimento())
    assert r.conteudo["programa_indicacao"] is None
    assert "indic" not in r.conteudo["situacao"].lower()
    assert r.passo is not None and r.passo.passo is Passo.NENHUM


@pytest.mark.parametrize(
    ("entrada", "trecho"),
    [
        ({"data": "20/12/2026", "motivo": "compra_futura"}, "AAAA-MM-DD"),
        ({"data": "2026-11-19", "motivo": "compra_futura"}, "já passou"),
        ({"data": "2026-12-05", "motivo": "talvez"}, "Motivo inválido"),
        ({"data": "2026-12-05"}, "motivo"),
        ({"decisor": "quem sabe"}, "Decisor inválido"),
        ({}, "Informe"),
        ({"data": 5, "motivo": "compra_futura"}, "texto"),
    ],
)
async def test_entradas_invalidas_viram_erro_amigavel(
    entrada: dict[str, object], trecho: str
) -> None:
    amb = await criar_ambiente()
    antes = EstadoAtendimento()
    r = await amb.rodar("registrar_retorno", entrada, antes)
    assert r.erro is True
    assert trecho in r.conteudo["erro"]
    assert r.estado == antes


async def test_data_de_hoje_vale() -> None:
    amb = await criar_ambiente()
    r = await amb.rodar(
        "registrar_retorno",
        {"data": HOJE.isoformat(), "motivo": "pediu_para_falar_depois"},
        EstadoAtendimento(),
    )
    assert not r.erro


# --- registrar_indicacao -------------------------------------------------------------------


async def test_indicacao_grava_na_ficha_sem_enviar_nada() -> None:
    amb = await criar_ambiente()
    await _com_programa(amb)
    r = await amb.rodar(
        "registrar_indicacao",
        {"nome": " Maria Souza ", "telefone": "(11) 98888-7777"},
        EstadoAtendimento(),
    )
    assert not r.erro, r.conteudo
    (item,) = r.estado.indicacoes
    assert item["nome"] == "Maria Souza"
    assert item["telefone"] == "11988887777"
    assert "registrada_em" in item
    assert r.conteudo["total_indicacoes"] == 1
    assert "nenhuma mensagem" in r.conteudo["aviso"].lower()


async def test_indicacoes_se_acumulam_e_telefone_repetido_nao_duplica() -> None:
    amb = await criar_ambiente()
    await _com_programa(amb)
    estado, _ = await amb.seq(
        EstadoAtendimento(),
        ("registrar_indicacao", {"nome": "Maria", "telefone": "11988887777"}),
        ("registrar_indicacao", {"nome": "João", "telefone": "21977776666"}),
    )
    assert [i["nome"] for i in estado.indicacoes] == ["Maria", "João"]
    r = await amb.rodar(
        "registrar_indicacao", {"nome": "Maria S.", "telefone": "+55 11 98888-7777"}, estado
    )
    assert not r.erro
    assert len(r.estado.indicacoes) == 2


async def test_indicacao_recusada_com_programa_desligado() -> None:
    amb = await criar_ambiente()
    await _com_programa(amb, None)
    antes = EstadoAtendimento()
    r = await amb.rodar("registrar_indicacao", {"nome": "Maria", "telefone": "11988887777"}, antes)
    assert r.erro is True
    assert "programa de indicação" in r.conteudo["erro"]
    assert r.estado == antes


@pytest.mark.parametrize(
    ("entrada", "trecho"),
    [
        ({"nome": "", "telefone": "11988887777"}, "nome"),
        ({"nome": "Maria", "telefone": ""}, "telefone"),
        ({"nome": "Maria", "telefone": "12345"}, "Telefone inválido"),
        ({"nome": "Maria", "telefone": "abc"}, "Telefone inválido"),
    ],
)
async def test_indicacao_invalida_vira_erro_amigavel(
    entrada: dict[str, object], trecho: str
) -> None:
    amb = await criar_ambiente()
    await _com_programa(amb)
    r = await amb.rodar("registrar_indicacao", entrada, EstadoAtendimento())
    assert r.erro is True
    assert trecho in r.conteudo["erro"]
    assert r.estado.indicacoes == ()


async def test_indicacao_nao_chama_nenhum_canal() -> None:
    """A ferramenta so conhece o ContextoFerramentas: sem canal, nada sai para o indicado."""
    campos = set(ContextoFerramentas.__dataclass_fields__)
    assert not {"canal", "canais", "enviar_mensagem"} & campos
