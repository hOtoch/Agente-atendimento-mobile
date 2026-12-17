"""Caso de uso `MetricasAgente`: KPIs, variacao vs. periodo anterior, series e custo."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from uuid import UUID, uuid4

import pytest

from app.application.config.modelos import ErrosDeValidacao, LojaNaoEncontrada
from app.application.metricas import (
    AtividadeIa,
    CelulaHorario,
    ContagemPorTipo,
    DiaBruto,
    Latencia,
    MetricasAgente,
    ModeloProcurado,
    TotaisPeriodo,
    UsoFerramenta,
    UsoModelo,
)
from app.domain.fora_do_horario import HandoffIa, RespostaIa
from app.domain.metricas import Periodo

SONNET = "claude-sonnet-5-5"
LOJA = uuid4()


class LojasFalso:
    def __init__(self, existe: bool = True) -> None:
        self._existe = existe

    async def criar(self, nome: str) -> UUID:
        raise NotImplementedError

    async def existe(self, loja_id: UUID) -> bool:
        return self._existe


class LeitorFalso:
    def __init__(
        self,
        totais: dict[Periodo, TotaisPeriodo] | None = None,
        dias: dict[Periodo, list[DiaBruto]] | None = None,
        atividade: dict[Periodo, AtividadeIa] | None = None,
    ) -> None:
        self._totais = totais or {}
        self._dias = dias or {}
        self._atividade = atividade or {}
        self.consultas: list[Periodo] = []

    async def totais(self, loja_id: UUID, periodo: Periodo) -> TotaisPeriodo:
        self.consultas.append(periodo)
        return self._totais.get(periodo, TotaisPeriodo())

    async def dias(self, loja_id: UUID, periodo: Periodo) -> Sequence[DiaBruto]:
        return self._dias.get(periodo, [])

    async def atividade_ia(self, loja_id: UUID, periodo: Periodo) -> AtividadeIa:
        return self._atividade.get(periodo, AtividadeIa((), frozenset(), ()))


class HorarioFalso:
    def __init__(self, horarios: Mapping[str, str] | None = None) -> None:
        self._horarios = horarios or {}

    async def horarios(self, loja_id: UUID) -> Mapping[str, str]:
        return self._horarios


GRADE = {
    "seg": "09:00-18:00",
    "ter": "09:00-18:00",
    "qua": "09:00-18:00",
    "qui": "09:00-18:00",
    "sex": "09:00-18:00",
    "sab": "09:00-13:00",
}


def _caso(
    leitor: LeitorFalso,
    *,
    existe: bool = True,
    hoje: date = date(2026, 11, 22),
    horarios: Mapping[str, str] | None = None,
) -> MetricasAgente:
    return MetricasAgente(LojasFalso(existe), leitor, HorarioFalso(horarios), hoje=lambda: hoje)


def _uso(modelo: str = SONNET, e: int = 0, s: int = 0, cl: int = 0, ce: int = 0) -> UsoModelo:
    return UsoModelo(modelo, e, s, cl, ce, chamadas=1)


ATUAL = Periodo(date(2026, 11, 8), date(2026, 11, 14))
ANTERIOR = Periodo(date(2026, 11, 1), date(2026, 11, 7))


async def test_loja_inexistente() -> None:
    with pytest.raises(LojaNaoEncontrada):
        await _caso(LeitorFalso(), existe=False).executar(LOJA, None, None)


async def test_padrao_sao_os_ultimos_30_dias_ate_hoje() -> None:
    leitor = LeitorFalso()
    r = await _caso(leitor).executar(LOJA, None, None)
    assert (r.periodo.de, r.periodo.ate) == (date(2026, 10, 24), date(2026, 11, 22))
    assert r.periodo.dias == 30
    assert r.periodo_anterior == Periodo(date(2026, 9, 24), date(2026, 10, 23))
    assert leitor.consultas == [r.periodo, r.periodo_anterior]


async def test_so_o_ate_informado_conta_30_dias_para_tras() -> None:
    r = await _caso(LeitorFalso()).executar(LOJA, None, date(2026, 11, 10))
    assert (r.periodo.de, r.periodo.ate) == (date(2026, 10, 12), date(2026, 11, 10))


async def test_so_o_de_informado_vai_ate_hoje() -> None:
    r = await _caso(LeitorFalso()).executar(LOJA, date(2026, 11, 15), None)
    assert (r.periodo.de, r.periodo.ate) == (date(2026, 11, 15), date(2026, 11, 22))


@pytest.mark.parametrize(
    ("de", "ate", "campo"),
    [
        (date(2026, 11, 10), date(2026, 11, 9), "de"),
        (date(2024, 1, 1), date(2026, 11, 9), "de"),  # mais de 366 dias
    ],
)
async def test_periodo_invalido_e_recusado(de: date, ate: date, campo: str) -> None:
    with pytest.raises(ErrosDeValidacao) as exc:
        await _caso(LeitorFalso()).executar(LOJA, de, ate)
    assert exc.value.erros[0].caminho == campo


async def test_periodo_sem_dados_devolve_zeros_e_listas_vazias() -> None:
    r = await _caso(LeitorFalso()).executar(LOJA, ATUAL.de, ATUAL.ate)
    k = r.kpis
    assert k.conversas_ativas.valor == 0
    assert k.mensagens_recebidas.valor == 0
    assert k.acordos_fechados.valor == 0
    assert k.custo_total_usd.valor == Decimal(0)
    assert k.tokens_total.valor == 0
    # sem denominador nao ha razao: None, nao zero
    assert k.mensagens_por_conversa.valor is None
    assert k.taxa_conversao.valor is None
    assert k.taxa_handoff.valor is None
    assert k.taxa_cache.valor is None
    assert k.custo_por_conversa_usd.valor is None
    assert k.custo_por_acordo_usd.valor is None
    # sem amostra: latencia nula (nunca zero)
    assert k.latencia_llm_media_ms.valor is None
    assert k.latencia_llm_p95_ms.valor is None
    assert k.tempo_resposta_p95_ms.valor is None
    assert k.conversas_ativas.variacao_pct == Decimal("0.0")
    assert r.custo.total_usd == Decimal(0)
    assert r.custo.completo is True
    assert r.custo.por_modelo == ()
    assert r.ferramentas == ()
    assert r.modelos_procurados == ()
    assert r.mapa_horario == ()
    assert r.erros.total == 0
    assert r.erros.llm_por_tipo == ()
    # funil e motivos de handoff sao fixos (todos com zero); a serie tem todos os dias
    assert [e.leads for e in r.funil] == [0, 0, 0, 0, 0]
    assert [h.quantidade for h in r.handoffs] == [0, 0, 0, 0, 0]
    assert [p.dia for p in r.series] == ATUAL.listar_dias()
    assert all(p.conversas_novas == 0 and p.custo_usd == Decimal(0) for p in r.series)
    assert all(p.latencia_llm_media_ms is None for p in r.series)


async def test_kpis_e_variacao_contra_o_periodo_anterior() -> None:
    atual = TotaisPeriodo(
        conversas_novas=12,
        conversas_ativas=10,
        mensagens_recebidas=60,
        mensagens_enviadas=70,
        mensagens_enviadas_ia=65,
        leads_com_handoff=4,
        acordos_fechados=2,
        uso_por_modelo=(_uso(e=1_000_000, s=100_000, cl=2_000_000, ce=400_000),),  # US$ 4,20
        latencia_llm=Latencia(Decimal(900), Decimal(2000), 8),
        tempo_resposta=Latencia(Decimal(4000), Decimal(9000), 8),
    )
    anterior = TotaisPeriodo(conversas_ativas=5, acordos_fechados=2, mensagens_recebidas=0)
    leitor = LeitorFalso({ATUAL: atual, ANTERIOR: anterior})
    r = await _caso(leitor).executar(LOJA, ATUAL.de, ATUAL.ate)
    k = r.kpis

    assert k.conversas_ativas.valor == 10
    assert k.conversas_ativas.anterior == 5
    assert k.conversas_ativas.variacao_pct == Decimal("100.0")
    assert k.acordos_fechados.variacao_pct == Decimal("0.0")
    assert k.mensagens_recebidas.variacao_pct is None  # anterior zerado
    assert k.mensagens_por_conversa.valor == Decimal("13")  # (60 + 70) / 10
    assert k.taxa_conversao.valor == Decimal("0.2")  # 2 acordos / 10 conversas ativas
    assert k.taxa_handoff.valor == Decimal("0.4")
    assert k.latencia_llm_media_ms.valor == Decimal(900)
    assert k.latencia_llm_p95_ms.valor == Decimal(2000)
    assert k.tempo_resposta_media_ms.valor == Decimal(4000)
    assert k.tempo_resposta_p95_ms.valor == Decimal(9000)
    assert k.latencia_llm_media_ms.anterior is None
    # custo e razoes de custo
    assert k.custo_total_usd.valor == Decimal("4.20")
    assert k.custo_por_conversa_usd.valor == Decimal("0.42")
    assert k.custo_por_acordo_usd.valor == Decimal("2.10")
    assert k.tokens_total.valor == 3_500_000
    # 2.000.000 lidos / (1.000.000 + 2.000.000 + 400.000)
    assert k.taxa_cache.valor == Decimal(2_000_000) / Decimal(3_400_000)


async def test_custo_por_modelo_marca_modelo_sem_preco_sem_inventar() -> None:
    totais = TotaisPeriodo(
        conversas_ativas=1,
        uso_por_modelo=(
            _uso(SONNET, e=1_000_000),  # 2,00
            _uso("modelo-x", e=5_000_000, s=1_000),
        ),
    )
    r = await _caso(LeitorFalso({ATUAL: totais})).executar(LOJA, ATUAL.de, ATUAL.ate)
    assert r.custo.completo is False
    assert r.custo.modelos_sem_preco == ("modelo-x",)
    assert r.custo.total_usd == Decimal("2.00")  # so o que tem preco
    por_modelo = {m.modelo: m for m in r.custo.por_modelo}
    assert por_modelo[SONNET].custo_usd == Decimal("2.00")
    assert por_modelo["modelo-x"].custo_usd is None
    assert por_modelo["modelo-x"].entrada == 5_000_000


async def test_funil_segue_a_ordem_do_kanban_com_zeros_e_o_periodo_anterior() -> None:
    atual = TotaisPeriodo(leads_por_etapa={"venda_fechada": 2, "novo_contato": 5})
    anterior = TotaisPeriodo(leads_por_etapa={"novo_contato": 3})
    r = await _caso(LeitorFalso({ATUAL: atual, ANTERIOR: anterior})).executar(
        LOJA, ATUAL.de, ATUAL.ate
    )
    assert [(e.etapa, e.leads, e.leads_anterior) for e in r.funil] == [
        ("novo_contato", 5, 3),
        ("interesse_identificado", 0, 0),
        ("interesse_qualificado", 0, 0),
        ("com_o_vendedor", 0, 0),
        ("venda_fechada", 2, 0),
    ]
    assert r.funil[0].nome == "Novo contato"


async def test_handoffs_agrupados_por_categoria() -> None:
    atual = TotaisPeriodo(
        handoffs_por_motivo={
            "acordo_fechado": 3,
            "falha_llm": 1,
            "Cliente pediu para falar com um atendente": 2,
            "O cliente quer falar com uma pessoa": 1,
            "Desconto acima do teto": 4,
        },
        leads_com_handoff=10,
    )
    r = await _caso(LeitorFalso({ATUAL: atual})).executar(LOJA, ATUAL.de, ATUAL.ate)
    assert [(h.motivo, h.quantidade) for h in r.handoffs] == [
        ("pedido_cliente", 3),
        ("acordo_fechado", 3),
        ("falha_tecnica", 1),
        ("negociacao", 0),
        ("outros", 4),
    ]
    assert r.handoffs[0].nome == "Pedido do cliente"
    assert r.total_handoffs == 11


async def test_erros_somam_llm_ferramentas_limite_e_descartes() -> None:
    atual = TotaisPeriodo(
        erros_llm_por_tipo=(ContagemPorTipo("RateLimit", 2), ContagemPorTipo("Timeout", 1)),
        ferramentas=(
            UsoFerramenta("consultar_estoque", 10, 1),
            UsoFerramenta("registrar_usado", 4, 2),
        ),
        limite_iteracoes=1,
        respostas_descartadas=2,
    )
    r = await _caso(LeitorFalso({ATUAL: atual})).executar(LOJA, ATUAL.de, ATUAL.ate)
    assert r.erros.llm == 3
    assert r.erros.ferramentas == 3
    assert r.erros.limite_iteracoes == 1
    assert r.erros.respostas_descartadas == 2
    assert r.erros.total == 9
    assert r.kpis.erros.valor == 9
    assert r.kpis.respostas_descartadas.valor == 2
    assert r.erros.sem_resposta == 0 and r.erros.vigia_disparou == 0
    assert r.erros.llm_por_tipo[0].tipo == "RateLimit"
    assert [f.nome for f in r.ferramentas] == ["consultar_estoque", "registrar_usado"]


async def test_series_diarias_incluem_todos_os_dias_com_zeros_e_custo_por_dia() -> None:
    dias = [
        DiaBruto(
            dia=date(2026, 11, 9),
            conversas_novas=2,
            conversas_ativas=3,
            mensagens_recebidas=10,
            uso_por_modelo=(_uso(e=1_000_000),),
            latencia_llm=Latencia(Decimal(800), Decimal(1500), 4),
            tempo_resposta=Latencia(Decimal(3000), Decimal(7000), 4),
            erros=1,
        ),
        DiaBruto(dia=date(2026, 11, 12), conversas_novas=1, erros=0),
    ]
    r = await _caso(LeitorFalso(dias={ATUAL: dias})).executar(LOJA, ATUAL.de, ATUAL.ate)
    assert [p.dia for p in r.series] == ATUAL.listar_dias()
    por_dia = {p.dia: p for p in r.series}
    d9 = por_dia[date(2026, 11, 9)]
    assert (d9.conversas_novas, d9.conversas_ativas, d9.mensagens_recebidas) == (2, 3, 10)
    assert d9.custo_usd == Decimal("2.00")
    assert d9.tokens == 1_000_000
    assert d9.latencia_llm_media_ms == Decimal(800)
    assert d9.latencia_llm_p95_ms == Decimal(1500)
    assert d9.tempo_resposta_media_ms == Decimal(3000)
    assert d9.tempo_resposta_p95_ms == Decimal(7000)
    assert d9.erros == 1
    vazio = por_dia[date(2026, 11, 10)]
    assert (vazio.conversas_novas, vazio.tokens, vazio.erros) == (0, 0, 0)
    assert vazio.custo_usd == Decimal(0)
    assert vazio.latencia_llm_media_ms is None
    assert por_dia[date(2026, 11, 12)].conversas_novas == 1


async def test_rankings_e_mapa_horario_passam_do_leitor() -> None:
    atual = TotaisPeriodo(
        modelos_procurados=(ModeloProcurado("iPhone 15", 4),),
        mapa_horario=(CelulaHorario(dia_semana=0, hora=9, mensagens=7),),
    )
    r = await _caso(LeitorFalso({ATUAL: atual})).executar(LOJA, ATUAL.de, ATUAL.ate)
    assert r.modelos_procurados == (ModeloProcurado("iPhone 15", 4),)
    assert r.mapa_horario == (CelulaHorario(0, 9, 7),)


async def test_sem_resposta_e_vigia_contam_como_erro() -> None:
    atual = TotaisPeriodo(
        limite_iteracoes=1,
        respostas_descartadas=2,
        sem_resposta=3,
        vigia_disparou=4,
    )
    anterior = TotaisPeriodo(sem_resposta=1)
    r = await _caso(LeitorFalso({ATUAL: atual, ANTERIOR: anterior})).executar(
        LOJA, ATUAL.de, ATUAL.ate
    )
    assert r.erros.sem_resposta == 3
    assert r.erros.vigia_disparou == 4
    assert r.erros.total == 1 + 2 + 3 + 4
    assert r.kpis.erros.valor == 10
    assert r.kpis.erros.anterior == 1


# --- ganho fora do horario ----------------------------------------------------------------------


def _fora(quando_local: datetime, lead: UUID | None = None) -> RespostaIa:
    """Resposta da IA; `quando_local` e a hora de Sao Paulo (UTC-3), gravada em UTC."""
    instante = quando_local.replace(tzinfo=UTC) + timedelta(hours=3)
    return RespostaIa(uuid4(), lead or uuid4(), instante, None)


NOITE = datetime(2026, 11, 10, 21, 0)  # terca 21h: fora (abre quarta 9h: espera de 12 h)
SABADO_14 = datetime(2026, 11, 14, 14, 0)  # sabado 14h: fora (abre segunda 9h: 43 h)


async def test_sem_grade_none() -> None:
    leitor = LeitorFalso({ATUAL: TotaisPeriodo(conversas_ativas=10)})
    r = await _caso(leitor, horarios={}).executar(LOJA, ATUAL.de, ATUAL.ate)
    assert r.fora_do_horario is None


async def test_grade_ilegivel_tambem_e_sem_grade() -> None:
    r = await _caso(LeitorFalso(), horarios={"Segunda a sexta": "das nove as seis"}).executar(
        LOJA, ATUAL.de, ATUAL.ate
    )
    assert r.fora_do_horario is None


async def test_grade_parcialmente_legivel_nao_e_grade() -> None:
    """Revisão do PR #491 (2026-12-17): um texto antigo não convertido com faixas `HH:MM-HH:MM`
    em chaves livres não pode virar uma grade parcial (terça a sexta contariam como fechadas);
    a regra de "cadastrado" é a mesma da tela de Ajustes (`GradeLoja.de_mapa`)."""
    horarios = {
        "Segunda a sexta": "09:00-18:00",
        "Sábado": "09:00-13:00",
        "Domingo e feriados": "Consultar",
    }
    leitor = LeitorFalso(atividade={ATUAL: AtividadeIa((_fora(NOITE),), frozenset(), ())})
    r = await _caso(leitor, horarios=horarios).executar(LOJA, ATUAL.de, ATUAL.ate)
    assert r.fora_do_horario is None


async def test_fora_do_horario_taxas() -> None:
    leads = [uuid4() for _ in range(40)]
    respostas = [_fora(NOITE, lead) for lead in leads]
    atividade = AtividadeIa(respostas, frozenset(leads[:6]), ())
    totais = TotaisPeriodo(conversas_ativas=100)
    leitor = LeitorFalso({ATUAL: totais}, atividade={ATUAL: atividade})
    r = await _caso(leitor, horarios=GRADE).executar(LOJA, ATUAL.de, ATUAL.ate)
    f = r.fora_do_horario
    assert f is not None
    assert f.conversas.valor == 40
    assert f.acordos.valor == 6
    assert f.taxa_conversao.valor == Decimal("0.15")
    assert f.fatia.valor == Decimal("0.4")


async def test_fora_do_horario_espera_tempo_de_resposta_e_prontos() -> None:
    lead = uuid4()
    resposta = RespostaIa(uuid4(), lead, NOITE.replace(tzinfo=UTC) + timedelta(hours=3), None)
    resposta_b = _fora(SABADO_14)
    handoff = HandoffIa(lead, NOITE.replace(tzinfo=UTC) + timedelta(hours=5))  # 23h local
    atividade = AtividadeIa([resposta, resposta_b], frozenset(), [handoff])
    leitor = LeitorFalso(atividade={ATUAL: atividade})
    r = await _caso(leitor, horarios=GRADE).executar(LOJA, ATUAL.de, ATUAL.ate)
    f = r.fora_do_horario
    assert f is not None
    assert f.espera_media_ms.valor == Decimal(
        int(timedelta(hours=27, minutes=30).total_seconds() * 1000)
    )
    assert f.tempo_resposta_media_ms.valor is None  # sem `cliente_em` em nenhuma resposta
    assert f.prontos_vendedor.valor == 1


async def test_fora_do_horario_sem_denominador_e_none_nao_zero() -> None:
    r = await _caso(LeitorFalso(), horarios=GRADE).executar(LOJA, ATUAL.de, ATUAL.ate)
    f = r.fora_do_horario
    assert f is not None
    assert f.conversas.valor == 0
    assert f.taxa_conversao.valor is None  # 0 acordos / 0 conversas
    assert f.fatia.valor is None  # sem conversas ativas
    assert f.espera_media_ms.valor is None
    assert f.tempo_resposta_media_ms.valor is None


async def test_fora_do_horario_compara_anterior() -> None:
    atual = AtividadeIa([_fora(NOITE) for _ in range(6)], frozenset(), ())
    antes = AtividadeIa([_fora(NOITE) for _ in range(4)], frozenset(), ())
    leitor = LeitorFalso(
        {ATUAL: TotaisPeriodo(conversas_ativas=12), ANTERIOR: TotaisPeriodo(conversas_ativas=8)},
        atividade={ATUAL: atual, ANTERIOR: antes},
    )
    r = await _caso(leitor, horarios=GRADE).executar(LOJA, ATUAL.de, ATUAL.ate)
    f = r.fora_do_horario
    assert f is not None
    assert (f.conversas.valor, f.conversas.anterior) == (6, 4)
    assert f.conversas.variacao_pct == Decimal("50.0")
    assert f.fatia.valor == Decimal("0.5")
    assert f.fatia.anterior == Decimal("0.5")
    assert f.fatia.variacao_pct == Decimal("0.0")
    assert f.espera_media_ms.anterior == Decimal(12 * 3600 * 1000)
    for indicador in (
        f.conversas, f.acordos, f.taxa_conversao, f.fatia,
        f.espera_media_ms, f.tempo_resposta_media_ms, f.prontos_vendedor,
    ):  # fmt: skip
        assert hasattr(indicador, "anterior") and hasattr(indicador, "variacao_pct")


async def test_fora_do_horario_usa_a_mesma_grade_nos_dois_periodos() -> None:
    """Terca 17h59 local conta como dentro nos dois periodos (nada de grade por periodo)."""
    dentro = _fora(datetime(2026, 11, 10, 17, 59))
    leitor = LeitorFalso(
        atividade={ATUAL: AtividadeIa([dentro], frozenset(), ())},
    )
    r = await _caso(leitor, horarios=GRADE).executar(LOJA, ATUAL.de, ATUAL.ate)
    assert r.fora_do_horario is not None
    assert r.fora_do_horario.conversas.valor == 0
