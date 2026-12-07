"""SQL da consulta da qualidade da IA (spec 013, T4) no Postgres real.

As tabelas sao populadas direto (sem depender da analise diaria).
"""

from __future__ import annotations

from datetime import UTC, date, datetime
from decimal import Decimal
from uuid import UUID, uuid4

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.outbound.auth.usuarios import RepositorioUsuariosSql
from app.adapters.outbound.db.config import RepositorioLojasSql
from app.adapters.outbound.db.models import (
    QualidadeConversaRow,
    QualidadeDiaRow,
    QualidadeViolacaoRow,
)
from app.adapters.outbound.db.qualidade_consulta import LeituraQualidadeSql
from app.application.qualidade.consultar import FiltroViolacoes
from app.domain.qualidade.modelos import Metrica

pytestmark = pytest.mark.integration

D1, D2, D3 = date(2026, 12, 1), date(2026, 12, 2), date(2026, 12, 3)


async def _loja(session: AsyncSession, nome: str) -> UUID:
    loja = await RepositorioLojasSql(session).criar(nome)
    await session.commit()
    return loja


async def _conversa(
    session: AsyncSession, loja: UUID, dia: date, *, custo_sem_base: bool = False
) -> UUID:
    linha = QualidadeConversaRow(
        dia=dia,
        loja_id=loja,
        conversa_id=uuid4(),
        lead_id=uuid4(),
        custo_sem_base=custo_sem_base,
        modelo="m",
        custo_usd=Decimal("0.01"),
    )
    session.add(linha)
    await session.flush()
    return linha.id


async def _violacao(
    session: AsyncSession,
    resultado: UUID,
    metrica: Metrica = Metrica.FALA_FIEL,
    checagem: str = "acao_fantasma",
    *,
    trecho: object = None,
    nao_e_erro_por: UUID | None = None,
) -> UUID:
    linha = QualidadeViolacaoRow(
        resultado_id=resultado,
        metrica=metrica.value,
        checagem=checagem,
        turno_indice=2,
        motivo="motivo",
        trecho=trecho,  # type: ignore[arg-type]
        nao_e_erro_por=nao_e_erro_por,
        nao_e_erro_em=datetime(2026, 12, 4, tzinfo=UTC) if nao_e_erro_por else None,
    )
    session.add(linha)
    await session.flush()
    return linha.id


def _valor(valores: object, metrica: Metrica) -> tuple[int, int]:
    v = next(x for x in valores if x.metrica is metrica)  # type: ignore[attr-defined]
    return v.aprovadas, v.analisadas


async def test_resumo_conta_conversas_sem_violacao_valida(session: AsyncSession) -> None:
    loja = await _loja(session, "Loja A")
    ids = [await _conversa(session, loja, D1) for _ in range(40)]
    for rid in ids[:4]:
        await _violacao(session, rid, Metrica.FALA_FIEL)
    # 2 violacoes da mesma metrica na mesma conversa contam uma reprovacao so
    await _violacao(session, ids[0], Metrica.FALA_FIEL, "valor_sem_origem")
    await _violacao(session, ids[10], Metrica.REGRAS, "mais_de_uma_pergunta")
    await session.commit()

    r = await LeituraQualidadeSql(session).resumo(D1, D3, None)
    assert r.analisadas == 40
    assert _valor(r.valores, Metrica.FALA_FIEL) == (36, 40)
    assert _valor(r.valores, Metrica.REGRAS) == (39, 40)
    assert _valor(r.valores, Metrica.FERRAMENTA) == (40, 40)
    assert [v.metrica for v in r.valores] == list(Metrica)
    assert r.custo_sem_base is False


async def test_nao_e_erro_sai_da_conta_e_desmarcar_volta(session: AsyncSession) -> None:
    loja = await _loja(session, "Loja A")
    usuario = (
        await RepositorioUsuariosSql(session).criar(loja, "e@a.com", "h", senha_provisoria=False)
    ).id
    rid = await _conversa(session, loja, D1)
    vid = await _violacao(session, rid, Metrica.FALA_FIEL)
    await session.commit()
    leitura = LeituraQualidadeSql(session)
    assert _valor((await leitura.resumo(D1, D1, None)).valores, Metrica.FALA_FIEL) == (0, 1)

    assert await leitura.marcar_nao_e_erro(vid, usuario) is True
    await session.commit()
    assert _valor((await leitura.resumo(D1, D1, None)).valores, Metrica.FALA_FIEL) == (1, 1)
    item = (await leitura.violacao(vid)).item  # type: ignore[union-attr]
    assert item.nao_e_erro is not None and item.nao_e_erro.por_email == "e@a.com"

    assert await leitura.desmarcar_nao_e_erro(vid) is True
    await session.commit()
    assert _valor((await leitura.resumo(D1, D1, None)).valores, Metrica.FALA_FIEL) == (0, 1)
    assert (await leitura.violacao(vid)).item.nao_e_erro is None  # type: ignore[union-attr]


async def test_marcar_de_novo_mantem_a_marca_original(session: AsyncSession) -> None:
    loja = await _loja(session, "Loja A")
    repo = RepositorioUsuariosSql(session)
    primeiro = (await repo.criar(loja, "a@a.com", "h", senha_provisoria=False)).id
    segundo = (await repo.criar(loja, "b@a.com", "h", senha_provisoria=False)).id
    vid = await _violacao(session, await _conversa(session, loja, D1))
    await session.commit()
    leitura = LeituraQualidadeSql(session)
    assert await leitura.marcar_nao_e_erro(vid, primeiro)
    assert await leitura.marcar_nao_e_erro(vid, segundo)
    await session.commit()
    item = (await leitura.violacao(vid)).item  # type: ignore[union-attr]
    assert item.nao_e_erro is not None and item.nao_e_erro.por_email == "a@a.com"


async def test_marcar_e_desmarcar_inexistente_devolve_false(session: AsyncSession) -> None:
    leitura = LeituraQualidadeSql(session)
    assert await leitura.marcar_nao_e_erro(uuid4(), uuid4()) is False
    assert await leitura.desmarcar_nao_e_erro(uuid4()) is False
    assert await leitura.violacao(uuid4()) is None


async def test_resumo_filtra_periodo_e_loja(session: AsyncSession) -> None:
    a, b = await _loja(session, "Loja A"), await _loja(session, "Loja B")
    await _conversa(session, a, D1)
    await _conversa(session, a, D3)
    await _conversa(session, b, D1, custo_sem_base=True)
    await session.commit()
    leitura = LeituraQualidadeSql(session)
    assert (await leitura.resumo(D1, D3, None)).analisadas == 3
    assert (await leitura.resumo(D1, D3, a)).analisadas == 2
    assert (await leitura.resumo(D1, D2, a)).analisadas == 1
    assert (await leitura.resumo(D1, D3, a)).custo_sem_base is False
    assert (await leitura.resumo(D1, D3, b)).custo_sem_base is True
    vazio = await leitura.resumo(date(2026, 1, 1), date(2026, 1, 2), None)
    assert vazio.analisadas == 0 and _valor(vazio.valores, Metrica.REGRAS) == (0, 0)


async def test_serie_traz_dias_analisados_e_conta_por_dia(session: AsyncSession) -> None:
    loja = await _loja(session, "Loja A")
    session.add_all([QualidadeDiaRow(dia=D1, conversas=2), QualidadeDiaRow(dia=D3, conversas=0)])
    r1, _ = await _conversa(session, loja, D1), await _conversa(session, loja, D1)
    await _violacao(session, r1, Metrica.REGRAS, "mais_de_uma_pergunta")
    await session.commit()

    dias = await LeituraQualidadeSql(session).serie(D1, D3, None)
    assert [d.dia for d in dias] == [D1, D3]  # D2 nao foi analisado
    assert dias[0].analisadas == 2
    assert _valor(dias[0].valores, Metrica.REGRAS) == (1, 2)
    assert dias[1].analisadas == 0
    outra = await _loja(session, "Loja B")
    so_b = await LeituraQualidadeSql(session).serie(D1, D3, outra)
    assert [(d.dia, d.analisadas) for d in so_b] == [(D1, 0), (D3, 0)]


async def test_serie_dia_com_conversa_sem_linha_de_dia_conta_como_analisado(
    session: AsyncSession,
) -> None:
    loja = await _loja(session, "Loja A")
    await _conversa(session, loja, D2)
    await session.commit()
    dias = await LeituraQualidadeSql(session).serie(D1, D3, None)
    assert [(d.dia, d.analisadas) for d in dias] == [(D2, 1)]


async def test_violacoes_paginadas_mais_recentes_primeiro_com_filtros(
    session: AsyncSession,
) -> None:
    a, b = await _loja(session, "Loja A"), await _loja(session, "Loja B")
    ra = await _conversa(session, a, D1)
    rb = await _conversa(session, b, D3)
    for i in range(52):
        await _violacao(session, ra, Metrica.REGRAS, f"c{i}")
    nova = await _violacao(session, rb, Metrica.FALA_FIEL)
    await session.commit()
    leitura = LeituraQualidadeSql(session)

    p1 = await leitura.violacoes(FiltroViolacoes(D1, D3))
    assert p1.total == 53 and len(p1.itens) == 50
    assert p1.itens[0].id == nova and p1.itens[0].loja_nome == "Loja B"
    assert p1.itens[0].dia == D3
    p2 = await leitura.violacoes(FiltroViolacoes(D1, D3, pagina=2))
    assert len(p2.itens) == 3 and p2.total == 53
    assert {i.id for i in p1.itens}.isdisjoint({i.id for i in p2.itens})

    so_a = await leitura.violacoes(FiltroViolacoes(D1, D3, loja_id=a))
    assert so_a.total == 52
    fala = await leitura.violacoes(FiltroViolacoes(D1, D3, metrica=Metrica.FALA_FIEL))
    assert [i.id for i in fala.itens] == [nova] and fala.itens[0].metrica is Metrica.FALA_FIEL
    fora = await leitura.violacoes(FiltroViolacoes(D1, D2, metrica=Metrica.FALA_FIEL))
    assert fora.total == 0 and fora.itens == ()


async def test_lista_inclui_as_marcadas_com_a_marca(session: AsyncSession) -> None:
    loja = await _loja(session, "Loja A")
    usuario = (
        await RepositorioUsuariosSql(session).criar(loja, "e@a.com", "h", senha_provisoria=False)
    ).id
    rid = await _conversa(session, loja, D1)
    await _violacao(session, rid, nao_e_erro_por=usuario)
    await session.commit()
    pagina = await LeituraQualidadeSql(session).violacoes(FiltroViolacoes(D1, D1))
    marca = pagina.itens[0].nao_e_erro
    assert marca is not None and marca.por_email == "e@a.com"
    assert marca.em == datetime(2026, 12, 4, tzinfo=UTC)


async def test_detalhe_traz_o_trecho_guardado(session: AsyncSession) -> None:
    loja = await _loja(session, "Loja A")
    rid = await _conversa(session, loja, D1)
    trecho = {
        "cliente": ["quanto sai o iPhone?"],
        "resposta_anterior": "Oi!",
        "respostas": ["Já avisei o vendedor."],
        "ferramentas": [
            {"nome": "consultar_preco", "entrada": {"a": 1}, "saida": {}, "erro": False}
        ],
    }
    vid = await _violacao(session, rid, trecho=trecho)
    sem_trecho = await _violacao(session, rid, checagem="outra")
    await session.commit()
    leitura = LeituraQualidadeSql(session)
    detalhe = await leitura.violacao(vid)
    assert detalhe is not None and detalhe.turno_indice == 2
    assert detalhe.item.loja_nome == "Loja A" and detalhe.item.checagem == "acao_fantasma"
    t = detalhe.trecho
    assert t is not None
    assert t.cliente == ("quanto sai o iPhone?",)
    assert t.resposta_anterior == "Oi!"
    assert t.respostas == ("Já avisei o vendedor.",)
    assert t.ferramentas[0]["nome"] == "consultar_preco"
    assert (await leitura.violacao(sem_trecho)).trecho is None  # type: ignore[union-attr]
