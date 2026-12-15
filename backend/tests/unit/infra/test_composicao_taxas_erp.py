"""Spec 038: o botao "Sincronizar agora" e o cron do worker sincronizam tambem as taxas do ERP."""

from __future__ import annotations

from typing import Any
from unittest.mock import MagicMock
from uuid import UUID

from app.adapters.outbound.mercadophone.cliente import ClienteMercadoPhone
from app.infra import composicao
from app.infra.dependencias import get_sincronizar_estoque_erp
from app.infra.mercadophone import FontesErpMercadoPhone


async def _sem_chave(loja_id: UUID) -> ClienteMercadoPhone | None:
    return None


def test_botao_sincronizar_liga_as_taxas_do_erp() -> None:
    fontes = FontesErpMercadoPhone(_sem_chave)
    caso = get_sincronizar_estoque_erp(MagicMock(), fontes, fontes)
    assert caso._taxas is not None


async def test_cron_do_worker_liga_as_taxas_do_erp(monkeypatch: Any) -> None:
    capturado: dict[str, Any] = {}

    def montar(session: Any, fontes: Any, **kw: Any) -> Any:
        capturado.update(kw)

        class _Caso:
            async def sincronizar_vencidas(self) -> list[Any]:
                return []

        return _Caso()

    monkeypatch.setattr(composicao, "montar_sincronizar_estoque_erp", montar)
    monkeypatch.setattr(composicao, "criar_provedor_cliente_erp", lambda factory: _sem_chave)

    class _Sessao:
        async def __aenter__(self) -> Any:
            return MagicMock()

        async def __aexit__(self, *a: Any) -> None:
            return None

    sincronizar = composicao.criar_sincronizador_erp(lambda: _Sessao())  # type: ignore[arg-type]
    await sincronizar()
    assert isinstance(capturado.get("fontes_taxas"), FontesErpMercadoPhone)
