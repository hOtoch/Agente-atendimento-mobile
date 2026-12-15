"""Estado das taxas do ERP na `MemoriaConexaoErp` (spec 038): mesmo comportamento do SQL."""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import uuid4

from app.application.config.memoria import MemoriaConexaoErp
from app.domain.conexao_erp import ConexaoErp

EM = datetime(2026, 12, 15, 12, 0, tzinfo=UTC)


async def test_conexao_nova_tem_os_padroes() -> None:
    repo = MemoriaConexaoErp()
    loja = uuid4()
    await repo.salvar(ConexaoErp(loja_id=loja, system_unit_id=1))
    c = await repo.obter(loja)
    assert c is not None
    assert (c.usar_taxas_erp, c.taxas_do_erp, c.taxas_sincronizadas_em) == (True, False, None)
    assert c.taxas_avisos == ()


async def test_registrar_taxas_grava_e_none_nao_mexe_na_flag() -> None:
    repo = MemoriaConexaoErp()
    loja = uuid4()
    await repo.salvar(ConexaoErp(loja_id=loja, system_unit_id=1))
    await repo.registrar_taxas(loja, do_erp=True, em=EM, avisos=["a"])
    c = await repo.obter(loja)
    assert c is not None
    assert (c.taxas_do_erp, c.taxas_sincronizadas_em, c.taxas_avisos) == (True, EM, ("a",))

    await repo.registrar_taxas(loja, do_erp=None, em=EM, avisos=[])
    c2 = await repo.obter(loja)
    assert c2 is not None
    assert (c2.taxas_do_erp, c2.taxas_avisos) == (True, ())

    await repo.registrar_taxas(loja, do_erp=False, em=EM, avisos=["b"])
    c3 = await repo.obter(loja)
    assert c3 is not None
    assert (c3.taxas_do_erp, c3.taxas_avisos) == (False, ("b",))


async def test_registrar_taxas_sem_conexao_nao_faz_nada() -> None:
    repo = MemoriaConexaoErp()
    loja = uuid4()
    await repo.registrar_taxas(loja, do_erp=True, em=EM, avisos=[])
    assert await repo.obter(loja) is None


async def test_salvar_preserva_o_estado_das_taxas_e_desligar_zera_taxas_do_erp() -> None:
    repo = MemoriaConexaoErp()
    loja = uuid4()
    await repo.salvar(ConexaoErp(loja_id=loja, system_unit_id=1))
    await repo.registrar_taxas(loja, do_erp=True, em=EM, avisos=["x"])

    await repo.salvar(ConexaoErp(loja_id=loja, system_unit_id=2))
    c = await repo.obter(loja)
    assert c is not None
    assert (c.usar_taxas_erp, c.taxas_do_erp, c.taxas_sincronizadas_em) == (True, True, EM)

    await repo.salvar(ConexaoErp(loja_id=loja, system_unit_id=2, usar_taxas_erp=False))
    c2 = await repo.obter(loja)
    assert c2 is not None
    assert (c2.usar_taxas_erp, c2.taxas_do_erp) == (False, False)
    assert (c2.taxas_sincronizadas_em, c2.taxas_avisos) == (EM, ("x",))
