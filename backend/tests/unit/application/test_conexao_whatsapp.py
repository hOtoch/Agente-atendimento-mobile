"""`ConexaoWhatsappGateway`: estado da Evolution visto como bool | None."""

from __future__ import annotations

from uuid import UUID, uuid4

import pytest

from app.application.onboarding.conexao import ConexaoWhatsappGateway
from app.application.whatsapp import ErroGateway, EstadoConexao


class GatewayFalso:
    def __init__(self, resultado: EstadoConexao | Exception) -> None:
        self.resultado = resultado

    async def status_conexao(self, loja_id: UUID) -> EstadoConexao:
        if isinstance(self.resultado, Exception):
            raise self.resultado
        return self.resultado


@pytest.mark.parametrize(
    ("estado", "esperado"),
    [
        (EstadoConexao.CONECTADO, True),
        (EstadoConexao.CONECTANDO, False),
        (EstadoConexao.DESCONECTADO, False),
        (EstadoConexao.INEXISTENTE, False),  # loja sem instancia
    ],
)
async def test_estado_vira_bool(estado: EstadoConexao, esperado: bool) -> None:
    conexao = ConexaoWhatsappGateway(GatewayFalso(estado))  # type: ignore[arg-type]
    assert await conexao.conectado(uuid4()) is esperado


async def test_evolution_fora_vira_none() -> None:
    conexao = ConexaoWhatsappGateway(GatewayFalso(ErroGateway("fora")))  # type: ignore[arg-type]
    assert await conexao.conectado(uuid4()) is None
