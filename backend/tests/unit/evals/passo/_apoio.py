"""Pecas dos testes do pacote `evals.passo`: um caso pequeno montado em codigo."""

from __future__ import annotations

from dataclasses import replace
from typing import Any

from app.application.agente.estado import EstadoAtendimento
from app.application.agente.transcricao import serializar_mensagem
from app.application.llm import BlocoTexto, ChamadaFerramenta, MensagemLLM, ResultadoFerramenta
from evals.modelos import Cenario, Expectativas
from evals.passo.caso import AmbientePasso, CasoPasso, Gravidade


def historico_com_ferramenta() -> tuple[dict[str, Any], ...]:
    """Uma rodada com ferramenta (consultar_estoque) e a resposta final da IA."""
    mensagens = [
        MensagemLLM("user", [BlocoTexto("quero um iphone 15 de 256gb")]),
        MensagemLLM("system", [BlocoTexto("[estado] nada ainda")]),
        MensagemLLM(
            "assistant",
            [ChamadaFerramenta("toolu_hist_1", "consultar_estoque", {"modelo": "iPhone 15"})],
        ),
        MensagemLLM(
            "user",
            [ResultadoFerramenta("toolu_hist_1", '{"itens": [{"modelo": "iPhone 15"}]}', False)],
        ),
        MensagemLLM("assistant", [BlocoTexto("Tenho o iPhone 15 256GB. Você tem troca?")]),
    ]
    return tuple(serializar_mensagem(m) for m in mensagens)


def caso_basico(**mudancas: Any) -> CasoPasso:
    caso = CasoPasso(
        id="teste_basico",
        titulo="Caso de teste",
        origem="teste:basico#2",
        gravidade=Gravidade.DESEJAVEL,
        ambiente=AmbientePasso(),
        historico=historico_com_ferramenta(),
        estado=EstadoAtendimento().para_dict(),
        entrada=("não tenho troca, pago no pix",),
        checagens=(),
        rubrica=(),
        roteiro_fake=(
            {
                "texto": "Combinado! Quando você quer retirar?",
                "uso": {"modelo": "fake", "entrada": 800, "saida": 60, "cache_leitura": 1500},
            },
        ),
    )
    return replace(caso, **mudancas)


def cenario_so_oi() -> Cenario:
    """Uma conversa minima para os testes do runner real da fumaca: o "oi" so recebe a abertura do
    codigo (spec 056, sem LLM); a IA responde a segunda fala (fixa, para o cliente simulado)."""
    return Cenario(
        id="so_oi",
        titulo="Só 'oi'",
        persona="Cliente que só cumprimenta e espera.",
        objetivo="Mandar só 'oi' e ver o que acontece.",
        roteiro=("oi", "quero um iphone 15"),
        falas_fixas={1: "quero um iphone 15"},
        expectativas=Expectativas(),
    )
