"""Guarda da chave do Mercado Phone no Postgres real (spec 025): upsert, cifra, CASCADE."""

from __future__ import annotations

import uuid
from uuid import UUID

import pytest
from cryptography.fernet import Fernet
from sqlalchemy import delete, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.outbound.cripto.fernet import CofreFernet
from app.adapters.outbound.db.credencial_erp import RepositorioCredencialErpSql
from app.adapters.outbound.db.models import Loja
from app.application.config.credencial_erp import (
    CofreIndisponivel,
    CredencialIlegivel,
    EstadoCredencial,
)
from app.domain.credencial_erp import (
    CredencialMercadoPhone,
    TipoCredencial,
    interpretar_credencial,
)
from tests.integration.conftest import aplicar_migrations
from tests.integration.test_migration_0018 import _descer_para, _nova_loja, _sql

pytestmark = pytest.mark.integration

MESTRA = Fernet.generate_key().decode()
TOKEN = CredencialMercadoPhone(TipoCredencial.TOKEN_LINK, "mpl_abc12345segredo")
CHAVE = CredencialMercadoPhone(TipoCredencial.CHAVE, "mpk_zzz98765outra")


async def _loja(session: AsyncSession) -> UUID:
    loja = Loja(nome="L")
    session.add(loja)
    await session.flush()
    return loja.id


def _repo(session: AsyncSession, mestra: str | None = MESTRA) -> RepositorioCredencialErpSql:
    return RepositorioCredencialErpSql(session, CofreFernet(mestra))


async def test_sem_chave_obter_none_e_estado_nao_configurada(session: AsyncSession) -> None:
    repo = _repo(session)
    loja = await _loja(session)
    assert await repo.obter(loja) is None
    assert await repo.estado(loja) == EstadoCredencial(
        configurada=False, tipo=None, atualizada_em=None
    )


async def test_salva_e_obtem_a_credencial_original(session: AsyncSession) -> None:
    repo = _repo(session)
    loja = await _loja(session)
    await repo.salvar(loja, TOKEN)
    assert await repo.obter(loja) == TOKEN
    estado = await repo.estado(loja)
    assert estado.configurada is True
    assert estado.tipo is TipoCredencial.TOKEN_LINK
    assert estado.atualizada_em is not None


async def test_coluna_nao_contem_o_texto_colado(session: AsyncSession) -> None:
    repo = _repo(session)
    loja = await _loja(session)
    colado = f"  https://platform.mercadophone.tech/mcp/platform/?key={TOKEN.valor}\n"
    await repo.salvar(loja, interpretar_credencial(colado))
    linha = (
        await session.execute(
            text("SELECT valor_cifrado, tipo, provedor FROM credencial_erp WHERE loja_id = :l"),
            {"l": loja},
        )
    ).one()
    bruto = bytes(linha.valor_cifrado)
    assert TOKEN.valor.encode() not in bruto
    assert b"mercadophone" not in bruto
    assert "abc12345segredo" not in bruto.decode("latin-1")
    assert (linha.tipo, linha.provedor) == ("token_link", "mercadophone")


async def test_salvar_duas_vezes_deixa_uma_linha_com_atualizada_em_novo(
    session: AsyncSession,
) -> None:
    repo = _repo(session)
    loja = await _loja(session)
    await repo.salvar(loja, TOKEN)
    primeiro = (await repo.estado(loja)).atualizada_em
    await repo.salvar(loja, CHAVE)
    segundo = await repo.estado(loja)
    total = (
        await session.execute(
            text("SELECT count(*) FROM credencial_erp WHERE loja_id = :l"), {"l": loja}
        )
    ).scalar_one()
    assert total == 1
    assert await repo.obter(loja) == CHAVE
    assert segundo.tipo is TipoCredencial.CHAVE
    assert primeiro is not None and segundo.atualizada_em is not None
    assert segundo.atualizada_em > primeiro


async def test_lojas_diferentes_tem_chaves_diferentes(session: AsyncSession) -> None:
    repo = _repo(session)
    a, b = await _loja(session), await _loja(session)
    await repo.salvar(a, TOKEN)
    await repo.salvar(b, CHAVE)
    assert await repo.obter(a) == TOKEN
    assert await repo.obter(b) == CHAVE


async def test_remover_e_idempotente(session: AsyncSession) -> None:
    repo = _repo(session)
    loja = await _loja(session)
    await repo.remover(loja)  # nada para remover
    await repo.salvar(loja, TOKEN)
    await repo.remover(loja)
    await repo.remover(loja)
    assert await repo.obter(loja) is None
    assert (await repo.estado(loja)).configurada is False


async def test_estado_nao_decifra(session: AsyncSession) -> None:
    loja = await _loja(session)
    await _repo(session).salvar(loja, TOKEN)
    sem_mestra = _repo(session, None)
    estado = await sem_mestra.estado(loja)
    assert estado.configurada is True
    assert estado.tipo is TipoCredencial.TOKEN_LINK


async def test_salvar_sem_chave_mestra_recusa_e_nao_grava(session: AsyncSession) -> None:
    loja = await _loja(session)
    repo = _repo(session, None)
    with pytest.raises(CofreIndisponivel):
        await repo.salvar(loja, TOKEN)
    assert (await repo.estado(loja)).configurada is False


async def test_obter_com_outra_chave_mestra_e_ilegivel(session: AsyncSession) -> None:
    loja = await _loja(session)
    await _repo(session).salvar(loja, TOKEN)
    outro = _repo(session, Fernet.generate_key().decode())
    with pytest.raises(CredencialIlegivel):
        await outro.obter(loja)


async def test_apagar_a_loja_leva_a_credencial(session: AsyncSession) -> None:
    repo = _repo(session)
    loja = await _loja(session)
    await repo.salvar(loja, TOKEN)
    await session.execute(delete(Loja).where(Loja.id == loja))
    total = (await session.execute(text("SELECT count(*) FROM credencial_erp"))).scalar_one()
    assert total == 0


async def test_checks_recusam_tipo_e_provedor_invalidos(session: AsyncSession) -> None:
    loja = await _loja(session)
    with pytest.raises(IntegrityError):
        async with session.begin_nested():
            await session.execute(
                text(
                    "INSERT INTO credencial_erp (loja_id, tipo, valor_cifrado) "
                    "VALUES (:l, 'qualquer', :v)"
                ),
                {"l": loja, "v": b"x"},
            )
    with pytest.raises(IntegrityError):
        async with session.begin_nested():
            await session.execute(
                text(
                    "INSERT INTO credencial_erp (loja_id, provedor, tipo, valor_cifrado) "
                    "VALUES (:l, 'outro', 'chave', :v)"
                ),
                {"l": loja, "v": b"x"},
            )


async def _tabela_existe(url: str) -> bool:
    return bool(await _sql(url, "SELECT 1 FROM pg_tables WHERE tablename = 'credencial_erp'"))


async def test_migration_0020_sobe_com_dados_e_desce_sem_erro(db_url: str) -> None:
    await aplicar_migrations(db_url, "0019")
    assert not await _tabela_existe(db_url)
    loja: uuid.UUID = await _nova_loja(db_url)

    await aplicar_migrations(db_url, "head")
    assert await _tabela_existe(db_url)
    await _sql(
        db_url,
        "INSERT INTO credencial_erp (loja_id, tipo, valor_cifrado) VALUES (:l, 'chave', :v)",
        l=loja,
        v=b"x",
    )
    (linha,) = await _sql(db_url, "SELECT provedor, atualizada_em FROM credencial_erp")
    assert linha["provedor"] == "mercadophone"
    assert linha["atualizada_em"] is not None

    await _descer_para(db_url, "0019")
    assert not await _tabela_existe(db_url)
    (existe,) = await _sql(db_url, "SELECT count(*) AS n FROM lojas")
    assert existe["n"] == 1  # a loja fica; so a tabela some

    await aplicar_migrations(db_url, "head")
    assert await _tabela_existe(db_url)
