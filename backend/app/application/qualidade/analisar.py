"""Analise diaria da qualidade (spec 013, T3): le as conversas do dia, confere, grava.

Nenhuma LLM e chamada: as checagens sao codigo (`domain.qualidade`). A fonte (SQL) monta cada
`ConversaAnalisada` a partir do rastro dos turnos; aqui so se busca a mediana de custo do modelo
(`GravacaoQualidade`), roda `avaliar_conversa` e monta o `Trecho` ANONIMIZADO de cada turno com
violacao (guardado 90 dias junto com a violacao; o rastro dura 30).
"""

from __future__ import annotations

import json
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Any, Protocol
from uuid import UUID

from app.domain.anonimizar import anonimizar
from app.domain.qualidade.checagens import avaliar_conversa
from app.domain.qualidade.modelos import (
    ConversaAnalisada,
    Limites,
    ResultadoConversa,
    TurnoAnalisado,
)

JANELA_CUSTO_DIAS = 30
"""Dias anteriores ao dia analisado que formam a base da mediana de custo do modelo."""
LIMITE_SAIDA_BYTES = 4 * 1024
"""Tamanho maximo (JSON) da entrada/saida de cada ferramenta no trecho."""


@dataclass(frozen=True)
class Trecho:
    """Contexto anonimizado de um turno com violacao (nao expira com o rastro)."""

    cliente: tuple[str, ...]
    """Falas do cliente no turno."""
    resposta_anterior: str | None
    """Ultima resposta da IA antes do turno."""
    respostas: tuple[str, ...]
    """O que a IA respondeu no turno."""
    ferramentas: tuple[dict[str, Any], ...]
    """`{nome, entrada, saida, erro, recusa}`; entrada e saida limitadas a 4 KB."""

    def para_dict(self) -> dict[str, Any]:
        return {
            "cliente": list(self.cliente),
            "resposta_anterior": self.resposta_anterior,
            "respostas": list(self.respostas),
            "ferramentas": [dict(f) for f in self.ferramentas],
        }


class FonteConversas(Protocol):
    async def conversas_do_dia(self, dia: date) -> list[ConversaAnalisada]:
        """So lojas liberadas, canal real (sem simulador nem demo), com ao menos um turno da IA
        no dia (Brasilia). Os turnos anteriores entram com `do_dia=False`, em ordem de `indice`."""
        ...


class GravacaoQualidade(Protocol):
    async def mediana_custo(self, modelo: str, ate: date, dias: int, minimo: int) -> Decimal | None:
        """Mediana do custo das conversas do modelo nos `dias` dias antes de `ate`; `None` com
        menos de `minimo` conversas."""
        ...

    async def gravar_dia(
        self,
        dia: date,
        resultados: Sequence[ResultadoConversa],
        trechos: Mapping[tuple[UUID, int], Trecho],
    ) -> None:
        """Substitui o dia; mantem a marca "nao e erro" das violacoes de mesma chave
        `(conversa_id, checagem, turno_indice)`."""
        ...

    async def apagar_anteriores_a(self, dia: date) -> int:
        """Apaga o que for de antes de `dia` (violacoes em cascata); devolve quantas conversas."""
        ...


def _anonimo(valor: Any, nomes: Sequence[str]) -> Any:
    if isinstance(valor, str):
        return anonimizar(valor, nomes)
    if isinstance(valor, Mapping):
        return {str(k): _anonimo(v, nomes) for k, v in valor.items()}
    if isinstance(valor, list | tuple):
        return [_anonimo(v, nomes) for v in valor]
    return valor


def _limitar(valor: Any) -> Any:
    texto = json.dumps(valor, ensure_ascii=False, default=str)
    bruto = texto.encode()
    if len(bruto) <= LIMITE_SAIDA_BYTES:
        return valor
    return {
        "truncado": True,
        "tamanho_bytes": len(bruto),
        "previa": bruto[:LIMITE_SAIDA_BYTES].decode(errors="ignore"),
    }


def _montar_trecho(c: ConversaAnalisada, turno: TurnoAnalisado) -> Trecho:
    nomes = c.nomes_do_cliente
    anterior: str | None = None
    for t in c.turnos:
        if t.indice >= turno.indice:
            break
        if t.respostas:
            anterior = t.respostas[-1]
    return Trecho(
        cliente=tuple(anonimizar(e, nomes) for e in turno.entradas),
        resposta_anterior=None if anterior is None else anonimizar(anterior, nomes),
        respostas=tuple(anonimizar(r, nomes) for r in turno.respostas),
        ferramentas=tuple(
            {
                "nome": f.nome,
                "entrada": _limitar(_anonimo(f.entrada, nomes)),
                "saida": _limitar(_anonimo(f.saida, nomes)),
                "erro": f.erro,
                "recusa": f.recusa,
            }
            for f in turno.ferramentas
        ),
    )


def _modelo_do_dia(c: ConversaAnalisada) -> str | None:
    modelos = Counter(t.modelo for t in c.turnos if t.do_dia and t.modelo)
    return modelos.most_common(1)[0][0] if modelos else None


class AnalisarDia:
    """`AnalisarDia(...)(dia)` analisa as conversas do dia e devolve quantas foram."""

    def __init__(
        self, *, fonte: FonteConversas, gravacao: GravacaoQualidade, limites: Limites
    ) -> None:
        self._fonte = fonte
        self._gravacao = gravacao
        self._limites = limites

    async def __call__(self, dia: date) -> int:
        conversas = await self._fonte.conversas_do_dia(dia)
        medianas: dict[str, Decimal | None] = {}
        resultados: list[ResultadoConversa] = []
        trechos: dict[tuple[UUID, int], Trecho] = {}
        for conversa in conversas:
            modelo = _modelo_do_dia(conversa)
            mediana: Decimal | None = None
            if modelo is not None:
                if modelo not in medianas:
                    medianas[modelo] = await self._gravacao.mediana_custo(
                        modelo, dia, JANELA_CUSTO_DIAS, self._limites.amostra_minima_custo
                    )
                mediana = medianas[modelo]
            resultado = avaliar_conversa(conversa, self._limites, mediana)
            resultados.append(resultado)
            por_indice = {t.indice: t for t in conversa.turnos}
            for violacao in resultado.violacoes:
                chave = (conversa.conversa_id, violacao.turno_indice)
                if chave not in trechos and violacao.turno_indice in por_indice:
                    trechos[chave] = _montar_trecho(conversa, por_indice[violacao.turno_indice])
        await self._gravacao.gravar_dia(dia, resultados, trechos)
        return len(resultados)
