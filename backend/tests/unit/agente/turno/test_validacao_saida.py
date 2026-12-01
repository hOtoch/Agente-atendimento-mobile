"""Gancho `validacao_saida`: monta o contexto da rodada e grava `saida_corrigida`."""

from __future__ import annotations

from datetime import UTC, date, datetime
from typing import Any
from uuid import uuid4

from app.adapters.outbound.llm.fake import RespostaRoteirizada
from app.application.agente.estado import EstadoAtendimento
from app.application.agente.texto_resposta import FRASE_NEUTRA, FRASE_PIX_NEUTRA
from app.application.agente.turno import ContextoTurno, validacao_saida
from app.application.config.modelos import PerfilLoja
from tests.unit.application.agente.apoio_processar import (
    COMPRA_HOJE_12X,
    INTERESSE_16,
    USADO_EXEMPLO,
    chamada,
    criar_cenario,
    texto,
)

CHAVE = "pix@lojademo.exemplo"

_PERFIL = PerfilLoja(
    nome_exibicao="Loja",
    tom_de_voz="amigavel",
    endereco="Rua A, 1",
    horarios={},
    whatsapp_contato="5511999990000",
)


def _ctx() -> ContextoTurno:
    return ContextoTurno(
        loja_id=uuid4(),
        lead_id=uuid4(),
        conversa_id=uuid4(),
        perfil=_PERFIL,
        textos=("oi",),
        hoje=date(2026, 11, 20),
        agora=datetime(2026, 11, 20, tzinfo=UTC),
    )


def _cores(n: int) -> dict[str, Any]:
    cores = ["Preto", "Branco", "Azul", "Rosa", "Verde", "Roxo"][:n]
    return {
        "nome": "consultar_estoque",
        "entrada": {},
        "saida": {
            "status": "ok",
            "etapa": "cores",
            "capacidade": "128GB",
            "cores": [{"cor": c, "condicao": "novo", "unidades": 1} for c in cores],
        },
        "erro": False,
        "latencia_ms": None,
    }


# --- gancho direto ------------------------------------------------------------------------


async def test_sem_nada_a_corrigir_devolve_o_texto_e_nenhum_evento() -> None:
    saida = await validacao_saida.processar(_ctx(), EstadoAtendimento(), "Oi! Tudo bem?", ())
    assert saida.texto == "Oi! Tudo bem?"
    assert saida.eventos == ()


async def test_qual_delas_depois_de_consulta_com_6_cores_lista_ate_3() -> None:
    saida = await validacao_saida.processar(
        _ctx(), EstadoAtendimento(), "Qual delas você prefere?", (_cores(6),)
    )
    assert "• Preto" in saida.texto and "• Branco" in saida.texto and "• Azul" in saida.texto
    assert "Rosa" not in saida.texto
    assert saida.texto.endswith("Qual delas você prefere?")
    assert saida.eventos == (("saida_corrigida", {"tipo": "escolha_sem_opcoes"}),)


async def test_cores_ja_listadas_no_texto_nao_mudam() -> None:
    t = "Temos preto, branco e azul. Qual delas você prefere?"
    saida = await validacao_saida.processar(_ctx(), EstadoAtendimento(), t, (_cores(3),))
    assert saida.texto == t and saida.eventos == ()


async def test_opcoes_de_ferramenta_com_erro_ou_antiga_demais_nao_valem() -> None:
    erro = {**_cores(6), "erro": True}
    saida = await validacao_saida.processar(
        _ctx(), EstadoAtendimento(), "Qual delas você prefere?", (erro,)
    )
    assert saida.texto == "Qual delas você prefere?"


async def test_opcoes_de_estoque_com_modelo_capacidade_e_cor() -> None:
    opcoes = {
        "nome": "consultar_estoque",
        "entrada": {},
        "saida": {
            "status": "ok",
            "etapa": "opcoes",
            "opcoes": [
                {"sku": "A", "modelo": "iPhone 16", "capacidade": "128GB", "cor": "Preto",
                 "condicao": "seminovo", "bateria_pct": 91},
                {"sku": "B", "modelo": "iPhone 16", "capacidade": "128GB", "cor": "Preto",
                 "condicao": "novo"},
            ],
        },
        "erro": False,
        "latencia_ms": None,
    }  # fmt: skip
    saida = await validacao_saida.processar(
        _ctx(), EstadoAtendimento(), "Qual você quer?", (opcoes,)
    )
    assert "seminovo" in saida.texto and "91%" in saida.texto
    assert saida.texto.count("•") == 2


async def test_termo_proibido_e_trocado_e_grava_evento() -> None:
    saida = await validacao_saida.processar(
        _ctx(), EstadoAtendimento(), "Esse aparelho está sem percentual cadastrado.", ()
    )
    assert saida.texto == FRASE_NEUTRA
    assert saida.eventos == (("saida_corrigida", {"tipo": "termo_proibido"}),)


async def test_chave_do_acordo_do_estado_e_barrada_em_outra_saida() -> None:
    estado = EstadoAtendimento(
        acordo={"informado": {"chave_pix": {"tipo": "email", "chave": CHAVE, "favorecido": "X"}}}
    )
    saida = await validacao_saida.processar(
        _ctx(), estado, f"Reenviando a chave: {CHAVE}. Obrigado!", ()
    )
    assert CHAVE not in saida.texto
    assert saida.texto == f"{FRASE_PIX_NEUTRA} Obrigado!"
    assert saida.eventos == (("saida_corrigida", {"tipo": "chave_pix"}),)


# --- orquestrador com FakeLLM ---------------------------------------------------------------


async def test_orquestrador_escolha_sem_opcoes_lista_as_capacidades_e_grava_evento() -> None:
    c = await criar_cenario(
        [
            RespostaRoteirizada(
                chamadas=[chamada("t1", "consultar_estoque", {"modelo": "iPhone 16"})]
            ),
            texto("Tenho o iPhone 16 por aqui. Qual delas você prefere?"),
        ]
    )
    await c.turno("quero um iphone 16")
    (resposta,) = c.canal.textos
    assert "• 128GB" in resposta and "• 256GB" in resposta
    assert resposta.endswith("Qual delas você prefere?")
    assert "saida_corrigida" in c.tipos_de_evento()
    evento = next(e for e in c.eventos.registrados if e.tipo == "saida_corrigida")
    assert evento.payload == {"tipo": "escolha_sem_opcoes"}
    # o que o cliente viu e o que fica na transcricao e o texto corrigido
    historico = await c.transcricao.listar(c.conversa_id)
    assert "• 128GB" in str(historico[-1].blocos[0])


async def test_orquestrador_erro_interno_nao_chega_ao_cliente() -> None:
    c = await criar_cenario([texto("Ocorreu um erro interno. Quer ver outro modelo?")])
    await c.turno("oi")
    assert c.canal.textos == [f"{FRASE_NEUTRA} Quer ver outro modelo?"]
    assert "saida_corrigida" in c.tipos_de_evento()


async def test_orquestrador_chave_pix_antes_do_acordo_e_barrada() -> None:
    c = await criar_cenario([texto(f"Pode pagar agora na chave Pix {CHAVE}, combinado?")])
    await c.turno("quero pagar")
    (resposta,) = c.canal.textos
    assert CHAVE not in resposta
    assert resposta == f"{FRASE_PIX_NEUTRA}"
    evento = next(e for e in c.eventos.registrados if e.tipo == "saida_corrigida")
    assert evento.payload == {"tipo": "chave_pix"}


RETIRADA = {
    "modo": "loja",
    "data": "2026-11-21",
    "hora": "10:00",
    "periodo": None,
    "endereco_entrega": None,
    "sem_data": False,
}


async def test_orquestrador_fechamento_no_pix_leva_a_chave() -> None:
    pix = {**COMPRA_HOJE_12X, "tipo_pagamento": "pix", "parcelas": None, "bandeira": None}
    c = await criar_cenario(
        [
            RespostaRoteirizada(
                chamadas=[
                    chamada("t1", "registrar_interesse", INTERESSE_16),
                    chamada("t2", "consultar_estoque", INTERESSE_16),
                    chamada("t3", "registrar_usado", USADO_EXEMPLO),
                    chamada("t4", "registrar_compra", pix),
                    chamada("t5", "calcular_proposta"),
                ]
            ),
            texto("Aqui está a proposta."),
            RespostaRoteirizada(chamadas=[chamada("t6", "confirmar_pedido")]),
            RespostaRoteirizada(chamadas=[chamada("t6a", "agendar_retirada", RETIRADA)]),
            RespostaRoteirizada(chamadas=[chamada("t7", "fechar_acordo")]),
            RespostaRoteirizada(
                chamadas=[chamada("t8", "chamar_vendedor", {"motivo": "acordo_fechado"})]
            ),
            texto("Fechado!"),
            texto("Cliente fechou no Pix."),  # observacoes do resumo
        ]
    )
    await c.turno("quero o iphone 16, tenho um 13 pra troca, no pix, compro hoje")
    assert CHAVE not in c.canal.textos[0]
    await c.turno("sim, pode fechar")
    fechamento = c.canal.textos[1]
    assert f"Chave: {CHAVE}" in fechamento
    assert "Favorecido:" in fechamento
    assert "saida_corrigida" not in c.tipos_de_evento()


async def test_orquestrador_fechar_acordo_sem_confirmar_pedido_continua_recusando() -> None:
    c = await criar_cenario(
        [
            RespostaRoteirizada(
                chamadas=[
                    chamada("t1", "registrar_interesse", INTERESSE_16),
                    chamada("t2", "consultar_estoque", INTERESSE_16),
                    chamada("t3", "registrar_usado", USADO_EXEMPLO),
                    chamada("t4", "registrar_compra", COMPRA_HOJE_12X),
                    chamada("t5", "calcular_proposta"),
                    chamada("t6", "fechar_acordo"),
                ]
            ),
            texto("Segue a ficha."),
        ]
    )
    await c.turno("quero tudo, compro hoje")
    estado = await c.atendimento.obter(c.loja_id, c.lead_id)
    assert estado.acordo is None
    assert CHAVE not in "".join(c.canal.textos)
