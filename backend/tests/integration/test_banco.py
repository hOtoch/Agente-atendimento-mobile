import uuid

import pytest
from alembic import command
from sqlalchemy import inspect, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from app.adapters.outbound.db.models import Conversa, Lead, Loja, Mensagem
from app.adapters.outbound.db.repositorios import MensagemRepositorio
from tests.integration.conftest import alembic_config, aplicar_migrations

pytestmark = pytest.mark.integration

TABELAS = {
    "lojas",
    "vendedores",
    "leads",
    "conversas",
    "mensagens",
    "fichas",
    "eventos",
    "perfil_loja",
    "regras_preco",
    "taxas",
    "tabela_troca",
    "estoque_local",
    "mapeamento_sku",
    "config_followup",
    "conexao_erp",
    "pagamento_loja",
    "usuarios",
    "rastro_turno",
    "fotos_estoque",
    "onboarding_lojas",
    "perfis_atendimento",
}


async def _tabelas(url: str) -> set[str]:
    engine = create_async_engine(url)
    try:
        async with engine.connect() as conn:
            nomes = await conn.run_sync(lambda c: set(inspect(c).get_table_names()))
    finally:
        await engine.dispose()
    return nomes - {"alembic_version"}


async def test_migrations_sobem_e_descem(db_url: str) -> None:
    await aplicar_migrations(db_url, "head")
    assert await _tabelas(db_url) == TABELAS

    await aplicar_migrations(db_url, "base")
    assert await _tabelas(db_url) == set()

    await aplicar_migrations(db_url, "head")
    assert await _tabelas(db_url) == TABELAS


async def test_crud_basico_lead(session: AsyncSession) -> None:
    loja = Loja(nome="Loja Centro")
    session.add(loja)
    await session.flush()
    lead = Lead(loja_id=loja.id, telefone="5511999990000", canal="whatsapp", nome="Maria")
    session.add(lead)
    await session.flush()
    conversa = Conversa(loja_id=loja.id, lead_id=lead.id, canal="whatsapp")
    session.add(conversa)
    await session.flush()
    session.add(
        Mensagem(
            loja_id=loja.id,
            conversa_id=conversa.id,
            canal="whatsapp",
            direcao="entrada",
            tipo="texto",
            conteudo="Oi, tem iPhone 16?",
            id_externo="abc",
        )
    )
    loja_id, conversa_id = loja.id, conversa.id
    await session.commit()
    session.expire_all()

    lido = (
        await session.execute(select(Lead).where(Lead.telefone == "5511999990000"))
    ).scalar_one()
    assert lido.loja_id == loja_id
    assert lido.etapa == "novo_contato"
    assert lido.dono == "ia"
    assert lido.vendedor_id is None
    assert lido.criado_em.tzinfo is not None
    msg = (await session.execute(select(Mensagem))).scalar_one()
    assert msg.conteudo == "Oi, tem iPhone 16?"
    assert msg.conversa_id == conversa_id


async def test_idempotencia_mensagem(session: AsyncSession) -> None:
    loja = Loja(nome="Loja Centro")
    session.add(loja)
    await session.flush()
    lead = Lead(loja_id=loja.id, telefone="5511999990000", canal="whatsapp")
    session.add(lead)
    await session.flush()
    conversa = Conversa(loja_id=loja.id, lead_id=lead.id, canal="whatsapp")
    session.add(conversa)
    await session.flush()

    repo = MensagemRepositorio(session)
    dados = {
        "loja_id": loja.id,
        "conversa_id": conversa.id,
        "canal": "whatsapp",
        "direcao": "entrada",
        "tipo": "texto",
        "conteudo": "oi",
        "id_externo": "wamid.123",
    }
    primeira = await repo.inserir_se_nova(id=uuid.uuid4(), **dados)
    segunda = await repo.inserir_se_nova(id=uuid.uuid4(), **dados)
    outro_canal = await repo.inserir_se_nova(id=uuid.uuid4(), **{**dados, "canal": "webchat"})
    await session.commit()

    assert primeira is True
    assert segunda is False
    assert outro_canal is True
    total = (await session.execute(select(Mensagem))).scalars().all()
    assert len(total) == 2


async def _executar(url: str, sql: str, **params: object) -> list[dict[str, object]]:
    engine = create_async_engine(url)
    try:
        async with engine.begin() as conn:
            r = await conn.execute(text(sql), params)
            return [dict(m) for m in r.mappings()] if r.returns_rows else []
    finally:
        await engine.dispose()


async def test_0011_lojas_existentes_liberadas(db_url: str) -> None:
    """Lojas que ja existiam no deploy nao podem parar de atender; as novas nascem aguardando."""
    await aplicar_migrations(db_url, "0010")
    antiga = uuid.uuid4()
    await _executar(db_url, "INSERT INTO lojas (id, nome) VALUES (:id, 'Antiga')", id=antiga)

    await aplicar_migrations(db_url, "head")
    nova = uuid.uuid4()
    await _executar(db_url, "INSERT INTO lojas (id, nome) VALUES (:id, 'Nova')", id=nova)

    linhas = {
        r["id"]: r
        for r in await _executar(
            db_url, "SELECT id, situacao_agente, onboarding_enviado_em FROM lojas"
        )
    }
    assert linhas[antiga]["situacao_agente"] == "liberado"
    assert linhas[nova]["situacao_agente"] == "aguardando_onboarding"
    assert linhas[antiga]["onboarding_enviado_em"] is None


async def test_0011_check_recusa_situacao_invalida(db_url: str) -> None:
    await aplicar_migrations(db_url, "head")
    with pytest.raises(IntegrityError):
        await _executar(
            db_url,
            "INSERT INTO lojas (id, nome, situacao_agente) VALUES (:id, 'X', 'qualquer')",
            id=uuid.uuid4(),
        )


async def test_0011_downgrade_e_upgrade_de_novo(db_url: str) -> None:
    await aplicar_migrations(db_url, "head")
    engine = create_async_engine(db_url)
    try:
        async with engine.connect() as conn:

            def _descer(sync_conn) -> None:  # type: ignore[no-untyped-def]
                cfg = alembic_config(db_url)
                cfg.attributes["connection"] = sync_conn
                command.downgrade(cfg, "0010")

            await conn.run_sync(_descer)
            await conn.commit()
            colunas = await conn.run_sync(
                lambda c: {col["name"] for col in inspect(c).get_columns("lojas")}
            )
            tabelas = await conn.run_sync(lambda c: set(inspect(c).get_table_names()))
    finally:
        await engine.dispose()
    assert not {"situacao_agente", "onboarding_enviado_em"} & colunas
    assert "onboarding_lojas" not in tabelas
    await aplicar_migrations(db_url, "head")
