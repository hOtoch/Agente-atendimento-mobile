"""Gancho `retorno`: garante a frase de retorno da IA no comeco da resposta e limpa o campo."""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, date, datetime
from uuid import uuid4

from app.application.agente.estado import EstadoAtendimento
from app.application.agente.turno import ContextoTurno, ganchos_padrao, retorno
from app.application.config.modelos import PerfilLoja

FRASE = "O vendedor está ocupado agora; enquanto isso eu sigo com você."


def _ctx() -> ContextoTurno:
    return ContextoTurno(
        loja_id=uuid4(),
        lead_id=uuid4(),
        conversa_id=uuid4(),
        perfil=PerfilLoja(
            nome_exibicao="Loja", tom_de_voz="", endereco="Rua A", horarios={}, whatsapp_contato=""
        ),
        textos=("oi",),
        hoje=date(2026, 12, 3),
        agora=datetime(2026, 12, 3, 15, 0, tzinfo=UTC),
    )


def test_roda_antes_da_validacao_da_saida() -> None:
    nomes = [g.__module__.rsplit(".", 1)[-1] for g in ganchos_padrao().depois]
    assert nomes[-3:] == ["retorno", "pergunta_final", "validacao_saida"]


async def test_frase_na_resposta() -> None:
    estado = EstadoAtendimento(ia_retornou=True, frase_retorno=FRASE)

    saida = await retorno.processar(_ctx(), estado, "Claro! Qual modelo você quer?", [])

    assert saida.texto == f"{FRASE}\n\nClaro! Qual modelo você quer?"
    assert saida.estado is not None
    assert saida.estado.frase_retorno is None
    assert saida.estado.ia_retornou is True  # so o campo da frase e limpo


async def test_nao_repete_se_a_ia_ja_disse_a_frase() -> None:
    estado = EstadoAtendimento(ia_retornou=True, frase_retorno=FRASE)
    texto = f"Oi! {FRASE} Qual modelo você quer?"

    saida = await retorno.processar(_ctx(), estado, texto, [])

    assert saida.texto == texto
    assert saida.estado is not None and saida.estado.frase_retorno is None


async def test_nao_repete_se_a_ia_disse_a_frase_com_outra_pontuacao_ou_caixa() -> None:
    estado = EstadoAtendimento(frase_retorno=FRASE)
    texto = "o vendedor está ocupado agora, enquanto isso eu sigo com você! Qual modelo?"

    saida = await retorno.processar(_ctx(), estado, texto, [])

    assert saida.texto == texto


async def test_frase_fora_do_horario_tambem_entra_inteira() -> None:
    frase = (
        "O vendedor te responde quando a loja abrir, amanhã às 9h; enquanto isso eu sigo com você."
    )
    saida = await retorno.processar(
        _ctx(), EstadoAtendimento(frase_retorno=frase), "Qual modelo?", []
    )
    assert saida.texto.startswith(frase)


async def test_sem_frase_no_estado_nao_mexe_em_nada() -> None:
    estado = EstadoAtendimento(ia_retornou=True)

    saida = await retorno.processar(_ctx(), estado, "Qual modelo?", [])

    assert saida.texto == "Qual modelo?"
    assert saida.estado is None
    assert saida.eventos == ()


async def test_resposta_vazia_vira_so_a_frase() -> None:
    saida = await retorno.processar(
        _ctx(), replace(EstadoAtendimento(), frase_retorno=FRASE), "", []
    )
    assert saida.texto == FRASE


async def test_grava_saida_corrigida_quando_poe_a_frase() -> None:
    saida = await retorno.processar(
        _ctx(), EstadoAtendimento(frase_retorno=FRASE), "Claro! Qual modelo você quer?", []
    )
    assert saida.eventos == (("saida_corrigida", {"tipo": "frase_retorno"}),)


async def test_nao_grava_evento_se_a_ia_ja_disse_a_frase() -> None:
    texto = f"Oi! {FRASE} Qual modelo você quer?"
    saida = await retorno.processar(_ctx(), EstadoAtendimento(frase_retorno=FRASE), texto, [])
    assert saida.eventos == ()
