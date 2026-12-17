import uuid
from datetime import UTC, datetime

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
    "horario_ia",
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
    "troca_loja",
    "estoque_local",
    "mapeamento_sku",
    "config_followup",
    "conexao_erp",
    "credencial_erp",
    "pagamento_loja",
    "usuarios",
    "rastro_turno",
    "qualidade_dias",
    "qualidade_conversas",
    "qualidade_violacoes",
    "fotos_estoque",
    "onboarding_lojas",
    "perfis_atendimento",
    "apontamentos",
    "regras_equipe",
    "eval_rodadas",
    "eval_itens",
    "eval_marcacoes",
    "eval_decisoes_caso",
    "cadastro_erp_regras",
    "cadastro_erp_pendentes",
    "leads_vistos",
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


async def _descer_para(url: str, revisao: str) -> None:
    engine = create_async_engine(url)
    try:
        async with engine.connect() as conn:

            def _descer(sync_conn) -> None:  # type: ignore[no-untyped-def]
                cfg = alembic_config(url)
                cfg.attributes["connection"] = sync_conn
                command.downgrade(cfg, revisao)

            await conn.run_sync(_descer)
            await conn.commit()
    finally:
        await engine.dispose()


async def _colunas(url: str, tabela: str) -> set[str]:
    engine = create_async_engine(url)
    try:
        async with engine.connect() as conn:
            return await conn.run_sync(
                lambda c: {col["name"] for col in inspect(c).get_columns(tabela)}
            )
    finally:
        await engine.dispose()


_RESPOSTAS_ANTIGAS = (
    '{"tom": "descontraido", "emoji": "poucos", "ritmo": "direto", "diferenciais": [],'
    ' "diferenciais_extras": [], "expressoes": ["show", "bora"]}'
)
_VOZ_ANTIGA = (
    '{"cumprimento": "Fala, tudo bem?", "despedida": "Qualquer coisa chama", '
    '"expressoes": ["Bora", "tamo junto"], '
    '"frases_exemplo": ["f1", "f2", "f3", "f4", "f5", "f6", "f7"],'
    ' "tom_observado": null, "emoji_observado": null}'
)


async def test_0013_converte_voz_e_reverte(db_url: str) -> None:
    """A leitura de conversas sai: voz vira exemplos no formulario, em_leitura e falha_leitura
    viram substituido, e o downgrade devolve as colunas e `em_teste` volta a `em_revisao`."""
    await aplicar_migrations(db_url, "0012")
    loja = uuid.uuid4()
    await _executar(db_url, "INSERT INTO lojas (id, nome) VALUES (:id, 'L')", id=loja)
    ids = {nome: uuid.uuid4() for nome in ("leitura", "falha", "revisao", "aprovado", "sem_voz")}
    situacoes = {
        "leitura": "em_leitura",
        "falha": "falha_leitura",
        "revisao": "em_revisao",
        "aprovado": "aprovado",
        "sem_voz": "recusado",
    }
    for numero, (nome, id_) in enumerate(ids.items(), start=1):
        com_voz = nome in ("revisao", "aprovado")
        await _executar(
            db_url,
            "INSERT INTO perfis_atendimento (id, loja_id, numero, situacao, respostas, voz,"
            " decidido_em) VALUES (:id, :loja, :n, :s, CAST(:r AS jsonb), CAST(:v AS jsonb),"
            " :d)",
            id=id_,
            loja=loja,
            n=numero,
            s=situacoes[nome],
            r=_RESPOSTAS_ANTIGAS,
            v=_VOZ_ANTIGA if com_voz else None,
            d=datetime(2026, 12, 3, 12, 0, tzinfo=UTC) if nome == "aprovado" else None,
        )

    await aplicar_migrations(db_url, "0013")

    colunas = await _colunas(db_url, "perfis_atendimento")
    assert not {"voz", "conversas", "divergencias"} & colunas
    assert {"tentativas_teste", "conta_no_limite", "aprovado_em"} <= colunas
    linhas = {
        r["id"]: r
        for r in await _executar(
            db_url,
            "SELECT id, situacao, respostas, tentativas_teste, conta_no_limite, aprovado_em,"
            " decidido_em FROM perfis_atendimento",
        )
    }
    assert linhas[ids["leitura"]]["situacao"] == "substituido"
    assert linhas[ids["falha"]]["situacao"] == "substituido"
    assert linhas[ids["revisao"]]["situacao"] == "em_revisao"
    aprovado = linhas[ids["aprovado"]]
    assert aprovado["situacao"] == "aprovado"
    assert aprovado["aprovado_em"] == aprovado["decidido_em"] is not None
    assert linhas[ids["revisao"]]["aprovado_em"] is None
    assert (aprovado["tentativas_teste"], aprovado["conta_no_limite"]) == (0, True)

    convertida = aprovado["respostas"]
    assert convertida["cumprimentos"] == ["Fala, tudo bem?"]
    assert convertida["despedidas"] == ["Qualquer coisa chama"]
    assert convertida["frases"] == ["f1", "f2", "f3", "f4", "f5"]
    assert convertida["expressoes"] == ["show", "bora", "tamo junto"]  # sem repetir "Bora"
    assert convertida["rapport"] is True
    sem_voz = linhas[ids["sem_voz"]]["respostas"]
    assert sem_voz["cumprimentos"] == [] and sem_voz["frases"] == []
    assert sem_voz["expressoes"] == ["show", "bora"] and sem_voz["rapport"] is True

    with pytest.raises(IntegrityError):  # a constraint nova nao aceita as situacoes antigas
        await _executar(
            db_url,
            "UPDATE perfis_atendimento SET situacao = 'em_leitura' WHERE id = :id",
            id=ids["revisao"],
        )
    await _executar(
        db_url,
        "UPDATE perfis_atendimento SET situacao = 'em_teste' WHERE id = :id",
        id=ids["revisao"],
    )

    await _descer_para(db_url, "0012")

    colunas = await _colunas(db_url, "perfis_atendimento")
    assert {"voz", "conversas", "divergencias"} <= colunas
    assert not {"tentativas_teste", "conta_no_limite", "aprovado_em"} & colunas
    antigas = {
        r["id"]: r
        for r in await _executar(
            db_url,
            "SELECT id, situacao, voz, conversas, divergencias, respostas FROM perfis_atendimento",
        )
    }
    assert antigas[ids["revisao"]]["situacao"] == "em_revisao"  # era em_teste
    assert antigas[ids["revisao"]]["voz"] is None and antigas[ids["revisao"]]["conversas"] is None
    assert antigas[ids["revisao"]]["divergencias"] == []
    assert antigas[ids["aprovado"]]["respostas"]["cumprimentos"] == ["Fala, tudo bem?"]
    await _executar(  # a constraint antiga voltou
        db_url,
        "UPDATE perfis_atendimento SET situacao = 'em_leitura' WHERE id = :id",
        id=ids["leitura"],
    )
    with pytest.raises(IntegrityError):
        await _executar(
            db_url,
            "UPDATE perfis_atendimento SET situacao = 'em_teste' WHERE id = :id",
            id=ids["leitura"],
        )

    await aplicar_migrations(db_url, "head")  # sobe de novo sem erro


async def test_0014_retorno_ia_sobe_com_5_nas_lojas_existentes_e_desce(db_url: str) -> None:
    """A coluna entra com 5 nas configuracoes que ja existem e o downgrade a remove."""
    await aplicar_migrations(db_url, "0013")
    loja = uuid.uuid4()
    await _executar(db_url, "INSERT INTO lojas (id, nome) VALUES (:id, 'L')", id=loja)
    await _executar(db_url, "INSERT INTO config_followup (loja_id) VALUES (:id)", id=loja)
    assert "retorno_ia_minutos" not in await _colunas(db_url, "config_followup")

    await aplicar_migrations(db_url, "0014")

    assert "retorno_ia_minutos" in await _colunas(db_url, "config_followup")
    (linha,) = await _executar(
        db_url, "SELECT retorno_ia_minutos FROM config_followup WHERE loja_id = :id", id=loja
    )
    assert linha["retorno_ia_minutos"] == 5

    await _descer_para(db_url, "0013")

    assert "retorno_ia_minutos" not in await _colunas(db_url, "config_followup")


async def test_0023_opcoes_do_retorno_ligadas_nas_lojas_existentes_e_desce(db_url: str) -> None:
    """Spec 032: lojas que ja tem config ganham A e B ligadas e 15 min; o downgrade remove."""
    await aplicar_migrations(db_url, "0022")
    loja = uuid.uuid4()
    await _executar(db_url, "INSERT INTO lojas (id, nome) VALUES (:id, 'L')", id=loja)
    await _executar(db_url, "INSERT INTO config_followup (loja_id) VALUES (:id)", id=loja)
    novas = {"retorno_apos_fala_vendedor", "retorno_cliente_calado", "retorno_calado_minutos"}
    assert not novas & await _colunas(db_url, "config_followup")

    await aplicar_migrations(db_url, "0023")

    assert novas <= await _colunas(db_url, "config_followup")
    (linha,) = await _executar(
        db_url,
        "SELECT retorno_apos_fala_vendedor, retorno_cliente_calado, retorno_calado_minutos "
        "FROM config_followup WHERE loja_id = :id",
        id=loja,
    )
    assert linha == {
        "retorno_apos_fala_vendedor": True,
        "retorno_cliente_calado": True,
        "retorno_calado_minutos": 15,
    }
    for minutos in (4, 121):  # o CHECK recusa fora de 5 a 120
        with pytest.raises(IntegrityError):
            await _executar(
                db_url,
                "UPDATE config_followup SET retorno_calado_minutos = :m WHERE loja_id = :id",
                id=loja,
                m=minutos,
            )

    await _descer_para(db_url, "0022")

    assert not novas & await _colunas(db_url, "config_followup")


async def test_0024_apontamentos_e_regras_sobem_e_descem(db_url: str) -> None:
    """Spec 033: as duas tabelas novas sobem na 0024 e o downgrade as apaga."""
    await aplicar_migrations(db_url, "0023")
    assert not {"apontamentos", "regras_equipe"} & await _tabelas(db_url)

    await aplicar_migrations(db_url, "0024")

    assert {"apontamentos", "regras_equipe"} <= await _tabelas(db_url)
    assert {"nota_equipe", "decidido_por", "texto_original"} <= await _colunas(
        db_url, "apontamentos"
    )
    assert {"texto", "apontamento_id", "criado_por"} <= await _colunas(db_url, "regras_equipe")

    await _descer_para(db_url, "0023")

    assert not {"apontamentos", "regras_equipe"} & await _tabelas(db_url)


async def test_0025_horario_ia_sobe_e_desce(db_url: str) -> None:
    """Spec 034: a tabela `horario_ia` sobe na 0025 e o downgrade a apaga."""
    await aplicar_migrations(db_url, "0024")
    assert "horario_ia" not in await _tabelas(db_url)

    await aplicar_migrations(db_url, "0025")

    assert "horario_ia" in await _tabelas(db_url)
    assert {"loja_id", "dias", "atualizado_em"} <= await _colunas(db_url, "horario_ia")

    await _descer_para(db_url, "0024")

    assert "horario_ia" not in await _tabelas(db_url)


async def test_0015_catalogo_cadastro_sobe_com_padroes_nas_lojas_existentes_e_desce(
    db_url: str,
) -> None:
    """Colunas novas entram nulas ou com padrao, sem backfill; o downgrade as remove."""
    await aplicar_migrations(db_url, "0014")
    loja = uuid.uuid4()
    await _executar(db_url, "INSERT INTO lojas (id, nome) VALUES (:id, 'L')", id=loja)
    await _executar(
        db_url, "INSERT INTO perfil_loja (loja_id, nome_exibicao) VALUES (:id, 'L')", id=loja
    )
    await _executar(db_url, "INSERT INTO pagamento_loja (loja_id) VALUES (:id)", id=loja)
    await _executar(
        db_url,
        "INSERT INTO regras_preco (loja_id, max_parcelas, repassa_taxa, desconto_pix_tipo, "
        "aceita_entrada_mais_cartao, desconto_teto, desconto_degrau, oportunidade_ativa, "
        "oportunidade_dias_minimos, oportunidade_valor, oportunidade_conta_no_teto) "
        "VALUES (:id, 12, true, 'nenhum', true, 0, 10, false, 0, 0, false)",
        id=loja,
    )
    assert "nota_fiscal" not in await _colunas(db_url, "perfil_loja")

    await aplicar_migrations(db_url, "0015")

    assert {
        "nota_fiscal",
        "nota_fiscal_observacao",
        "garantia_novo",
        "garantia_seminovo",
        "outras_informacoes",
    } <= await _colunas(db_url, "perfil_loja")
    assert "moedas" in await _colunas(db_url, "pagamento_loja")
    assert {"regra_debito", "desconto_debito_pct"} <= await _colunas(db_url, "regras_preco")
    (perfil,) = await _executar(db_url, "SELECT * FROM perfil_loja WHERE loja_id = :id", id=loja)
    assert perfil["nota_fiscal"] is None
    assert perfil["garantia_novo"] is None
    assert perfil["outras_informacoes"] is None
    (pagamento,) = await _executar(
        db_url, "SELECT moedas FROM pagamento_loja WHERE loja_id = :id", id=loja
    )
    assert pagamento["moedas"] == []
    (preco,) = await _executar(
        db_url,
        "SELECT regra_debito, desconto_debito_pct FROM regras_preco WHERE loja_id = :id",
        id=loja,
    )
    assert preco["regra_debito"] == "com_taxa"
    assert preco["desconto_debito_pct"] == 0

    with pytest.raises(Exception, match="regra_debito"):
        await _executar(db_url, "UPDATE regras_preco SET regra_debito = 'gratis'")
    with pytest.raises(Exception, match="desconto_debito_pct"):
        await _executar(db_url, "UPDATE regras_preco SET desconto_debito_pct = 100")

    await _descer_para(db_url, "0014")

    assert "nota_fiscal" not in await _colunas(db_url, "perfil_loja")
    assert "moedas" not in await _colunas(db_url, "pagamento_loja")
    assert "regra_debito" not in await _colunas(db_url, "regras_preco")
    await aplicar_migrations(db_url, "head")  # sobe de novo sem erro


_RESPOSTAS_0030 = '{"tom": "neutro", "emoji": "poucos", "ritmo": "direto"}'


async def test_0030_promove_pendentes_e_reverte(db_url: str) -> None:
    """Spec 045: o perfil vale na hora. A migration promove a versao pendente de cada loja
    (em teste, em revisao ou recusada pelo teste automatico) se for mais nova que a aprovada, e
    nao promove o que a equipe derrubou. Quatro lojas, como na tech-spec."""
    await aplicar_migrations(db_url, "0029")
    lojas = {
        nome: uuid.uuid4() for nome in ("so_em_teste", "recusada_pelo_teste", "derrubada", "sem")
    }
    for nome, id_ in lojas.items():
        await _executar(db_url, "INSERT INTO lojas (id, nome) VALUES (:id, :n)", id=id_, n=nome)

    async def versao(loja: str, numero: int, situacao: str, **extra: object) -> uuid.UUID:
        id_ = uuid.uuid4()
        await _executar(
            db_url,
            "INSERT INTO perfis_atendimento (id, loja_id, numero, situacao, respostas, teste,"
            " aprovado_em, decidido_em, motivo_recusa) VALUES (:id, :loja, :n, :s,"
            " CAST(:r AS jsonb), CAST(:t AS jsonb), :ap, :ap, :m)",
            id=id_,
            loja=lojas[loja],
            n=numero,
            s=situacao,
            r=_RESPOSTAS_0030,
            t=extra.get("teste"),
            ap=extra.get("aprovado_em"),
            m=extra.get("motivo_recusa"),
        )
        return id_

    antes = datetime(2026, 12, 1, 12, 0, tzinfo=UTC)
    # 1. so em_teste (primeiro perfil da loja)
    em_teste = await versao("so_em_teste", 1, "em_teste")
    # 2. aprovada v1 e v2 recusada pelo teste automatico (mais nova): a v2 sobe, a v1 sai
    aprovada_antiga = await versao("recusada_pelo_teste", 1, "aprovado", aprovado_em=antes)
    recusada_teste = await versao(
        "recusada_pelo_teste",
        2,
        "recusado",
        teste='{"quebrados": ["brinde"], "completo": true}',
        motivo_recusa="Com este perfil, a IA prometeu um brinde.",
    )
    # 3. aprovada derrubada pela equipe (aprovado_em preenchido): nao volta
    derrubada = await versao(
        "derrubada",
        1,
        "recusado",
        aprovado_em=antes,
        motivo_recusa="tom errado",
        teste='{"quebrados": ["x"]}',
    )
    em_revisao_antiga = await versao("derrubada", 2, "substituido")
    # 4. loja sem pendente mais nova que a aprovada: nada sobe, e a em_revisao antiga sai de cena
    em_revisao_velha = await versao("sem", 1, "em_revisao")
    sem_pendente = await versao("sem", 2, "aprovado", aprovado_em=antes)

    await aplicar_migrations(db_url, "0030")

    colunas = await _colunas(db_url, "perfis_atendimento")
    assert {"enviado_por", "aceite_em", "aceite_texto", "teste"} <= colunas
    # so aditiva: o codigo anterior (rollback do CD) ainda le estas colunas
    assert {"tentativas_teste", "conta_no_limite"} <= colunas
    assert "perfil_versao_id" in await _colunas(db_url, "mensagens")
    linhas = {
        r["id"]: r
        for r in await _executar(
            db_url,
            "SELECT id, situacao, aprovado_em, decidido_em, motivo_recusa, enviado_por, aceite_em"
            " FROM perfis_atendimento",
        )
    }
    assert linhas[em_teste]["situacao"] == "aprovado"  # promovida
    assert linhas[em_teste]["aprovado_em"] is not None
    assert linhas[em_teste]["aprovado_em"] == linhas[em_teste]["decidido_em"]
    assert (linhas[em_teste]["enviado_por"], linhas[em_teste]["aceite_em"]) == (None, None)
    assert linhas[recusada_teste]["situacao"] == "aprovado"  # recusada pelo teste: promovida
    assert linhas[recusada_teste]["motivo_recusa"] is None
    assert linhas[aprovada_antiga]["situacao"] == "substituido"  # a anterior sai de cena
    assert linhas[derrubada]["situacao"] == "recusado"  # a equipe derrubou: nao volta
    assert linhas[derrubada]["motivo_recusa"] == "tom errado"
    assert linhas[em_revisao_antiga]["situacao"] == "substituido"
    assert linhas[sem_pendente]["situacao"] == "aprovado"  # sem pendente mais nova: nao muda
    assert linhas[em_revisao_velha]["situacao"] == "substituido"  # sai de cena
    assert linhas[sem_pendente]["aprovado_em"] == antes
    em_uso = [r for r in linhas.values() if r["situacao"] == "aprovado"]
    assert len(em_uso) == 3  # uma por loja que tinha algo para valer

    # a CHECK continua com as 5 situacoes: o codigo anterior (rollback do CD) ainda grava em_teste
    await _executar(
        db_url, "UPDATE perfis_atendimento SET situacao = 'em_teste' WHERE id = :id", id=em_teste
    )
    await _executar(
        db_url, "UPDATE perfis_atendimento SET situacao = 'aprovado' WHERE id = :id", id=em_teste
    )

    await _descer_para(db_url, "0029")

    colunas = await _colunas(db_url, "perfis_atendimento")
    assert {"tentativas_teste", "conta_no_limite"} <= colunas
    assert not {"enviado_por", "aceite_em", "aceite_texto"} & colunas
    assert "perfil_versao_id" not in await _colunas(db_url, "mensagens")
    antigas = {
        r["id"]: r
        for r in await _executar(
            db_url, "SELECT id, situacao, tentativas_teste, conta_no_limite FROM perfis_atendimento"
        )
    }
    assert antigas[em_teste]["situacao"] == "aprovado"  # a promocao nao e desfeita
    assert antigas[em_teste]["tentativas_teste"] == 0
    assert antigas[em_teste]["conta_no_limite"] is True

    await aplicar_migrations(db_url, "head")  # sobe de novo sem erro
    (n,) = await _executar(db_url, "SELECT count(*) AS n FROM perfis_atendimento")
    assert n["n"] == 7  # nada some na ida e na volta
