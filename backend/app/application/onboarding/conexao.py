"""`ConexaoWhatsapp` sobre o gateway da Evolution: o onboarding so precisa saber se conectou."""

from __future__ import annotations

from uuid import UUID

from app.application.whatsapp import ErroGateway, EstadoConexao, WhatsAppGateway


class ConexaoWhatsappGateway:
    def __init__(self, gateway: WhatsAppGateway) -> None:
        self._gateway = gateway

    async def conectado(self, loja_id: UUID) -> bool | None:
        """True so se conectado; loja sem instancia e False; Evolution fora e None."""
        try:
            estado = await self._gateway.status_conexao(loja_id)
        except ErroGateway:
            return None
        return estado is EstadoConexao.CONECTADO
