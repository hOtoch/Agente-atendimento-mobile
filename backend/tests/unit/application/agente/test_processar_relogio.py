"""Hora, loja aberta e saudacao no estado do turno (spec 029, T4): E2E em memoria."""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime, timedelta

from app.application.agente.prompt import carregar_prefixo

from .apoio_processar import Cenario, criar_cenario, texto

# 23:15 UTC = 20:15 em Brasilia (quinta, 2026-12-10)
QUINTA_20H15 = datetime(2026, 12, 10, 23, 15, tzinfo=UTC)
HORARIOS = {d: "09:00-18:00" for d in ("seg", "ter", "qua", "qui", "sex", "sab", "dom")}


async def _cenario(roteiro: int = 1, horarios: dict[str, str] | None = None) -> Cenario:
    from app.application.relogio import RelogioParedeFalso

    c = await criar_cenario(
        [texto(f"Resposta {n}.") for n in range(roteiro)],
        parede=RelogioParedeFalso(QUINTA_20H15),
    )
    perfil = await c.amb.casos.obter_perfil(c.loja_id)
    assert perfil is not None
    await c.amb.casos.atualizar_perfil(
        c.loja_id, replace(perfil, horarios=HORARIOS if horarios is None else horarios)
    )
    return c


def _estados(c: Cenario) -> list[str]:
    textos: list[str] = []
    for chamada in c.llm.chamadas:
        msg = next(m for m in reversed(chamada.mensagens) if m.papel == "system")
        textos.append(msg.blocos[0].texto)  # type: ignore[union-attr]
    return textos


async def test_estado_do_turno_leva_hora_loja_fechada_e_saudacao() -> None:
    c = await _cenario()
    await c.turno("oi")
    [estado] = _estados(c)
    assert "Agora são 20:15 (quinta). Loja fechada, abre amanhã (sexta) às 09:00." in estado
    assert "Se cumprimentar, use: boa noite." in estado


async def test_loja_sem_horario_so_traz_a_hora() -> None:
    c = await _cenario(horarios={})
    await c.turno("oi")
    [estado] = _estados(c)
    assert "Agora são 20:15 (quinta)." in estado
    assert "Loja fechada" not in estado and "Loja aberta" not in estado


async def test_segunda_resposta_5_minutos_depois_nao_saude() -> None:
    c = await _cenario(roteiro=2)
    await c.turno("oi")
    c.conversas._relogio += timedelta(minutes=5)
    await c.turno("quero um iphone")
    primeiro, segundo = _estados(c)
    assert "Se cumprimentar" in primeiro
    assert "Agora são" in segundo and "Se cumprimentar" not in segundo


async def test_7_horas_sem_mensagem_saude_de_novo() -> None:
    c = await _cenario(roteiro=2)
    await c.turno("oi")
    c.conversas._relogio += timedelta(hours=7)
    c.parede.avancar(7 * 3600)  # 03:15 em Brasilia
    await c.turno("voltei")
    _, segundo = _estados(c)
    assert "Se cumprimentar, use: boa noite." in segundo


async def test_hora_nunca_entra_no_system_o_prefixo_nao_muda() -> None:
    c = await _cenario()
    await c.turno("oi")
    sistema = c.llm.chamadas[0].sistema
    assert sistema[0] == carregar_prefixo()
    assert all("Agora são" not in bloco for bloco in sistema)
