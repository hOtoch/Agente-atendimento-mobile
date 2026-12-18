"""Filtro do SSE do painel (specs 046 e 057).

Ninguem recebe o conteudo (`MensagemNova`, `EtapaMudou`) de conversa de teste (Simulador): sem
isso cada mensagem do simulador faria os paineis abertos recarregarem a lista. O vendedor so
recebe o conteudo das conversas que ele ve (`pode_ver_lead`); gerente e admin, o das conversas
reais. `DonoMudou` e `LeadRemovido` nao levam conteudo e passam sempre: a tela usa os dois para
tirar ou trazer a conversa, e a lista ja vem sem a conversa de teste.

A decisao e `decidir_entrega` (pura). `FiltroEventosPainel` consulta o lead uma vez por evento,
com cache curto por `lead_id` (o canal de um lead nunca muda), invalidado em `DonoMudou`.
"""

from __future__ import annotations

import time
from collections.abc import AsyncIterator, Awaitable, Callable
from uuid import UUID

from app.application.canal import Canal
from app.application.simulador.conversa_de_teste import e_conversa_de_teste
from app.domain.acesso import Papel
from app.domain.equipe import pode_ver_lead

EVENTOS_SEM_CONTEUDO = frozenset({"DonoMudou", "LeadRemovido"})
EVENTOS_DE_CONTEUDO = frozenset({"MensagemNova", "EtapaMudou"})
EVENTO_DONO_MUDOU = "DonoMudou"
VALIDADE_CACHE_S = 30.0

LeadDoEvento = tuple[str, UUID | None, Canal]
"""`(dono, vendedor_id, canal)` do lead: o que `pode_ver_lead` e a regra do teste precisam."""

ConsultaLead = Callable[[UUID], Awaitable[LeadDoEvento | None]]
"""Le o lead da loja (None se nao existe mais)."""


def decidir_entrega(evento: str, *, visivel: bool | None) -> bool:
    """Entrega o evento? `visivel`: o login pode ver o lead (None = nao foi possivel saber).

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


class FiltroEventosPainel:
    def __init__(
        self,
        *,
        papel: Papel | None,
        vendedor_id: UUID | None,
        consulta: ConsultaLead,
        agora: Callable[[], float] = time.monotonic,
        validade_s: float = VALIDADE_CACHE_S,
    ) -> None:
        self._papel = papel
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
        visivel = self._decidir_visibilidade(lead)
        self._cache[lead_id] = (agora + self._validade_s, visivel)
        return visivel

    def _decidir_visibilidade(self, lead: LeadDoEvento | None) -> bool:
        """Conversa de teste: ninguem; vendedor: `pode_ver_lead`; gerente e admin: as demais.

        `papel=None` e o admin geral (ou acesso sem login), que ve toda conversa real.
        """
        if lead is not None and e_conversa_de_teste(lead[2]):
            return False
        if self._papel is not Papel.VENDEDOR:
            return True
        return lead is not None and pode_ver_lead(
            papel=Papel.VENDEDOR,
            vendedor_do_login=self._vendedor_id,
            dono=lead[0],
            vendedor_do_lead=lead[1],
        )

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
    origem: AsyncIterator[dict[str, object]], filtro: FiltroEventosPainel
) -> AsyncIterator[dict[str, object]]:
    """O stream do barramento so com o que o login pode ver; fecha a origem ao terminar."""
    try:
        async for payload in origem:
            if await filtro.deixa_passar(payload):
                yield payload
    finally:
        aclose = getattr(origem, "aclose", None)
        if aclose is not None:
            await aclose()
