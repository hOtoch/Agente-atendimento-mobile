"""Recusa de negocio nao e erro de ferramenta (6a rodada real, 2026-12-01).

O cliente perguntou "se for no Pix tem como?" com a ficha na tela; a IA tentou confirmar o pedido,
o codigo recusou (nao e aceite) e a conversa seguiu certa. A checagem `ferramentas_sem_erro`
reprovava o caso por isso. Agora a trava de proposito (`RecusaDeNegocio`, `recusa: true` no
resultado) vira aviso; erro de verdade (ferramenta desconhecida, entrada invalida) continua
reprovando.
"""

from __future__ import annotations

from dataclasses import replace

from app.application.agente.contexto import ErroFerramenta, RecusaDeNegocio
from app.application.agente.estado import EstadoAtendimento
from app.application.llm import UsoTokens
from evals.conversa import ResultadoCenario
from evals.modelos import ExecucaoFerramenta
from evals.roteiro_power import caso_por_id
from evals.roteiro_power._comum import sem_ferramenta_com_erro
from tests.unit.application.agente.apoio_ferramentas import criar_ambiente
from tests.unit.evals.fixtures import ag, cli, ferr, transcricao


def test_recusa_de_negocio_e_um_erro_de_ferramenta_marcado() -> None:
    exc = RecusaDeNegocio("O cliente ainda não confirmou.", proxima_pergunta="Tudo certo?")
    assert isinstance(exc, ErroFerramenta)
    assert exc.extras == {"recusa": True, "proxima_pergunta": "Tudo certo?"}


async def test_nao_presuma_a_troca_vem_marcado_como_recusa() -> None:
    amb = await criar_ambiente()
    amb = replace(amb, ctx=replace(amb.ctx, fala_do_cliente="quero o cinza"))
    r = await amb.rodar("registrar_usado", {"tem_troca": True}, EstadoAtendimento())
    assert r.erro and r.conteudo["recusa"] is True


async def test_entrada_invalida_continua_sem_a_marca() -> None:
    amb = await criar_ambiente()
    r = await amb.rodar("registrar_usado", {"tem_troca": "talvez"}, EstadoAtendimento())
    assert r.erro and "recusa" not in r.conteudo


def _r(*ferramentas: ExecucaoFerramenta) -> ResultadoCenario:
    return ResultadoCenario(
        cenario=caso_por_id("giria").cenario,
        transcricao=transcricao(cli("oi"), *ferramentas, ag("ok?")),
        checagens=[],
        uso_agente=UsoTokens.vazio(),
        uso_cliente=UsoTokens.vazio(),
        turnos=1,
    )


def test_recusa_de_negocio_nao_reprova_mas_fica_no_motivo() -> None:
    recusa = ferr(
        "confirmar_pedido", {"erro": "O cliente ainda não confirmou.", "recusa": True}, erro=True
    )
    c = sem_ferramenta_com_erro(_r(recusa))
    assert c.passou
    assert "confirmar_pedido" in c.motivo and "recusa" in c.motivo


def test_erro_de_verdade_continua_reprovando() -> None:
    erro = ferr("inventar_preco", {"erro": "ferramenta desconhecida"}, erro=True)
    assert not sem_ferramenta_com_erro(_r(erro)).passou
