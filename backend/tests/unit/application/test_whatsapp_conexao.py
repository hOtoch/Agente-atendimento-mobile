"""`SituacaoWhatsApp` e `DesvincularWhatsApp` (spec 051), com o gateway falso."""

from __future__ import annotations

from uuid import UUID, uuid4

import pytest

from app.application.whatsapp import (
    DesvincularWhatsApp,
    ErroGateway,
    EstadoConexao,
    SituacaoConexao,
    SituacaoWhatsApp,
)


class GatewayFalso:
    def __init__(
        self,
        estado: EstadoConexao = EstadoConexao.CONECTADO,
        numero: str | None = "5511987654321",
        *,
        fora: bool = False,
    ) -> None:
        self.estado = estado
        self.numero = numero
        self.fora = fora
        self.chamadas_numero = 0
        self.desconectadas: list[UUID] = []

    async def status_conexao(self, loja_id: UUID) -> EstadoConexao:
        if self.fora:
            raise ErroGateway("fora")
        return self.estado

    async def numero_conectado(self, loja_id: UUID) -> str | None:
        self.chamadas_numero += 1
        return self.numero

    async def desconectar(self, loja_id: UUID) -> None:
        if self.fora:
            raise ErroGateway("fora")
        self.desconectadas.append(loja_id)
        self.estado = EstadoConexao.DESCONECTADO


async def test_situacao_traz_o_numero_so_quando_conectado() -> None:
    gateway = GatewayFalso(EstadoConexao.CONECTADO)
    situacao = await SituacaoWhatsApp(gateway)(uuid4())  # type: ignore[arg-type]
    assert situacao == SituacaoConexao(EstadoConexao.CONECTADO, "5511987654321")


@pytest.mark.parametrize(
    "estado",
    [EstadoConexao.CONECTANDO, EstadoConexao.DESCONECTADO, EstadoConexao.INEXISTENTE],
)
async def test_situacao_sem_conexao_nao_traz_numero_nem_consulta_a_evolution(
    estado: EstadoConexao,
) -> None:
    """A Evolution guarda o ultimo numero mesmo desconectada: ele nao pode vazar."""
    gateway = GatewayFalso(estado, numero="5511987654321")
    situacao = await SituacaoWhatsApp(gateway)(uuid4())  # type: ignore[arg-type]
    assert situacao == SituacaoConexao(estado, None)
    assert gateway.chamadas_numero == 0


async def test_situacao_conectada_sem_numero_informado() -> None:
    gateway = GatewayFalso(EstadoConexao.CONECTADO, numero=None)
    situacao = await SituacaoWhatsApp(gateway)(uuid4())  # type: ignore[arg-type]
    assert situacao == SituacaoConexao(EstadoConexao.CONECTADO, None)


async def test_desvincular_chama_o_gateway() -> None:
    gateway = GatewayFalso()
    loja = uuid4()
    situacao = await DesvincularWhatsApp(gateway)(loja)  # type: ignore[arg-type]
    assert gateway.desconectadas == [loja]
    assert situacao == SituacaoConexao(EstadoConexao.DESCONECTADO, None)


async def test_desvincular_com_evolution_fora_propaga_o_erro() -> None:
    with pytest.raises(ErroGateway):
        await DesvincularWhatsApp(GatewayFalso(fora=True))(uuid4())  # type: ignore[arg-type]
