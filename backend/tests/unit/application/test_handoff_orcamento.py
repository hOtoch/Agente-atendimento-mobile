"""Orcamento e uso no resumo do handoff (#109)."""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal

from app.application.agente.estado import EstadoAtendimento
from app.application.handoff import ResumoHandoff, montar_resumo_estruturado
from app.domain.ficha import Ficha
from app.domain.valores import Dinheiro

AGORA = datetime(2026, 11, 20, 15, 0, tzinfo=UTC)


def _estado(**campos: object) -> EstadoAtendimento:
    return EstadoAtendimento(ficha=Ficha.vazia().com(**campos))


def test_resumo_traz_orcamento_e_uso_da_ficha() -> None:
    estado = _estado(orcamento_max=Dinheiro(Decimal(2500)), uso="fotos")
    r = montar_resumo_estruturado(estado, motivo="x", agora=AGORA)
    assert r.orcamento_max == Decimal("2500.00") and r.uso == "fotos"
    assert r.perfil_de_compra == "Orçamento: até R$ 2.500 · Usa para: fotos"


def test_resumo_com_so_um_dos_dois() -> None:
    so_orcamento = montar_resumo_estruturado(
        _estado(orcamento_max=Dinheiro(Decimal("2499.90"))), motivo="x", agora=AGORA
    )
    assert so_orcamento.perfil_de_compra == "Orçamento: até R$ 2.499,90"
    so_uso = montar_resumo_estruturado(_estado(uso="jogos"), motivo="x", agora=AGORA)
    assert so_uso.perfil_de_compra == "Usa para: jogos"


def test_resumo_sem_orcamento_nem_uso() -> None:
    r = montar_resumo_estruturado(EstadoAtendimento(), motivo="x", agora=AGORA)
    assert r.orcamento_max is None and r.uso is None and r.perfil_de_compra is None


def test_resumo_ida_e_volta_com_orcamento_e_uso() -> None:
    estado = _estado(orcamento_max=Dinheiro(Decimal(2500)), uso="fotos")
    r = montar_resumo_estruturado(estado, motivo="x", agora=AGORA)
    assert ResumoHandoff.de_dict(r.para_dict()) == r


def test_resumo_antigo_sem_as_chaves_continua_legivel() -> None:
    r = montar_resumo_estruturado(EstadoAtendimento(), motivo="x", agora=AGORA)
    antigo = r.para_dict()
    antigo.pop("orcamento_max")
    antigo.pop("uso")
    lido = ResumoHandoff.de_dict(antigo)
    assert lido.orcamento_max is None and lido.uso is None
