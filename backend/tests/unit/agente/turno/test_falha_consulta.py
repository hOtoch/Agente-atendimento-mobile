"""Gancho `falha_consulta` (spec 029, T7): consulta que falhou duas vezes passa ao vendedor.

O executor repete a ferramenta uma vez; falhando de novo, o resultado leva `transferir:
"consulta_falhou"`. O codigo (nao a LLM) marca a transferencia e o cliente recebe a frase do
vendedor, nunca a promessa "ja te confirmo".
"""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, date, datetime
from typing import Any
from uuid import uuid4

from app.application.agente.estado import EstadoAtendimento
from app.application.agente.turno import ContextoTurno, falha_consulta, ganchos_padrao
from app.application.config.modelos import PerfilLoja

FRASE_VENDEDOR = "Vou pedir pro vendedor confirmar isso pra você, ele já te chama."


def _ctx() -> ContextoTurno:
    return ContextoTurno(
        loja_id=uuid4(),
        lead_id=uuid4(),
        conversa_id=uuid4(),
        perfil=PerfilLoja("Loja Demo Celulares", "Lucas", "Rua A, 1", {}, ""),
        textos=("tem o iphone 16?",),
        hoje=date(2026, 12, 12),
        agora=datetime(2026, 12, 12, 15, 0, tzinfo=UTC),
    )


def _falhou() -> dict[str, Any]:
    return {
        "nome": "consultar_estoque",
        "entrada": {},
        "saida": {
            "erro": "resposta pendente",
            "status": "estoque_indisponivel",
            "transferir": "consulta_falhou",
            "mensagem_ao_cliente": FRASE_VENDEDOR,
        },
        "erro": True,
        "latencia_ms": None,
    }


def _ok() -> dict[str, Any]:
    return {"nome": "consultar_estoque", "entrada": {}, "saida": {}, "erro": False}


async def test_com_o_sinal_transfere_com_o_motivo_novo() -> None:
    saida = await falha_consulta.processar(
        _ctx(), EstadoAtendimento(), "ja te confirmo", [_falhou()]
    )
    assert saida.estado is not None
    assert saida.estado.handoff_solicitado
    assert saida.estado.motivo_handoff == "consulta_falhou"
    assert ("handoff", {"motivo": "consulta_falhou"}) in saida.eventos
    assert saida.texto == FRASE_VENDEDOR


async def test_texto_vazio_vira_a_frase_do_vendedor() -> None:
    saida = await falha_consulta.processar(_ctx(), EstadoAtendimento(), "", [_falhou()])
    assert saida.texto == FRASE_VENDEDOR


async def test_a_frase_que_a_ia_ja_escreveu_fica() -> None:
    texto = f"Opa! {FRASE_VENDEDOR}"
    saida = await falha_consulta.processar(_ctx(), EstadoAtendimento(), texto, [_falhou()])
    assert saida.texto == texto
    assert saida.estado is not None and saida.estado.handoff_solicitado


async def test_sem_o_sinal_nao_faz_nada() -> None:
    saida = await falha_consulta.processar(_ctx(), EstadoAtendimento(), "Temos sim!", [_ok()])
    assert saida.texto == "Temos sim!"
    assert saida.estado is None and saida.eventos == ()


async def test_erro_comum_de_ferramenta_nao_transfere() -> None:
    comum = {"nome": "x", "entrada": {}, "saida": {"erro": "falta o modelo"}, "erro": True}
    saida = await falha_consulta.processar(_ctx(), EstadoAtendimento(), "Qual modelo?", [comum])
    assert saida.texto == "Qual modelo?" and saida.estado is None


async def test_conversa_ja_com_o_vendedor_nao_transfere_de_novo() -> None:
    estado = replace(EstadoAtendimento(), handoff_solicitado=True, motivo_handoff="pos_venda")
    saida = await falha_consulta.processar(_ctx(), estado, "texto", [_falhou()])
    assert saida.texto == "texto"
    assert saida.estado is None and saida.eventos == ()


async def test_consulta_que_falhou_e_depois_deu_certo_nao_transfere() -> None:
    saida = await falha_consulta.processar(
        _ctx(), EstadoAtendimento(), "Temos!", [_falhou(), _ok()]
    )
    assert saida.texto == "Temos!" and saida.estado is None


def test_o_gancho_esta_registrado_antes_dos_outros_de_saida() -> None:
    depois = ganchos_padrao().depois
    assert depois[0] is falha_consulta.processar
