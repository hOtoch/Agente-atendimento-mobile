"""Migration 0022 (spec 031): uma conversa por lead; junta as duplicadas na mais recente."""

import uuid
from datetime import datetime

import pytest
from sqlalchemy.exc import IntegrityError

from tests.integration.conftest import aplicar_migrations
from tests.integration.test_migration_0018 import _descer_para, _nova_loja, _sql

pytestmark = pytest.mark.integration

# Toda FK para `conversas` que a migration precisa mover. Uma FK nova no futuro quebra este
# teste: some-se aqui e confirme que a migration (que le as FKs do catalogo) a cobre.
FKS_PARA_CONVERSAS = {
    ("mensagens", "conversa_id"),
    ("rastro_turno", "conversa_id"),
    ("apontamentos", "conversa_id"),  # spec 033 (0024): SET NULL, nada a mover
}


async def _novo_lead(url: str, loja: uuid.UUID, telefone: str) -> uuid.UUID:
    lead = uuid.uuid4()
    await _sql(
        url,
        "INSERT INTO leads (id, loja_id, canal, telefone, etapa, dono) "
        "VALUES (:id, :loja, 'webchat', :tel, 'novo_contato', 'ia')",
        id=lead,
        loja=loja,
        tel=telefone,
    )
    return lead


async def _nova_conversa(url: str, loja: uuid.UUID, lead: uuid.UUID, criado_em: str) -> uuid.UUID:
    conversa = uuid.uuid4()
    await _sql(
        url,
        "INSERT INTO conversas (id, loja_id, lead_id, canal, criado_em) "
        "VALUES (:id, :loja, :lead, 'webchat', :em)",
        id=conversa,
        loja=loja,
        lead=lead,
        em=datetime.fromisoformat(criado_em),
    )
    return conversa


async def _nova_mensagem(url: str, loja: uuid.UUID, conversa: uuid.UUID, ext: str) -> None:
    await _sql(
        url,
        "INSERT INTO mensagens (id, loja_id, conversa_id, canal, direcao, conteudo, id_externo) "
        "VALUES (:id, :loja, :conversa, 'webchat', 'entrada', 'oi', :ext)",
        id=uuid.uuid4(),
        loja=loja,
        conversa=conversa,
        ext=ext,
    )


async def _novo_rastro(url: str, loja: uuid.UUID, lead: uuid.UUID, conversa: uuid.UUID) -> None:
    await _sql(
        url,
        "INSERT INTO rastro_turno (id, loja_id, lead_id, conversa_id, rodada) "
        "VALUES (:id, :loja, :lead, :conversa, 1)",
        id=uuid.uuid4(),
        loja=loja,
        lead=lead,
        conversa=conversa,
    )


async def test_fks_para_conversas_conhecidas(db_url: str) -> None:
    await aplicar_migrations(db_url, "head")
    linhas = await _sql(
        db_url,
        "SELECT tc.table_name AS tabela, kcu.column_name AS coluna "
        "FROM information_schema.table_constraints tc "
        "JOIN information_schema.key_column_usage kcu "
        "  ON kcu.constraint_name = tc.constraint_name AND kcu.table_schema = tc.table_schema "
        "JOIN information_schema.constraint_column_usage ccu "
        "  ON ccu.constraint_name = tc.constraint_name AND ccu.table_schema = tc.table_schema "
        "WHERE tc.constraint_type = 'FOREIGN KEY' AND ccu.table_name = 'conversas'",
    )
    assert {(r["tabela"], r["coluna"]) for r in linhas} == FKS_PARA_CONVERSAS


async def test_junta_duplicadas_na_mais_recente_com_as_filhas(db_url: str) -> None:
    await aplicar_migrations(db_url, "0021")
    loja = await _nova_loja(db_url)
    lead = await _novo_lead(db_url, loja, "sessao-1")
    outro_lead = await _novo_lead(db_url, loja, "sessao-2")
    antiga = await _nova_conversa(db_url, loja, lead, "2026-12-01 10:00:00+00:00")
    meio = await _nova_conversa(db_url, loja, lead, "2026-12-02 10:00:00+00:00")
    recente = await _nova_conversa(db_url, loja, lead, "2026-12-03 10:00:00+00:00")
    solta = await _nova_conversa(db_url, loja, outro_lead, "2026-12-01 10:00:00+00:00")
    for i, conversa in enumerate((antiga, meio, recente, solta)):
        await _nova_mensagem(db_url, loja, conversa, f"m{i}")
    await _novo_rastro(db_url, loja, lead, antiga)
    await _novo_rastro(db_url, loja, lead, meio)

    await aplicar_migrations(db_url, "head")

    conversas = await _sql(db_url, "SELECT id, lead_id FROM conversas ORDER BY lead_id, id")
    assert {c["id"] for c in conversas} == {recente, solta}
    mensagens = await _sql(db_url, "SELECT conversa_id FROM mensagens")
    assert sorted(str(m["conversa_id"]) for m in mensagens) == sorted(
        [str(recente)] * 3 + [str(solta)]
    )
    rastros = await _sql(db_url, "SELECT conversa_id FROM rastro_turno")
    assert [r["conversa_id"] for r in rastros] == [recente, recente]


async def test_indice_passa_a_ser_unico_e_desce_para_nao_unico(db_url: str) -> None:
    await aplicar_migrations(db_url, "head")
    loja = await _nova_loja(db_url)
    lead = await _novo_lead(db_url, loja, "sessao-1")
    await _nova_conversa(db_url, loja, lead, "2026-12-01 10:00:00+00:00")
    with pytest.raises(IntegrityError):
        await _nova_conversa(db_url, loja, lead, "2026-12-02 10:00:00+00:00")

    await _descer_para(db_url, "0021")
    await _nova_conversa(db_url, loja, lead, "2026-12-03 10:00:00+00:00")  # volta a aceitar
    (indice,) = await _sql(
        db_url, "SELECT indexdef FROM pg_indexes WHERE indexname = 'ix_conversas_lead_id'"
    )
    assert "UNIQUE" not in str(indice["indexdef"])

    await aplicar_migrations(db_url, "head")  # sobe de novo, juntando a duplicada
    assert len(await _sql(db_url, "SELECT 1 FROM conversas")) == 1
