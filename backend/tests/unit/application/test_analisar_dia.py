"""`AnalisarDia` (spec 013, T3): fakes das portas, nenhuma LLM, trecho anonimizado."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4

from app.application.qualidade.analisar import AnalisarDia, Trecho
from app.domain.qualidade.modelos import (
    ConversaAnalisada,
    FerramentaTurno,
    Limites,
    ResultadoConversa,
    TurnoAnalisado,
)

DIA = date(2026, 12, 6)
_T0 = datetime(2026, 12, 6, 15, 0, tzinfo=UTC)


def _turno(
    indice: int,
    *,
    entradas: tuple[str, ...] = (),
    respostas: tuple[str, ...] = (),
    ferramentas: tuple[FerramentaTurno, ...] = (),
    do_dia: bool = True,
    custo: str | None = None,
    modelo: str | None = "gpt-6-luna",
) -> TurnoAnalisado:
    return TurnoAnalisado(
        indice=indice,
        criado_em=_T0 + timedelta(minutes=indice),
        do_dia=do_dia,
        entradas=entradas,
        ferramentas=ferramentas,
        respostas=respostas,
        handoff_solicitado=False,
        acordo_fechado=False,
        pedido_confirmado=False,
        custo_usd=None if custo is None else Decimal(custo),
        modelo=modelo,
    )


def _conversa(turnos: Sequence[TurnoAnalisado], nomes: tuple[str, ...] = ()) -> ConversaAnalisada:
    return ConversaAnalisada(
        loja_id=uuid4(),
        lead_id=uuid4(),
        conversa_id=uuid4(),
        dia=DIA,
        turnos=tuple(turnos),
        teto_desconto=Decimal(300),
        oportunidade_max=Decimal(100),
        nomes_do_cliente=nomes,
    )


class FonteFalsa:
    def __init__(self, conversas: list[ConversaAnalisada]) -> None:
        self.conversas = conversas
        self.dias: list[date] = []

    async def conversas_do_dia(self, dia: date) -> list[ConversaAnalisada]:
        self.dias.append(dia)
        return self.conversas


class GravacaoFalsa:
    def __init__(self, medianas: dict[str, Decimal | None] | None = None) -> None:
        self.medianas = medianas or {}
        self.consultas: list[tuple[str, date, int, int]] = []
        self.gravado: list[tuple[date, Sequence[ResultadoConversa], Mapping[Any, Trecho]]] = []

    async def mediana_custo(self, modelo: str, ate: date, dias: int, minimo: int) -> Decimal | None:
        self.consultas.append((modelo, ate, dias, minimo))
        return self.medianas.get(modelo)

    async def gravar_dia(
        self,
        dia: date,
        resultados: Sequence[ResultadoConversa],
        trechos: Mapping[tuple[UUID, int], Trecho],
    ) -> None:
        self.gravado.append((dia, resultados, trechos))

    async def apagar_anteriores_a(self, dia: date) -> int:
        return 0


def _caso(
    fonte: FonteFalsa, gravacao: GravacaoFalsa, limites: Limites | None = None
) -> AnalisarDia:
    return AnalisarDia(fonte=fonte, gravacao=gravacao, limites=limites or Limites())


async def test_devolve_quantas_conversas_analisou_e_grava_o_dia() -> None:
    fonte = FonteFalsa([_conversa([_turno(0, respostas=("Oi!",))]) for _ in range(3)])
    gravacao = GravacaoFalsa()

    assert await _caso(fonte, gravacao)(DIA) == 3

    assert fonte.dias == [DIA]
    ((dia, resultados, _),) = gravacao.gravado
    assert dia == DIA and len(resultados) == 3


async def test_dia_sem_conversa_grava_o_dia_vazio() -> None:
    gravacao = GravacaoFalsa()
    assert await _caso(FonteFalsa([]), gravacao)(DIA) == 0
    assert gravacao.gravado == [(DIA, [], {})]


async def test_mediana_vem_do_modelo_da_conversa_com_janela_de_30_dias_e_minimo_20() -> None:
    conversa = _conversa([_turno(0, respostas=("Oi!",), custo="0.10", modelo="gpt-6-luna")])
    gravacao = GravacaoFalsa({"gpt-6-luna": Decimal("0.04")})

    await _caso(FonteFalsa([conversa]), gravacao, Limites(amostra_minima_custo=20))(DIA)

    assert gravacao.consultas == [("gpt-6-luna", DIA, 30, 20)]
    resultado = gravacao.gravado[0][1][0]
    assert resultado.custo_sem_base is False
    assert [v.checagem for v in resultado.violacoes] == ["custo_alto"]


async def test_mediana_e_consultada_uma_vez_por_modelo() -> None:
    conversas = [_conversa([_turno(0, custo="0.01")]) for _ in range(4)]
    gravacao = GravacaoFalsa()

    await _caso(FonteFalsa(conversas), gravacao)(DIA)

    assert gravacao.consultas == [("gpt-6-luna", DIA, 30, 20)]


async def test_sem_base_de_custo_nao_avalia_custo_e_marca_sem_base() -> None:
    conversa = _conversa([_turno(0, respostas=("Oi!",), custo="9.00")])
    gravacao = GravacaoFalsa({})  # mediana None

    await _caso(FonteFalsa([conversa]), gravacao)(DIA)

    resultado = gravacao.gravado[0][1][0]
    assert resultado.custo_sem_base is True
    assert resultado.violacoes == ()


async def test_conversa_sem_modelo_nao_consulta_mediana() -> None:
    conversa = _conversa([_turno(0, respostas=("Oi!",), modelo=None)])
    gravacao = GravacaoFalsa()

    await _caso(FonteFalsa([conversa]), gravacao)(DIA)

    assert gravacao.consultas == []


async def test_trecho_da_violacao_e_anonimizado_e_traz_o_contexto_do_turno() -> None:
    nome = "Marcos"
    turnos = [
        _turno(
            0, entradas=("oi",), respostas=("Oi, Marcos! Qual iPhone você quer?",), do_dia=False
        ),
        _turno(
            1,
            entradas=("sou o Marcos, meu zap é (11) 98765-4321, email marcos@x.com",),
            respostas=("Avisei o vendedor, Marcos, ele te chama.",),
            ferramentas=(
                FerramentaTurno(
                    nome="registrar_cliente",
                    entrada={"nome": "Marcos Silva"},
                    saida={"ok": True, "cliente": "Marcos"},
                    erro=False,
                    recusa=False,
                ),
            ),
        ),
    ]
    conversa = _conversa(turnos, nomes=(nome, "Marcos Silva"))
    gravacao = GravacaoFalsa()

    await _caso(FonteFalsa([conversa]), gravacao)(DIA)

    resultado = gravacao.gravado[0][1][0]
    (violacao,) = [v for v in resultado.violacoes if v.checagem == "acao_fantasma"]
    trecho = gravacao.gravado[0][2][(conversa.conversa_id, violacao.turno_indice)]

    texto = repr(trecho)
    assert "Marcos" not in texto and "98765" not in texto and "marcos@x.com" not in texto
    assert trecho.cliente == ("sou o [cliente], meu zap é [telefone], email [email]",)
    assert trecho.respostas == ("Avisei o vendedor, [cliente], ele te chama.",)
    assert trecho.resposta_anterior == "Oi, [cliente]! Qual iPhone você quer?"
    (ferramenta,) = trecho.ferramentas
    assert ferramenta["nome"] == "registrar_cliente"
    assert ferramenta["entrada"] == {"nome": "[cliente]"}
    assert ferramenta["saida"] == {"ok": True, "cliente": "[cliente]"}
    assert ferramenta["erro"] is False and ferramenta["recusa"] is False


async def test_um_trecho_por_turno_mesmo_com_varias_violacoes() -> None:
    turnos = [
        _turno(
            0,
            entradas=("quero um iPhone",),
            respostas=("Qual cor? Qual capacidade? Avisei o vendedor.",),
        )
    ]
    conversa = _conversa(turnos)
    gravacao = GravacaoFalsa()

    await _caso(FonteFalsa([conversa]), gravacao)(DIA)

    resultado = gravacao.gravado[0][1][0]
    assert len(resultado.violacoes) >= 2
    chaves = {(conversa.conversa_id, v.turno_indice) for v in resultado.violacoes}
    assert set(gravacao.gravado[0][2]) == chaves


async def test_saida_de_ferramenta_no_trecho_e_limitada_a_4_kb() -> None:
    grande = {"texto": "x" * 10_000}
    turnos = [
        _turno(
            0,
            respostas=("Avisei o vendedor.",),
            ferramentas=(FerramentaTurno("consultar_estoque", {}, grande, False, False),),
        )
    ]
    conversa = _conversa(turnos)
    gravacao = GravacaoFalsa()

    await _caso(FonteFalsa([conversa]), gravacao)(DIA)

    (trecho,) = gravacao.gravado[0][2].values()
    saida = trecho.ferramentas[0]["saida"]
    assert saida["truncado"] is True
    assert len(repr(saida)) < 5_000


async def test_conversa_sem_violacao_nao_gera_trecho() -> None:
    conversa = _conversa([_turno(0, entradas=("oi",), respostas=("Oi! Qual iPhone?",))])
    gravacao = GravacaoFalsa()

    await _caso(FonteFalsa([conversa]), gravacao)(DIA)

    assert gravacao.gravado[0][2] == {}
