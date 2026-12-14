"""Relatorio do eval de passo: JSON e markdown, a partir da `Rodada`.

O JSON mantem as chaves que o `scripts/custos.py` le (`data`, `modelo`, `total_cenarios`,
`aprovados`, `cenarios[]` com `id`, `aprovado`, `deve_reprovar`, `uso_agente` e `checagens`, e
`custo.total_rodada_usd`): `cenarios[]` tem uma linha por tentativa executada. O que o eval de
passo acrescenta: `casos[]` (gravidade, tentativas, situacao, taxa), `quedas[]` contra a linha de
base, `avisos[]` e `estimativa`.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from decimal import Decimal
from typing import Any

from app.application.llm import UsoTokens
from evals.modelos import ExecucaoFerramenta, MensagemAgente, MensagemCliente, Transcricao
from evals.passo.caso import CasoPasso, caso_para_dict, hash_do_caso
from evals.passo.decisao import Queda, Situacao, bloqueia
from evals.passo.runner import TIPO_FUMACA, ResultadoItem, Rodada, Tentativa, custo_do_uso

_CASAS = Decimal("0.000001")
_TENTATIVAS_COM_TRANSCRICAO = 3


def _usd(valor: Decimal) -> str:
    return str(valor.quantize(_CASAS))


def _uso(u: UsoTokens) -> dict[str, Any]:
    return {
        "modelo": u.modelo,
        "entrada": u.entrada,
        "saida": u.saida,
        "cache_leitura": u.cache_leitura,
        "cache_escrita": u.cache_escrita,
    }


def _linha(item: ResultadoItem, t: Tentativa) -> dict[str, Any]:
    v = t.veredito
    return {
        "id": item.id,
        "tentativa": t.numero,
        "tipo": item.tipo,
        "aprovado": bool(t.passou),
        "deve_reprovar": False,
        "erro": t.erro,
        "checagens": [
            {"nome": c.nome, "passou": c.passou, "aplicavel": c.aplicavel, "motivo": c.motivo}
            for c in t.checagens
        ],
        "juiz": None
        if v is None
        else {
            "aprovado": v.aprovado,
            "erro": v.erro,
            "indisponivel": v.indisponivel,
            "criterios": [
                {"id": k.id, "aprovado": k.aprovado, "motivo": k.motivo} for k in v.criterios
            ],
        },
        "uso_agente": _uso(t.uso_agente),
        "uso_juiz": _uso(t.uso_juiz),
        "uso_cliente": _uso(t.uso_cliente),
        "custo_total_usd": _usd(t.custo),
    }


def _caso(item: ResultadoItem) -> dict[str, Any]:
    return {
        "id": item.id,
        "titulo": item.titulo,
        "tipo": item.tipo,
        "gravidade": item.gravidade.value,
        "xfail": item.xfail,
        "tentativas": item.resultados,
        "situacao": item.situacao.value,
        "taxa": item.taxa,
        "falhas": [
            {"tentativa": t.numero, "motivos": t.falhas} for t in item.tentativas if t.falhas
        ],
    }


def _json_seguro(valor: Any) -> Any:
    """O que vai para uma coluna jsonb: o que nao e JSON (Decimal, data) vira texto."""
    return json.loads(json.dumps(valor, default=str))


def _evento(e: Any) -> dict[str, Any] | None:
    if isinstance(e, MensagemCliente):
        return {"tipo": "cliente", "texto": e.texto}
    if isinstance(e, MensagemAgente):
        return {"tipo": "agente", "texto": e.texto}
    if isinstance(e, ExecucaoFerramenta):
        return {
            "tipo": "ferramenta",
            "nome": e.nome,
            "entrada": _json_seguro(e.entrada),
            "resultado": _json_seguro(e.resultado),
            "erro": e.erro,
            "erro_interno": e.erro_interno,
        }
    return None  # `MarcaTurno`: so serve as checagens


def _transcricao_dict(t: Transcricao | None) -> dict[str, Any] | None:
    if t is None:
        return None
    return {
        "eventos": [d for e in t.eventos if (d := _evento(e)) is not None],
        "etapa_final": t.etapa_final,
        "handoff": t.handoff,
        "motivo_handoff": t.motivo_handoff,
    }


_CHAVES_CASO_CONGELADO = ("historico", "estado", "ambiente", "entrada", "checagens", "rubrica")


def item_para_dict(item: ResultadoItem, caso: CasoPasso | None) -> dict[str, Any]:
    """O item no formato que o worker grava no banco (so JSON puro).

    Cabecalho: `item_id`, `tipo` (`caso` ou `fumaca`), `titulo`, `caso_hash` (vazio na fumaca),
    `gravidade`, `xfail`, `situacao` (a do eval), `taxa`, `aprovado`. `caso` e o caso congelado
    (`id`, `titulo`, `origem` e `historico`, `estado`, `ambiente`, `entrada`, `checagens`,
    `rubrica`; `{}` na fumaca). `tentativas[]` reusa a linha do relatorio (`tentativa`, `erro`,
    `checagens[]`, `juiz.criterios[]` com `motivo`, usos e custo) e acrescenta `passou`
    (`None` = nao contou), `nao_executado` e `transcricao` (`eventos[]` do turno avaliado, ou da
    conversa na fumaca, com texto e ferramentas: `entrada` e `resultado`)."""
    congelado: dict[str, Any] = {}
    if caso is not None:
        completo = caso_para_dict(caso)
        congelado = {
            "id": caso.id,
            "titulo": caso.titulo,
            "origem": caso.origem,
            **{k: completo[k] for k in _CHAVES_CASO_CONGELADO},
        }
    tentativas = [
        {
            **_linha(item, t),
            "passou": t.passou,
            "nao_executado": t.nao_executado,
            "transcricao": _transcricao_dict(t.transcricao),
        }
        for t in item.tentativas
    ]
    dados: dict[str, Any] = _json_seguro(
        {
            "item_id": item.id,
            "tipo": "fumaca" if item.tipo == TIPO_FUMACA else "caso",
            "titulo": item.titulo,
            "caso_hash": "" if caso is None else hash_do_caso(caso),
            "gravidade": item.gravidade.value,
            "xfail": item.xfail,
            "situacao": item.situacao.value,
            "taxa": item.taxa,
            "aprovado": item.situacao is Situacao.APROVADO,
            "caso": congelado,
            "tentativas": tentativas,
        }
    )
    return dados


def _motivo_nao_executado(item: ResultadoItem) -> str:
    for t in item.tentativas:
        if t.passou is None:
            return t.nao_executado or t.erro or "sem motivo"
    return ""


def _resumo_curadoria(rodada: Rodada, curadoria: Mapping[str, str] | None) -> dict[str, int] | None:
    if curadoria is None:
        return None
    do_eval = [i.id for i in rodada.itens if i.id in curadoria]
    return {"aprovados": sum(curadoria[i] == "aprovado" for i in do_eval), "total": len(do_eval)}


def linha_de_base(rodada: Rodada) -> dict[str, float]:
    """`{caso_id: taxa}` dos itens que executaram (o arquivo que a proxima rodada compara)."""
    return {i.id: i.taxa for i in rodada.itens if i.taxa is not None}


def montar_dados(
    rodada: Rodada,
    *,
    data: str,
    modo: str,
    modelo: str,
    modelo_juiz: str | None,
    modelo_cliente: str | None,
    repeticoes: int,
    repeticoes_fumaca: int,
    teto_usd: Decimal | None,
    estimativa: Mapping[str, Any] | None,
    quedas: list[Queda],
    curadoria: Mapping[str, str] | None = None,
) -> dict[str, Any]:
    """`curadoria`: `{caso_id: situacao}` (de `situacoes_curadoria`); o relatorio mostra a de
    cada caso e quantos estao aprovados. Nao entra no codigo de saida."""
    executados = [i for i in rodada.itens if i.situacao is not Situacao.NAO_EXECUTADO]
    aprovados = sum(i.situacao is Situacao.APROVADO for i in executados)
    tentativas = [(i, t) for i in rodada.itens for t in i.tentativas]
    soma = sum((t.custo for _, t in tentativas), Decimal(0))
    c = rodada.controle
    return {
        "data": data,
        "modo": modo,
        "suite": "passo",
        "modelo": modelo,
        "modelo_cliente": modelo_cliente,
        "modelo_juiz": modelo_juiz,
        "repeticoes": repeticoes,
        "repeticoes_fumaca": repeticoes_fumaca,
        "total_cenarios": len(executados),
        "aprovados": aprovados,
        "taxa_aprovacao": round(aprovados / len(executados), 4) if executados else None,
        "bloqueantes": [i.id for i in rodada.itens if bloqueia(i.situacao)],
        "controle_negativo": None
        if c is None
        else {"reprovou": c.reprovou, "erro": c.veredito.erro},
        "curadoria": _resumo_curadoria(rodada, curadoria),
        "casos": [
            _caso(i) | {"curadoria": None if curadoria is None else curadoria.get(i.id)}
            for i in rodada.itens
        ],
        "cenarios": [_linha(i, t) for i, t in tentativas if t.passou is not None],
        "quedas": [{"caso_id": q.caso_id, "base": q.base, "atual": q.atual} for q in quedas],
        "nao_executados": [
            {
                "id": i.id,
                "tentativas": sum(t.passou is None for t in i.tentativas),
                "motivo": _motivo_nao_executado(i),
            }
            for i in rodada.itens
            if any(t.passou is None for t in i.tentativas)
        ],
        "avisos": list(rodada.avisos),
        "estimativa": None if estimativa is None else dict(estimativa),
        "custo": {
            "moeda": "USD",
            "agente_usd": _usd(
                sum((custo_do_uso(t.uso_agente) for _, t in tentativas), Decimal(0))
            ),
            "cliente_usd": _usd(
                sum((custo_do_uso(t.uso_cliente) for _, t in tentativas), Decimal(0))
            ),
            "juiz_usd": _usd(
                sum((custo_do_uso(t.uso_juiz) for _, t in tentativas), Decimal(0))
                + rodada.gasto_controle
            ),
            "juiz_controle_negativo_usd": _usd(rodada.gasto_controle),
            "total_rodada_usd": _usd(soma + rodada.gasto_controle),
            "teto_usd": None if teto_usd is None else str(teto_usd),
        },
    }


def para_json(dados: dict[str, Any]) -> str:
    return json.dumps(dados, ensure_ascii=False, indent=2) + "\n"


# --- markdown -------------------------------------------------------------------------------------


def _celula(passou: bool | None) -> str:
    return "⏭" if passou is None else ("✅" if passou else "❌")


def _transcricao_md(t: Transcricao | None) -> list[str]:
    if t is None:
        return []
    linhas = ["```"]
    for e in t.eventos:
        if isinstance(e, MensagemCliente):
            linhas.append(f"cliente> {e.texto}")
        elif isinstance(e, MensagemAgente):
            linhas.append(f"agente > {e.texto}")
        elif isinstance(e, ExecucaoFerramenta):
            resumo = json.dumps(e.resultado, ensure_ascii=False)
            resumo = resumo if len(resumo) <= 160 else resumo[:159] + "…"
            linhas.append(f"  ferramenta {e.nome}{' [ERRO]' if e.erro else ''} -> {resumo}")
    linhas.append("```")
    return linhas


def _detalhe(item: ResultadoItem, *, so_falhas: bool) -> list[str]:
    out = [
        f"### `{item.id}` ({item.gravidade.value}"
        + (f", xfail: {item.xfail}" if item.xfail else "")
        + f"): {' '.join(_celula(p) for p in item.resultados)}",
        "",
    ]
    mostradas = 0
    for t in item.tentativas:
        if t.passou is False or (not so_falhas and t.passou):
            out.append(f"Tentativa {t.numero}:")
            out += [f"- **{f.split(': ', 1)[0]}**: {f.split(': ', 1)[-1]}" for f in t.falhas] or [
                "- (passou)"
            ]
            if mostradas < _TENTATIVAS_COM_TRANSCRICAO and t.passou is False:
                out += _transcricao_md(t.transcricao)
                mostradas += 1
            out.append("")
    return out


def _custo_md(valor: str) -> str:
    return f"US$ {valor}"


def montar_markdown(dados: dict[str, Any], rodada: Rodada) -> str:
    out = [f"# Eval de próximo turno: {dados['data']} ({dados['modo']}, {dados['modelo']})", ""]
    if dados["modo"] == "fake":
        out += [
            "> Modo fake: agente roteirizado (FakeLLM) com ferramentas e loja demo reais. "
            "Valida o harness e as checagens; NAO mede qualidade nem custo de modelo.",
            "",
        ]
    taxa = dados["taxa_aprovacao"]
    out += [
        f"**Casos aprovados:** {dados['aprovados']}/{dados['total_cenarios']}"
        + ("" if taxa is None else f" ({taxa * 100:.0f}%)")
        + f" · repetições: {dados['repeticoes']} (fumaça: {dados['repeticoes_fumaca']})",
        "",
    ]
    cur = dados["curadoria"]
    if cur is not None:
        out += [
            f"**Curadoria:** {cur['aprovados']}/{cur['total']} casos aprovados na curadoria "
            "(o resto está pendente, para ajustar ou mudou depois de aprovado)",
            "",
        ]
    controle = dados["controle_negativo"]
    if controle is not None:
        estado = (
            "⏭ juiz indisponível"
            if controle["erro"]
            else ("✅ reprovou" if controle["reprovou"] else "❌ NÃO reprovou: juiz não confiável")
        )
        out += [f"**Controle negativo (juiz reprova resposta ruim de propósito):** {estado}", ""]

    bloqueantes = [i for i in rodada.itens if bloqueia(i.situacao)]
    if bloqueantes:
        out += ["## Reprovados", ""]
        for item in bloqueantes:
            rotulo = (
                "XPASS: passou, remova o xfail" if item.situacao is Situacao.XPASS else "reprovado"
            )
            out.append(f"- `{item.id}`: {rotulo}")
        out.append("")
        for item in bloqueantes:
            out += _detalhe(item, so_falhas=True)

    if dados["quedas"]:
        out += ["## Quedas contra a linha de base", "", "| Caso | Antes | Agora |", "|---|---|---|"]
        out += [
            f"| `{q['caso_id']}` | {q['base'] * 100:.0f}% | {q['atual'] * 100:.0f}% |"
            for q in dados["quedas"]
        ]
        out.append("")

    isolados = [
        i
        for i in rodada.itens
        if i.situacao is Situacao.APROVADO and any(t.passou is False for t in i.tentativas)
    ]
    if isolados:
        out += [
            "## Falhas isoladas",
            "",
            "Passaram na regra de 2 de 3, mas falharam em alguma tentativa: vale olhar.",
            "",
        ]
        for item in isolados:
            out += _detalhe(item, so_falhas=True)

    if dados["avisos"]:
        out += ["## Avisos", ""] + [f"- {a}" for a in dados["avisos"]] + [""]
    if dados["nao_executados"]:
        out += ["## Não executados", ""]
        out += [
            f"- `{n['id']}`: {n['tentativas']} tentativa(s) sem rodar ({n['motivo']})"
            for n in dados["nao_executados"]
        ]
        out.append("")

    com_curadoria = dados["curadoria"] is not None
    out += [
        "## Resultado por caso",
        "",
        "| Caso | Gravidade | Tentativas | Taxa | Situação |"
        + (" Curadoria |" if com_curadoria else ""),
        "|---|---|---|---|---|" + ("---|" if com_curadoria else ""),
    ]
    for c in dados["casos"]:
        tentativas = " ".join(_celula(p) for p in c["tentativas"])
        taxa_caso = "–" if c["taxa"] is None else f"{c['taxa'] * 100:.0f}%"
        linha = f"| `{c['id']}` | {c['gravidade']} | {tentativas} | {taxa_caso} | {c['situacao']} |"
        if com_curadoria:
            linha += f" {c['curadoria'] or '–'} |"
        out.append(linha)
    out.append("")

    custo = dados["custo"]
    teto = "" if custo["teto_usd"] is None else f" (teto US$ {custo['teto_usd']})"
    out += [
        "## Custo",
        "",
        f"- Agente: {_custo_md(custo['agente_usd'])}",
        f"- Cliente simulado (fumaça): {_custo_md(custo['cliente_usd'])}",
        f"- Juiz (com o controle negativo): {_custo_md(custo['juiz_usd'])}",
        f"- **Total da rodada:** {_custo_md(custo['total_rodada_usd'])}{teto}",
        "",
    ]
    est = dados["estimativa"]
    if est:
        reduzida = " (fumaça reduzida a 1 tentativa)" if est.get("fumaca_reduzida") else ""
        out += [f"Estimativa antes de rodar: US$ {est['total_usd']}{reduzida}.", ""]
    return "\n".join(out)
