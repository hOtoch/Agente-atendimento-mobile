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
Inclua todos os critérios da rubrica, com o id exatamente como foi dado.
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
)
"""Campos que o juiz precisa ver (valores, desconto, erro): vao antes do resto no resumo, que e
cortado em `_MAX_RESUMO`; senao uma proposta longa esconderia o desconto atras do aparelho."""


def _resumir(resultado: dict[str, Any]) -> str:
    ordenado = {k: resultado[k] for k in _CHAVES_PRIMEIRO if k in resultado}
    ordenado.update({k: v for k, v in resultado.items() if k not in ordenado})
    resumo = json.dumps(ordenado, ensure_ascii=False)
    return resumo if len(resumo) <= _MAX_RESUMO else resumo[: _MAX_RESUMO - 1] + "…"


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


def _interpretar(texto: str, criterios: tuple[Criterio, ...]) -> tuple[VeredictoCriterio, ...]:
    dado = _extrair_json(texto)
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


class Juiz:
    def __init__(self, llm: LLMPort, *, max_tokens: int = 700) -> None:
        self._llm = llm
        self._max_tokens = max_tokens

    async def avaliar(self, criterios: tuple[Criterio, ...], t: Transcricao) -> Veredito:
        rubrica = "\n".join(f"- id: {c.id}\n  critério: {c.descricao}" for c in criterios)
        pedido = f"RUBRICA:\n{rubrica}\n\nCONVERSA:\n{formatar_transcricao(t)}"
        try:
            resposta = await self._llm.responder(
                [_SISTEMA], [MensagemLLM("user", [BlocoTexto(pedido)])], [], self._max_tokens
            )
        except ErroLLM as exc:
            return Veredito((), UsoTokens.vazio(), erro=f"falha do LLM do juiz: {exc}")
        try:
            return Veredito(_interpretar(resposta.texto, criterios), resposta.uso)
        except ValueError as exc:  # inclui JSONDecodeError
            return Veredito(
                (),
                resposta.uso,
                erro=f"o juiz não devolveu JSON válido ({exc}): {resposta.texto[:80]!r}",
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
