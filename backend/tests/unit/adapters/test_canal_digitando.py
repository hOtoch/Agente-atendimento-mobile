"""`CanalComDigitando`: o indicador de 'digitando...' entre as partes da resposta (spec 015)."""

from __future__ import annotations

from uuid import UUID

import httpx

from app.adapters.outbound.barramento.memoria import BarramentoEmMemoria
from app.adapters.outbound.canal.enviadas import RegistroEnviadasMemoria
from app.adapters.outbound.canal.evolution import EvolutionAdapter
from app.adapters.outbound.canal.instagram import InstagramAdapter
from app.adapters.outbound.canal.webchat import WebChatAdapter
from app.application.canal import CanalComDigitando

LOJA = UUID(int=9)
NUMERO = "5511987654321"


class GatewayFalso:
    def __init__(self) -> None:
        self.digitando_chamadas: list[tuple[UUID, str, int]] = []

    async def digitando(self, loja_id: UUID, numero: str, duracao_ms: int = 1500) -> None:
        self.digitando_chamadas.append((loja_id, numero, duracao_ms))


def _evolution(gateway: GatewayFalso) -> EvolutionAdapter:
    return EvolutionAdapter(gateway, RegistroEnviadasMemoria())  # type: ignore[arg-type]


async def test_evolution_converte_segundos_em_milissegundos() -> None:
    gateway = GatewayFalso()
    canal = _evolution(gateway)

    await canal.digitando(LOJA, NUMERO, 1.5)

    assert gateway.digitando_chamadas == [(LOJA, NUMERO, 1500)]


async def test_evolution_cumpre_a_porta_com_digitando() -> None:
    assert isinstance(_evolution(GatewayFalso()), CanalComDigitando)


async def test_webchat_tem_digitando_sem_efeito() -> None:
    barramento = BarramentoEmMemoria()
    canal = WebChatAdapter(barramento)
    assert isinstance(canal, CanalComDigitando)

    await canal.digitando(LOJA, "sessao-1", 1.5)  # nao publica nada, nao levanta


async def test_instagram_tem_digitando_sem_efeito() -> None:
    chamadas: list[httpx.Request] = []

    def servidor(request: httpx.Request) -> httpx.Response:
        chamadas.append(request)
        return httpx.Response(200, json={})

    cliente = httpx.AsyncClient(
        base_url="https://graph.instagram.com", transport=httpx.MockTransport(servidor)
    )
    canal = InstagramAdapter(cliente, token_da_loja=lambda _loja: "tok")
    assert isinstance(canal, CanalComDigitando)

    await canal.digitando(LOJA, "1234", 1.5)

    assert chamadas == []  # nenhuma chamada a Graph API
