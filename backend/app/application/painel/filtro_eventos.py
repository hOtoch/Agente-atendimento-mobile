"""Filtro do SSE do painel para o vendedor (spec 046).

O vendedor so recebe o conteudo (`MensagemNova`, `EtapaMudou`) das conversas que ele ve
(`pode_ver_lead`). `DonoMudou` e `LeadRemovido` nao levam conteudo e passam sempre: a tela usa
os dois para tirar ou trazer a conversa. Gerente e admin nao passam por aqui.

A decisao e `decidir_entrega` (pura). `FiltroEventosVendedor` consulta o lead uma vez por evento,
com cache curto por `lead_id`, invalidado em `DonoMudou`.
"""

from __future__ import annotations

import time
from collections.abc import AsyncIterator, Awaitable, Callable
from uuid import UUID

from app.domain.acesso import Papel
from app.domain.equipe import pode_ver_lead

EVENTOS_SEM_CONTEUDO = frozenset({"DonoMudou", "LeadRemovido"})
EVENTOS_DE_CONTEUDO = frozenset({"MensagemNova", "EtapaMudou"})
EVENTO_DONO_MUDOU = "DonoMudou"
VALIDADE_CACHE_S = 30.0

LeadDoEvento = tuple[str, UUID | None]
"""`(dono, vendedor_id)` do lead: o que `pode_ver_lead` precisa."""

ConsultaLead = Callable[[UUID], Awaitable[LeadDoEvento | None]]
"""Le o lead da loja (None se nao existe mais)."""


def decidir_entrega(evento: str, *, visivel: bool | None) -> bool:
    """Entrega o evento ao vendedor? `visivel`: o lead e dele (None = nao foi possivel saber).

    Evento desconhecido nao passa: um tipo novo com conteudo nao vaza sem alguem decidir.
    """
    if evento in EVENTOS_SEM_CONTEUDO:
        return True
    if evento in EVENTOS_DE_CONTEUDO:
        return visivel is True
    return False


def _lead_id(payload: dict[str, object]) -> UUID | None:
    try:
        return UUID(str(payload["lead_id"]))
    except (KeyError, ValueError):
        return None


class FiltroEventosVendedor:
    def __init__(
        self,
        *,
        vendedor_id: UUID | None,
        consulta: ConsultaLead,
        agora: Callable[[], float] = time.monotonic,
        validade_s: float = VALIDADE_CACHE_S,
    ) -> None:
        self._vendedor_id = vendedor_id
        self._consulta = consulta
        self._agora = agora
        self._validade_s = validade_s
        self._cache: dict[UUID, tuple[float, bool]] = {}

    async def _visivel(self, lead_id: UUID) -> bool:
        agora = self._agora()
        achado = self._cache.get(lead_id)
        if achado is not None and achado[0] > agora:
            return achado[1]
        lead = await self._consulta(lead_id)
        visivel = lead is not None and pode_ver_lead(
            papel=Papel.VENDEDOR,
            vendedor_do_login=self._vendedor_id,
            dono=lead[0],
            vendedor_do_lead=lead[1],
        )
        self._cache[lead_id] = (agora + self._validade_s, visivel)
        return visivel

    async def deixa_passar(self, payload: dict[str, object]) -> bool:
        evento = str(payload.get("evento", ""))
        lead_id = _lead_id(payload)
        if evento == EVENTO_DONO_MUDOU and lead_id is not None:
            self._cache.pop(lead_id, None)
        if evento in EVENTOS_SEM_CONTEUDO or evento not in EVENTOS_DE_CONTEUDO:
            return decidir_entrega(evento, visivel=None)
        visivel = None if lead_id is None else await self._visivel(lead_id)
        return decidir_entrega(evento, visivel=visivel)


async def filtrar_eventos(
    origem: AsyncIterator[dict[str, object]], filtro: FiltroEventosVendedor
) -> AsyncIterator[dict[str, object]]:
    """O stream do barramento so com o que o vendedor pode ver; fecha a origem ao terminar."""
    try:
        async for payload in origem:
            if await filtro.deixa_passar(payload):
                yield payload
    finally:
        aclose = getattr(origem, "aclose", None)
        if aclose is not None:
            await aclose()
