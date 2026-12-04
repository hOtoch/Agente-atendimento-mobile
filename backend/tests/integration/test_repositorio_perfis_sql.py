"""RepositorioPerfisSql e LeitorPerfilAtivoSql contra Postgres real, mais a migration 0012."""

import asyncio
import uuid
from collections.abc import AsyncIterator

import pytest
from alembic import command
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.adapters.outbound.db.config import RepositorioLojasSql
from app.adapters.outbound.db.perfil_atendimento import (
    LeitorPerfilAtivoPorFabrica,
    LeitorPerfilAtivoSql,
    RepositorioPerfisSql,
)
from app.application.perfil_atendimento.casos_de_uso import CasosPerfilDono
from app.application.perfil_atendimento.portas import RepositorioPerfis
from app.domain.perfil_atendimento import (
    PerfilAtendimento,
    SituacaoPerfil,
    VozExtraida,
    aprovar,
    concluir_leitura,
    substituir,
)
from tests.contract.contrato_repositorio_perfis import (
    AGORA,
    CONVERSAS,
    RESPOSTAS,
    ContratoRepositorioPerfis,
    nova_em_leitura,
    nova_em_revisao,
)
from tests.integration.conftest import alembic_config, aplicar_migrations

pytestmark = pytest.mark.integration


class TestRepositorioPerfisSql(ContratoRepositorioPerfis):
    """A mesma suite de contrato da memoria, agora com FK de loja de verdade."""

    @pytest.fixture
    async def loja_a(self, session: AsyncSession) -> uuid.UUID:
        return await RepositorioLojasSql(session).criar("Loja A")

    @pytest.fixture
    async def loja_b(self, session: AsyncSession) -> uuid.UUID:
        return await RepositorioLojasSql(session).criar("Loja B")

    @pytest.fixture
    async def repo(self, session: AsyncSession) -> RepositorioPerfis:
        return RepositorioPerfisSql(session)


# --- especificos do SQL ------------------------------------------------------------------------


async def test_ida_e_volta_depois_do_commit(session: AsyncSession) -> None:
    loja = await RepositorioLojasSql(session).criar("Loja")
    repo = RepositorioPerfisSql(session)
    criada = await repo.criar_versao(loja, nova_em_leitura())
    await session.commit()
    session.expire_all()
    lida = await repo.obter(criada.id)
    assert lida is not None
    assert lida.respostas == RESPOSTAS
    assert lida.conversas == CONVERSAS
    assert lida.criado_em.tzinfo is not None


async def test_jsonb_guarda_enums_como_texto_e_conjunto_ordenado(session: AsyncSession) -> None:
    loja = await RepositorioLojasSql(session).criar("Loja")
    criada = await RepositorioPerfisSql(session).criar_versao(loja, nova_em_leitura())
    linha = (
        (
            await session.execute(
                text("SELECT respostas, conversas, voz FROM perfis_atendimento WHERE id = :i"),
                {"i": criada.id},
            )
        )
        .mappings()
        .one()
    )
    assert linha["respostas"]["tom"] == "descontraido"
    assert linha["respostas"]["diferenciais"] == ["entrega_mesmo_dia", "garantia_propria"]
    assert linha["conversas"][0][0] == ["cliente", "oi, tem iphone?"]
    assert linha["voz"] is None


async def test_salvar_com_conversas_none_grava_null(session: AsyncSession) -> None:
    loja = await RepositorioLojasSql(session).criar("Loja")
    repo = RepositorioPerfisSql(session)
    criada = await repo.criar_versao(loja, nova_em_leitura())
    await repo.salvar(concluir_leitura(criada, VozExtraida(), ()))
    (conversas,) = (
        await session.execute(
            text("SELECT conversas FROM perfis_atendimento WHERE id = :i"), {"i": criada.id}
        )
    ).one()
    assert conversas is None


async def test_numero_repetido_na_loja_e_recusado(session: AsyncSession) -> None:
    loja = await RepositorioLojasSql(session).criar("Loja")
    await RepositorioPerfisSql(session).criar_versao(loja, nova_em_revisao())
    with pytest.raises(IntegrityError):
        await session.execute(
            text(
                "INSERT INTO perfis_atendimento (id, loja_id, numero, situacao, respostas) "
                "VALUES (:id, :l, 1, 'em_revisao', '{}'::jsonb)"
            ),
            {"id": uuid.uuid4(), "l": loja},
        )


async def test_situacao_invalida_e_recusada(session: AsyncSession) -> None:
    loja = await RepositorioLojasSql(session).criar("Loja")
    with pytest.raises(IntegrityError):
        await session.execute(
            text(
                "INSERT INTO perfis_atendimento (id, loja_id, numero, situacao, respostas) "
                "VALUES (:id, :l, 1, 'qualquer', '{}'::jsonb)"
            ),
            {"id": uuid.uuid4(), "l": loja},
        )


async def test_apagar_a_loja_apaga_as_versoes(session: AsyncSession) -> None:
    loja = await RepositorioLojasSql(session).criar("Loja")
    await RepositorioPerfisSql(session).criar_versao(loja, nova_em_revisao())
    await session.execute(text("DELETE FROM lojas WHERE id = :l"), {"l": loja})
    (n,) = (await session.execute(text("SELECT count(*) FROM perfis_atendimento"))).one()
    assert n == 0


async def test_definir_ativo_em_loja_inexistente_nao_cria_nada(session: AsyncSession) -> None:
    repo = RepositorioPerfisSql(session)
    await repo.definir_ativo(uuid.uuid4(), False)
    assert await repo.ativo(uuid.uuid4()) is True


async def test_salvar_se_situacao_ignora_a_linha_velha_do_identity_map(
    session: AsyncSession, fabrica: async_sessionmaker[AsyncSession]
) -> None:
    """A sessao do job ja tem a v1 `em_leitura` em cache quando outra sessao a substitui."""
    loja = await RepositorioLojasSql(session).criar("Loja")
    criada = await RepositorioPerfisSql(session).criar_versao(loja, nova_em_leitura())
    await session.commit()

    job = RepositorioPerfisSql(session)
    em_cache = await job.obter(criada.id)  # a linha fica no identity map desta sessao
    assert em_cache is not None and em_cache.situacao is SituacaoPerfil.EM_LEITURA

    async with fabrica() as outra:  # o dono reenvia: a API substitui a v1 e comita
        repo_api = RepositorioPerfisSql(outra)
        await repo_api.salvar(substituir(criada))
        await outra.commit()

    gravou = await job.salvar_se_situacao(
        concluir_leitura(criada, VozExtraida(cumprimento="Fala!"), ()), SituacaoPerfil.EM_LEITURA
    )
    await session.commit()

    assert gravou is False
    async with fabrica() as conferencia:
        (linha,) = (
            await conferencia.execute(
                text("SELECT situacao, voz, conversas FROM perfis_atendimento WHERE id = :i"),
                {"i": criada.id},
            )
        ).all()
    assert linha.situacao == "substituido"
    assert linha.voz is None
    assert linha.conversas is None
    visto = await job.obter(criada.id)
    assert visto is not None and visto.situacao is SituacaoPerfil.SUBSTITUIDO


async def test_salvar_se_situacao_atualiza_a_linha_em_cache(session: AsyncSession) -> None:
    loja = await RepositorioLojasSql(session).criar("Loja")
    repo = RepositorioPerfisSql(session)
    criada = await repo.criar_versao(loja, nova_em_leitura())
    assert await repo.obter(criada.id) is not None
    voz = VozExtraida(cumprimento="Fala!")
    assert await repo.salvar_se_situacao(
        concluir_leitura(criada, voz, ("x",)), SituacaoPerfil.EM_LEITURA
    )
    lida = await repo.obter(criada.id)
    assert lida is not None
    assert lida.situacao is SituacaoPerfil.EM_REVISAO
    assert lida.voz == voz
    assert lida.divergencias == ("x",)
    assert lida.conversas is None


class _FilaFalsa:
    async def enfileirar(self, versao_id: uuid.UUID) -> None:
        return None


async def test_dois_envios_simultaneos_deixam_so_uma_versao_viva(
    session: AsyncSession, fabrica: async_sessionmaker[AsyncSession]
) -> None:
    """Revisao 1 do PR #189: duplo clique em "enviar". Cada envio roda na propria sessao e
    transacao; o segundo espera a trava da loja, ve a primeira e a substitui."""
    loja = await RepositorioLojasSql(session).criar("Loja")
    await session.commit()

    async def enviar() -> None:
        async with fabrica() as s:
            await CasosPerfilDono(RepositorioPerfisSql(s), _FilaFalsa()).enviar_versao(
                loja, RESPOSTAS, [], consentimento=False
            )
            await s.commit()

    await asyncio.gather(enviar(), enviar(), enviar())

    async with fabrica() as conferencia:
        versoes = await RepositorioPerfisSql(conferencia).versoes(loja)
    vivas = [v for v in versoes if v.situacao is SituacaoPerfil.EM_REVISAO]
    assert sorted(v.numero for v in versoes) == [1, 2, 3]
    assert len(vivas) == 1 and vivas[0].numero == 3


# --- leitor do perfil em vigor -----------------------------------------------------------------


async def test_leitor_sem_versao_devolve_none(session: AsyncSession) -> None:
    loja = await RepositorioLojasSql(session).criar("Loja")
    assert await LeitorPerfilAtivoSql(session).perfil_ativo(loja) is None


async def test_leitor_ignora_versao_em_revisao(session: AsyncSession) -> None:
    loja = await RepositorioLojasSql(session).criar("Loja")
    await RepositorioPerfisSql(session).criar_versao(loja, nova_em_revisao())
    assert await LeitorPerfilAtivoSql(session).perfil_ativo(loja) is None


async def test_leitor_devolve_a_aprovada_mais_recente(session: AsyncSession) -> None:
    loja = await RepositorioLojasSql(session).criar("Loja")
    repo = RepositorioPerfisSql(session)
    velha = await repo.criar_versao(loja, nova_em_revisao())
    await repo.salvar(aprovar(velha, AGORA))
    voz = VozExtraida(cumprimento="Fala!", expressoes=("bora",))
    nova = await repo.criar_versao(loja, nova_em_revisao(voz=voz))
    await repo.salvar(aprovar(nova, AGORA))
    perfil = await LeitorPerfilAtivoSql(session).perfil_ativo(loja)
    assert perfil == PerfilAtendimento(respostas=RESPOSTAS, voz=voz)


async def test_leitor_volta_ao_padrao_quando_desativado(session: AsyncSession) -> None:
    loja = await RepositorioLojasSql(session).criar("Loja")
    repo = RepositorioPerfisSql(session)
    await repo.salvar(aprovar(await repo.criar_versao(loja, nova_em_revisao()), AGORA))
    leitor = LeitorPerfilAtivoSql(session)
    assert await leitor.perfil_ativo(loja) is not None
    await repo.definir_ativo(loja, False)
    assert await leitor.perfil_ativo(loja) is None
    await repo.definir_ativo(loja, True)
    assert await leitor.perfil_ativo(loja) is not None


async def test_leitor_nao_mistura_lojas(session: AsyncSession) -> None:
    a = await RepositorioLojasSql(session).criar("A")
    b = await RepositorioLojasSql(session).criar("B")
    repo = RepositorioPerfisSql(session)
    await repo.salvar(aprovar(await repo.criar_versao(a, nova_em_revisao()), AGORA))
    assert await LeitorPerfilAtivoSql(session).perfil_ativo(b) is None


@pytest.fixture
async def fabrica(session: AsyncSession) -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    yield async_sessionmaker(session.bind, expire_on_commit=False)


async def test_leitor_por_fabrica_abre_sessao_propria(
    session: AsyncSession, fabrica: async_sessionmaker[AsyncSession]
) -> None:
    loja = await RepositorioLojasSql(session).criar("Loja")
    repo = RepositorioPerfisSql(session)
    await repo.salvar(aprovar(await repo.criar_versao(loja, nova_em_revisao()), AGORA))
    await session.commit()
    perfil = await LeitorPerfilAtivoPorFabrica(fabrica).perfil_ativo(loja)
    assert perfil is not None and perfil.respostas == RESPOSTAS


# --- migration 0012 ----------------------------------------------------------------------------


async def _consultar(db_url: str, sql: str, **params: object) -> list[dict[str, object]]:
    engine = create_async_engine(db_url)
    try:
        async with engine.begin() as conn:
            r = await conn.execute(text(sql), params)
            return [dict(m) for m in r.mappings()] if r.returns_rows else []
    finally:
        await engine.dispose()


async def test_0012_lojas_existentes_ficam_ativas_e_sem_versao(db_url: str) -> None:
    await aplicar_migrations(db_url, "0011")
    loja = uuid.uuid4()
    await _consultar(db_url, "INSERT INTO lojas (id, nome) VALUES (:id, 'Antiga')", id=loja)

    await aplicar_migrations(db_url, "head")

    (linha,) = await _consultar(
        db_url, "SELECT perfil_atendimento_ativo FROM lojas WHERE id = :id", id=loja
    )
    assert linha["perfil_atendimento_ativo"] is True
    (contagem,) = await _consultar(db_url, "SELECT count(*) AS n FROM perfis_atendimento")
    assert contagem["n"] == 0


async def test_0012_downgrade_e_upgrade_de_novo(db_url: str) -> None:
    await aplicar_migrations(db_url, "head")
    engine = create_async_engine(db_url)
    try:
        async with engine.connect() as conn:

            def _descer(sync_conn) -> None:  # type: ignore[no-untyped-def]
                cfg = alembic_config(db_url)
                cfg.attributes["connection"] = sync_conn
                command.downgrade(cfg, "-1")

            await conn.run_sync(_descer)
            await conn.commit()

            def _ler(c):  # type: ignore[no-untyped-def]
                insp = inspect(c)
                return (
                    "perfis_atendimento" in insp.get_table_names(),
                    {col["name"] for col in insp.get_columns("lojas")},
                )

            existe, colunas = await conn.run_sync(_ler)
            assert not existe
            assert "perfil_atendimento_ativo" not in colunas
    finally:
        await engine.dispose()
    await aplicar_migrations(db_url, "head")
    (linha,) = await _consultar(db_url, "SELECT count(*) AS n FROM perfis_atendimento")
    assert linha["n"] == 0


async def test_0012_indices_existem(db_url: str) -> None:
    await aplicar_migrations(db_url, "head")
    linhas = await _consultar(
        db_url, "SELECT indexname FROM pg_indexes WHERE tablename = 'perfis_atendimento'"
    )
    nomes = {str(linha["indexname"]) for linha in linhas}
    assert {
        "ix_perfis_atendimento_loja_id_numero",
        "ix_perfis_atendimento_situacao",
        "uq_perfis_atendimento_loja_id",
    } <= nomes
