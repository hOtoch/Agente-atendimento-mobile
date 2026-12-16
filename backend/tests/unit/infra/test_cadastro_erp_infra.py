"""Montagem dos casos de uso do cadastro do ERP com uma sessao (sem tocar no banco)."""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.application.cadastro_erp import CasosCadastroErp
from app.infra.cadastro_erp import montar_casos_cadastro_erp


def test_monta_os_casos_de_uso() -> None:
    casos = montar_casos_cadastro_erp(AsyncSession())
    assert isinstance(casos, CasosCadastroErp)
    assert casos.classificar is not None and casos.consultar is not None
    assert casos.voltar is not None and casos.confirmar_sugestoes is not None
    assert casos.importados is not None and casos.alertas is not None
