"""Verificador `uma_pergunta` (spec 037, item 10): so uma pergunta por mensagem.

Caso real de 2026-12-14 (PRD 037): a IA perguntou "para quando voce pensa em comprar" e, na mesma
mensagem, "qual opcao prefere, novo ou seminovo?". O codigo so garantia pelo menos uma pergunta
(`pergunta_final`); o verificador pede a reescrita (uma vez, pelo laco da spec 017) mantendo so a
pergunta da proxima etapa. O codigo nao corta nem reescreve texto.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, date, datetime
from typing import Any
from uuid import uuid4

from app.application.agente.estado import EstadoAtendimento
from app.application.agente.turno import ContextoTurno, ganchos_padrao, uma_pergunta
from app.application.config.modelos import PerfilLoja
from app.application.llm import BlocoTexto
from app.domain.ficha import Ficha
from tests.unit.application.agente.apoio_processar import (
    Cenario,
    criar_cenario,
    ganchos_sem_troca_presumida,
    texto,
)

DUAS = "Qual cor você prefere? E pra quando seria a compra?"


def _ctx() -> ContextoTurno:
    return ContextoTurno(
        loja_id=uuid4(),
        lead_id=uuid4(),
        conversa_id=uuid4(),
        perfil=PerfilLoja(
            nome_exibicao="Loja", tom_de_voz="", endereco="Rua A", horarios={}, whatsapp_contato=""
        ),
        textos=("quero um iphone 16",),
        hoje=date(2026, 12, 14),
        agora=datetime(2026, 12, 14, 15, 0, tzinfo=UTC),
    )


async def _falta(texto_ia: str, resultados: Sequence[dict[str, Any]] = ()) -> str | None:
    return await uma_pergunta.falta(
        _ctx(), EstadoAtendimento(ficha=Ficha()), texto_ia, tuple(resultados)
    )


async def test_duas_perguntas_pedem_a_reescrita() -> None:
    nota = await _falta(DUAS)
    assert nota is not None
    assert "pergunta" in nota and "próxima etapa" in nota


async def test_o_caso_real_de_2026_12_14() -> None:
    nota = await _falta(
        "Perfeito! Para quando você pensa em comprar? E qual opção prefere, novo ou seminovo?"
    )
    assert nota is not None


async def test_uma_pergunta_so_nao_pede() -> None:
    assert await _falta("Qual cor você prefere?") is None


async def test_pergunta_seguida_de_afirmacao_nao_pede() -> None:
    assert await _falta("Qual a bateria? Você confere em Ajustes > Bateria.") is None


async def test_interrogacao_de_url_nao_conta() -> None:
    assert await _falta("Veja https://loja.com/p?id=3 e https://loja.com/q?id=4. Qual cor?") is None


async def test_mensagem_pronta_de_ferramenta_nao_pede() -> None:
    pronta = "Confirma pra mim? Posso fechar assim? Responda sim."
    resultado = {
        "nome": "montar_ficha",
        "entrada": {},
        "saida": {"mensagem_ao_cliente": pronta},
        "erro": None,
        "latencia_ms": None,
    }
    assert await _falta(f"Tudo certo! {pronta}", [resultado]) is None
    assert await _falta(pronta, [resultado]) is None


async def test_texto_vazio_nao_pede() -> None:
    assert await _falta("   ") is None


def test_registrado_depois_da_pergunta_final() -> None:
    nomes = [(v.__module__.rsplit(".", 1)[-1], v.__name__) for v in ganchos_padrao().verificadores]
    assert nomes.index(("uma_pergunta", "falta")) == nomes.index(("pergunta_final", "falta")) + 1


async def test_cumprimento_antes_da_pergunta_nao_conta() -> None:
    """Como no `uma_pergunta` do texto (e na checagem da qualidade): "tudo bem?" e cortesia."""
    assert await _falta("Oi, tudo bem? Qual aparelho você procura?") is None


# --- turno inteiro: os verificadores veem o texto antes do corte (spec 037) -------------------

PRIMEIRA_FALA = "Oi, boa tarde"
UMA = "Qual aparelho você procura?"


def _eventos(c: Cenario) -> list[tuple[str, dict[str, Any]]]:
    return [(e.tipo, e.payload) for e in c.eventos.registrados]


def _tipos_corrigidos(c: Cenario) -> list[str]:
    return [p["tipo"] for t, p in _eventos(c) if t == "saida_corrigida"]


def _texto_da(mensagem: Any) -> str:
    return "\n".join(b.texto for b in mensagem.blocos if isinstance(b, BlocoTexto))


async def _turno(*roteiro: Any) -> Cenario:
    c = await criar_cenario(list(roteiro), ganchos=ganchos_sem_troca_presumida(reescrita=True))
    await c.turno(PRIMEIRA_FALA)
    return c


async def test_turno_duas_perguntas_levam_a_uma_reescrita() -> None:
    """Caso de 2026-12-14: o rascunho com 2 perguntas volta a IA (o corte do codigo nao o
    esconde dos verificadores) e sai a versao reescrita, sem corte."""
    c = await _turno(texto(DUAS), texto(UMA))

    assert len(c.llm.chamadas) == 2
    assert c.canal.textos == [UMA]
    nota = c.llm.chamadas[1].mensagens[-1]
    assert nota.papel == "user" and _texto_da(nota).startswith("[Sistema]")
    rascunho = c.llm.chamadas[1].mensagens[-2]
    assert rascunho.papel == "assistant" and _texto_da(rascunho) == DUAS  # inteiro, sem corte
    assert ("reescrita_pedida", {"faltas": ["uma_pergunta"]}) in _eventos(c)
    assert "uma_pergunta" not in _tipos_corrigidos(c)


async def test_turno_reescrita_ainda_com_duas_perguntas_sai_cortada() -> None:
    """A rede continua: a 2a versao com 2 perguntas sai cortada, sem 3a chamada."""
    c = await _turno(texto(DUAS), texto(DUAS))

    assert len(c.llm.chamadas) == 2
    assert c.canal.textos == ["Qual cor você prefere?"]
    assert [t for t, _ in _eventos(c)].count("reescrita_pedida") == 1
    assert "uma_pergunta" in _tipos_corrigidos(c)


async def test_turno_uma_pergunta_so_uma_chamada() -> None:
    c = await _turno(texto(UMA))

    assert len(c.llm.chamadas) == 1
    assert c.canal.textos == [UMA]
    assert "reescrita_pedida" not in [t for t, _ in _eventos(c)]


async def test_turno_sem_reescrita_o_corte_continua() -> None:
    """Sem verificadores (o padrao dos outros testes de turno) o corte do codigo age como antes."""
    c = await criar_cenario([texto(DUAS)], ganchos=ganchos_sem_troca_presumida())
    await c.turno(PRIMEIRA_FALA)

    assert len(c.llm.chamadas) == 1
    assert c.canal.textos == ["Qual cor você prefere?"]
    assert _tipos_corrigidos(c) == ["uma_pergunta"]
