"""Casos de uso de consulta da qualidade da IA (spec 013, T4), com leitura falsa."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from uuid import UUID, uuid4

import pytest

from app.application.config.modelos import ErrosDeValidacao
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
    ViolacaoNaoEncontrada,
)
from app.domain.qualidade.agregacao import ValorMetrica
from app.domain.qualidade.modelos import Metrica

HOJE = date(2026, 12, 7)


def _valores(**aprovadas: tuple[int, int]) -> list[ValorMetrica]:
    return [ValorMetrica(m, *aprovadas.get(m.value, (0, 0))) for m in Metrica]


class LeituraFalsa:
    def __init__(self) -> None:
        self.resumos: dict[tuple[date, date], ResumoBruto] = {}
        self.dias: list[DiaQualidade] = []
        self.pagina = PaginaViolacoes(itens=(), total=0)
        self.filtros: list[FiltroViolacoes] = []
        self.detalhes: dict[UUID, DetalheViolacao] = {}
        self.marcadas: dict[UUID, UUID] = {}
        self.chamadas_resumo: list[tuple[date, date, UUID | None]] = []

    async def resumo(self, de: date, ate: date, loja_id: UUID | None) -> ResumoBruto:
        self.chamadas_resumo.append((de, ate, loja_id))
        return self.resumos.get((de, ate), ResumoBruto(0, _valores(), False))

    async def serie(self, de: date, ate: date, loja_id: UUID | None) -> list[DiaQualidade]:
        return [d for d in self.dias if de <= d.dia <= ate]

    async def violacoes(self, filtro: FiltroViolacoes) -> PaginaViolacoes:
        self.filtros.append(filtro)
        return self.pagina

    async def violacao(self, violacao_id: UUID) -> DetalheViolacao | None:
        return self.detalhes.get(violacao_id)

    async def marcar_nao_e_erro(self, violacao_id: UUID, usuario_id: UUID) -> bool:
        if violacao_id not in self.detalhes:
            return False
        self.marcadas[violacao_id] = usuario_id
        return True

    async def desmarcar_nao_e_erro(self, violacao_id: UUID) -> bool:
        if violacao_id not in self.detalhes:
            return False
        self.marcadas.pop(violacao_id, None)
        return True


@pytest.fixture
def leitura() -> LeituraFalsa:
    return LeituraFalsa()


def _caso(leitura: LeituraFalsa) -> ConsultarQualidade:
    return ConsultarQualidade(leitura, hoje=lambda: HOJE)


async def test_resumo_traz_percentual_e_analisadas(leitura: LeituraFalsa) -> None:
    de, ate = date(2026, 11, 8), date(2026, 12, 7)  # 30 dias (padrao)
    leitura.resumos[(de, ate)] = ResumoBruto(40, _valores(fala_fiel=(36, 40)), False)
    r = await _caso(leitura).resumo(None, None, None)
    assert r.analisadas == 40
    fala = next(m for m in r.metricas if m.metrica is Metrica.FALA_FIEL)
    assert (fala.percentual, fala.aprovadas, fala.analisadas) == (Decimal("90.0"), 36, 40)
    assert [m.metrica for m in r.metricas] == list(Metrica)


async def test_resumo_sem_conversa_tem_percentual_none(leitura: LeituraFalsa) -> None:
    r = await _caso(leitura).resumo(None, None, None)
    assert r.analisadas == 0
    assert all(m.percentual is None and m.variacao is None for m in r.metricas)


async def test_variacao_contra_o_periodo_anterior_de_mesmo_tamanho(
    leitura: LeituraFalsa,
) -> None:
    de, ate = date(2026, 11, 8), date(2026, 12, 7)
    anterior = (date(2026, 10, 9), date(2026, 11, 7))
    leitura.resumos[(de, ate)] = ResumoBruto(40, _valores(regras=(36, 40)), False)
    leitura.resumos[anterior] = ResumoBruto(20, _valores(regras=(16, 20)), False)
    r = await _caso(leitura).resumo(None, None, None)
    regras = next(m for m in r.metricas if m.metrica is Metrica.REGRAS)
    assert regras.variacao == Decimal("10.0")  # 90,0 contra 80,0: pontos percentuais
    assert (anterior[0], anterior[1], None) in leitura.chamadas_resumo


async def test_variacao_none_sem_base_no_periodo_anterior(leitura: LeituraFalsa) -> None:
    de, ate = date(2026, 11, 8), date(2026, 12, 7)
    leitura.resumos[(de, ate)] = ResumoBruto(10, _valores(regras=(9, 10)), False)
    r = await _caso(leitura).resumo(None, None, None)
    regras = next(m for m in r.metricas if m.metrica is Metrica.REGRAS)
    assert regras.percentual == Decimal("90.0") and regras.variacao is None


async def test_custo_sem_base_vem_do_periodo(leitura: LeituraFalsa) -> None:
    de, ate = date(2026, 11, 8), date(2026, 12, 7)
    leitura.resumos[(de, ate)] = ResumoBruto(10, _valores(), True)
    assert (await _caso(leitura).resumo(None, None, None)).custo_sem_base is True


async def test_filtro_de_loja_e_repassado(leitura: LeituraFalsa) -> None:
    loja = uuid4()
    await _caso(leitura).resumo(date(2026, 12, 1), date(2026, 12, 7), loja)
    assert all(c[2] == loja for c in leitura.chamadas_resumo)


@pytest.mark.parametrize(
    ("de", "ate"),
    [(date(2026, 12, 7), date(2026, 12, 1)), (date(2025, 1, 1), date(2026, 12, 7))],
)
async def test_periodo_invalido_e_erro_de_validacao(
    leitura: LeituraFalsa, de: date, ate: date
) -> None:
    with pytest.raises(ErrosDeValidacao):
        await _caso(leitura).resumo(de, ate, None)
    with pytest.raises(ErrosDeValidacao):
        await _caso(leitura).serie(de, ate, None)
    with pytest.raises(ErrosDeValidacao):
        await _caso(leitura).violacoes(de, ate, None, None, 1)


async def test_serie_completa_todos_os_dias_e_marca_sem_analise(leitura: LeituraFalsa) -> None:
    leitura.dias = [
        DiaQualidade(date(2026, 12, 5), 10, _valores(regras=(9, 10), fala_fiel=(10, 10))),
        DiaQualidade(date(2026, 12, 7), 0, _valores()),
    ]
    pontos = await _caso(leitura).serie(date(2026, 12, 5), date(2026, 12, 7), None)
    assert [p.dia for p in pontos] == [date(2026, 12, 5), date(2026, 12, 6), date(2026, 12, 7)]
    assert [p.sem_analise for p in pontos] == [False, True, False]
    assert pontos[0].percentuais[Metrica.REGRAS] == Decimal("90.0")
    assert pontos[0].percentuais[Metrica.FALA_FIEL] == Decimal("100.0")
    assert pontos[1].analisadas == 0
    assert all(v is None for v in pontos[1].percentuais.values())
    # dia analisado sem conversa: sem valor, mas nao e "sem analise"
    assert all(v is None for v in pontos[2].percentuais.values())


async def test_violacoes_padrao_30_dias_e_50_por_pagina(leitura: LeituraFalsa) -> None:
    await _caso(leitura).violacoes(None, None, None, Metrica.FALA_FIEL, 2)
    f = leitura.filtros[-1]
    assert (f.de, f.ate, f.metrica, f.pagina, f.por_pagina) == (
        date(2026, 11, 8),
        HOJE,
        Metrica.FALA_FIEL,
        2,
        50,
    )


def _detalhe(violacao_id: UUID) -> DetalheViolacao:
    item = ItemViolacao(
        id=violacao_id,
        dia=HOJE - timedelta(days=1),
        loja_id=uuid4(),
        loja_nome="Loja A",
        metrica=Metrica.FALA_FIEL,
        checagem="acao_fantasma",
        motivo="m",
        nao_e_erro=None,
    )
    return DetalheViolacao(item=item, turno_indice=3, trecho=None)


async def test_detalhe_inexistente_levanta(leitura: LeituraFalsa) -> None:
    with pytest.raises(ViolacaoNaoEncontrada):
        await _caso(leitura).violacao(uuid4())


async def test_detalhe_existente(leitura: LeituraFalsa) -> None:
    vid = uuid4()
    leitura.detalhes[vid] = _detalhe(vid)
    assert (await _caso(leitura).violacao(vid)).item.id == vid


async def test_marcar_e_desfazer(leitura: LeituraFalsa) -> None:
    vid, usuario = uuid4(), uuid4()
    leitura.detalhes[vid] = _detalhe(vid)
    caso = MarcarNaoEErro(leitura)
    await caso.marcar(vid, usuario)
    assert leitura.marcadas == {vid: usuario}
    await caso.desfazer(vid)
    assert leitura.marcadas == {}


async def test_marcar_inexistente_levanta(leitura: LeituraFalsa) -> None:
    caso = MarcarNaoEErro(leitura)
    with pytest.raises(ViolacaoNaoEncontrada):
        await caso.marcar(uuid4(), uuid4())
    with pytest.raises(ViolacaoNaoEncontrada):
        await caso.desfazer(uuid4())


def test_marca_tem_email_e_data() -> None:
    m = MarcaNaoEErro(por_email="a@b.com", em=datetime(2026, 12, 7, tzinfo=UTC))
    assert m.por_email == "a@b.com"
