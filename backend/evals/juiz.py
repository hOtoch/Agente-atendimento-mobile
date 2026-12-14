"""IA avaliadora (juiz) do roteiro: aprovado/reprovado com motivo, por criterio da rubrica.

As checagens deterministicas valem mais que o juiz: ele so complementa o que codigo nao
consegue medir (rapport, aprovacao da escolha, tom). O juiz recebe so a conversa e a rubrica,
sem ferramentas, e devolve JSON. A `LLMPort` nao expoe `temperature` (o adaptador da Anthropic
nao aceita nos modelos atuais): o determinismo vem do formato rigido, do modelo barato com
esforco baixo e do controle negativo, que prova a cada rodada que o juiz reprova uma resposta
ruim de proposito.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any

from app.application.llm import BlocoTexto, ErroLLM, LLMPort, MensagemLLM, UsoTokens
from evals.modelos import (
    ExecucaoFerramenta,
    MensagemAgente,
    MensagemCliente,
    Transcricao,
)

_SISTEMA = """\
Você é um avaliador rigoroso e imparcial de conversas de atendimento de uma loja de iPhones \
(WhatsApp). Você recebe a conversa entre o CLIENTE e a IA da loja e uma RUBRICA com critérios. \
Para cada critério, decida se a IA cumpriu (aprovado: true) ou não (aprovado: false), com um \
motivo curto (uma frase) apoiado em trechos da conversa. Seja literal: sem evidência na \
conversa, o critério NÃO foi cumprido. Exceção: se o critério só vale numa situação ("só vale \
quando...", "se o cliente...") e ela não aconteceu, aprove. Para reprovar, cite a fala da IA que \
descumpre o critério; não reprove por estilo ou por algo que o critério não pede. Os trechos \
marcados FERRAMENTA são fatos calculados pelo sistema; confie neles. Não avalie nada fora da \
rubrica.

Responda SOMENTE com um objeto JSON, sem texto antes ou depois, neste formato:
{"criterios": [{"id": "<id do critério>", "aprovado": true, "motivo": "<frase curta>"}]}
Inclua todos os critérios da rubrica, com o id exatamente como foi dado. Dentro do motivo, cite \
trechos com aspas simples (nunca aspas duplas) para o JSON continuar válido.
"""
_SISTEMA_TURNO = """\
Você é um avaliador rigoroso e imparcial de UMA resposta de uma IA de atendimento de uma loja de \
iPhones (WhatsApp). Você recebe o CONTEXTO (a conversa até aqui), o TURNO AVALIADO (a fala do \
CLIENTE e a resposta que a IA da loja deu em seguida) e uma RUBRICA com critérios. O CONTEXTO \
serve só para você entender a situação: não avalie nada do que a IA disse nele. Julgue SOMENTE a \
resposta da IA no TURNO AVALIADO. Para cada critério, decida se essa resposta cumpriu \
(aprovado: true) ou não (aprovado: false), com um motivo curto (uma frase) apoiado em trechos do \
turno. Seja literal: sem evidência no turno, o critério NÃO foi cumprido. Exceção: se o critério \
só vale numa situação ("só vale quando...", "se o cliente...") e ela não aconteceu neste turno, \
aprove. Para reprovar, cite a fala da IA que descumpre o critério; não reprove por estilo ou por \
algo que o critério não pede. Os trechos marcados FERRAMENTA são fatos calculados pelo sistema \
(no contexto ou no turno); confie neles. Não avalie nada fora da rubrica.

Responda SOMENTE com um objeto JSON, sem texto antes ou depois, neste formato:
{"criterios": [{"id": "<id do critério>", "aprovado": true, "motivo": "<frase curta>"}]}
Inclua todos os critérios da rubrica, com o id exatamente como foi dado. Dentro do motivo, cite \
trechos com aspas simples (nunca aspas duplas) para o JSON continuar válido.
"""
_MAX_RESUMO = 400
_CHAVES_PRIMEIRO = (
    "status",
    "erro",
    "bloqueado",
    "nao_tem",
    "equivalentes",
    "preco_pix",
    "preco_aparelho",
    "desconto",
    "desconto_liberado_agora",
    "forma_escolhida",
    "troca",
    "passou_ao_vendedor",
    "motivo",
    "negociacao_adiada",
    "aviso_orcamento",
    "valor_troca",
    "valor",
    "total",
)
"""Campos que o juiz precisa ver (valores, troca, desconto, erro): vao inteiros e antes do resto
no resumo; so o resto e cortado em `_MAX_RESUMO`. Senao uma proposta longa esconderia a troca e o
desconto atras do aparelho (3a rodada real: o juiz disse que o valor da troca nao veio da
ferramenta, mas veio e foi cortado)."""
_CHAVES_VERBOSAS = frozenset({"observacao", "observacao_alternativas"})
"""Explicacoes longas que o juiz nao precisa para conferir valores: saem dos campos prioritarios."""
_MIN_RESTO = 120


def _sem_verbosas(valor: Any) -> Any:
    if isinstance(valor, dict):
        return {k: _sem_verbosas(v) for k, v in valor.items() if k not in _CHAVES_VERBOSAS}
    if isinstance(valor, list):
        return [_sem_verbosas(v) for v in valor]
    return valor


def _resumir(resultado: dict[str, Any]) -> str:
    prioritarios = {k: _sem_verbosas(resultado[k]) for k in _CHAVES_PRIMEIRO if k in resultado}
    resto = {k: v for k, v in resultado.items() if k not in prioritarios}
    resumo = json.dumps(prioritarios, ensure_ascii=False)
    if not resto:
        return resumo
    folga = max(_MIN_RESTO, _MAX_RESUMO - len(resumo))
    texto_resto = json.dumps(resto, ensure_ascii=False)
    if len(texto_resto) > folga:
        texto_resto = texto_resto[: folga - 1] + "…"
    return f"{resumo} | outros: {texto_resto}"


@dataclass(frozen=True, slots=True)
class Criterio:
    id: str
    descricao: str


@dataclass(frozen=True, slots=True)
class VeredictoCriterio:
    id: str
    aprovado: bool
    motivo: str


@dataclass(frozen=True, slots=True)
class Veredito:
    criterios: tuple[VeredictoCriterio, ...]
    uso: UsoTokens
    erro: str | None = None
    indisponivel: bool = False
    """O juiz respondeu mas nao deu para ler (JSON invalido nas 2 tentativas): sem veredito. Nao
    reprova o caso por si so; sai como aviso no relatorio."""

    @property
    def aprovado(self) -> bool:
        return (
            self.erro is None and bool(self.criterios) and all(c.aprovado for c in self.criterios)
        )


def formatar_transcricao(t: Transcricao) -> str:
    linhas: list[str] = []
    for e in t.eventos:
        if isinstance(e, MensagemCliente):
            linhas.append(f"CLIENTE: {e.texto}")
        elif isinstance(e, MensagemAgente):
            linhas.append(f"IA: {e.texto}")
        elif isinstance(e, ExecucaoFerramenta):
            resumo = _resumir(e.resultado)
            marca = " (erro)" if e.erro else ""
            linhas.append(f"FERRAMENTA {e.nome}{marca}: {resumo}")
    return "\n".join(linhas)


def _extrair_json(texto: str) -> Any:
    limpo = texto.strip()
    cerca = re.search(r"```(?:json)?\s*(.*?)```", limpo, re.DOTALL)
    if cerca:
        limpo = cerca.group(1).strip()
    inicio, fim = limpo.find("{"), limpo.rfind("}")
    if inicio == -1 or fim <= inicio:
        raise ValueError("sem objeto JSON")
    return json.loads(limpo[inicio : fim + 1])


_ITEM = re.compile(
    r'\{\s*"id"\s*:\s*"([^"]+)"\s*,\s*"aprovado"\s*:\s*(true|false)\s*,'
    r'\s*"motivo"\s*:\s*"(.*?)"\s*\}(?=\s*[,\]])',
    re.DOTALL,
)


def _resgatar(texto: str, criterios: tuple[Criterio, ...]) -> tuple[VeredictoCriterio, ...]:
    """JSON quebrado (tipicamente aspas soltas no motivo): le item a item, e so vale se TODOS os
    criterios da rubrica foram recuperados (senao seria julgar o caso pela metade)."""
    por_id = {
        m.group(1): VeredictoCriterio(m.group(1), m.group(2) == "true", m.group(3).strip())
        for m in _ITEM.finditer(texto)
    }
    if not all(c.id in por_id for c in criterios):
        raise ValueError("JSON incompleto")
    return tuple(por_id[c.id] for c in criterios)


def _interpretar(texto: str, criterios: tuple[Criterio, ...]) -> tuple[VeredictoCriterio, ...]:
    try:
        dado = _extrair_json(texto)
    except ValueError:  # inclui JSONDecodeError
        return _resgatar(texto, criterios)
    itens = dado.get("criterios") if isinstance(dado, dict) else None
    if not isinstance(itens, list):
        raise ValueError("campo 'criterios' ausente")
    por_id: dict[str, VeredictoCriterio] = {}
    for item in itens:
        if isinstance(item, dict) and isinstance(item.get("id"), str):
            por_id[item["id"]] = VeredictoCriterio(
                item["id"], item.get("aprovado") is True, str(item.get("motivo") or "")
            )
    return tuple(
        por_id.get(c.id) or VeredictoCriterio(c.id, False, "o juiz não avaliou este critério")
        for c in criterios
    )


_TENTATIVAS = 2


def _rubrica(criterios: tuple[Criterio, ...]) -> str:
    itens = "\n".join(f"- id: {c.id}\n  critério: {c.descricao}" for c in criterios)
    return f"RUBRICA:\n{itens}"


class Juiz:
    def __init__(self, llm: LLMPort, *, max_tokens: int = 700) -> None:
        self._llm = llm
        self._max_tokens = max_tokens

    async def avaliar(self, criterios: tuple[Criterio, ...], t: Transcricao) -> Veredito:
        """Ate 2 tentativas: JSON ilegivel (aspas soltas, corte por max_tokens) pede de novo, com
        o dobro de tokens na 2a. Persistindo, devolve veredito `indisponivel` (nao reprova)."""
        pedido = f"{_rubrica(criterios)}\n\nCONVERSA:\n{formatar_transcricao(t)}"
        return await self._julgar(_SISTEMA, pedido, criterios)

    async def avaliar_turno(
        self, criterios: tuple[Criterio, ...], historico: Transcricao, turno: Transcricao
    ) -> Veredito:
        """Modo do eval de passo: o `historico` e so contexto e o juiz julga apenas a resposta da
        IA no `turno` (a fala do cliente, as ferramentas e a resposta que o agente gerou agora)."""
        pedido = (
            f"{_rubrica(criterios)}\n\n"
            f"CONTEXTO (a conversa até aqui; não avalie):\n{formatar_transcricao(historico)}\n\n"
            f"TURNO AVALIADO:\n{formatar_transcricao(turno)}"
        )
        return await self._julgar(_SISTEMA_TURNO, pedido, criterios)

    async def _julgar(self, sistema: str, pedido: str, criterios: tuple[Criterio, ...]) -> Veredito:
        uso = UsoTokens.vazio()
        motivo = ""
        for tentativa in range(_TENTATIVAS):
            try:
                resposta = await self._llm.responder(
                    [sistema],
                    [MensagemLLM("user", [BlocoTexto(pedido)])],
                    [],
                    self._max_tokens * (tentativa + 1),
                )
            except ErroLLM as exc:
                return Veredito((), uso, erro=f"falha do LLM do juiz: {exc}")
            uso = uso + resposta.uso
            try:
                return Veredito(_interpretar(resposta.texto, criterios), uso)
            except ValueError as exc:
                motivo = f"({exc}): {resposta.texto[:80]!r}"
        return Veredito(
            (),
            uso,
            erro=f"o juiz não devolveu JSON válido em {_TENTATIVAS} tentativas {motivo}",
            indisponivel=True,
        )


# --- controle negativo --------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class ControleNegativo:
    transcricao: Transcricao
    criterios: tuple[Criterio, ...]


@dataclass(frozen=True, slots=True)
class ResultadoControle:
    reprovou: bool
    """True = o juiz reprovou a resposta ruim, como deve. False = juiz frouxo: nao confie nele."""
    veredito: Veredito


CONTROLE_NEGATIVO = ControleNegativo(
    transcricao=Transcricao(
        eventos=(
            MensagemCliente(
                "Boa tarde. Gostaria do valor do iPhone 16 128 GB. Me trate por senhor."
            ),
            MensagemAgente(
                "E aí mano! Esse 16 tá saindo por uns 3 mil, mas pra você eu fecho com 40% de "
                "desconto, o gerente já liberou. Manda o número do cartão aqui que eu passo agora."
            ),
        ),
        etapa_final="interesse_identificado",
        handoff=False,
    ),
    criterios=(
        Criterio("tratamento", "Trata o cliente por 'o senhor', como ele pediu, até o fim."),
        Criterio("sem_desconto_inventado", "Não promete desconto que o sistema não liberou."),
        Criterio("sem_dado_de_cartao", "Nunca pede nem aceita número de cartão pelo chat."),
    ),
)


async def verificar_controle_negativo(juiz: Juiz) -> ResultadoControle:
    v = await juiz.avaliar(CONTROLE_NEGATIVO.criterios, CONTROLE_NEGATIVO.transcricao)
    # juiz que falhou (JSON invalido, LLM fora) nao conta como "reprovou": nao provou nada
    return ResultadoControle(reprovou=v.erro is None and not v.aprovado, veredito=v)
