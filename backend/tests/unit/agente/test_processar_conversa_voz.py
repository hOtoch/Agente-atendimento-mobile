"""O turno com perfil de atendimento (M18, #180): voz no prompt e "emojis: nenhum" pelo codigo.

Cenario em memoria com `FakeLLM`: nenhuma chamada paga.
"""

from __future__ import annotations

from uuid import UUID

from app.adapters.outbound.llm.fake import FakeLLM
from app.application.agente.prompt import bloco_voz, carregar_prefixo
from app.domain.perfil_atendimento import (
    PerfilAtendimento,
    RespostasAtendimento,
    Ritmo,
    TomPartida,
    UsoEmoji,
    VozExtraida,
)
from tests.unit.application.agente.apoio_processar import Cenario, criar_cenario, texto


class LeitorFalso:
    """`LeitorPerfilAtivo` em memoria: o que `perfil` guardar e o que o turno le."""

    def __init__(self, perfil: PerfilAtendimento | None) -> None:
        self.perfil = perfil
        self.lidos: list[UUID] = []

    async def perfil_ativo(self, loja_id: UUID) -> PerfilAtendimento | None:
        self.lidos.append(loja_id)
        return self.perfil


def _perfil(
    emoji: UsoEmoji = UsoEmoji.NENHUM, tom: TomPartida = TomPartida.DESCONTRAIDO
) -> PerfilAtendimento:
    return PerfilAtendimento(
        respostas=RespostasAtendimento(
            tom=tom,
            emoji=emoji,
            ritmo=Ritmo.CONSULTIVO,
            diferenciais=frozenset(),
            expressoes=("bora",),
        ),
        voz=VozExtraida(cumprimento="Fala, tudo bem?"),
    )


def _sistema(llm: FakeLLM, n: int = 0) -> list[str]:
    return list(llm.chamadas[n].sistema)


def _eventos(c: Cenario, tipo: str) -> list[object]:
    return [e.payload for e in c.eventos.registrados if e.tipo == tipo]


async def test_perfil_sem_emoji() -> None:
    c = await criar_cenario([texto("Oi! Tudo bem? 😍")])
    c.caso._perfis = LeitorFalso(_perfil(UsoEmoji.NENHUM))
    await c.turno("oi 😀😀 tem iphone?")
    assert c.canal.textos == ["Oi! Tudo bem?"]
    assert _eventos(c, "saida_corrigida") == [{"tipo": "sem_emoji"}]


async def test_perfil_com_emoji_poucos_nao_remove() -> None:
    c = await criar_cenario([texto("Oi! Tudo bem? 😍")])
    c.caso._perfis = LeitorFalso(_perfil(UsoEmoji.POUCOS))
    await c.turno("oi")
    assert c.canal.textos == ["Oi! Tudo bem? 😍"]
    assert _eventos(c, "saida_corrigida") == []


async def test_sem_perfil_nada_muda() -> None:
    c = await criar_cenario([texto("Oi! Tudo bem? 😍")])
    await c.turno("oi")
    assert c.canal.textos == ["Oi! Tudo bem? 😍"]
    sistema = _sistema(c.llm)
    assert "Voz da loja" not in sistema[1]
    assert "Tom de voz:" in sistema[1]


async def test_perfil_ativo_entra_no_bloco_da_loja_e_o_prefixo_nao_muda() -> None:
    perfil = _perfil(UsoEmoji.POUCOS)
    c = await criar_cenario([texto("Oi!")])
    leitor = LeitorFalso(perfil)
    c.caso._perfis = leitor
    await c.turno("oi")
    sistema = _sistema(c.llm)
    assert sistema[0] == carregar_prefixo()
    assert sistema[1].endswith(bloco_voz(perfil))
    assert "Tom de voz:" not in sistema[1]
    assert leitor.lidos == [c.loja_id]


async def test_perfil_desativado_usa_padrao() -> None:
    """Aprovado num turno e `None` (desativado) no seguinte: o sistema volta ao padrao."""
    c = await criar_cenario([texto("Oi! 😍"), texto("Tudo bem? 😍")])
    leitor = LeitorFalso(_perfil(UsoEmoji.NENHUM))
    c.caso._perfis = leitor
    await c.turno("oi")
    leitor.perfil = None  # o dono desativou
    await c.turno("tem iphone?")
    assert c.canal.textos == ["Oi!", "Tudo bem? 😍"]
    primeiro, segundo = _sistema(c.llm, 0), _sistema(c.llm, 1)
    assert "Voz da loja" in primeiro[1]
    assert "Voz da loja" not in segundo[1]
    assert "Tom de voz:" in segundo[1]
    assert segundo[0] == primeiro[0]
    assert len(leitor.lidos) == 2  # lido a cada turno


async def test_falha_ao_ler_o_perfil_vale_o_padrao() -> None:
    class Quebrado:
        async def perfil_ativo(self, loja_id: UUID) -> PerfilAtendimento | None:
            raise RuntimeError("banco fora")

    c = await criar_cenario([texto("Oi! 😍")])
    c.caso._perfis = Quebrado()
    await c.turno("oi")
    assert c.canal.textos == ["Oi! 😍"]
    assert "Voz da loja" not in _sistema(c.llm)[1]
