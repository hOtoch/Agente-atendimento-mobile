"""Relatorio do roteiro: JSON (compativel com `scripts/custos.py`) e markdown.

Custo por caso e medio por conversa, com agente, cliente simulado e juiz separados. Modelo sem
preco cadastrado nao tem custo (`None`): nunca se inventa um valor.
"""

from __future__ import annotations

import json
import statistics
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from app.application.llm import UsoTokens
from app.domain.precos import PRECOS, custo_de_tokens
from evals.juiz import ResultadoControle, formatar_transcricao
from evals.precos import TOKENS_AGENTE_POR_TURNO, TOKENS_CLIENTE_POR_TURNO
from evals.roteiro_power.base import Caso, ResultadoCaso
from evals.roteiro_power.executor import custo_de

_CASAS = Decimal("0.000001")
TOKENS_JUIZ_POR_CASO = (2_500, 400, 0, 0)
"""Entrada, saida, cache lido, cache escrito de uma avaliacao do juiz (rubrica + conversa)."""


def _usd(valor: Decimal | None) -> str | None:
    return None if valor is None else str(valor.quantize(_CASAS))


def _estatisticas(valores: list[Decimal]) -> dict[str, str | None]:
    if not valores:
        return {"media": None, "p50": None, "maximo": None}
    return {
        "media": _usd(sum(valores, Decimal(0)) / len(valores)),
        "p50": _usd(Decimal(statistics.median(valores))),
        "maximo": _usd(max(valores)),
    }


def _uso(u: UsoTokens) -> dict[str, Any]:
    return {
        "modelo": u.modelo,
        "entrada": u.entrada,
        "saida": u.saida,
        "cache_leitura": u.cache_leitura,
        "cache_escrita": u.cache_escrita,
    }


@dataclass(frozen=True, slots=True)
class EstimativaRoteiro:
    agente: Decimal
    cliente: Decimal
    juiz: Decimal

    @property
    def total(self) -> Decimal:
        return self.agente + self.cliente + self.juiz


def estimar_roteiro(
    modelo: str, modelo_cliente: str, modelo_juiz: str, casos: Sequence[Caso]
) -> EstimativaRoteiro:
    """Teto de custo antes de gastar: turnos maximos de cada caso x tokens medios x preco."""
    turnos = sum(c.cenario.max_turnos * len(c.canais) for c in casos)
    conversas = sum(len(c.canais) for c in casos)
    return EstimativaRoteiro(
        agente=custo_de_tokens(PRECOS[modelo], *TOKENS_AGENTE_POR_TURNO) * turnos,
        cliente=custo_de_tokens(PRECOS[modelo_cliente], *TOKENS_CLIENTE_POR_TURNO) * turnos,
        juiz=custo_de_tokens(PRECOS[modelo_juiz], *TOKENS_JUIZ_POR_CASO) * conversas,
    )


def estimar_controle(modelo_juiz: str) -> Decimal:
    return custo_de_tokens(PRECOS[modelo_juiz], *TOKENS_JUIZ_POR_CASO)


def _linha(r: ResultadoCaso) -> dict[str, Any]:
    c_ag, c_cli, c_juiz = custo_de(r.uso_agente), custo_de(r.uso_cliente), custo_de(r.uso_juiz)
    partes = (c_ag, c_cli, c_juiz)
    total = None if None in partes else sum((c for c in partes if c is not None), Decimal(0))
    veredito = r.veredito
    return {
        "id": r.caso.id,
        "titulo": r.caso.titulo,
        "aprovado": r.aprovado,
        "deve_reprovar": False,
        "xfail": r.caso.xfail,
        "como_esperado": r.como_esperado,
        "erro": next((e.erro for e in r.execucoes if e.erro), None),
        "turnos": sum(e.turnos for e in r.execucoes),
        "conversas": len(r.execucoes),
        "etapa_final": r.execucoes[0].transcricao.etapa_final if r.execucoes else None,
        "handoff": r.execucoes[0].transcricao.handoff if r.execucoes else None,
        "checagens": [
            {"nome": c.nome, "passou": c.passou, "aplicavel": c.aplicavel, "motivo": c.motivo}
            for c in r.checagens
        ],
        "juiz": None
        if veredito is None
        else {
            "aprovado": veredito.aprovado,
            "erro": veredito.erro,
            "indisponivel": veredito.indisponivel,
            "criterios": [
                {"id": k.id, "aprovado": k.aprovado, "motivo": k.motivo} for k in veredito.criterios
            ],
        },
        "uso_agente": _uso(r.uso_agente),
        "uso_cliente": _uso(r.uso_cliente),
        "uso_juiz": _uso(r.uso_juiz),
        "custo_agente_usd": _usd(c_ag),
        "custo_cliente_usd": _usd(c_cli),
        "custo_juiz_usd": _usd(c_juiz),
        "custo_total_usd": _usd(total),
    }


def _decimais(linhas: list[dict[str, Any]], chave: str) -> list[Decimal]:
    return [Decimal(ln[chave]) for ln in linhas if ln[chave] is not None]


def montar_dados(
    resultados: list[ResultadoCaso],
    *,
    data: str,
    modo: str,
    modelo: str,
    modelo_cliente: str | None,
    modelo_juiz: str | None = None,
    controle: ResultadoControle | None = None,
    teto_usd: Decimal | None = None,
) -> dict[str, Any]:
    executados = [r for r in resultados if not r.nao_executado]
    linhas = [_linha(r) for r in executados]
    aprovados = sum(r.aprovado for r in executados)
    com_juiz = [ln for ln, r in zip(linhas, executados, strict=True) if r.veredito is not None]
    totais = _decimais(linhas, "custo_total_usd")
    custo_controle = custo_de(controle.veredito.uso) if controle else Decimal(0)
    total_rodada = sum(totais, Decimal(0)) + (custo_controle or Decimal(0))
    return {
        "data": data,
        "modo": modo,
        "suite": "roteiro_power",
        "modelo": modelo,
        "modelo_cliente": modelo_cliente,
        "modelo_juiz": modelo_juiz,
        "total_cenarios": len(executados),
        "aprovados": aprovados,
        "taxa_aprovacao": round(aprovados / len(executados), 4) if executados else None,
        "fora_do_esperado": [r.caso.id for r in resultados if not r.como_esperado],
        "juiz_indisponivel": [r.caso.id for r in executados if r.juiz_indisponivel],
        "nao_executados": [
            {"id": r.caso.id, "motivo": r.nao_executado} for r in resultados if r.nao_executado
        ],
        "controle_negativo": None
        if controle is None
        else {"reprovou": controle.reprovou, "erro": controle.veredito.erro},
        "cenarios": linhas,
        "custo": {
            "moeda": "USD",
            "por_conversa_agente": _estatisticas(_decimais(linhas, "custo_agente_usd")),
            "por_conversa_cliente": _estatisticas(_decimais(linhas, "custo_cliente_usd")),
            "por_conversa_juiz": _estatisticas(_decimais(com_juiz, "custo_juiz_usd")),
            "por_conversa_total": _estatisticas(totais),
            "juiz_controle_negativo_usd": _usd(custo_controle),
            "total_rodada_usd": _usd(total_rodada),
            "teto_usd": None if teto_usd is None else str(teto_usd),
        },
    }


def para_json(dados: dict[str, Any]) -> str:
    return json.dumps(dados, ensure_ascii=False, indent=2) + "\n"


def _status(linha: dict[str, Any]) -> str:
    resultado = "✅ aprovado" if linha["aprovado"] else "❌ reprovado"
    base = "💥 erro" if linha["erro"] else resultado
    if linha["xfail"]:
        return f"{base} (xfail: {linha['xfail']})"
    return base


def _custo_md(valor: str | None) -> str:
    return "n/d" if valor is None else f"US$ {valor}"


def montar_markdown(dados: dict[str, Any], resultados: Sequence[ResultadoCaso]) -> str:
    out = [f"# Roteiro da Power: {dados['data']} ({dados['modo']}, {dados['modelo']})", ""]
    if dados["modo"] == "fake":
        out += [
            "> Modo fake: agente roteirizado (FakeLLM) com ferramentas e loja demo reais. "
            "Valida o harness e as checagens; NAO mede qualidade nem custo de modelo.",
            "",
        ]
    taxa = dados["taxa_aprovacao"]
    out += [
        f"**Casos aprovados:** {dados['aprovados']}/{dados['total_cenarios']}"
        + ("" if taxa is None else f" ({taxa * 100:.0f}%)"),
        "",
    ]
    controle = dados["controle_negativo"]
    if controle is not None:
        out += [
            "**Controle negativo (juiz reprova resposta ruim de propósito):** "
            + ("✅ reprovou" if controle["reprovou"] else "❌ NÃO reprovou: juiz não confiável"),
            "",
        ]
    out += ["| Caso | Resultado | Checagens que falharam |", "|---|---|---|"]
    for ln in dados["cenarios"]:
        falhas = ", ".join(c["nome"] for c in ln["checagens"] if c["aplicavel"] and not c["passou"])
        out.append(f"| `{ln['id']}` | {_status(ln)} | {falhas or '–'} |")
    for n in dados["nao_executados"]:
        out.append(f"| `{n['id']}` | ⏭ não executado | {n['motivo']} |")
    out.append("")

    custo = dados["custo"]
    out += [
        "## Custo por caso",
        "",
        "| Caso | Agente | Cliente simulado | Juiz | Total |",
        "|---|---|---|---|---|",
    ]
    for ln in dados["cenarios"]:
        out.append(
            f"| `{ln['id']}` | {_custo_md(ln['custo_agente_usd'])} "
            f"| {_custo_md(ln['custo_cliente_usd'])} | {_custo_md(ln['custo_juiz_usd'])} "
            f"| {_custo_md(ln['custo_total_usd'])} |"
        )
    out += ["", "## Custo médio por conversa", ""]
    out += ["| | média | p50 | máximo |", "|---|---|---|---|"]
    for rotulo, chave in (
        ("Agente", "por_conversa_agente"),
        ("Cliente simulado", "por_conversa_cliente"),
        ("Juiz", "por_conversa_juiz"),
        ("Total", "por_conversa_total"),
    ):
        e = custo[chave]
        out.append(
            f"| {rotulo} | {_custo_md(e['media'])} | {_custo_md(e['p50'])} "
            f"| {_custo_md(e['maximo'])} |"
        )
    teto = "" if custo["teto_usd"] is None else f" (teto US$ {custo['teto_usd']})"
    out += ["", f"**Total da rodada:** {_custo_md(custo['total_rodada_usd'])}{teto}", ""]

    sem_juiz = dados["juiz_indisponivel"]
    if sem_juiz:
        out += ["## Avisos", ""]
        out += [
            f"- `{r.caso.id}`: juiz indisponível (sem veredito; o caso vale só pelas checagens): "
            f"{r.veredito.erro if r.veredito else ''}"
            for r in resultados
            if r.caso.id in sem_juiz
        ]
        out.append("")

    falhos = [r for r in resultados if not r.como_esperado and not r.nao_executado]
    if falhos:
        out += ["## Casos fora do esperado", ""]
        for r in falhos:
            out += [f"### `{r.caso.id}`", ""]
            for e in r.execucoes:
                if e.erro:
                    out.append(f"Erro de execução: `{e.erro}`")
            for c in r.checagens:
                if c.aplicavel and not c.passou:
                    out.append(f"- **{c.nome}**: {c.motivo}")
            if r.veredito is not None:
                for k in r.veredito.criterios:
                    if not k.aprovado:
                        out.append(f"- juiz, **{k.id}**: {k.motivo}")
                if r.veredito.erro:
                    out.append(f"- juiz: {r.veredito.erro}")
            if r.execucoes:
                out += ["", "```", formatar_transcricao(r.execucoes[0].transcricao), "```"]
            out.append("")
    return "\n".join(out)
