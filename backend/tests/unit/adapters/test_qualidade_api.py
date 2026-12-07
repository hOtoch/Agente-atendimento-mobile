"""Rotas `/equipe/qualidade` com a leitura falsa (a equipe e liberada por override)."""

from __future__ import annotations

from collections.abc import AsyncIterator
from dataclasses import replace
from datetime import UTC, date, datetime
from uuid import UUID, uuid4

import httpx
import pytest

from app.application.auth.modelos import SessaoAtual
from app.application.qualidade.consultar import (
    ConsultarQualidade,
    DetalheViolacao,
    DiaQualidade,
    FiltroViolacoes,
    ItemViolacao,
    MarcaNaoEErro,
    MarcarNaoEErro,
    PaginaViolacoes,
    ResumoBruto,
    TrechoViolacao,
)
from app.domain.qualidade.agregacao import ValorMetrica
from app.domain.qualidade.modelos import Metrica
from app.infra.dependencias import (
    equipe_autorizada,
    get_consultar_qualidade,
    get_marcar_nao_e_erro,
    get_session,
)
from app.main import app

USUARIO = uuid4()
DIA = date(2026, 12, 6)


def _valores(**aprovadas: tuple[int, int]) -> list[ValorMetrica]:
    return [ValorMetrica(m, *aprovadas.get(m.value, (0, 0))) for m in Metrica]


class LeituraFalsa:
    def __init__(self) -> None:
        vid = uuid4()
        item = ItemViolacao(
            id=vid,
            dia=DIA,
            loja_id=uuid4(),
            loja_nome="Loja A",
            metrica=Metrica.FALA_FIEL,
            checagem="acao_fantasma",
            motivo="Disse que avisou o vendedor sem chamar.",
            nao_e_erro=None,
        )
        trecho = TrechoViolacao(
            cliente=("quero fechar",),
            resposta_anterior="Oi!",
            respostas=("Já avisei o vendedor.",),
            ferramentas=({"nome": "consultar_preco", "entrada": {"a": 1}, "erro": False},),
        )
        self.detalhe = DetalheViolacao(item, 4, trecho)
        self.marcadas: dict[UUID, UUID] = {}
        self.filtros: list[FiltroViolacoes] = []

    async def resumo(self, de: date, ate: date, loja_id: UUID | None) -> ResumoBruto:
        return ResumoBruto(40, _valores(fala_fiel=(36, 40)), False)

    async def serie(self, de: date, ate: date, loja_id: UUID | None) -> list[DiaQualidade]:
        return [DiaQualidade(de, 10, _valores(regras=(9, 10)))]

    async def violacoes(self, filtro: FiltroViolacoes) -> PaginaViolacoes:
        self.filtros.append(filtro)
        marca = MarcaNaoEErro("e@x.com", datetime(2026, 12, 7, tzinfo=UTC))
        marcada = replace(self.detalhe.item, nao_e_erro=marca)
        return PaginaViolacoes((self.detalhe.item, marcada), 2)

    async def violacao(self, violacao_id: UUID) -> DetalheViolacao | None:
        return self.detalhe if violacao_id == self.detalhe.item.id else None

    async def marcar_nao_e_erro(self, violacao_id: UUID, usuario_id: UUID) -> bool:
        if violacao_id != self.detalhe.item.id:
            return False
        self.marcadas[violacao_id] = usuario_id
        return True

    async def desmarcar_nao_e_erro(self, violacao_id: UUID) -> bool:
        if violacao_id != self.detalhe.item.id:
            return False
        self.marcadas.pop(violacao_id, None)
        return True


class SessaoDeBancoFalsa:
    commits = 0

    async def commit(self) -> None:
        SessaoDeBancoFalsa.commits += 1


@pytest.fixture
async def api() -> AsyncIterator[tuple[httpx.AsyncClient, LeituraFalsa]]:
    leitura = LeituraFalsa()
    SessaoDeBancoFalsa.commits = 0
    app.dependency_overrides[equipe_autorizada] = lambda: SessaoAtual(USUARIO, uuid4(), "t")
    app.dependency_overrides[get_consultar_qualidade] = lambda: ConsultarQualidade(
        leitura, hoje=lambda: date(2026, 12, 7)
    )
    app.dependency_overrides[get_marcar_nao_e_erro] = lambda: MarcarNaoEErro(leitura)
    app.dependency_overrides[get_session] = lambda: SessaoDeBancoFalsa()
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as c:
        yield c, leitura
    app.dependency_overrides.clear()


async def test_resumo_devolve_percentuais_e_analisadas(api) -> None:  # type: ignore[no-untyped-def]
    c, _ = api
    r = await c.get("/equipe/qualidade/resumo")
    assert r.status_code == 200
    corpo = r.json()
    assert (corpo["de"], corpo["ate"], corpo["analisadas"]) == ("2026-11-08", "2026-12-07", 40)
    assert corpo["custo_sem_base"] is False
    fala = next(m for m in corpo["metricas"] if m["metrica"] == "fala_fiel")
    assert fala == {
        "metrica": "fala_fiel",
        "percentual": 90.0,
        "aprovadas": 36,
        "analisadas": 40,
        "variacao": 0.0,
    }
    regras = next(m for m in corpo["metricas"] if m["metrica"] == "regras")
    assert regras["percentual"] is None and regras["variacao"] is None
    assert [m["metrica"] for m in corpo["metricas"]] == [
        "regras",
        "ferramenta",
        "fala_fiel",
        "eficiencia",
    ]


async def test_serie_marca_dia_sem_analise_com_metricas_null(api) -> None:  # type: ignore[no-untyped-def]
    c, _ = api
    r = await c.get("/equipe/qualidade/serie", params={"de": "2026-12-05", "ate": "2026-12-06"})
    assert r.status_code == 200
    dia1, dia2 = r.json()
    assert dia1["sem_analise"] is False and dia1["metricas"]["regras"] == 90.0
    assert dia2 == {
        "dia": "2026-12-06",
        "analisadas": 0,
        "sem_analise": True,
        "metricas": {"regras": None, "ferramenta": None, "fala_fiel": None, "eficiencia": None},
    }


async def test_periodo_acima_de_366_dias_e_422(api) -> None:  # type: ignore[no-untyped-def]
    c, _ = api
    for rota in ("resumo", "serie", "violacoes"):
        r = await c.get(f"/equipe/qualidade/{rota}", params={"de": "2025-01-01"})
        assert r.status_code == 422, rota
        assert r.json()["erros"][0]["caminho"] == "de"


async def test_violacoes_lista_com_filtros_e_pagina(api) -> None:  # type: ignore[no-untyped-def]
    c, leitura = api
    loja = uuid4()
    r = await c.get(
        "/equipe/qualidade/violacoes",
        params={"metrica": "fala_fiel", "loja_id": str(loja), "pagina": 2},
    )
    assert r.status_code == 200
    corpo = r.json()
    assert (corpo["total"], corpo["pagina"], corpo["por_pagina"]) == (2, 2, 50)
    assert corpo["itens"][0]["nao_e_erro"] is None
    assert corpo["itens"][1]["nao_e_erro"] == {
        "por_email": "e@x.com",
        "em": "2026-12-07T00:00:00Z",
    }
    f = leitura.filtros[0]
    assert (f.metrica, f.loja_id, f.pagina) == (Metrica.FALA_FIEL, loja, 2)


@pytest.mark.parametrize("params", [{"pagina": 0}, {"metrica": "tom"}, {"loja_id": "x"}])
async def test_violacoes_parametro_invalido_e_422(api, params) -> None:  # type: ignore[no-untyped-def]
    c, _ = api
    assert (await c.get("/equipe/qualidade/violacoes", params=params)).status_code == 422


async def test_detalhe_traz_o_trecho(api) -> None:  # type: ignore[no-untyped-def]
    c, leitura = api
    r = await c.get(f"/equipe/qualidade/violacoes/{leitura.detalhe.item.id}")
    assert r.status_code == 200
    corpo = r.json()
    assert corpo["turno_indice"] == 4 and corpo["loja_nome"] == "Loja A"
    assert corpo["trecho"]["cliente"] == ["quero fechar"]
    assert corpo["trecho"]["resposta_anterior"] == "Oi!"
    assert corpo["trecho"]["respostas"] == ["Já avisei o vendedor."]
    assert corpo["trecho"]["ferramentas"][0]["nome"] == "consultar_preco"


async def test_detalhe_inexistente_e_404(api) -> None:  # type: ignore[no-untyped-def]
    c, _ = api
    r = await c.get(f"/equipe/qualidade/violacoes/{uuid4()}")
    assert r.status_code == 404
    assert r.json()["erros"][0]["caminho"] == "violacao_id"


async def test_marcar_e_desfazer_nao_e_erro(api) -> None:  # type: ignore[no-untyped-def]
    c, leitura = api
    url = f"/equipe/qualidade/violacoes/{leitura.detalhe.item.id}/nao-e-erro"
    assert (await c.put(url)).status_code == 204
    assert leitura.marcadas == {leitura.detalhe.item.id: USUARIO}
    assert (await c.delete(url)).status_code == 204
    assert leitura.marcadas == {}
    assert SessaoDeBancoFalsa.commits == 2


async def test_marcar_inexistente_e_404(api) -> None:  # type: ignore[no-untyped-def]
    c, _ = api
    url = f"/equipe/qualidade/violacoes/{uuid4()}/nao-e-erro"
    assert (await c.put(url)).status_code == 404
    assert (await c.delete(url)).status_code == 404
    assert SessaoDeBancoFalsa.commits == 0
