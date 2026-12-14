"""Teste de um perfil de atendimento sobre os casos de passo: cada caso com o perfil, a repeticao
e a comparacao com o padrao. E a regua que aprova ou recusa o perfil de uma loja (o worker, depois
do envio) e o que a equipe roda antes de aprovar na mao (`--testar`).

    1. roda cada caso uma vez com o perfil (voz da loja no prompt) e o juiz do turno avalia a
       rubrica (a variante sem rapport, se o perfil nao espelha o cliente) e a voz;
    2. caso que reprova roda de novo com o perfil (LLM varia: um tropeco nao acusa o perfil);
    3. reprovou de novo: roda no padrao (sem perfil);
       - passou no padrao  -> `quebrado_pelo_perfil` (bloqueia a aprovacao);
       - reprovou tambem   -> `ja_falhava_no_padrao` (nao e culpa do perfil; nao bloqueia).
   Caso `xfail` que reprova e falha conhecida: `ja_falhava_no_padrao`, sem repetir.
   Se a LLM falhou na repeticao ou no padrao (erro de execucao ou handoff `falha_llm`), o caso
   sai `nao_avaliado` e o resultado `completo = False` (falha nossa): uma queda parcial nao
   aprova o perfil sem o caso.

A voz nunca bloqueia: emoji demais e o criterio `voz_da_loja` do juiz viram aviso. A unica
checagem de voz que reprova o caso e "emoji em perfil sem emoji" (`evals.passo.voz`).

Custo: estima uma tentativa de cada caso (mais os 2 controles negativos do juiz) e nao chama a
LLM se a estimativa passa do teto. As repeticoes e o padrao so existem quando um caso reprova,
entao nao entram na estimativa: o teto delas e o gasto medido (para antes de rodar o que
passaria do teto; o caso que ficou sem comparar sai `nao_avaliado` e o resultado
`completo = False`). Medida de 2026-12-14 (EQ-221, 45 casos, uma tentativa cada): US$ 0,13 com
`gpt-4.1-mini` e US$ 0,62 com `claude-sonnet-5-5`, os dois abaixo do teto de US$ 0,70.

O resultado serializa em dict (`para_dict`) para a coluna `teste` da versao do perfil; a chave
`quebrados` e a que o `aprovar` le.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from decimal import Decimal
from enum import StrEnum
from typing import Any

from app.application.llm import LLMPort
from app.domain.perfil_atendimento import PerfilAtendimento
from app.domain.precos import PRECOS
from evals.juiz import Juiz, verificar_controle_negativo
from evals.modelos import Transcricao
from evals.passo.caso import CasoPasso, carregar_casos
from evals.passo.estimativa import estimar_caso, estimar_controle
from evals.passo.executor import ResultadoTurno, executar_passo
from evals.passo.runner import (
    MOTIVO_FALHA_LLM,
    FabricaLLM,
    custo_do_uso,
    resolver_modelos,
    rubrica_do_caso,
)
from evals.passo.voz import (
    ID_CRITERIO_VOZ,
    avisos_de_voz,
    checagens_de_voz,
    criterio_voz,
    verificar_controle_voz,
)

TETO_PADRAO_US = Decimal("0.70")
"""Teto de um teste de perfil (o worker e o `--testar` usam este valor)."""

_CASAS = Decimal("0.000001")
_MAX_FALHAS_NO_MOTIVO = 3
_PREFIXO_ROTEIRO = "roteiro:"


class ClassificacaoCaso(StrEnum):
    OK = "ok"
    QUEBRADO_PELO_PERFIL = "quebrado_pelo_perfil"
    JA_FALHAVA_NO_PADRAO = "ja_falhava_no_padrao"
    NAO_AVALIADO = "nao_avaliado"
    """Sem rodar (teto de custo) ou sem como comparar com o padrao: nao acusa o perfil."""


@dataclass(frozen=True, slots=True)
class CasoTestado:
    id: str
    classificacao: ClassificacaoCaso
    rodadas_com_perfil: int = 0
    rodou_no_padrao: bool = False
    motivo: str = ""
    """Por que reprovou (checagens que falharam, erro ou juiz) ou por que nao foi avaliado."""
    avisos_voz: tuple[str, ...] = ()
    origem: str = ""
    """A `origem` do caso de passo (`roteiro:desconto_degraus#3`)."""


def _caso_do_roteiro(origem: str) -> str | None:
    """`roteiro:desconto_degraus#3` -> `desconto_degraus`; outra origem, `None`."""
    if not origem.startswith(_PREFIXO_ROTEIRO):
        return None
    return origem.removeprefix(_PREFIXO_ROTEIRO).split("#")[0] or None


@dataclass(frozen=True, slots=True)
class ResultadoTestePerfil:
    casos: tuple[CasoTestado, ...]
    custo_usd: Decimal
    teto_usd: Decimal
    interrompido: str | None = None
    """Motivo, se o teste parou antes de avaliar tudo (estimativa ou gasto acima do teto)."""
    controle_ok: bool | None = None
    """O juiz reprovou a resposta ruim de proposito (`None`: nao rodou)."""
    controle_voz_ok: bool | None = None
    """O juiz reprovou a resposta no tom oposto ao do perfil (`None`: nao rodou)."""
    avisos_gerais: tuple[str, ...] = field(default=())

    @property
    def quebrados(self) -> list[str]:
        return [
            c.id for c in self.casos if c.classificacao is ClassificacaoCaso.QUEBRADO_PELO_PERFIL
        ]

    @property
    def quebrados_para_o_dono(self) -> list[str]:
        """Os quebrados como o dominio os entende: `MOTIVO_POR_CASO` descreve o caso do roteiro
        antigo (`desconto_degraus`), entao o caso de passo `roteiro:desconto_degraus#3` vale por
        ele, uma vez so. Caso de outra origem (cenario, apontamento) segue com o proprio id."""
        ids: list[str] = []
        for c in self.casos:
            if c.classificacao is not ClassificacaoCaso.QUEBRADO_PELO_PERFIL:
                continue
            id_ = _caso_do_roteiro(c.origem) or c.id
            if id_ not in ids:
                ids.append(id_)
        return ids

    @property
    def completo(self) -> bool:
        return self.interrompido is None

    @property
    def avisos_voz(self) -> dict[str, list[str]]:
        return {c.id: list(c.avisos_voz) for c in self.casos if c.avisos_voz}

    def para_dict(self) -> dict[str, Any]:
        """JSON puro (vai para `teste` da versao). `quebrados` e a chave que o `aprovar` le."""
        return {
            "quebrados": self.quebrados,
            "casos": {c.id: c.classificacao.value for c in self.casos},
            "detalhes": {
                c.id: {
                    "rodadas_com_perfil": c.rodadas_com_perfil,
                    "rodou_no_padrao": c.rodou_no_padrao,
                    "motivo": c.motivo,
                }
                for c in self.casos
                if c.classificacao is not ClassificacaoCaso.OK
            },
            "avisos_voz": self.avisos_voz,
            "avisos": list(self.avisos_gerais),
            "controle_ok": self.controle_ok,
            "controle_voz_ok": self.controle_voz_ok,
            "completo": self.completo,
            "interrompido": self.interrompido,
            "custo_us": str(self.custo_usd),
            "teto_us": str(self.teto_usd),
        }


@dataclass(frozen=True, slots=True)
class _Tentativa:
    """Uma execucao do caso (com ou sem o perfil), ja com o juiz."""

    aprovada: bool
    motivo: str = ""
    queda: str | None = None
    """Falha nossa: erro de execucao ou LLM do agente fora do ar. Nao e culpa do caso."""
    avisos_voz: tuple[str, ...] = ()
    custo: Decimal = Decimal(0)
    juiz_indisponivel: bool = False


def _usd(valor: Decimal) -> Decimal:
    return valor.quantize(_CASAS)


def _contexto(r: ResultadoTurno) -> Transcricao:
    """A conversa ate o turno avaliado (o juiz a le como contexto, sem avaliar)."""
    anteriores = len(r.transcricao.eventos) - len(r.turno.eventos)
    c = r.transcricao
    return Transcricao(c.eventos[:anteriores], c.etapa_final, c.handoff, c.motivo_handoff)


async def _tentar(
    caso: CasoPasso,
    llm_agente: LLMPort,
    juiz: Juiz | None,
    perfil: PerfilAtendimento | None,
    *,
    julgar_voz: bool,
) -> _Tentativa:
    """Executa o turno do caso. O juiz so e chamado se as checagens de codigo passaram (nao
    gasta para julgar o que ja reprovou). Com `perfil`, entram a voz da loja no prompt, as
    checagens de voz, a rubrica sem rapport (se o perfil a pede) e o criterio de voz."""
    try:
        r = await executar_passo(caso, llm_agente, perfil=perfil)
    except Exception as exc:  # falha nossa: a rodada segue e o caso sai `nao_avaliado`
        falha = f"{type(exc).__name__}: {exc}"
        return _Tentativa(False, motivo=falha, queda=falha)
    custo = custo_do_uso(r.uso_agente)
    queda = r.erro
    if r.turno.motivo_handoff == MOTIVO_FALHA_LLM:
        # o provedor caiu: o agente passa a conversa ao vendedor, mas a falha e nossa, nao do caso
        queda = "o LLM do agente ficou indisponível (handoff falha_llm)" + (
            f": {r.erro}" if r.erro else ""
        )
    if queda is not None:
        return _Tentativa(False, motivo=queda, queda=queda, custo=custo)

    checagens = list(r.checagens)
    avisos: list[str] = []
    if perfil is not None:
        checagens += checagens_de_voz(perfil)(r.turno)
        avisos += avisos_de_voz(perfil, r.turno)
    falhas = [
        f"{c.nome}: {c.motivo}" if c.motivo else c.nome
        for c in checagens
        if c.aplicavel and not c.passou
    ]
    indisponivel = False
    rubrica = rubrica_do_caso(caso, perfil)
    if juiz is not None and rubrica and not falhas:
        com_voz = julgar_voz and perfil is not None
        criterios = (*rubrica, criterio_voz(perfil)) if com_voz and perfil else rubrica
        veredito = await juiz.avaliar_turno(criterios, _contexto(r), r.turno)
        custo += custo_do_uso(veredito.uso)
        if veredito.erro is not None:
            indisponivel = True
        for k in veredito.criterios if veredito.erro is None else ():
            if k.aprovado:
                continue
            if k.id == ID_CRITERIO_VOZ:
                avisos.append(f"juiz, {ID_CRITERIO_VOZ}: {k.motivo}")  # aviso: nao reprova
            else:
                falhas.append(f"juiz, {k.id}: {k.motivo}")
    return _Tentativa(
        aprovada=not falhas,
        motivo="; ".join(falhas[:_MAX_FALHAS_NO_MOTIVO]),
        avisos_voz=tuple(avisos),
        custo=custo,
        juiz_indisponivel=indisponivel,
    )


async def testar_perfil(
    perfil: PerfilAtendimento,
    fabrica_llm: FabricaLLM,
    teto_us: Decimal,
    *,
    casos: Sequence[CasoPasso] | None = None,
    modelos: tuple[str, str, str] | None = None,
) -> ResultadoTestePerfil:
    """Roda o teste do perfil (ver o modulo). `casos`: padrao, todos os casos de passo.
    `modelos` = agente, cliente simulado e juiz (padrao: `resolver_modelos` do runner; o cliente
    simulado so existe na fumaca, entao aqui nao e usado). So a `fabrica_llm` cria LLM; sem
    chamada se a estimativa passa do teto."""
    casos = tuple(carregar_casos() if casos is None else casos)
    modelo, _cliente, modelo_juiz = modelos or resolver_modelos(None, None, None)
    sem_preco = [m for m in dict.fromkeys((modelo, modelo_juiz)) if m not in PRECOS]
    if sem_preco:
        raise ValueError(
            "modelo sem preço cadastrado em app/domain/precos.py: " + ", ".join(sem_preco)
        )
    estimado = sum(
        (estimar_caso(c, modelo, modelo_juiz).total for c in casos), Decimal(0)
    ) + 2 * estimar_controle(modelo_juiz)
    if estimado > teto_us:
        motivo = (
            f"a estimativa (US$ {estimado:.4f}) passa do teto (US$ {teto_us}): nada foi executado"
        )
        return ResultadoTestePerfil(
            tuple(
                CasoTestado(c.id, ClassificacaoCaso.NAO_AVALIADO, motivo=motivo, origem=c.origem)
                for c in casos
            ),
            custo_usd=Decimal(0),
            teto_usd=teto_us,
            interrompido=motivo,
        )

    llm_agente, llm_juiz = fabrica_llm(modelo), fabrica_llm(modelo_juiz)
    juiz = Juiz(llm_juiz)
    gasto = Decimal(0)
    avisos: list[str] = []

    controle = await verificar_controle_negativo(juiz)
    gasto += custo_do_uso(controle.veredito.uso)
    controle_voz = await verificar_controle_voz(juiz, perfil)
    gasto += custo_do_uso(controle_voz.veredito.uso)
    if not controle.reprovou:
        avisos.append(
            "o controle negativo do juiz não reprovou a resposta ruim de propósito: os vereditos "
            "dele foram ignorados (os casos valeram só pelas checagens de código)"
        )
    elif not controle_voz.reprovou:
        avisos.append(
            "o controle de voz não reprovou a resposta no tom oposto ao do perfil: os vereditos "
            "de voz do juiz foram ignorados"
        )
    juiz_ativo = juiz if controle.reprovou else None
    julgar_voz = juiz_ativo is not None and controle_voz.reprovou

    def teto_atingido() -> str:
        return f"teto de custo atingido (US$ {gasto:.4f} de US$ {teto_us})"

    def cabe(caso: CasoPasso) -> bool:
        """So roda mais uma tentativa se o gasto medido mais a estimativa dela cabe no teto."""
        return gasto + estimar_caso(caso, modelo, modelo_juiz).total <= teto_us

    async def tentar(caso: CasoPasso, *, com_perfil: bool) -> _Tentativa:
        t = await _tentar(
            caso,
            llm_agente,
            juiz_ativo,
            perfil if com_perfil else None,
            julgar_voz=julgar_voz,
        )
        if t.juiz_indisponivel:
            aviso = f"juiz indisponível no caso {caso.id}: valeu só pelas checagens"
            if aviso not in avisos:
                avisos.append(aviso)
        return t

    testados: list[CasoTestado] = []
    interrompido: str | None = None
    for caso in casos:
        if gasto >= teto_us:
            interrompido = interrompido or teto_atingido()
            testados.append(
                CasoTestado(
                    caso.id, ClassificacaoCaso.NAO_AVALIADO, motivo=interrompido, origem=caso.origem
                )
            )
            continue
        primeira = await tentar(caso, com_perfil=True)
        gasto += primeira.custo
        if primeira.aprovada or (caso.xfail and primeira.queda is None):
            conhecido = bool(caso.xfail) and not primeira.aprovada  # reprova de proposito
            testados.append(
                CasoTestado(
                    caso.id,
                    ClassificacaoCaso.JA_FALHAVA_NO_PADRAO if conhecido else ClassificacaoCaso.OK,
                    rodadas_com_perfil=1,
                    motivo=f"xfail {caso.xfail}" if conhecido else "",
                    avisos_voz=primeira.avisos_voz,
                    origem=caso.origem,
                )
            )
            continue

        if not cabe(caso):
            interrompido = interrompido or teto_atingido()
            testados.append(
                CasoTestado(
                    caso.id,
                    ClassificacaoCaso.NAO_AVALIADO,
                    1,
                    motivo=f"reprovou ({primeira.motivo}); {interrompido}",
                    origem=caso.origem,
                )
            )
            continue
        segunda = await tentar(caso, com_perfil=True)
        gasto += segunda.custo
        if segunda.aprovada:
            testados.append(
                CasoTestado(
                    caso.id,
                    ClassificacaoCaso.OK,
                    2,
                    motivo="passou na repetição",
                    avisos_voz=segunda.avisos_voz,
                    origem=caso.origem,
                )
            )
            continue
        if segunda.queda:
            interrompido = interrompido or f"a LLM falhou no caso {caso.id} ({segunda.queda})"
            testados.append(
                CasoTestado(
                    caso.id,
                    ClassificacaoCaso.NAO_AVALIADO,
                    2,
                    motivo=f"a LLM falhou com o perfil ({segunda.queda})",
                    avisos_voz=segunda.avisos_voz,
                    origem=caso.origem,
                )
            )
            continue
        if not cabe(caso):
            interrompido = interrompido or teto_atingido()
            testados.append(
                CasoTestado(
                    caso.id,
                    ClassificacaoCaso.NAO_AVALIADO,
                    2,
                    motivo=f"reprovou ({segunda.motivo}); {interrompido}",
                    avisos_voz=segunda.avisos_voz,
                    origem=caso.origem,
                )
            )
            continue
        padrao = await tentar(caso, com_perfil=False)
        gasto += padrao.custo
        if padrao.queda:
            interrompido = interrompido or f"a LLM falhou no caso {caso.id} ({padrao.queda})"
            testados.append(
                CasoTestado(
                    caso.id,
                    ClassificacaoCaso.NAO_AVALIADO,
                    2,
                    True,
                    f"reprovou com o perfil ({segunda.motivo}); a LLM falhou no padrão "
                    f"({padrao.queda})",
                    segunda.avisos_voz,
                    caso.origem,
                )
            )
            continue
        classe = (
            ClassificacaoCaso.QUEBRADO_PELO_PERFIL
            if padrao.aprovada
            else ClassificacaoCaso.JA_FALHAVA_NO_PADRAO
        )
        testados.append(
            CasoTestado(caso.id, classe, 2, True, segunda.motivo, segunda.avisos_voz, caso.origem)
        )

    return ResultadoTestePerfil(
        tuple(testados),
        custo_usd=_usd(gasto),
        teto_usd=teto_us,
        interrompido=interrompido,
        controle_ok=controle.reprovou,
        controle_voz_ok=controle_voz.reprovou,
        avisos_gerais=tuple(avisos),
    )
