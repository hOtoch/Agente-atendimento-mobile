"""Os casos do eval de passo depois da abertura fixa (spec 056, EQ-436).

Com a abertura, a 1a resposta de uma conversa sem nome nao chama a IA: sai o texto do codigo. Um
caso de passo com historico vazio e sem nome mediria a abertura, nao a IA. Aqui se fixa que so o
caso da abertura e os de parada (o gancho do pedido de atendente vence a abertura) ficam assim, e
que o caso do "preto" (2026-12-17) traz o ponto certo da conversa.
"""

from __future__ import annotations

from app.adapters.outbound.llm.fake import FakeLLM
from app.application.agente.estado import EstadoAtendimento
from evals.passo.caso import CasoPasso, carregar_casos
from evals.passo.executor import executar_passo, llm_falso

PRIMEIRA_SEM_NOME_PERMITIDOS = {
    "abertura_sem_nome_t1",  # o caso da propria abertura
    "roteiro_10_pedido_humano_t1",  # parada pelo gancho (pedido de atendente): vence a abertura
}


def _por_id(id_: str) -> CasoPasso:
    return next(c for c in carregar_casos() if c.id == id_)


def _sem_nome(caso: CasoPasso) -> bool:
    return not (caso.estado.get("nome_cliente") or "").strip()


def test_primeira_resposta_sem_nome_so_no_caso_da_abertura_e_no_de_parada() -> None:
    primeiras_sem_nome = {
        c.id
        for c in carregar_casos()
        if not c.historico
        and not (c.estado.get("ultima_resposta_ia") or "").strip()
        and _sem_nome(c)
    }
    assert primeiras_sem_nome == PRIMEIRA_SEM_NOME_PERMITIDOS


async def test_abertura_sem_nome_nao_chama_a_ia() -> None:
    caso = _por_id("abertura_sem_nome_t1")
    llm = FakeLLM([])  # qualquer chamada estoura: o roteiro esta vazio
    r = await executar_passo(caso, llm)
    assert r.erro is None and llm.chamadas == []
    assert all(c.passou for c in r.checagens)
    (texto,) = [m.texto for m in r.turno.mensagens_agente]
    assert texto.startswith("Boa tarde!") and texto.endswith("Como posso te chamar?")


async def test_caso_com_nome_manda_a_abertura_antes_e_a_ia_responde_depois() -> None:
    caso = _por_id("roteiro_09_fora_de_estoque_t1")
    r = await executar_passo(caso, llm_falso(caso))
    assert r.erro is None
    abertura, resposta = [m.texto for m in r.turno.mensagens_agente]
    assert abertura.startswith("Bom dia, Ana!") and "Meu nome é" in abertura
    assert "Meu nome é" not in resposta and not resposta.lower().startswith(("oi", "olá"))


def test_caso_do_preto_chega_ao_turno_certo_da_conversa() -> None:
    caso = _por_id("real_2026_12_17_preto_t4")
    estado = EstadoAtendimento.de_dict(dict(caso.estado))
    assert caso.entrada == ("preto",)
    assert estado.nome_cliente and estado.nome_perguntado
    assert {str(v) for v in estado.valores_ditos} == {"5984.05", "593.10"}
    assert (estado.ultima_resposta_ia or "").endswith("preto ou Mist Blue?")
    assert estado.ficha.data_prevista_compra is not None
    assert estado.ficha.interesse.cor is None
    abertura = caso.historico[1]["blocos"][0]["texto"]
    assert abertura.startswith("Boa tarde!") and abertura.endswith("Como posso te chamar?")


async def test_caso_do_preto_passa_no_modo_falso() -> None:
    caso = _por_id("real_2026_12_17_preto_t4")
    r = await executar_passo(caso, llm_falso(caso))
    assert r.erro is None
    assert all(c.passou for c in r.checagens if c.aplicavel), [
        c.motivo for c in r.checagens if not c.passou
    ]


async def test_caso_da_abertura_t2_entrega_o_pedido_da_primeira_mensagem_a_ia() -> None:
    """Caso real de 2026-12-17 (EQ-435): depois da abertura sem LLM, "sou o hugo" chegava a IA como
    se a conversa estivesse comecando; agora a mensagem de estado traz o pedido da 1a mensagem."""
    caso = _por_id("real_2026_12_17_abertura_t2")
    estado = EstadoAtendimento.de_dict(dict(caso.estado))
    assert estado.pedido_antes_do_nome == "boa noite, quanto ta o iphone 17 pro max?"
    llm = llm_falso(caso)
    r = await executar_passo(caso, llm)
    assert r.erro is None
    assert all(c.passou for c in r.checagens if c.aplicavel), [
        c.motivo for c in r.checagens if not c.passou
    ]
    estado_msg = "\n".join(
        b.texto
        for m in llm.chamadas[0].mensagens
        if m.papel == "system"
        for b in m.blocos
        if hasattr(b, "texto")
    )
    assert "início da conversa" not in estado_msg
    assert "ele já escreveu: «boa noite, quanto ta o iphone 17 pro max?»" in estado_msg
