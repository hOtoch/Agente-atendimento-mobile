"""RepositorioCadastroErpSql contra Postgres real: o contrato da memoria e o que e so do SQL."""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.outbound.db.cadastro_erp import RepositorioCadastroErpSql
from app.adapters.outbound.db.conexao_erp import RepositorioConexaoErpSql
from app.adapters.outbound.db.config import RepositorioLojasSql
from app.adapters.outbound.db.models import CadastroErpPendenteRow, CadastroErpRegrasRow
from app.application.cadastro_erp_portas import RepositorioCadastroErp
from app.domain.cadastro_erp import StatusSugestao
from app.domain.conexao_erp import ConexaoErp
from tests.contract.contrato_repositorio_cadastro_erp import (
    T0,
    ContratoRepositorioCadastroErp,
    pendente,
    regras_ricas,
    sugestao,
    vistos,
)

pytestmark = pytest.mark.integration


class TestRepositorioCadastroErpSql(ContratoRepositorioCadastroErp):
    """A mesma suite de contrato da memoria, com FK de loja de verdade."""

    @pytest.fixture
    async def loja_a(self, session: AsyncSession) -> UUID:
        return await RepositorioLojasSql(session).criar("Loja A")

    @pytest.fixture
    async def loja_b(self, session: AsyncSession) -> UUID:
        return await RepositorioLojasSql(session).criar("Loja B")

    @pytest.fixture
    async def repo(self, session: AsyncSession) -> RepositorioCadastroErp:
        return RepositorioCadastroErpSql(session)


# --- so do SQL ---------------------------------------------------------------------------------


async def test_ida_e_volta_depois_do_commit(session: AsyncSession) -> None:
    loja = await RepositorioLojasSql(session).criar("Loja")
    repo = RepositorioCadastroErpSql(session)
    await repo.salvar_regras(loja, regras_ricas(), em=T0)
    await repo.registrar_leitura(loja, [pendente(1)], vistos(), em=T0)
    await repo.gravar_sugestao(loja, 1, "a" * 64, sugestao(), StatusSugestao.SUGERIDA, em=T0)
    await session.commit()
    session.expire_all()
    assert await repo.obter_regras(loja) == regras_ricas()
    g = await repo.obter_pendente(loja, 1)
    assert g is not None
    assert g.pendente == pendente(1)
    assert g.sugestao == sugestao()
    assert g.criado_em.tzinfo is not None
    assert await repo.obter_vistos(loja) == vistos()


async def test_jsonb_guarda_tipos_simples(session: AsyncSession) -> None:
    loja = await RepositorioLojasSql(session).criar("Loja")
    repo = RepositorioCadastroErpSql(session)
    await repo.salvar_regras(loja, regras_ricas(), em=T0)
    await repo.registrar_leitura(loja, [pendente(1)], vistos(), em=T0)
    (regras,) = (
        await session.execute(
            text("SELECT regras FROM cadastro_erp_regras WHERE loja_id = :l"), {"l": loja}
        )
    ).one()
    assert regras["tipos_celular"] == ["android", "celular", "ios"]
    assert regras["capacidades"] == {"7": 64, "9": 1024}
    (item_json, motivos) = (
        await session.execute(
            text("SELECT item, motivos FROM cadastro_erp_pendentes WHERE loja_id = :l"),
            {"l": loja},
        )
    ).one()
    assert item_json["preco"] == "1999.90"
    assert motivos == ["modelo_incerto", "estado_incerto"]


async def test_le_jsonb_antigo_sem_os_campos_da_spec_049(session: AsyncSession) -> None:
    """Linha gravada antes da spec 049 (sem `nomes_ignorados` e sem `importados`) continua lendo."""
    loja = await RepositorioLojasSql(session).criar("Loja")
    repo = RepositorioCadastroErpSql(session)
    await repo.salvar_regras(loja, regras_ricas(), em=T0)
    await repo.registrar_leitura(loja, [], vistos(), em=T0)
    await session.execute(
        text(
            "UPDATE cadastro_erp_regras SET regras = regras - 'nomes_ignorados',"
            " vistos = vistos - 'importados' WHERE loja_id = :l"
        ),
        {"l": loja},
    )
    session.expire_all()

    regras = await repo.obter_regras(loja)
    visto = await repo.obter_vistos(loja)

    assert regras.ignorados == regras_ricas().ignorados
    assert regras.nomes_ignorados == {}
    assert visto is not None
    assert visto.tipos == vistos().tipos
    assert visto.importados == {}


async def test_registrar_leitura_cria_uma_linha_por_produto(session: AsyncSession) -> None:
    loja = await RepositorioLojasSql(session).criar("Loja")
    repo = RepositorioCadastroErpSql(session)
    for _ in range(3):
        await repo.registrar_leitura(loja, [pendente(1), pendente(2)], vistos(), em=T0)
    n = (
        await session.execute(select(func.count()).select_from(CadastroErpPendenteRow))
    ).scalar_one()
    linhas = (await session.execute(select(CadastroErpRegrasRow))).scalars().all()
    assert (n, len(linhas)) == (2, 1)


async def test_apagar_a_loja_leva_regras_e_fila(session: AsyncSession) -> None:
    loja = await RepositorioLojasSql(session).criar("Loja")
    repo = RepositorioCadastroErpSql(session)
    await repo.salvar_regras(loja, regras_ricas(), em=T0)
    await repo.registrar_leitura(loja, [pendente(1)], vistos(), em=T0)
    await session.commit()
    await session.execute(text("DELETE FROM lojas WHERE id = :l"), {"l": loja})
    await session.commit()
    assert await repo.listar_pendentes(loja) == []
    assert await repo.obter_vistos(loja) is None
    assert await session.scalar(select(func.count()).select_from(CadastroErpRegrasRow)) == 0


# --- ultimo bom (conexao_erp) ------------------------------------------------------------------

EM = datetime(2026, 12, 15, 12, 30, tzinfo=UTC)
EM2 = datetime(2026, 12, 15, 13, 30, tzinfo=UTC)


async def test_sincronizacao_ok_grava_o_ultimo_bom_e_o_erro_nao_mexe(
    session: AsyncSession,
) -> None:
    loja = await RepositorioLojasSql(session).criar("Loja")
    repo = RepositorioConexaoErpSql(session)
    await repo.salvar(ConexaoErp(loja_id=loja, system_unit_id=1, ativo=True))
    await repo.registrar_sincronizacao(loja, em=EM, status="ok", relatorio={"importados": 120})
    await session.commit()
    c = await repo.obter(loja)
    assert c is not None
    assert (c.ultimo_bom_importados, c.ultimo_bom_em) == (120, EM)

    for status in ("parcial", "erro"):
        await repo.registrar_sincronizacao(loja, em=EM2, status=status, relatorio={"importados": 0})
    await repo.registrar_sincronizacao(loja, em=EM2, status="erro", relatorio=None)
    await session.commit()
    c = await repo.obter(loja)
    assert c is not None
    assert (c.ultimo_status, c.ultima_sincronizacao_em) == ("erro", EM2)
    assert (c.ultimo_bom_importados, c.ultimo_bom_em) == (120, EM)

    await repo.registrar_sincronizacao(loja, em=EM2, status="ok", relatorio={"importados": 40})
    await session.commit()
    c = await repo.obter(loja)
    assert c is not None
    assert (c.ultimo_bom_importados, c.ultimo_bom_em) == (40, EM2)


async def test_sincronizacao_ok_sem_importados_no_relatorio_nao_quebra(
    session: AsyncSession,
) -> None:
    loja = await RepositorioLojasSql(session).criar("Loja")
    repo = RepositorioConexaoErpSql(session)
    await repo.salvar(ConexaoErp(loja_id=loja, system_unit_id=1, ativo=True))
    await repo.registrar_sincronizacao(loja, em=EM, status="ok", relatorio=None)
    await repo.registrar_sincronizacao(loja, em=EM, status="ok", relatorio={"produtos": 3})
    await session.commit()
    c = await repo.obter(loja)
    assert c is not None
    assert (c.ultimo_status, c.ultimo_bom_importados, c.ultimo_bom_em) == ("ok", None, None)
