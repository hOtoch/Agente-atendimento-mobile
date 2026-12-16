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
from app.adapters.outbound.db.models import Conversa, Lead, Mensagem, UsuarioRow
from app.adapters.outbound.db.perfil_atendimento import (
    LeitorPerfilAtivoPorFabrica,
    LeitorPerfilAtivoSql,
    RepositorioPerfisSql,
)
from app.application.perfil_atendimento.casos_de_uso import CasosPerfilDono
from app.application.perfil_atendimento.portas import RepositorioPerfis
from app.application.relogio import RelogioParedeFalso
from app.domain.perfil_atendimento import (
    PerfilAtendimento,
    SituacaoPerfil,
    substituir,
)
from tests.contract.contrato_repositorio_perfis import (
    RESPOSTAS,
    ContratoRepositorioPerfis,
    Mensagens,
    nova,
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

    @pytest.fixture
    async def usuario(self, session: AsyncSession, loja_a: uuid.UUID) -> uuid.UUID:
        """O login de quem envia (a versao tem FK para `usuarios`)."""
        login = UsuarioRow(loja_id=loja_a, email="dono@loja.com", senha_hash="x")
        session.add(login)
        await session.flush()
        return login.id

    @pytest.fixture
    async def mensagem(self, session: AsyncSession, loja_a: uuid.UUID) -> Mensagens:
        lead = Lead(loja_id=loja_a, telefone="5511999990000", canal="whatsapp", nome="Maria")
        session.add(lead)
        await session.flush()
        conversa = Conversa(loja_id=loja_a, lead_id=lead.id, canal="whatsapp")
        session.add(conversa)
        await session.flush()

        async def criar(versao_id: uuid.UUID | None) -> uuid.UUID:
            m = Mensagem(
                loja_id=loja_a,
                conversa_id=conversa.id,
                canal="whatsapp",
                direcao="saida",
                autor="ia",
                conteudo="Oi!",
                perfil_versao_id=versao_id,
            )
            session.add(m)
            await session.flush()
            return m.id

        return criar


# --- especificos do SQL ------------------------------------------------------------------------


async def test_ida_e_volta_depois_do_commit(session: AsyncSession) -> None:
    loja = await RepositorioLojasSql(session).criar("Loja")
    repo = RepositorioPerfisSql(session)
    criada = await repo.criar_versao(loja, nova())
    await session.commit()
    session.expire_all()
    lida = await repo.obter(criada.id)
    assert lida is not None
    assert lida.respostas == RESPOSTAS
    assert lida.criado_em.tzinfo is not None


async def test_jsonb_guarda_enums_como_texto_e_conjunto_ordenado(session: AsyncSession) -> None:
    loja = await RepositorioLojasSql(session).criar("Loja")
    criada = await RepositorioPerfisSql(session).criar_versao(loja, nova())
    (resp,) = (
        await session.execute(
            text("SELECT respostas FROM perfis_atendimento WHERE id = :i"), {"i": criada.id}
        )
    ).one()
    assert resp["tom"] == "descontraido"
    assert resp["diferenciais"] == ["entrega_mesmo_dia", "garantia_propria"]
    assert resp["cumprimentos"] == ["Opa, tudo certo?", "Fala, beleza?"]
    assert resp["rapport"] is False


async def test_tabela_nao_tem_mais_as_colunas_da_leitura(session: AsyncSession) -> None:
    colunas = {
        c[0]
        for c in await session.execute(
            text(
                "SELECT column_name FROM information_schema.columns"
                " WHERE table_name = 'perfis_atendimento'"
            )
        )
    }
    assert not {"voz", "conversas", "divergencias"} & colunas
    # `tentativas_teste` e `conta_no_limite` ficam sem uso, para o rollback do CD (0030 so aditiva)
    assert {"aprovado_em", "enviado_por", "aceite_em", "aceite_texto", "teste"} <= colunas


async def test_versao_antiga_sem_os_campos_novos_le_com_padrao(session: AsyncSession) -> None:
    """`respostas` de antes do M19 (sem cumprimentos etc.) continuam legiveis."""
    loja = await RepositorioLojasSql(session).criar("Loja")
    await session.execute(
        text(
            "INSERT INTO perfis_atendimento (id, loja_id, numero, situacao, respostas) VALUES"
            " (:id, :l, 1, 'aprovado', CAST(:r AS jsonb))"
        ),
        {
            "id": (id_ := uuid.uuid4()),
            "l": loja,
            "r": '{"tom": "formal", "emoji": "nenhum", "ritmo": "direto"}',
        },
    )
    lida = await RepositorioPerfisSql(session).obter(id_)
    assert lida is not None
    assert lida.respostas.cumprimentos == () and lida.respostas.rapport is True


async def test_numero_repetido_na_loja_e_recusado(session: AsyncSession) -> None:
    loja = await RepositorioLojasSql(session).criar("Loja")
    await RepositorioPerfisSql(session).criar_versao(loja, nova())
    with pytest.raises(IntegrityError):
        await session.execute(
            text(
                "INSERT INTO perfis_atendimento (id, loja_id, numero, situacao, respostas) "
                "VALUES (:id, :l, 1, 'aprovado', '{}'::jsonb)"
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
    await RepositorioPerfisSql(session).criar_versao(loja, nova())
    await session.execute(text("DELETE FROM lojas WHERE id = :l"), {"l": loja})
    (n,) = (await session.execute(text("SELECT count(*) FROM perfis_atendimento"))).one()
    assert n == 0


async def test_definir_ativo_em_loja_inexistente_nao_cria_nada(session: AsyncSession) -> None:
    repo = RepositorioPerfisSql(session)
    await repo.definir_ativo(uuid.uuid4(), False)
    assert await repo.ativo(uuid.uuid4()) is True


async def test_dois_envios_simultaneos_deixam_so_uma_versao_em_uso(
    session: AsyncSession, fabrica: async_sessionmaker[AsyncSession]
) -> None:
    """Revisao 1 do PR #189: duplo clique em "enviar". Cada envio roda na propria sessao e
    transacao; o segundo espera a trava da loja, ve a primeira e a substitui."""
    loja = await RepositorioLojasSql(session).criar("Loja")
    login = UsuarioRow(loja_id=loja, email="dono@loja.com", senha_hash="x")
    session.add(login)
    await session.flush()
    usuario = login.id
    await session.commit()

    async def enviar() -> None:
        async with fabrica() as s:
            casos = CasosPerfilDono(RepositorioPerfisSql(s), RelogioParedeFalso())
            await casos.enviar_versao(loja, RESPOSTAS, aceite=True, enviado_por=usuario)
            await s.commit()

    await asyncio.gather(enviar(), enviar(), enviar())

    async with fabrica() as conferencia:
        versoes = await RepositorioPerfisSql(conferencia).versoes(loja)
    em_uso = [v for v in versoes if v.situacao is SituacaoPerfil.APROVADO]
    assert sorted(v.numero for v in versoes) == [1, 2, 3]
    assert len(em_uso) == 1 and em_uso[0].numero == 3


async def test_apagar_o_usuario_deixa_a_versao_sem_quem_enviou(session: AsyncSession) -> None:
    """FK SET NULL: o login pode sair e a versao (a prova) continua, sem o `enviado_por`."""
    loja = await RepositorioLojasSql(session).criar("Loja")
    login = UsuarioRow(loja_id=loja, email="dono@loja.com", senha_hash="x")
    session.add(login)
    await session.flush()
    repo = RepositorioPerfisSql(session)
    criada = await repo.criar_versao(loja, nova(enviado_por=login.id, aceite_em=None))
    assert criada.enviado_por_email == "dono@loja.com"
    await session.execute(text("DELETE FROM usuarios WHERE id = :i"), {"i": login.id})
    lida = await repo.obter(criada.id)
    assert lida is not None and lida.enviado_por is None and lida.enviado_por_email is None


async def test_apagar_a_versao_deixa_a_mensagem_sem_perfil(session: AsyncSession) -> None:
    """FK SET NULL em `mensagens.perfil_versao_id`: a mensagem fica, sem a referencia."""
    loja = await RepositorioLojasSql(session).criar("Loja")
    repo = RepositorioPerfisSql(session)
    versao = await repo.criar_versao(loja, nova())
    lead = Lead(loja_id=loja, telefone="5511999990000", canal="whatsapp", nome="Maria")
    session.add(lead)
    await session.flush()
    conversa = Conversa(loja_id=loja, lead_id=lead.id, canal="whatsapp")
    session.add(conversa)
    await session.flush()
    m = Mensagem(
        loja_id=loja,
        conversa_id=conversa.id,
        canal="whatsapp",
        direcao="saida",
        autor="ia",
        conteudo="Oi",
        perfil_versao_id=versao.id,
    )
    session.add(m)
    await session.flush()
    await session.execute(text("DELETE FROM perfis_atendimento WHERE id = :i"), {"i": versao.id})
    assert await repo.da_mensagem(m.id) is None


# --- leitor do perfil em vigor -----------------------------------------------------------------


async def test_leitor_sem_versao_devolve_none(session: AsyncSession) -> None:
    loja = await RepositorioLojasSql(session).criar("Loja")
    assert await LeitorPerfilAtivoSql(session).perfil_ativo(loja) is None


async def test_leitor_ignora_versao_recusada(session: AsyncSession) -> None:
    loja = await RepositorioLojasSql(session).criar("Loja")
    repo = RepositorioPerfisSql(session)
    criada = await repo.criar_versao(loja, nova(situacao=SituacaoPerfil.RECUSADO))
    assert criada.situacao is SituacaoPerfil.RECUSADO
    assert await LeitorPerfilAtivoSql(session).perfil_ativo(loja) is None


async def test_leitor_devolve_a_aprovada_mais_recente(session: AsyncSession) -> None:
    loja = await RepositorioLojasSql(session).criar("Loja")
    repo = RepositorioPerfisSql(session)
    velha = await repo.criar_versao(loja, nova())
    await repo.salvar(substituir(velha))
    atual = await repo.criar_versao(loja, nova())
    perfil = await LeitorPerfilAtivoSql(session).perfil_ativo(loja)
    # o perfil leva o id da versao que montou o prompt (a prova que a mensagem grava)
    assert perfil == PerfilAtendimento(respostas=RESPOSTAS, versao_id=atual.id)


async def test_leitor_volta_ao_padrao_quando_desativado(session: AsyncSession) -> None:
    loja = await RepositorioLojasSql(session).criar("Loja")
    repo = RepositorioPerfisSql(session)
    await repo.criar_versao(loja, nova())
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
    await repo.criar_versao(a, nova())
    assert await LeitorPerfilAtivoSql(session).perfil_ativo(b) is None


@pytest.fixture
async def fabrica(session: AsyncSession) -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    yield async_sessionmaker(session.bind, expire_on_commit=False)


async def test_leitor_por_fabrica_abre_sessao_propria(
    session: AsyncSession, fabrica: async_sessionmaker[AsyncSession]
) -> None:
    loja = await RepositorioLojasSql(session).criar("Loja")
    repo = RepositorioPerfisSql(session)
    criada = await repo.criar_versao(loja, nova())
    await session.commit()
    perfil = await LeitorPerfilAtivoPorFabrica(fabrica).perfil_ativo(loja)
    assert perfil is not None and perfil.respostas == RESPOSTAS and perfil.versao_id == criada.id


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
                command.downgrade(cfg, "0011")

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
