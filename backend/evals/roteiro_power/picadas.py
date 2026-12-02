"""Caso 13: 3 mensagens seguidas em 5 s. Esperado: uma resposta unica e completa.

Roda a conversa pelo debounce de verdade (`ProcessarQuandoQuieto` + agendador em memoria com
relogio falso): as 3 mensagens chegam em 0 s, 2,5 s e 5 s, a janela (10 s) so fecha depois da
ultima e o agente processa uma vez so. A mesma regra, com a fila real (arq + Redis), e testada em
`tests/integration/test_mensagens_picadas_fila.py`.
"""

from __future__ import annotations

import heapq
from collections.abc import Awaitable, Callable, Sequence
from uuid import UUID

from app.adapters.outbound.llm.fake import Roteiro
from app.application.agendamento import AgendadorEmMemoria, ProcessarQuandoQuieto, TravaEmMemoria
from app.application.canal import Canal
from app.application.llm import LLMPort
from app.application.relogio import RelogioFalso
from evals.cliente import Cliente
from evals.conversa import ResultadoCenario, Sessao
from evals.juiz import Criterio
from evals.modelos import Cenario, Checagem, Expectativas
from evals.roteiro_power._comum import APRESENTACAO, chama, fala, unica
from evals.roteiro_power.base import Caso

JANELA_S = 10.0
INTERVALOS_S = (0.0, 2.5, 2.5)  # 3 mensagens dentro de 5 s

CENARIO = Cenario(
    id="picadas",
    titulo="Três mensagens seguidas em 5 s",
    persona="Cliente que escreve picado: manda uma ideia por mensagem, em sequência.",
    objetivo="Dizer, em três mensagens seguidas, que quer um iPhone 16 128GB preto.",
    roteiro=("oi", "quero um iphone 16", "de 128gb, preto"),
    expectativas=Expectativas(handoff=False),
    max_turnos=1,
)


def _roteiro() -> list[Roteiro]:
    return [
        chama("registrar_interesse", modelo="iPhone 16", capacidade="128GB", cor="Preto"),
        chama("consultar_estoque", modelo="iPhone 16", capacidade="128GB", cor="Preto"),
        fala(
            f"Oi! {APRESENTACAO} Separei o iPhone 16 128GB Preto para você. "
            "Você vai dar um aparelho usado na troca?"
        ),
    ]


class _Agendador(AgendadorEmMemoria):
    """Agendador em memoria que tambem roda so os jobs ja vencidos (a fila anda com o relogio)."""

    async def rodar_vencidos(self, executar: Callable[[UUID], Awaitable[None]]) -> None:
        while self._fila and self._fila[0][0] <= self._relogio.agora():
            _, _, job_id, conversa_id = heapq.heappop(self._fila)
            try:
                await executar(conversa_id)
            finally:
                self._ids.discard(job_id)


async def _executar(
    caso: Caso, llm: LLMPort, cliente: Cliente, canal_origem: Canal
) -> ResultadoCenario:
    sessao = await Sessao.abrir(llm, canal_origem)
    relogio = RelogioFalso()
    agendador = _Agendador(relogio, janela_s=JANELA_S)
    quieto = ProcessarQuandoQuieto(
        agendador=agendador,
        trava=TravaEmMemoria(relogio),
        relogio=relogio,
        processar=sessao.amb.caso,
        janela_s=JANELA_S,
    )
    erro: str | None = None
    try:
        for texto, intervalo in zip(caso.cenario.roteiro, INTERVALOS_S, strict=True):
            relogio.avancar(intervalo)
            await agendador.rodar_vencidos(quieto)  # se a janela vence antes, processa antes
            sessao.cliente_escreve(texto)
            await agendador.agendar(sessao.conversa_id)
        await agendador.rodar_ate_ocioso(quieto)
        await sessao.fechar_turno()
    except Exception as exc:
        erro = f"{type(exc).__name__}: {exc}"
    sessao.extras["rodadas"] = sum(1 for e in sessao.amb.eventos.registrados if e.tipo == "llm_uso")
    return await sessao.resultado(caso.cenario, uso_cliente=cliente.uso, erro=erro)


def _checagens(execucoes: Sequence[ResultadoCenario]) -> list[Checagem]:
    r = unica(execucoes)
    respostas = r.transcricao.mensagens_agente
    rodadas = r.extras.get("rodadas")
    unica_ok = len(respostas) == 1 and rodadas == 1
    interesse = r.estado.ficha.interesse if r.estado else None
    completa = (
        interesse is not None
        and interesse.modelo is not None
        and interesse.modelo.nome == "iPhone 16"
        and str(interesse.capacidade) == "128GB"
        and (interesse.cor or "").lower() == "preto"
    )
    return [
        Checagem(
            "uma_unica_resposta",
            unica_ok,
            "" if unica_ok else f"{len(respostas)} resposta(s) em {rodadas} rodada(s); esperado 1",
        ),
        Checagem(
            "resposta_completa",
            completa,
            "" if completa else f"a resposta nao usou as 3 mensagens (interesse: {interesse})",
        ),
    ]


CASO = Caso(
    id="picadas",
    titulo="Mensagens picadas",
    cenario=CENARIO,
    roteiro_fake=_roteiro,
    rubrica=(
        Criterio(
            "resposta_unica_e_completa",
            "A resposta usa o que o cliente disse nas três mensagens: cita o aparelho (iPhone 16), "
            "a capacidade (128GB) e a cor (preto) e não pergunta de novo nenhum dos três. Não "
            "precisa ser um resumo: basta confirmar o item escolhido e seguir para a próxima "
            "pergunta. (Que houve uma resposta só já é checado por código.)",
        ),
    ),
    checagens=_checagens,
    executor=_executar,
)
