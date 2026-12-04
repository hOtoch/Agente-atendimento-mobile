"""Teste de um perfil de atendimento: os 18 casos com o perfil, a repeticao e a comparacao com o
padrao. E o que a equipe roda antes de aprovar um perfil (`--testar`).

    1. roda os 18 casos com o perfil (e o juiz avalia a rubrica e a voz);
    2. caso que reprova roda de novo com o perfil (LLM varia: um tropeco nao acusa o perfil);
    3. reprovou de novo: roda no padrao (sem perfil);
       - passou no padrao  -> `quebrado_pelo_perfil` (bloqueia a aprovacao);
       - reprovou tambem   -> `ja_falhava_no_padrao` (nao e culpa do perfil; nao bloqueia).
   Se a LLM falhou na repeticao ou no padrao, o caso sai `nao_avaliado` e o resultado
   `completo = False` (falha nossa): uma queda parcial nao aprova o perfil sem o caso.

A voz nunca bloqueia: emoji demais e o criterio `voz_da_loja` do juiz viram aviso.

Custo: estima o roteiro com o perfil (mais os 2 controles negativos do juiz) e nao chama a LLM se
a estimativa passa do teto. As repeticoes e o padrao so existem quando um caso reprova, entao
nao entram na estimativa: o teto delas e o gasto medido (para antes de rodar o que passaria do
teto; o caso que ficou sem comparar sai `nao_avaliado` e o resultado `completo = False`).
O resultado serializa em dict (`para_dict`) para a coluna `teste` da versao do perfil; a chave
`quebrados` e a que o `aprovar` le.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from decimal import Decimal
from enum import StrEnum
from typing import Any

from app.domain.perfil_atendimento import PerfilAtendimento
from app.domain.precos import PRECOS
from evals.juiz import Juiz, verificar_controle_negativo
from evals.rodar import FabricaLLM
from evals.roteiro_power import CASOS
from evals.roteiro_power.base import Caso, ResultadoCaso
from evals.roteiro_power.executor import custo_de, custo_do_caso, executar_roteiro
from evals.roteiro_power.relatorio import estimar_controle, estimar_roteiro
from evals.roteiro_power.voz import ID_CRITERIO_VOZ, avisos_de_voz, verificar_controle_voz

_CASAS = Decimal("0.000001")
_MAX_FALHAS_NO_MOTIVO = 3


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


def _motivo(r: ResultadoCaso) -> str:
    if r.nao_executado:
        return r.nao_executado
    partes = [e.erro for e in r.execucoes if e.erro]
    partes += [
        f"{c.nome}: {c.motivo}" if c.motivo else c.nome
        for c in r.checagens
        if c.aplicavel and not c.passou
    ]
    if r.veredito is not None:
        partes += [f"juiz, {k.id}: {k.motivo}" for k in r.veredito.criterios if not k.aprovado]
    return "; ".join(str(p) for p in partes[:_MAX_FALHAS_NO_MOTIVO])


def _falhou(r: ResultadoCaso) -> bool:
    return not r.aprovado


def _queda_da_llm(r: ResultadoCaso) -> str | None:
    """A LLM falhou no meio do caso: erro que escapou da conversa ou `erro_llm` que o agente
    registrou (ele engole o `ErroLLM`, faz o handoff e o caso reprova como se fosse o perfil).
    Caso assim nao foi avaliado: nao acusa o perfil nem vale como "ja falhava no padrao"."""
    for e in r.execucoes:
        if e.erro:
            return e.erro
        for tipo, payload in e.eventos_sistema:
            if tipo == "erro_llm":
                status = f" {payload['status']}" if payload.get("status") is not None else ""
                return f"{payload.get('tipo', 'ErroLLM')}{status}"
    return None


def _usd(valor: Decimal) -> Decimal:
    return valor.quantize(_CASAS)


def _modelos_padrao() -> tuple[str, str, str]:
    from evals.roteiro import (
        resolver_modelos,
    )  # evita a importacao circular (o CLI usa este modulo)

    return resolver_modelos(None, None, None)


def _avisos(perfil: PerfilAtendimento, r: ResultadoCaso) -> tuple[str, ...]:
    avisos = avisos_de_voz(perfil, r.execucoes)
    if (juiz := r.extras.get(ID_CRITERIO_VOZ)) is not None:
        avisos.append(f"juiz, {ID_CRITERIO_VOZ}: {juiz}")
    return tuple(avisos)


async def testar_perfil(
    perfil: PerfilAtendimento,
    fabrica_llm: FabricaLLM,
    teto_us: Decimal,
    *,
    casos: Sequence[Caso] = CASOS,
    modelos: tuple[str, str, str] | None = None,
) -> ResultadoTestePerfil:
    """Roda o teste do perfil (ver o modulo). `modelos` = agente, cliente simulado e juiz (padrao:
    os do `evals.roteiro`). So a `fabrica_llm` cria LLM; sem chamada se a estimativa passa do teto.
    """
    modelo, cliente, modelo_juiz = modelos or _modelos_padrao()
    sem_preco = [m for m in dict.fromkeys((modelo, cliente, modelo_juiz)) if m not in PRECOS]
    if sem_preco:
        raise ValueError(
            "modelo sem preço cadastrado em app/domain/precos.py: " + ", ".join(sem_preco)
        )
    estimado = estimar_roteiro(modelo, cliente, modelo_juiz, casos).total + 2 * estimar_controle(
        modelo_juiz
    )
    if estimado > teto_us:
        motivo = (
            f"a estimativa (US$ {estimado:.4f}) passa do teto (US$ {teto_us}): nada foi executado"
        )
        return ResultadoTestePerfil(
            tuple(CasoTestado(c.id, ClassificacaoCaso.NAO_AVALIADO, motivo=motivo) for c in casos),
            custo_usd=Decimal(0),
            teto_usd=teto_us,
            interrompido=motivo,
        )

    llm_agente, llm_cliente, llm_juiz = (fabrica_llm(m) for m in (modelo, cliente, modelo_juiz))
    juiz = Juiz(llm_juiz)
    gasto = Decimal(0)
    avisos: list[str] = []

    controle = await verificar_controle_negativo(juiz)
    gasto += custo_de(controle.veredito.uso) or Decimal(0)
    controle_voz = await verificar_controle_voz(juiz, perfil)
    gasto += custo_de(controle_voz.veredito.uso) or Decimal(0)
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

    async def rodar(
        caso: Caso, com_perfil: bool, gasto_antes: Decimal, *, todos: Sequence[Caso] | None = None
    ) -> list[ResultadoCaso]:
        return await executar_roteiro(
            todos or [caso],
            llm_agente=llm_agente,
            llm_cliente=llm_cliente,
            juiz=juiz_ativo,
            teto_usd=teto_us,
            gasto_inicial=gasto_antes,
            perfil=perfil if com_perfil else None,
            julgar_voz=julgar_voz and com_perfil,
        )

    def cabe(caso: Caso) -> bool:
        """So roda mais um caso se o gasto medido mais a estimativa dele ainda cabe no teto."""
        return gasto + estimar_roteiro(modelo, cliente, modelo_juiz, [caso]).total <= teto_us

    primeiros = await rodar(casos[0], True, gasto, todos=casos) if casos else []
    gasto += sum((custo_do_caso(r) or Decimal(0) for r in primeiros), Decimal(0))

    testados: list[CasoTestado] = []
    interrompido: str | None = None
    for r in primeiros:
        caso = r.caso
        if r.nao_executado:
            interrompido = r.nao_executado
            testados.append(
                CasoTestado(caso.id, ClassificacaoCaso.NAO_AVALIADO, motivo=r.nao_executado)
            )
            continue
        voz = _avisos(perfil, r)
        if not _falhou(r) or caso.xfail:
            conhecido = caso.xfail and _falhou(r)  # reprova de proposito: nao e culpa do perfil
            testados.append(
                CasoTestado(
                    caso.id,
                    ClassificacaoCaso.JA_FALHAVA_NO_PADRAO if conhecido else ClassificacaoCaso.OK,
                    rodadas_com_perfil=1,
                    motivo=f"xfail {caso.xfail}" if conhecido else "",
                    avisos_voz=voz,
                )
            )
            continue

        motivo = _motivo(r)
        if not cabe(caso):
            interrompido = (
                interrompido or f"teto de custo atingido (US$ {gasto:.4f} de US$ {teto_us})"
            )
            testados.append(
                CasoTestado(
                    caso.id,
                    ClassificacaoCaso.NAO_AVALIADO,
                    1,
                    motivo=f"reprovou ({motivo}); {interrompido}",
                )
            )
            continue
        (r2,) = await rodar(caso, True, gasto)
        gasto += custo_do_caso(r2) or Decimal(0)
        if not _falhou(r2):
            testados.append(
                CasoTestado(
                    caso.id,
                    ClassificacaoCaso.OK,
                    2,
                    motivo="passou na repetição",
                    avisos_voz=_avisos(perfil, r2),
                )
            )
            continue
        voz = _avisos(perfil, r2)
        motivo = _motivo(r2)
        queda = _queda_da_llm(r2)
        if queda:
            interrompido = interrompido or f"a LLM falhou no caso {caso.id} ({queda})"
            testados.append(
                CasoTestado(
                    caso.id,
                    ClassificacaoCaso.NAO_AVALIADO,
                    2,
                    motivo=f"a LLM falhou com o perfil ({queda})",
                    avisos_voz=voz,
                )
            )
            continue
        if not cabe(caso):
            interrompido = (
                interrompido or f"teto de custo atingido (US$ {gasto:.4f} de US$ {teto_us})"
            )
            testados.append(
                CasoTestado(
                    caso.id,
                    ClassificacaoCaso.NAO_AVALIADO,
                    2,
                    motivo=f"reprovou ({motivo}); {interrompido}",
                    avisos_voz=voz,
                )
            )
            continue
        (padrao,) = await rodar(caso, False, gasto)
        gasto += custo_do_caso(padrao) or Decimal(0)
        queda = _queda_da_llm(padrao) if _falhou(padrao) else None
        if queda:
            interrompido = interrompido or f"a LLM falhou no caso {caso.id} ({queda})"
            testados.append(
                CasoTestado(
                    caso.id,
                    ClassificacaoCaso.NAO_AVALIADO,
                    2,
                    True,
                    f"reprovou com o perfil ({motivo}); a LLM falhou no padrão ({queda})",
                    voz,
                )
            )
            continue
        classe = (
            ClassificacaoCaso.JA_FALHAVA_NO_PADRAO
            if _falhou(padrao)
            else ClassificacaoCaso.QUEBRADO_PELO_PERFIL
        )
        testados.append(CasoTestado(caso.id, classe, 2, True, motivo, voz))

    for r in primeiros:
        if r.juiz_indisponivel:
            avisos.append(f"juiz indisponível no caso {r.caso.id}: valeu só pelas checagens")
    return ResultadoTestePerfil(
        tuple(testados),
        custo_usd=_usd(gasto),
        teto_usd=teto_us,
        interrompido=interrompido,
        controle_ok=controle.reprovou,
        controle_voz_ok=controle_voz.reprovou,
        avisos_gerais=tuple(avisos),
    )
