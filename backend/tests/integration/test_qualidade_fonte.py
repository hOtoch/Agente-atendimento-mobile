"""Fonte SQL da analise de qualidade (spec 013, T3): filtros, janela de Brasilia, truncagem."""

from __future__ import annotations

import json
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.adapters.outbound.db.models import (
    Conversa,
    Ficha,
    Lead,
    Loja,
    RastroTurnoRow,
    RegrasPrecoRow,
)
from app.adapters.outbound.db.qualidade_fonte import FonteConversasSql
from app.adapters.outbound.db.transcricao import RepositorioTranscricaoSql
from app.application.llm import BlocoTexto, ChamadaFerramenta, MensagemLLM, ResultadoFerramenta
from app.application.qualidade.analisar import AnalisarDia
from app.domain.qualidade.modelos import Limites

pytestmark = pytest.mark.integration

DIA = date(2026, 12, 6)
# 12h de Brasilia (UTC-3) do dia analisado
MEIO_DIA = datetime(2026, 12, 6, 15, 0, tzinfo=UTC)


def _factory(session: AsyncSession) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(session.bind, expire_on_commit=False)


async def _regras(session: AsyncSession, loja_id: UUID, teto: str = "300", op: str = "100") -> None:
    session.add(
        RegrasPrecoRow(
            loja_id=loja_id,
            max_parcelas=12,
            repassa_taxa=True,
            desconto_pix_tipo="nenhum",
            aceita_entrada_mais_cartao=True,
            desconto_teto=Decimal(teto),
            desconto_degrau=Decimal(50),
            oportunidade_ativa=True,
            oportunidade_dias_minimos=30,
            oportunidade_valor=Decimal(op),
            oportunidade_conta_no_teto=False,
        )
    )


async def _conversa(
    session: AsyncSession,
    *,
    situacao: str = "liberado",
    canal: str = "whatsapp",
    telefone: str = "5511999990000",
    nome_lead: str | None = None,
    nome_na_ficha: str | None = None,
    loja_id: UUID | None = None,
) -> tuple[UUID, UUID, UUID]:
    if loja_id is None:
        loja = Loja(nome="Loja", situacao_agente=situacao)
        session.add(loja)
        await session.flush()
        loja_id = loja.id
        await _regras(session, loja_id)
    lead = Lead(loja_id=loja_id, telefone=telefone, canal=canal, nome=nome_lead)
    session.add(lead)
    await session.flush()
    conversa = Conversa(loja_id=loja_id, lead_id=lead.id, canal=canal)
    session.add(conversa)
    if nome_na_ficha:
        session.add(Ficha(loja_id=loja_id, lead_id=lead.id, dados={"nome_cliente": nome_na_ficha}))
    await session.commit()
    return loja_id, lead.id, conversa.id


def _dados(**campos: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "entradas": ["oi"],
        "estado": [],
        "ferramentas": [],
        "chamadas_llm": [{"modelo": "gpt-6-luna", "custo_usd": "0.01"}],
        "texto_final": "Oi! Qual iPhone?",
        "saidas_enviadas": 1,
        "handoff": {"solicitado": False, "motivo": None},
        "eventos": [],
        "custo_usd": "0.01",
        "erro": None,
    }
    base.update(campos)
    return base


async def _rastro(
    session: AsyncSession,
    ids: tuple[UUID, UUID, UUID],
    quando: datetime,
    rodada: int = 1,
    **campos: Any,
) -> None:
    loja_id, lead_id, conversa_id = ids
    session.add(
        RastroTurnoRow(
            loja_id=loja_id,
            lead_id=lead_id,
            conversa_id=conversa_id,
            rodada=rodada,
            criado_em=quando,
            dados=_dados(**campos),
        )
    )
    await session.commit()


async def test_filtra_webchat_demo_e_loja_nao_liberada(session: AsyncSession) -> None:
    real = await _conversa(session)
    simulador = await _conversa(session, canal="webchat", telefone="sim:abc")
    demo = await _conversa(session, telefone="demo:123")
    suspensa = await _conversa(session, situacao="suspenso")
    aguardando = await _conversa(session, situacao="aguardando_liberacao")
    for ids in (real, simulador, demo, suspensa, aguardando):
        await _rastro(session, ids, MEIO_DIA)

    conversas = await FonteConversasSql(_factory(session)).conversas_do_dia(DIA)

    assert [c.conversa_id for c in conversas] == [real[2]]
    assert conversas[0].loja_id == real[0] and conversas[0].lead_id == real[1]
    assert conversas[0].dia == DIA


async def test_dia_em_brasilia_e_historico_sem_o_futuro(session: AsyncSession) -> None:
    ids = await _conversa(session)
    base = MEIO_DIA
    # 23h50 de 05/12 em Brasilia (02h50 UTC de 06/12): historico
    await _rastro(session, ids, datetime(2026, 12, 6, 2, 50, tzinfo=UTC), 1, entradas=["antes"])
    # 00h10 de 06/12 em Brasilia (03h10 UTC): do dia
    await _rastro(session, ids, datetime(2026, 12, 6, 3, 10, tzinfo=UTC), 2, entradas=["a"])
    await _rastro(session, ids, base, 3, entradas=["b"])
    # 23h50 de 06/12 em Brasilia (02h50 UTC de 07/12): ainda do dia
    await _rastro(session, ids, datetime(2026, 12, 7, 2, 50, tzinfo=UTC), 4, entradas=["c"])
    # 00h10 de 07/12 em Brasilia: nem entra (e o dia seguinte)
    await _rastro(session, ids, datetime(2026, 12, 7, 3, 10, tzinfo=UTC), 5, entradas=["depois"])

    (conversa,) = await FonteConversasSql(_factory(session)).conversas_do_dia(DIA)

    assert [(t.indice, t.entradas, t.do_dia) for t in conversa.turnos] == [
        (0, ("antes",), False),
        (1, ("a",), True),
        (2, ("b",), True),
        (3, ("c",), True),
    ]


async def test_conversa_so_com_turno_fora_do_dia_nao_entra(session: AsyncSession) -> None:
    ids = await _conversa(session)
    await _rastro(session, ids, MEIO_DIA - timedelta(days=2))

    assert await FonteConversasSql(_factory(session)).conversas_do_dia(DIA) == []


async def test_monta_o_turno_a_partir_do_rastro(session: AsyncSession) -> None:
    ids = await _conversa(session)
    await _rastro(
        session,
        ids,
        MEIO_DIA,
        entradas=["quero um iPhone 15", "128gb"],
        estado=[
            {"campo": "acordo.valor", "antes": None, "depois": "4200"},
            {"campo": "pedido_confirmado", "antes": False, "depois": True},
        ],
        ferramentas=[
            {
                "nome": "consultar_preco",
                "entrada": {"modelo": "iPhone 15"},
                "saida": {"preco": 4299},
                "erro": False,
                "truncada": False,
            },
            {
                "nome": "fechar_acordo",
                "entrada": {},
                "saida": {"recusa": True, "motivo": "acima do teto"},
                "erro": False,
                "truncada": False,
            },
            {
                "nome": "consultar_estoque",
                "entrada": {},
                "saida": {"erro": "falhou"},
                "erro": True,
                "truncada": False,
            },
        ],
        chamadas_llm=[
            {"modelo": "gpt-6-luna", "custo_usd": "0.02"},
            {"modelo": "gpt-6-luna", "custo_usd": "0.01"},
        ],
        texto_final="Fechado! Pedido confirmado.",
        saidas_enviadas=1,
        handoff={"solicitado": True, "motivo": "acordo"},
        custo_usd="0.03",
    )

    (conversa,) = await FonteConversasSql(_factory(session)).conversas_do_dia(DIA)
    (t,) = conversa.turnos

    assert t.criado_em == MEIO_DIA and t.do_dia is True
    assert t.entradas == ("quero um iPhone 15", "128gb")
    assert t.respostas == ("Fechado! Pedido confirmado.",)
    assert t.handoff_solicitado is True
    assert t.acordo_fechado is True and t.pedido_confirmado is True
    assert t.custo_usd == Decimal("0.03") and t.modelo == "gpt-6-luna"
    preco, recusa, erro = t.ferramentas
    assert (preco.nome, dict(preco.entrada), dict(preco.saida)) == (
        "consultar_preco",
        {"modelo": "iPhone 15"},
        {"preco": 4299},
    )
    assert preco.recusa is False and preco.erro is False and preco.saida_disponivel is True
    assert recusa.recusa is True and recusa.erro is False
    assert erro.erro is True and erro.recusa is False


async def test_resposta_descartada_ou_sem_envio_nao_vira_resposta(session: AsyncSession) -> None:
    ids = await _conversa(session)
    await _rastro(
        session, ids, MEIO_DIA, texto_final="Texto que nao foi enviado", saidas_enviadas=0
    )
    await _rastro(
        session, ids, MEIO_DIA + timedelta(minutes=1), 2, texto_final=None, saidas_enviadas=0
    )

    (conversa,) = await FonteConversasSql(_factory(session)).conversas_do_dia(DIA)

    assert [t.respostas for t in conversa.turnos] == [(), ()]
    assert [t.acordo_fechado for t in conversa.turnos] == [False, False]
    assert conversa.turnos[0].custo_usd == Decimal("0.01")


async def test_acordo_que_ja_existia_nao_conta_como_fechado_no_turno(session: AsyncSession) -> None:
    ids = await _conversa(session)
    await _rastro(
        session,
        ids,
        MEIO_DIA,
        estado=[{"campo": "acordo.valor", "antes": "4000", "depois": "4200"}],
    )

    (conversa,) = await FonteConversasSql(_factory(session)).conversas_do_dia(DIA)

    assert conversa.turnos[0].acordo_fechado is False


async def test_teto_oportunidade_e_nomes_do_cliente(session: AsyncSession) -> None:
    ids = await _conversa(session, nome_lead="Joana", nome_na_ficha="Joana Souza")
    await _rastro(session, ids, MEIO_DIA)

    (conversa,) = await FonteConversasSql(_factory(session)).conversas_do_dia(DIA)

    assert conversa.teto_desconto == Decimal("300") and conversa.oportunidade_max == Decimal("100")
    assert set(conversa.nomes_do_cliente) == {"Joana", "Joana Souza"}


async def test_oportunidade_inativa_ou_dentro_do_teto_nao_soma(session: AsyncSession) -> None:
    ids = await _conversa(session)
    from sqlalchemy import update

    await session.execute(
        update(RegrasPrecoRow)
        .where(RegrasPrecoRow.loja_id == ids[0])
        .values(oportunidade_conta_no_teto=True)
    )
    await session.commit()
    await _rastro(session, ids, MEIO_DIA)

    (conversa,) = await FonteConversasSql(_factory(session)).conversas_do_dia(DIA)

    assert conversa.oportunidade_max == Decimal(0)


def _truncada(previa: str, tamanho: int = 9000) -> dict[str, Any]:
    return {"truncado": True, "tamanho_bytes": tamanho, "previa": previa}


async def _transcrever(
    session: AsyncSession,
    conversa_id: UUID,
    chamadas: list[tuple[str, str, dict[str, Any], dict[str, Any]]],
) -> None:
    """(id, nome, entrada, saida) de cada ferramenta, na ordem da conversa."""
    repo = RepositorioTranscricaoSql(session)
    for id_, nome, entrada, saida in chamadas:
        await repo.acrescentar(
            conversa_id,
            [
                MensagemLLM(
                    "assistant",
                    [BlocoTexto("vou consultar"), ChamadaFerramenta(id_, nome, entrada)],
                ),
                MensagemLLM(
                    "user", [ResultadoFerramenta(id_, json.dumps(saida, ensure_ascii=False))]
                ),
            ],
        )


async def test_saida_truncada_vem_completa_da_transcricao(session: AsyncSession) -> None:
    ids = await _conversa(session)
    completa = {"itens": [{"modelo": "iPhone 15", "preco": 4299} for _ in range(300)], "total": 300}
    texto = json.dumps(completa, ensure_ascii=False)
    outra = {"itens": [], "total": 0}
    await _transcrever(
        session,
        ids[2],
        [
            ("t1", "consultar_estoque", {"q": "x"}, outra),
            ("t2", "consultar_estoque", {"q": "iphone"}, completa),
        ],
    )
    await _rastro(
        session,
        ids,
        MEIO_DIA,
        ferramentas=[
            {
                "nome": "consultar_estoque",
                "entrada": {"q": "iphone"},
                "saida": _truncada(texto[:4096], len(texto.encode())),
                "erro": False,
                "truncada": True,
            }
        ],
    )

    (conversa,) = await FonteConversasSql(_factory(session)).conversas_do_dia(DIA)
    (ferramenta,) = conversa.turnos[0].ferramentas

    assert dict(ferramenta.saida) == completa
    assert ferramenta.saida_disponivel is True


async def test_truncada_sem_par_na_transcricao_fica_indisponivel(session: AsyncSession) -> None:
    ids = await _conversa(session)
    await _rastro(
        session,
        ids,
        MEIO_DIA,
        ferramentas=[
            {
                "nome": "consultar_estoque",
                "entrada": {"q": "iphone"},
                "saida": _truncada('{"itens": ['),
                "erro": False,
                "truncada": True,
            }
        ],
    )

    (conversa,) = await FonteConversasSql(_factory(session)).conversas_do_dia(DIA)
    (ferramenta,) = conversa.turnos[0].ferramentas

    assert ferramenta.saida_disponivel is False
    assert dict(ferramenta.saida) == {}


async def test_duas_truncadas_iguais_pegam_cada_uma_a_sua(session: AsyncSession) -> None:
    ids = await _conversa(session)
    a = {"itens": ["a" * 5000], "marca": 1}
    b = {"itens": ["a" * 5000], "marca": 2}
    await _transcrever(
        session,
        ids[2],
        [("t1", "consultar_estoque", {"q": "x"}, a), ("t2", "consultar_estoque", {"q": "x"}, b)],
    )
    previa = json.dumps(a, ensure_ascii=False)[:4096]
    ferramenta = {
        "nome": "consultar_estoque",
        "entrada": {"q": "x"},
        "saida": _truncada(previa),
        "erro": False,
        "truncada": True,
    }
    await _rastro(session, ids, MEIO_DIA, 1, ferramentas=[ferramenta])
    await _rastro(session, ids, MEIO_DIA + timedelta(minutes=1), 2, ferramentas=[ferramenta])

    (conversa,) = await FonteConversasSql(_factory(session)).conversas_do_dia(DIA)

    assert [dict(t.ferramentas[0].saida)["marca"] for t in conversa.turnos] == [1, 2]


async def test_trecho_anonimizado_de_ponta_a_ponta(session: AsyncSession) -> None:
    from app.adapters.outbound.db.qualidade_gravacao import GravacaoQualidadeSql

    ids = await _conversa(session, nome_lead="Joana", nome_na_ficha="Joana Souza")
    await _rastro(
        session,
        ids,
        MEIO_DIA,
        entradas=["oi, sou a Joana Souza, 11 98765-4321, joana@x.com"],
        texto_final="Avisei o vendedor, Joana.",
    )
    factory = _factory(session)
    caso = AnalisarDia(
        fonte=FonteConversasSql(factory), gravacao=GravacaoQualidadeSql(factory), limites=Limites()
    )

    assert await caso(DIA) == 1

    from sqlalchemy import select

    from app.adapters.outbound.db.models import QualidadeViolacaoRow

    (violacao,) = (await session.execute(select(QualidadeViolacaoRow))).scalars().all()
    assert violacao.checagem == "acao_fantasma"
    texto = json.dumps(violacao.trecho, ensure_ascii=False)
    for proibido in ("Joana", "98765", "joana@x.com", "Souza"):
        assert proibido not in texto
    assert violacao.trecho["cliente"] == ["oi, sou a [cliente], [telefone], [email]"]
    assert violacao.trecho["respostas"] == ["Avisei o vendedor, [cliente]."]
