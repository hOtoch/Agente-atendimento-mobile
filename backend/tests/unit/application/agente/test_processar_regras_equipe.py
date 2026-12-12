"""Regras da equipe no turno (spec 033, SCRUM-196): lidas a cada turno, so da loja da conversa;
falha de leitura nao derruba o turno."""

from __future__ import annotations

from collections.abc import Sequence
from uuid import UUID, uuid4

from app.adapters.outbound.llm.fake import FakeLLM

from .apoio_processar import criar_cenario, texto

TITULO = "# Regras da equipe para esta loja"


class LeitorFalso:
    def __init__(self, por_loja: dict[UUID, list[str]] | None = None) -> None:
        self.por_loja = por_loja or {}
        self.lidas: list[UUID] = []
        self.erro: Exception | None = None

    async def textos(self, loja_id: UUID) -> Sequence[str]:
        self.lidas.append(loja_id)
        if self.erro is not None:
            raise self.erro
        return list(self.por_loja.get(loja_id, []))


def _bloco_da_loja(llm: FakeLLM, chamada: int = 0) -> str:
    return llm.chamadas[chamada].sistema[1]


async def test_regras_da_loja_vao_ao_bloco_da_loja_e_o_prefixo_nao_muda() -> None:
    leitor = LeitorFalso()
    c = await criar_cenario([texto("Oi!")], regras=leitor)
    leitor.por_loja[c.loja_id] = ["Sempre pergunte o uso do aparelho.", "Não prometa brinde."]

    await c.turno("oi")

    sistema = c.llm.chamadas[0].sistema
    assert TITULO in sistema[1]
    assert "- Sempre pergunte o uso do aparelho.\n- Não prometa brinde." in sistema[1]
    assert TITULO not in sistema[0]

    sem = await criar_cenario([texto("Oi!")])
    await sem.turno("oi")
    assert sem.llm.chamadas[0].sistema[0] == sistema[0]


async def test_loja_b_sem_regras_nao_recebe_as_da_loja_a() -> None:
    loja_a = uuid4()
    leitor = LeitorFalso({loja_a: ["Regra só da loja A."]})
    c = await criar_cenario([texto("Oi!")], regras=leitor)  # a conversa e da outra loja

    await c.turno("oi")

    assert c.loja_id != loja_a
    assert leitor.lidas == [c.loja_id]
    assert TITULO not in _bloco_da_loja(c.llm)
    assert "Regra só da loja A." not in _bloco_da_loja(c.llm)


async def test_regra_criada_e_apagada_vale_na_proxima_mensagem() -> None:
    leitor = LeitorFalso()
    c = await criar_cenario([texto("Oi!"), texto("Claro."), texto("Certo.")], regras=leitor)

    await c.turno("oi")
    leitor.por_loja[c.loja_id] = ["Cumprimente pelo nome."]
    await c.turno("quero um iphone")
    leitor.por_loja[c.loja_id] = []
    await c.turno("e o preço?")

    assert TITULO not in _bloco_da_loja(c.llm, 0)
    assert "Cumprimente pelo nome." in _bloco_da_loja(c.llm, 1)
    assert TITULO not in _bloco_da_loja(c.llm, 2)


async def test_falha_ao_ler_as_regras_nao_derruba_o_turno() -> None:
    leitor = LeitorFalso()
    leitor.erro = RuntimeError("banco fora")
    c = await criar_cenario([texto("Oi!")], regras=leitor)

    await c.turno("oi")

    assert len(c.canal.textos) == 1 and c.canal.textos[0].startswith("Oi!")
    assert TITULO not in _bloco_da_loja(c.llm)


async def test_sem_leitor_o_sistema_e_o_de_hoje() -> None:
    c = await criar_cenario([texto("Oi!")])
    await c.turno("oi")
    assert TITULO not in _bloco_da_loja(c.llm)
