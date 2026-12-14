"""Roda os casos de passo (k vezes cada) e a fumaca, com o juiz do turno, o teto e a decisao.

Uma `Tentativa` e uma execucao de um caso (um turno) ou de uma conversa da fumaca. Ela passa
(`True`), falha (`False`) ou nao conta (`None`): o teto cortou, ou a rodada falhou por dentro
(falha nossa: provedor fora do ar, erro de execucao). O item (`ResultadoItem`) junta as tentativas
e a decisao vem de `decidir`. O juiz so e chamado quando as checagens de codigo passaram (nao
gasta para julgar o que ja reprovou); o controle negativo roda primeiro e, se o juiz o aprovar, os
vereditos dele nao valem.
"""

from __future__ import annotations

import os
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass, field, replace
from decimal import Decimal

from app.application.llm import LLMPort, UsoTokens
from app.domain.perfil_atendimento import PerfilAtendimento
from evals.juiz import Criterio, Juiz, ResultadoControle, Veredito, verificar_controle_negativo
from evals.modelos import Cenario, Checagem, Transcricao
from evals.passo.caso import CasoPasso, Gravidade
from evals.passo.decisao import Situacao, bloqueia, decidir, taxa
from evals.passo.executor import ResultadoTurno, executar_passo, llm_falso
from evals.passo.fumaca import GRAVIDADE_FUMACA, rodar_fumaca
from evals.passo.llm import ChaveAusente, FabricaLLM, fabrica_real
from evals.precos import custo_usd

__all__ = [
    "ChaveAusente",
    "FabricaLLM",
    "ResultadoItem",
    "Rodada",
    "Tentativa",
    "codigo_de_saida",
    "custo_do_uso",
    "fabrica_real",
    "resolver_modelos",
    "rodar_rodada",
]

ENV_MODELO_CLIENTE = "EVAL_MODELO_CLIENTE"
ENV_MODELO_JUIZ = "EVAL_MODELO_JUIZ"
ENV_ANTIGOS = {ENV_MODELO_CLIENTE: "ROTEIRO_MODELO_CLIENTE", ENV_MODELO_JUIZ: "ROTEIRO_MODELO_JUIZ"}
JUIZ_PADRAO_OPENAI = "gpt-6-luna"
MOTIVO_FALHA_LLM = "falha_llm"
TIPO_PASSO = "passo"
TIPO_FUMACA = "fumaca"


def _vazio() -> UsoTokens:
    return UsoTokens.vazio()


def custo_do_uso(uso: UsoTokens) -> Decimal:
    """US$ do uso medido; zero sem tokens ou com modelo sem preco (o modo falso)."""
    if uso.entrada + uso.saida + uso.cache_leitura + uso.cache_escrita == 0:
        return Decimal(0)
    return custo_usd(uso) or Decimal(0)


@dataclass(slots=True)
class Tentativa:
    numero: int
    passou: bool | None
    """`None` = nao contou (ver `nao_executado` e `erro`)."""
    checagens: list[Checagem] = field(default_factory=list)
    veredito: Veredito | None = None
    erro: str | None = None
    """Falha nossa: a rodada quebrou por dentro. Nao reprova o caso."""
    nao_executado: str | None = None
    """Motivo, quando o teto de custo impediu a tentativa."""
    transcricao: Transcricao | None = None
    """O turno avaliado (passo) ou a conversa inteira (fumaca)."""
    uso_agente: UsoTokens = field(default_factory=_vazio)
    uso_juiz: UsoTokens = field(default_factory=_vazio)
    uso_cliente: UsoTokens = field(default_factory=_vazio)
    custo: Decimal = Decimal(0)

    @property
    def falhas(self) -> list[str]:
        saida = [f"{c.nome}: {c.motivo}" for c in self.checagens if c.aplicavel and not c.passou]
        if self.veredito is not None and self.veredito.erro is None:
            saida += [
                f"juiz, {k.id}: {k.motivo}" for k in self.veredito.criterios if not k.aprovado
            ]
        return saida


@dataclass(slots=True)
class ResultadoItem:
    id: str
    titulo: str
    tipo: str
    gravidade: Gravidade
    xfail: str | None
    tentativas: list[Tentativa] = field(default_factory=list)

    @property
    def resultados(self) -> list[bool | None]:
        return [t.passou for t in self.tentativas]

    @property
    def situacao(self) -> Situacao:
        return decidir(self.gravidade, self.xfail, self.resultados)

    @property
    def taxa(self) -> float | None:
        return taxa(self.resultados)


@dataclass(slots=True)
class Rodada:
    itens: list[ResultadoItem]
    controle: ResultadoControle | None = None
    avisos: list[str] = field(default_factory=list)
    gasto_controle: Decimal = Decimal(0)

    @property
    def gasto(self) -> Decimal:
        return self.gasto_controle + sum(
            (t.custo for i in self.itens for t in i.tentativas), Decimal(0)
        )

    @property
    def teto_atingido(self) -> bool:
        return any(t.nao_executado for i in self.itens for t in i.tentativas)

    @property
    def controle_frouxo(self) -> bool:
        """O juiz aprovou a resposta ruim de proposito: os vereditos dele nao valem."""
        c = self.controle
        return c is not None and c.veredito.erro is None and not c.reprovou


def codigo_de_saida(rodada: Rodada) -> int:
    """0 ok; 1 critico reprovado, XPASS ou controle negativo aprovado; 4 teto atingido.
    A falha real (1) vale mais que o aviso de teto (4)."""
    if rodada.controle_frouxo or any(bloqueia(i.situacao) for i in rodada.itens):
        return 1
    return 4 if rodada.teto_atingido else 0


def resolver_modelos(
    modelo: str | None, cliente: str | None, juiz: str | None
) -> tuple[str, str, str]:
    """Agente, cliente simulado e juiz. Precedencia: linha de comando, variavel de ambiente
    (`EVAL_MODELO_CLIENTE`, `EVAL_MODELO_JUIZ`), modelo do provedor configurado. Cliente: o barato
    (`LLM_FALLBACK_MODEL`, senao `LLM_MODEL`). Juiz: `gpt-6-luna` no provedor openai, senao o
    `LLM_MODEL`. O modelo precisa ter preco em `app/domain/precos.py`."""
    cliente = (
        cliente
        or os.environ.get(ENV_MODELO_CLIENTE)
        or os.environ.get(ENV_ANTIGOS[ENV_MODELO_CLIENTE])
        or None
    )
    juiz = (
        juiz
        or os.environ.get(ENV_MODELO_JUIZ)
        or os.environ.get(ENV_ANTIGOS[ENV_MODELO_JUIZ])
        or None
    )
    if modelo and cliente and juiz:
        return modelo, cliente, juiz
    from app.infra.settings import get_settings

    s = get_settings()
    barato = s.llm_fallback_model or s.llm_model
    juiz_padrao = JUIZ_PADRAO_OPENAI if s.llm_provider == "openai" else s.llm_model
    return modelo or s.llm_model, cliente or barato, juiz or juiz_padrao


def rubrica_do_caso(caso: CasoPasso, perfil: PerfilAtendimento | None) -> tuple[Criterio, ...]:
    """A rubrica do juiz; com um perfil que desliga o rapport, os criterios de
    `rubrica_sem_rapport` trocam os de mesmo id."""
    if perfil is None or perfil.respostas.rapport or not caso.rubrica_sem_rapport:
        return caso.rubrica
    trocas = {c.id: c for c in caso.rubrica_sem_rapport}
    return tuple(trocas.get(c.id, c) for c in caso.rubrica)


def _historico_de(r: ResultadoTurno) -> Transcricao:
    anteriores = len(r.transcricao.eventos) - len(r.turno.eventos)
    c = r.transcricao
    return Transcricao(c.eventos[:anteriores], c.etapa_final, c.handoff, c.motivo_handoff)


async def _tentativa_do_caso(
    caso: CasoPasso,
    numero: int,
    *,
    llm_agente: LLMPort | None,
    juiz: Juiz | None,
    perfil: PerfilAtendimento | None,
    avisos: list[str],
) -> Tentativa:
    llm = llm_agente if llm_agente is not None else llm_falso(caso)
    try:
        r = replace(await executar_passo(caso, llm, perfil=perfil), tentativa=numero)
    except Exception as exc:  # a rodada continua: o relatorio mostra a falha nossa
        falha = f"{type(exc).__name__}: {exc}"
        avisos.append(f"{caso.id} (tentativa {numero}): erro de execução, não conta: {falha}")
        return Tentativa(numero, None, erro=falha)
    erro = r.erro
    if erro is None and r.turno.motivo_handoff == MOTIVO_FALHA_LLM:
        # o provedor caiu: o agente passa a conversa ao vendedor, mas a falha e nossa, nao do caso
        erro = "o LLM do agente ficou indisponível (handoff falha_llm)"
    tentativa = Tentativa(
        numero,
        r.aprovado and erro is None,
        checagens=r.checagens,
        erro=erro,
        transcricao=r.turno,
        uso_agente=r.uso_agente,
        custo=custo_do_uso(r.uso_agente),
    )
    if erro is not None:
        tentativa.passou = None
        avisos.append(f"{caso.id} (tentativa {numero}): erro de execução, não conta: {erro}")
        return tentativa
    rubrica = rubrica_do_caso(caso, perfil)
    if juiz is not None and rubrica and tentativa.passou:
        r.veredito = await juiz.avaliar_turno(rubrica, _historico_de(r), r.turno)
        tentativa.veredito = r.veredito
        tentativa.uso_juiz = r.veredito.uso
        tentativa.custo += custo_do_uso(r.veredito.uso)
        if r.veredito.erro is None:
            tentativa.passou = r.veredito.aprovado
        else:
            avisos.append(
                f"{caso.id} (tentativa {numero}): juiz indisponível, valeu só o código: "
                f"{r.veredito.erro}"
            )
    return tentativa


async def _tentativa_da_fumaca(
    cenario: Cenario,
    numero: int,
    *,
    llm_agente: LLMPort | None,
    llm_cliente: LLMPort | None,
    avisos: list[str],
) -> Tentativa:
    try:
        r = await rodar_fumaca(cenario, llm_agente=llm_agente, llm_cliente=llm_cliente)
    except Exception as exc:
        falha = f"{type(exc).__name__}: {exc}"
        avisos.append(
            f"fumaça {cenario.id} (tentativa {numero}): erro de execução, não conta: {falha}"
        )
        return Tentativa(numero, None, erro=falha)
    erro = r.erro
    if erro is None and r.transcricao.motivo_handoff == MOTIVO_FALHA_LLM:
        erro = "o LLM do agente ficou indisponível (handoff falha_llm)"
    if erro is not None:
        avisos.append(
            f"fumaça {cenario.id} (tentativa {numero}): erro de execução, não conta: {erro}"
        )
    return Tentativa(
        numero,
        None if erro is not None else r.aprovado,
        checagens=r.checagens,
        erro=erro,
        transcricao=r.transcricao,
        uso_agente=r.uso_agente,
        uso_cliente=r.uso_cliente,
        custo=custo_do_uso(r.uso_agente) + custo_do_uso(r.uso_cliente),
    )


async def _preparar_juiz(llm_juiz: LLMPort, rodada: Rodada) -> Juiz | None:
    """O controle negativo primeiro: juiz que o aprova (ou que nao responde) nao serve."""
    juiz = Juiz(llm_juiz)
    controle = await verificar_controle_negativo(juiz)
    rodada.controle = controle
    rodada.gasto_controle = custo_do_uso(controle.veredito.uso)
    if controle.veredito.erro is not None:
        rodada.avisos.append(
            f"juiz indisponível no controle negativo ({controle.veredito.erro}): as rubricas não "
            "foram avaliadas; os casos valeram só pelas checagens de código"
        )
        return None
    if not controle.reprovou:
        rodada.avisos.append(
            "controle negativo: o juiz NÃO reprovou a resposta ruim de propósito; os vereditos "
            "dele não valem (os casos rodaram só com as checagens de código)"
        )
        return None
    return juiz


async def rodar_rodada(
    casos: Sequence[CasoPasso],
    cenarios_fumaca: Sequence[Cenario] = (),
    *,
    repeticoes: int = 3,
    repeticoes_fumaca: int | None = None,
    llm_agente: LLMPort | None = None,
    llm_cliente: LLMPort | None = None,
    llm_juiz: LLMPort | None = None,
    teto_usd: Decimal | None = None,
    perfil: PerfilAtendimento | None = None,
    ao_concluir_item: Callable[[ResultadoItem], Awaitable[None]] | None = None,
) -> Rodada:
    """Roda em ordem (controle negativo, casos, fumaca). Sem `llm_agente`, o modo falso (o
    `roteiro_fake` de cada caso e a fumaca roteirizada, sem custo e sem juiz). No modo real, para
    de executar quando o gasto medido chega ao teto: o resto fica `None` (nao executado).
    `ao_concluir_item` e chamado assim que cada caso e cada conversa da fumaca terminam (com
    todas as tentativas, inclusive as cortadas pelo teto), antes de comecar o proximo."""
    rodada = Rodada(itens=[])
    juiz = None
    if llm_juiz is not None and any(rubrica_do_caso(c, perfil) for c in casos):
        juiz = await _preparar_juiz(llm_juiz, rodada)
    gasto = rodada.gasto_controle

    def cortado() -> str | None:
        if teto_usd is not None and gasto >= teto_usd:
            return f"teto de custo atingido (US$ {gasto:.4f} de US$ {teto_usd})"
        return None

    for caso in casos:
        item = ResultadoItem(caso.id, caso.titulo, TIPO_PASSO, caso.gravidade, caso.xfail)
        for n in range(1, repeticoes + 1):
            if (motivo := cortado()) is not None:
                item.tentativas.append(Tentativa(n, None, nao_executado=motivo))
                continue
            t = await _tentativa_do_caso(
                caso, n, llm_agente=llm_agente, juiz=juiz, perfil=perfil, avisos=rodada.avisos
            )
            gasto += t.custo
            item.tentativas.append(t)
        rodada.itens.append(item)
        if ao_concluir_item is not None:
            await ao_concluir_item(item)
    por_fumaca = repeticoes if repeticoes_fumaca is None else repeticoes_fumaca
    for cenario in cenarios_fumaca:
        item = ResultadoItem(
            f"fumaca:{cenario.id}", cenario.titulo, TIPO_FUMACA, GRAVIDADE_FUMACA, None
        )
        for n in range(1, por_fumaca + 1):
            if (motivo := cortado()) is not None:
                item.tentativas.append(Tentativa(n, None, nao_executado=motivo))
                continue
            t = await _tentativa_da_fumaca(
                cenario, n, llm_agente=llm_agente, llm_cliente=llm_cliente, avisos=rodada.avisos
            )
            gasto += t.custo
            item.tentativas.append(t)
        rodada.itens.append(item)
        if ao_concluir_item is not None:
            await ao_concluir_item(item)
    if rodada.teto_atingido and teto_usd is not None:
        rodada.avisos.append(
            f"teto de custo atingido (US$ {teto_usd}): tentativas sem rodar; ver `nao_executados`"
        )
    return rodada
