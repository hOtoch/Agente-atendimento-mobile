"""Nome antes de qualquer valor (spec 048, EQ-344).

Caso de 2026-12-15 (eval, "Compra so daqui a 20 dias"): o cliente disse que so compra em 20 dias, a
IA passou o preco sem saber o nome dele. A ordem agora e: aparelho escolhido, a IA pergunta o nome
(uma vez) e so entao qualquer valor (preco, proposta, troca, sugestoes com preco, desconto,
concorrente, desconto da oportunidade unica). Se o cliente nao disser o nome, os valores liberam na
mensagem seguinte; o nome do perfil do WhatsApp ou dito pelo cliente nunca segura nada.
"""

from __future__ import annotations

import json
from dataclasses import replace
from datetime import timedelta
from typing import Any

import pytest

from app.application.agente.estado import EstadoAtendimento
from app.application.agente.ferramentas import ResultadoFerramenta
from app.domain.estoque import Condicao

from .apoio_ferramentas import (
    COMPRA_HOJE_12X,
    HOJE,
    INTERESSE_16,
    USADO_EXEMPLO,
    Ambiente,
    criar_ambiente,
    item,
    na_rodada,
)

VAZIO = EstadoAtendimento()
PERGUNTA_NOME = "Como posso te chamar?"
ITEM_OPCAO_UNICA = item("N15-256-AZUL", "iPhone 15", 256, "Azul", 5000, qtd=1)


def _sem_nome(estado: EstadoAtendimento, **mudancas: Any) -> EstadoAtendimento:
    """O mesmo atendimento, mas sem o nome e sem o pedido do nome."""
    return replace(estado, nome_cliente=None, nome_pedido_na_mensagem=None, **mudancas)


async def _ficha_completa(amb: Ambiente) -> EstadoAtendimento:
    """Ficha completa, proposta feita e preco mostrado: tudo o que libera um valor, menos o nome
    (que e retirado depois)."""
    estado, _ = await amb.seq(
        replace(VAZIO, nome_cliente="Ana"),
        ("registrar_interesse", INTERESSE_16),
        ("consultar_estoque", INTERESSE_16),
        ("registrar_usado", USADO_EXEMPLO),
        ("registrar_compra", COMPRA_HOJE_12X),
        ("consultar_preco", {"modelo": "iPhone 16", "capacidade": "128GB", "condicao": None}),
        ("calcular_proposta", {}),
    )
    assert estado.preco_mostrado is not None
    return _sem_nome(estado)


def _json(conteudo: dict[str, Any]) -> str:
    return json.dumps(conteudo, ensure_ascii=False)


def _bloqueio_do_nome(r: ResultadoFerramenta, estado: EstadoAtendimento) -> None:
    assert not r.erro, r.conteudo
    assert r.conteudo == {
        "status": "bloqueado_nome",
        "proxima_pergunta": PERGUNTA_NOME,
        "mensagem": "Antes de passar valores, pergunte como pode chamar o cliente (uma vez só).",
    }
    assert "R$" not in _json(r.conteudo)
    assert r.estado.nome_pedido_na_mensagem == estado.mensagens_cliente


# --- uma por ferramenta de valor -----------------------------------------------------------


async def test_consultar_preco_bloqueia_sem_nome() -> None:
    """O caso de 2026-12-15: ficha pronta para o preco, nome desconhecido e nunca pedido."""
    amb = await criar_ambiente()
    estado = await _ficha_completa(amb)
    entrada = {"modelo": "iPhone 16", "capacidade": "128GB", "condicao": None}
    r = await amb.rodar("consultar_preco", entrada, estado)
    _bloqueio_do_nome(r, estado)
    assert r.estado.preco_mostrado == estado.preco_mostrado  # nada novo foi mostrado


async def test_calcular_proposta_bloqueia_sem_nome() -> None:
    amb = await criar_ambiente()
    estado = await _ficha_completa(amb)
    r = await amb.rodar("calcular_proposta", {}, estado)
    _bloqueio_do_nome(r, estado)
    assert r.estado.ultima_proposta == estado.ultima_proposta


async def test_liberar_desconto_bloqueia_sem_nome() -> None:
    amb = await criar_ambiente()
    estado = await _ficha_completa(amb)
    entrada = {"pedido": "mais_desconto", "motivo": "pediu desconto"}
    r = await na_rodada(amb, "r2").rodar("liberar_desconto", entrada, estado)
    _bloqueio_do_nome(r, estado)
    assert r.estado.desconto == estado.desconto  # nenhum degrau foi dado


async def test_liberar_desconto_sem_preco_mostrado_anota_o_pedido_e_pede_o_nome() -> None:
    amb = await criar_ambiente()
    entrada = {"pedido": "mais_desconto", "motivo": "pediu desconto"}
    r = await na_rodada(amb, "r2").rodar("liberar_desconto", entrada, VAZIO)
    _bloqueio_do_nome(r, VAZIO)
    assert r.estado.desconto_pedido_antes is True  # a primeira ficha ainda traz o degrau


async def test_liberar_desconto_de_brinde_nao_trava_por_causa_do_nome() -> None:
    """Brinde nao leva valor nenhum: so anota."""
    amb = await criar_ambiente()
    estado = await _ficha_completa(amb)
    entrada = {"pedido": "brinde_ou_beneficio", "motivo": "quer uma capinha"}
    r = await na_rodada(amb, "r2").rodar("liberar_desconto", entrada, estado)
    assert r.conteudo["status"] == "ok"
    assert r.estado.brindes_pedidos == ("quer uma capinha",)


async def test_comparar_concorrente_bloqueia_sem_nome() -> None:
    amb = await criar_ambiente()
    estado = replace(VAZIO, preco_mostrado={"sku": "IP16-128-PRETO", "preco_pix": "4830.00"})
    entrada = {"valor": "4500", "forma": "pix"}
    r = await na_rodada(amb, "r2", "na outra loja ta mais barato").rodar(
        "comparar_concorrente", entrada, estado
    )
    _bloqueio_do_nome(r, estado)


async def test_recomendar_aparelho_lista_sem_preco() -> None:
    amb = await criar_ambiente()
    entrada = {"orcamento_max": "R$ 5.000", "uso": "fotos"}
    r = await amb.rodar("recomendar_aparelho", entrada, VAZIO)
    assert not r.erro, r.conteudo
    c = r.conteudo
    assert c["status"] == "ok" and c["principal"]["sku"]
    textos = _json({k: v for k, v in c.items() if k != "orcamento_max"})
    # nenhum preco do estoque, nenhuma diferenca: so o orcamento que o proprio cliente disse
    assert "preco_pix" not in textos and "diferenca" not in textos
    assert "R$" not in textos.replace("R$ 5.000", "")
    assert "à vista" not in c["texto_pronto"] and "por *R$" not in c["texto_pronto"]
    assert c["principal"]["modelo"] in c["texto_pronto"]
    assert r.estado.nome_pedido_na_mensagem is None  # a pergunta do nome vem no aparelho escolhido


async def test_recomendar_aparelho_sugestao_de_entrada_sem_preco() -> None:
    amb = await criar_ambiente()
    estado = replace(VAZIO, perguntas_anteriores=("orcamento",))
    r = await amb.rodar("recomendar_aparelho", {"orcamento_max": None, "uso": None}, estado)
    assert not r.erro, r.conteudo
    c = r.conteudo
    assert c["status"] == "sugestao_de_entrada"
    assert "R$" not in _json(c) and "preco_pix" not in _json(c)
    assert len([linha for linha in c["texto_pronto"].split("\n") if linha.startswith("• ")]) == 3


async def test_registrar_usado_sem_estimativa_da_troca() -> None:
    amb = await criar_ambiente()
    estado = await _ficha_completa(amb)
    # a troca ainda sem avaliacao fechada: o usado vai ser registrado de novo
    estado = replace(estado, ficha=estado.ficha.com_usado(bateria_pct=None))
    r = await amb.rodar("registrar_usado", USADO_EXEMPLO, estado)
    assert not r.erro, r.conteudo
    assert "estimativa_troca" not in r.conteudo
    assert r.estado.ficha.usado.bateria_pct == 79  # o registro em si segue


async def test_registrar_usado_com_o_nome_traz_a_estimativa() -> None:
    amb = await criar_ambiente()
    estado = await _ficha_completa(amb)
    estado = replace(estado, nome_cliente="Ana", ficha=estado.ficha.com_usado(bateria_pct=None))
    r = await amb.rodar("registrar_usado", USADO_EXEMPLO, estado)
    assert "estimativa_troca" in r.conteudo


async def test_registrar_compra_sem_o_valor_do_desconto_da_oportunidade() -> None:
    """A data de mais de 14 dias ativa o desconto da oportunidade unica: o valor e um valor, e fica
    para depois do nome."""
    amb = await criar_ambiente()
    amb.ctx = replace(amb.ctx, fala_do_cliente="so compro daqui a 20 dias")
    entrada = {"data_prevista": (HOJE + timedelta(days=20)).isoformat()}
    sem_nome = await amb.rodar("registrar_compra", entrada, VAZIO)
    assert not sem_nome.erro, sem_nome.conteudo
    assert "desconto_oportunidade" not in sem_nome.conteudo
    assert "mensagem_desconto" not in sem_nome.conteudo
    assert "R$" not in _json(sem_nome.conteudo)
    assert sem_nome.estado.ficha.data_prevista_compra == HOJE + timedelta(days=20)
    com_nome = await amb.rodar("registrar_compra", entrada, replace(VAZIO, nome_cliente="Ana"))
    assert com_nome.conteudo["desconto_oportunidade"]["valor"]


# --- o nome pedido e ignorado, o nome conhecido -----------------------------------------------


async def test_nome_pedido_e_ignorado_libera_na_mensagem_seguinte() -> None:
    """Pediu o nome na mensagem N: na N+1, sem o nome, os valores saem e o nome nao e pedido de
    novo (so uma vez)."""
    amb = await criar_ambiente()
    estado = await _ficha_completa(amb)
    entrada = {"modelo": "iPhone 16", "capacidade": "128GB", "condicao": None}
    pediu = await amb.rodar("consultar_preco", entrada, replace(estado, mensagens_cliente=4))
    assert pediu.conteudo["status"] == "bloqueado_nome"
    assert pediu.estado.nome_pedido_na_mensagem == 4
    # no mesmo turno ainda nao libera (a IA pode ter chamado a ferramenta duas vezes)
    de_novo = await amb.rodar("consultar_preco", entrada, pediu.estado)
    assert de_novo.conteudo["status"] == "bloqueado_nome"
    assert de_novo.estado.nome_pedido_na_mensagem == 4  # nao e pedido de novo
    # a mensagem seguinte do cliente nao traz o nome: o preco sai
    seguinte = await amb.rodar(
        "consultar_preco", entrada, replace(pediu.estado, mensagens_cliente=5)
    )
    assert seguinte.conteudo.get("status") != "bloqueado_nome"
    assert "preco_pix" in _json(seguinte.conteudo) or "R$" in _json(seguinte.conteudo)
    proposta = await amb.rodar("calcular_proposta", {}, replace(pediu.estado, mensagens_cliente=5))
    assert proposta.conteudo.get("status") != "bloqueado_nome"
    assert "mensagem_ao_cliente" in proposta.conteudo


async def test_nome_do_perfil_nao_trava() -> None:
    """O gancho `registro` grava o nome do perfil do WhatsApp em `nome_cliente`: nada e segurado."""
    amb = await criar_ambiente()
    estado = replace(await _ficha_completa(amb), nome_cliente="Murillo")
    r = await amb.rodar("calcular_proposta", {}, estado)
    assert r.conteudo.get("status") != "bloqueado_nome"
    assert "mensagem_ao_cliente" in r.conteudo
    assert r.estado.nome_pedido_na_mensagem is None


async def test_nome_dito_nao_trava() -> None:
    """O cliente diz o nome (`registrar_cliente`) e o valor sai na mesma conversa."""
    amb = await criar_ambiente()
    estado = await _ficha_completa(amb)
    bloqueado = await amb.rodar("calcular_proposta", {}, estado)
    assert bloqueado.conteudo["status"] == "bloqueado_nome"
    r1 = await amb.rodar("registrar_cliente", {"nome": "Ricardo"}, bloqueado.estado)
    assert not r1.erro, r1.conteudo
    assert r1.estado.nome_cliente == "Ricardo"
    r = await amb.rodar("calcular_proposta", {}, r1.estado)
    assert "mensagem_ao_cliente" in r.conteudo


async def test_estado_antigo_com_nome_perguntado() -> None:
    """Conversa antiga (`nome_perguntado=True`): vale como pedido no turno 0, e os valores liberam
    na proxima mensagem do cliente."""
    amb = await criar_ambiente()
    estado = await _ficha_completa(amb)
    dados = {**estado.para_dict(), "nome_perguntado": True}
    dados.pop("nome_pedido_na_mensagem")
    antigo = EstadoAtendimento.de_dict(dados)
    assert antigo.nome_pedido_na_mensagem == 0
    r = await amb.rodar("calcular_proposta", {}, replace(antigo, mensagens_cliente=1))
    assert "mensagem_ao_cliente" in r.conteudo
    # sem nenhuma mensagem do cliente depois, nada libera
    seguro = await amb.rodar("calcular_proposta", {}, replace(antigo, mensagens_cliente=0))
    assert seguro.conteudo["status"] == "bloqueado_nome"


# --- as outras travas vem antes ---------------------------------------------------------------


async def test_ficha_incompleta_vem_antes_da_trava_do_nome() -> None:
    amb = await criar_ambiente()
    r = await amb.rodar("calcular_proposta", {}, VAZIO)
    assert r.conteudo["bloqueado"] is True
    assert r.conteudo["pendencias"]
    assert r.conteudo.get("status") != "bloqueado_nome"
    assert r.estado.nome_pedido_na_mensagem is None


async def test_preco_sem_a_data_continua_pedindo_a_data() -> None:
    amb = await criar_ambiente()
    estado, _ = await amb.seq(
        VAZIO,
        ("registrar_interesse", INTERESSE_16),
        ("consultar_estoque", INTERESSE_16),
    )
    entrada = {"modelo": "iPhone 16", "capacidade": "128GB", "condicao": None}
    r = await amb.rodar("consultar_preco", entrada, estado)
    assert r.conteudo["bloqueado"] is True and r.conteudo["faltam"] == ["data"]
    # o aparelho confirmado ja pediu o nome; a trava da data nao o grava de novo
    assert r.estado.nome_pedido_na_mensagem == estado.nome_pedido_na_mensagem


async def test_opcao_unica_pendente_vem_antes_da_trava_do_nome() -> None:
    amb = await criar_ambiente([ITEM_OPCAO_UNICA])
    entrada = {"modelo": "iPhone 15", "capacidade": "256GB", "cor": None}
    oferta = await amb.rodar("consultar_estoque", entrada, VAZIO)
    assert oferta.conteudo["etapa"] == "opcao_unica"
    r = await amb.rodar(
        "consultar_preco",
        {"modelo": "iPhone 15", "capacidade": "256GB", "condicao": None},
        oferta.estado,
    )
    assert r.conteudo["faltam"] == ["opcao"]
    assert r.estado.nome_pedido_na_mensagem is None


# --- o aparelho confirmado pede o nome, nao a data ------------------------------------------


async def test_item_confirmado_pede_o_nome_antes_da_data() -> None:
    amb = await criar_ambiente()
    estado = replace(VAZIO, mensagens_cliente=2)
    r = await amb.rodar("confirmar_item", {"sku": "IP16-128-PRETO"}, estado)
    assert not r.erro, r.conteudo
    assert r.conteudo["proxima_pergunta"] == PERGUNTA_NOME
    assert r.estado.nome_pedido_na_mensagem == 2
    # nome pedido uma vez: a pergunta seguinte volta a ser a da data
    de_novo = await amb.rodar("confirmar_item", {"sku": "IP16-128-PRETO"}, r.estado)
    assert de_novo.conteudo["proxima_pergunta"] != PERGUNTA_NOME
    assert "compra" in de_novo.conteudo["proxima_pergunta"]


async def test_item_confirmado_com_o_nome_conhecido_pergunta_a_data() -> None:
    amb = await criar_ambiente()
    estado = replace(VAZIO, nome_cliente="Ana", mensagens_cliente=2)
    r = await amb.rodar("confirmar_item", {"sku": "IP16-128-PRETO"}, estado)
    assert "compra" in r.conteudo["proxima_pergunta"]
    assert r.estado.nome_pedido_na_mensagem is None


async def test_confirmacao_automatica_da_busca_pede_o_nome_antes_da_data() -> None:
    """Modelo, capacidade e cor ditos: a `consultar_estoque` confirma o SKU sozinha e a proxima
    pergunta e o nome."""
    amb = await criar_ambiente()
    estado = replace(VAZIO, mensagens_cliente=3)
    r = await amb.rodar("consultar_estoque", INTERESSE_16, estado)
    assert not r.erro, r.conteudo
    assert r.conteudo["sku_confirmado"] == "IP16-128-PRETO"
    assert r.conteudo["proxima_pergunta"] == PERGUNTA_NOME
    assert r.estado.nome_pedido_na_mensagem == 3


async def test_confirmacao_automatica_com_o_nome_conhecido_nao_pede_o_nome() -> None:
    amb = await criar_ambiente()
    estado = replace(VAZIO, nome_cliente="Ana")
    r = await amb.rodar("consultar_estoque", INTERESSE_16, estado)
    assert r.conteudo["sku_confirmado"] == "IP16-128-PRETO"
    assert r.conteudo.get("proxima_pergunta") != PERGUNTA_NOME
    assert r.estado.nome_pedido_na_mensagem is None


async def test_opcao_unica_aceita_pede_o_nome_em_vez_da_data() -> None:
    amb = await criar_ambiente([ITEM_OPCAO_UNICA])
    entrada = {"modelo": "iPhone 15", "capacidade": "256GB", "cor": None}
    oferta = await amb.rodar("consultar_estoque", entrada, replace(VAZIO, mensagens_cliente=1))
    assert oferta.conteudo["etapa"] == "opcao_unica"
    assert oferta.estado.nome_pedido_na_mensagem is None  # a pergunta e a da opcao
    r = await amb.rodar(
        "confirmar_item", {"sku": "N15-256-AZUL"}, replace(oferta.estado, mensagens_cliente=2)
    )
    assert r.conteudo["proxima_pergunta"] == PERGUNTA_NOME
    assert r.estado.nome_pedido_na_mensagem == 2


@pytest.mark.parametrize("condicao", [Condicao.NOVO, Condicao.SEMINOVO])
async def test_a_trava_vale_para_novo_e_seminovo(condicao: Condicao) -> None:
    amb = await criar_ambiente(
        [
            item(
                "IPX",
                "iPhone 13",
                128,
                "Azul",
                2399,
                qtd=1,
                condicao=condicao,
                bateria=90 if condicao is Condicao.SEMINOVO else None,
            )
        ]
    )
    estado, _ = await amb.seq(
        replace(VAZIO, nome_cliente="Ana"),
        ("registrar_interesse", {"modelo": "iPhone 13", "capacidade": "128GB", "cor": "Azul"}),
        ("consultar_estoque", {"modelo": "iPhone 13", "capacidade": "128GB", "cor": "Azul"}),
        ("registrar_usado", {**USADO_EXEMPLO, "tem_troca": False}),
        ("registrar_compra", COMPRA_HOJE_12X),
    )
    r = await amb.rodar("calcular_proposta", {}, _sem_nome(estado))
    assert r.conteudo["status"] == "bloqueado_nome"
