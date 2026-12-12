"""RepositorioRegrasEquipeSql contra Postgres real (spec 033)."""

from __future__ import annotations

import uuid

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.outbound.db.apontamentos import RepositorioApontamentosSql
from app.adapters.outbound.db.config import RepositorioLojasSql
from app.adapters.outbound.db.regras_equipe import RepositorioRegrasEquipeSql
from app.application.apontamentos import NovoApontamento
from app.domain.apontamentos import OrigemApontamento

pytestmark = pytest.mark.integration


async def _loja(session: AsyncSession, nome: str) -> uuid.UUID:
    loja_id = await RepositorioLojasSql(session).criar(nome)
    await session.commit()
    return loja_id


async def test_criar_e_listar_em_ordem_de_criacao(session: AsyncSession) -> None:
    loja = await _loja(session, "A")
    repo = RepositorioRegrasEquipeSql(session)

    r1 = await repo.criar(loja, "Nunca ofereça modelo sem estoque.")
    r2 = await repo.criar(loja, "Cumprimente pelo nome.")
    r3 = await repo.criar(loja, "Não prometa prazo de entrega.")
    await session.commit()

    regras = await repo.listar(loja)
    assert [r.id for r in regras] == [r1.id, r2.id, r3.id]
    assert [r.texto for r in regras] == [
        "Nunca ofereça modelo sem estoque.",
        "Cumprimente pelo nome.",
        "Não prometa prazo de entrega.",
    ]
    assert regras[0].loja_id == loja
    assert regras[0].apontamento_id is None and regras[0].criado_por is None
    assert regras[0].criado_em is not None and regras[0].atualizado_em is not None
    assert await repo.contar(loja) == 3


async def test_regras_sao_por_loja(session: AsyncSession) -> None:
    a = await _loja(session, "A")
    b = await _loja(session, "B")
    repo = RepositorioRegrasEquipeSql(session)
    ra = await repo.criar(a, "Só da A.")
    await repo.criar(b, "Só da B.")
    await session.commit()

    assert [r.texto for r in await repo.listar(a)] == ["Só da A."]
    assert [r.texto for r in await repo.listar(b)] == ["Só da B."]
    assert (await repo.contar(a), await repo.contar(b)) == (1, 1)
    assert await repo.listar(uuid.uuid4()) == []
    assert await repo.contar(uuid.uuid4()) == 0

    # outra loja nao edita nem apaga
    assert await repo.editar(b, ra.id, "invasor") is None
    assert not await repo.apagar(b, ra.id)
    assert [r.texto for r in await repo.listar(a)] == ["Só da A."]


async def test_editar_troca_o_texto_e_mantem_a_ordem(session: AsyncSession) -> None:
    loja = await _loja(session, "A")
    repo = RepositorioRegrasEquipeSql(session)
    r1 = await repo.criar(loja, "Primeira.")
    r2 = await repo.criar(loja, "Segunda.")
    await session.commit()

    editada = await repo.editar(loja, r1.id, "Primeira, revista.")
    await session.commit()

    assert editada is not None
    assert (editada.id, editada.texto) == (r1.id, "Primeira, revista.")
    assert editada.atualizado_em >= r1.atualizado_em
    assert [r.id for r in await repo.listar(loja)] == [r1.id, r2.id]
    assert await repo.editar(loja, uuid.uuid4(), "nada") is None


async def test_apagar(session: AsyncSession) -> None:
    loja = await _loja(session, "A")
    repo = RepositorioRegrasEquipeSql(session)
    r1 = await repo.criar(loja, "Primeira.")
    await repo.criar(loja, "Segunda.")
    await session.commit()

    assert await repo.apagar(loja, r1.id)
    assert [r.texto for r in await repo.listar(loja)] == ["Segunda."]
    assert not await repo.apagar(loja, r1.id)
    assert await repo.contar(loja) == 1


async def test_check_recusa_texto_vazio_e_acima_de_300(session: AsyncSession) -> None:
    loja = await _loja(session, "A")
    repo = RepositorioRegrasEquipeSql(session)
    for texto in ("", "x" * 301):
        with pytest.raises(IntegrityError):
            await repo.criar(loja, texto)
        await session.rollback()
    ok = await repo.criar(loja, "x" * 300)
    assert len(ok.texto) == 300


async def test_regra_ligada_ao_apontamento_sobrevive_a_ele(session: AsyncSession) -> None:
    loja = await _loja(session, "A")
    aps = RepositorioApontamentosSql(session)
    ap = await aps.criar(
        NovoApontamento(
            loja_id=loja,
            conversa_id=None,
            mensagem_id=None,
            usuario_id=None,
            origem=OrigemApontamento.SIMULADOR,
            texto_original="t",
            correcao="c",
        )
    )
    repo = RepositorioRegrasEquipeSql(session)
    regra = await repo.criar(loja, "Regra.", apontamento_id=ap.id)
    await session.commit()
    assert regra.apontamento_id == ap.id

    await session.execute(text("DELETE FROM apontamentos WHERE id = :id"), {"id": ap.id})
    await session.commit()

    (lida,) = await repo.listar(loja)
    assert lida.apontamento_id is None


async def test_apagar_a_loja_leva_as_regras(session: AsyncSession) -> None:
    loja = await _loja(session, "A")
    repo = RepositorioRegrasEquipeSql(session)
    await repo.criar(loja, "Regra.")
    await session.commit()

    await session.execute(text("DELETE FROM lojas WHERE id = :id"), {"id": loja})
    await session.commit()

    assert await repo.listar(loja) == []


async def test_travar_loja_nao_quebra(session: AsyncSession) -> None:
    loja = await _loja(session, "A")
    repo = RepositorioRegrasEquipeSql(session)
    await repo.travar_loja(loja)
    await repo.travar_loja(uuid.uuid4())  # loja inexistente: sem erro
