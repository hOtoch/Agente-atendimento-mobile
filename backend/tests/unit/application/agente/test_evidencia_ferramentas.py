"""O codigo so grava na ficha o que o cliente disse (teste manual do dono, 2026-12-01).

A IA gravou troca sem o cliente falar nada ("quero o cinza") e perguntou o modelo do usado. Aqui
`registrar_usado(tem_troca=true)` e `registrar_compra` exigem prova: o cliente citou o assunto ou
a IA acabou de perguntar sobre ele. Sem prova o campo fica nulo e vira pergunta.
"""

from __future__ import annotations

from dataclasses import replace

from app.application.agente.estado import EstadoAtendimento
from app.domain.ficha import TipoPagamento
from app.domain.proximo_passo import Passo

from .apoio_ferramentas import HOJE, Ambiente, criar_ambiente

VAZIO = EstadoAtendimento()
TROCA_12 = {"tem_troca": True, "modelo": "iPhone 12", "capacidade": "128GB"}


def _fala(amb: Ambiente, fala: str) -> Ambiente:
    return replace(amb, ctx=replace(amb.ctx, fala_do_cliente=fala))


# --- troca "sim" -------------------------------------------------------------------------------


async def test_troca_sem_o_cliente_falar_e_recusada() -> None:
    amb = _fala(await criar_ambiente(), "quero o cinza")
    r = await amb.rodar("registrar_usado", TROCA_12, VAZIO)
    assert r.erro
    assert "não presuma" in r.conteudo["erro"]
    assert "proxima_pergunta" not in r.conteudo  # a pergunta da troca e do objetivo (spec 052)
    assert r.estado.ficha.tem_troca is None


async def test_troca_citada_pelo_cliente_e_gravada() -> None:
    amb = _fala(await criar_ambiente(), "tenho um iphone 12 pra dar na troca")
    r = await amb.rodar("registrar_usado", TROCA_12, VAZIO)
    assert not r.erro, r.conteudo
    assert r.estado.ficha.tem_troca is True


async def test_sim_depois_da_pergunta_da_troca_vale() -> None:
    amb = _fala(await criar_ambiente(), "sim, um 12 de 128")
    r = await amb.rodar("registrar_usado", TROCA_12, replace(VAZIO, troca_perguntada=True))
    assert not r.erro, r.conteudo
    assert r.estado.ficha.tem_troca is True


async def test_checklist_do_usado_continua_depois_da_troca_registrada() -> None:
    """Com a troca ja na ficha, "tela ok" completa o checklist sem falar de troca de novo."""
    amb = _fala(await criar_ambiente(), "tá tudo certo, sem trincado")
    estado = replace(VAZIO, ficha=VAZIO.ficha.com(tem_troca=True))
    r = await amb.rodar("registrar_usado", {"tem_troca": True, "tela_danificada": False}, estado)
    assert not r.erro, r.conteudo


# --- registrar_compra ---------------------------------------------------------------------------


async def test_compra_sem_prova_nao_grava_e_devolve_o_passo() -> None:
    amb = _fala(await criar_ambiente(), "quero o cinza")
    entrada = {"data_prevista": HOJE.isoformat(), "tipo_pagamento": "pix"}
    r = await amb.rodar("registrar_compra", entrada, VAZIO)
    assert not r.erro, r.conteudo
    ficha = r.estado.ficha
    assert ficha.data_prevista_compra is None and ficha.pagamento.tipo is None
    assert set(r.conteudo["nao_registrado"]) == {"data prevista da compra", "forma de pagamento"}
    assert "não presuma" in r.conteudo["instrucao"].lower()
    assert "proxima_pergunta" not in r.conteudo
    assert r.passo is not None and r.passo.passo is Passo.DATA


async def test_compra_grava_so_o_que_o_cliente_disse() -> None:
    amb = _fala(await criar_ambiente(), "compro hoje")
    entrada = {"data_prevista": HOJE.isoformat(), "tipo_pagamento": "pix"}
    r = await amb.rodar("registrar_compra", entrada, VAZIO)
    ficha = r.estado.ficha
    assert ficha.data_prevista_compra == HOJE
    assert ficha.pagamento.tipo is None
    assert r.conteudo["nao_registrado"] == ["forma de pagamento"]


async def test_resposta_a_pergunta_da_ia_vale_como_prova() -> None:
    """A IA perguntou a bandeira; "a da minha esposa" nao cita a bandeira, mas responde."""
    amb = _fala(await criar_ambiente(), "mastercard")
    r = await amb.rodar("registrar_compra", {"bandeira": "Mastercard"}, VAZIO)
    assert r.estado.ficha.pagamento.bandeira is not None
    amb = _fala(await criar_ambiente(), "pode ser hoje à tarde")
    perguntou = replace(VAZIO, assuntos_perguntados=("data",))
    r = await amb.rodar("registrar_compra", {"data_prevista": HOJE.isoformat()}, perguntou)
    assert r.estado.ficha.data_prevista_compra == HOJE
    amb = _fala(await criar_ambiente(), "10")
    perguntou = replace(VAZIO, assuntos_perguntados=("parcelas",))
    estado = replace(perguntou, ficha=perguntou.ficha.com_pagamento(tipo=TipoPagamento.CREDITO))
    r = await amb.rodar("registrar_compra", {"parcelas": 10}, estado)
    assert r.estado.ficha.pagamento.parcelas == 10


async def test_compra_que_repete_o_que_ja_esta_na_ficha_nao_precisa_de_prova() -> None:
    amb = _fala(await criar_ambiente(), "ok")
    estado = replace(VAZIO, ficha=VAZIO.ficha.com(data_prevista_compra=HOJE))
    r = await amb.rodar("registrar_compra", {"data_prevista": HOJE.isoformat()}, estado)
    assert "nao_registrado" not in r.conteudo
    assert r.estado.ficha.data_prevista_compra == HOJE


async def test_compra_com_tudo_dito_numa_frase_grava_tudo() -> None:
    amb = _fala(await criar_ambiente(), "compro hoje, 12x no visa")
    entrada = {
        "data_prevista": HOJE.isoformat(),
        "tipo_pagamento": "credito",
        "parcelas": 12,
        "bandeira": "Visa",
    }
    r = await amb.rodar("registrar_compra", entrada, VAZIO)
    assert "nao_registrado" not in r.conteudo
    p = r.estado.ficha.pagamento
    assert p.tipo is TipoPagamento.CREDITO and p.parcelas == 12 and p.bandeira is not None


def test_assuntos_perguntados_sobrevivem_a_serializacao() -> None:
    estado = replace(VAZIO, assuntos_perguntados=("data", "pagamento"))
    assert EstadoAtendimento.de_dict(estado.para_dict()).assuntos_perguntados == (
        "data",
        "pagamento",
    )
