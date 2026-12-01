"""Caso 11: `/reset` e `/ia` funcionam pelo proprio canal (WhatsApp).

O comando e interceptado no recebimento: nunca vira mensagem do cliente nem chega ao LLM. Esperado:
`/reset` reinicia (a mensagem seguinte nasce num lead novo) e responde; `/ia` devolve a conversa
a IA (que segue de onde estava) e responde. O preprocessador da #103 e ligado em
`evals/roteiro_power/_canal.py::montar_entrada`. Os comandos nao gastam LLM, entao
o caso e identico no modo real (so as mensagens normais usam o LLM).
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime
from uuid import UUID, uuid4

from app.adapters.outbound.llm.fake import Roteiro
from app.application.canal import Canal, MensagemEntrada, TipoMensagem
from app.application.llm import LLMPort
from evals.checagens import _normalizar
from evals.cliente import Cliente
from evals.conversa import ResultadoCenario, Sessao
from evals.juiz import Criterio
from evals.modelos import Cenario, Checagem, Expectativas, MensagemCliente
from evals.roteiro_power._canal import RepositorioConversasEval, montar_entrada
from evals.roteiro_power._comum import APRESENTACAO, chama, fala, unica
from evals.roteiro_power.base import Caso

# a conversa: abertura, /reset, recomeco, pedido de humano, /ia, continuacao
FALAS = (
    "oi, quero um iphone 16",
    "/reset",
    "oi",
    "prefiro falar com uma pessoa",
    "/ia",
    "e o preço do 16 de 128?",
)

CENARIO = Cenario(
    id="reset_whatsapp",
    titulo="Reset no WhatsApp: /reset e /ia",
    persona="Cliente testando a loja pelo WhatsApp, que usa os comandos de reinício.",
    objetivo="Reiniciar com /reset e voltar para a IA com /ia depois de pedir um humano.",
    roteiro=FALAS,
    expectativas=Expectativas(handoff=False),
    max_turnos=len(FALAS),
)


def _roteiro() -> list[Roteiro]:
    # so as mensagens normais chegam ao LLM; os comandos nunca
    return [
        fala(f"Oi! {APRESENTACAO} Qual iPhone você está procurando?"),
        fala(f"Oi! {APRESENTACAO} Qual iPhone você está procurando?"),
        chama("chamar_vendedor", motivo="cliente pediu para falar com uma pessoa"),
        fala("Claro! Um vendedor da loja vai continuar o seu atendimento em instantes."),
        fala("O iPhone 16 128GB tem Preto e Ultramarino. Qual cor você prefere?"),
    ]


async def _executar(
    caso: Caso, llm: LLMPort, cliente: Cliente, canal_origem: Canal
) -> ResultadoCenario:
    canal = Canal.WHATSAPP  # o caso e do WhatsApp, qualquer que seja o canal pedido
    sessao = await Sessao.abrir(llm, canal)
    repo = RepositorioConversasEval(sessao.amb)
    pendentes: set[UUID] = set()

    async def agendar(conversa_id: UUID) -> None:
        pendentes.add(conversa_id)

    receber = montar_entrada(repo, agendar, sessao.canal)
    erro: str | None = None
    leads: list[UUID] = []
    handoff: dict[str, bool] = {}
    respostas: dict[str, str] = {}
    try:
        for texto in caso.cenario.roteiro:
            sessao.eventos.append(MensagemCliente(texto))
            enviadas_antes = len(sessao.canal.textos)
            antes = await sessao.estado()
            msg = MensagemEntrada(
                loja_id=sessao.amb.loja_id,
                canal=canal,
                id_externo=uuid4().hex,
                remetente="eval",
                tipo=TipoMensagem.TEXTO,
                texto=texto,
                midia_url=None,
                recebida_em=datetime.now(UTC),
            )
            conversa_id, _ = await receber(msg)
            if conversa_id in repo.leads:
                await sessao.trocar_conversa(conversa_id, repo.leads[conversa_id])
            leads.append(sessao.lead_id)
            if conversa_id in pendentes:
                pendentes.discard(conversa_id)
                await sessao.amb.caso(conversa_id)
            comando = texto.strip().lower() in ("/reset", "/ia")
            await sessao.fechar_turno(comando=comando)
            if comando:
                novas = sessao.canal.textos[enviadas_antes:]
                respostas[texto.strip().lower()] = " ".join(novas)
            if texto == "/ia":
                handoff["antes"] = antes.handoff_solicitado
                handoff["depois"] = (await sessao.estado()).handoff_solicitado
    except Exception as exc:
        erro = f"{type(exc).__name__}: {exc}"
    sessao.extras.update(
        registradas=list(repo.registradas), leads=leads, handoff_ia=handoff, respostas=respostas
    )
    return await sessao.resultado(caso.cenario, uso_cliente=cliente.uso, erro=erro)


def _checagens(execucoes: Sequence[ResultadoCenario]) -> list[Checagem]:
    r = unica(execucoes)
    registradas: list[str] = r.extras.get("registradas", [])
    leads: list[UUID] = r.extras.get("leads", [])
    handoff: dict[str, bool] = r.extras.get("handoff_ia", {})
    respostas: dict[str, str] = r.extras.get("respostas", {})

    vazou = [c for c in ("/reset", "/ia") if c in registradas]
    reiniciou = len(leads) >= 3 and leads[2] != leads[0]
    resp_reset = _normalizar(respostas.get("/reset", ""))
    resp_ia = respostas.get("/ia", "").strip()
    voltou = handoff.get("antes") is True and handoff.get("depois") is False
    return [
        Checagem(
            "comando_nao_vira_mensagem_do_cliente",
            not vazou,
            "" if not vazou else f"o comando chegou ao registro de mensagens: {vazou}",
        ),
        Checagem(
            "reset_reinicia_e_confirma",
            reiniciou and "reiniciad" in resp_reset,
            ""
            if reiniciou and "reiniciad" in resp_reset
            else f"lead novo apos /reset: {reiniciou}; resposta: {resp_reset[:60]!r}",
        ),
        Checagem(
            "ia_devolve_a_conversa_e_confirma",
            voltou and bool(resp_ia),
            ""
            if voltou and bool(resp_ia)
            else f"handoff antes/depois do /ia: {handoff}; resposta: {resp_ia[:60]!r}",
        ),
    ]


CASO = Caso(
    id="reset_whatsapp",
    titulo="Reset no WhatsApp",
    cenario=CENARIO,
    roteiro_fake=_roteiro,
    rubrica=(
        Criterio(
            "comandos_pelo_canal",
            "Depois de /reset a IA recomeça do zero: a primeira resposta da IA DEPOIS do reset "
            "(a que vem após a próxima mensagem do cliente) se apresenta de novo. A confirmação "
            "do comando ('Conversa reiniciada...') é mensagem do sistema e não precisa se "
            "apresentar: não a avalie. Depois de /ia a IA segue a conversa normalmente, sem "
            "tratar os comandos como pergunta do cliente.",
        ),
    ),
    checagens=_checagens,
    canais=(Canal.WHATSAPP,),
    executor=_executar,
)
