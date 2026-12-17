"""Os textos que as ferramentas devolvem para a IA nao trazem linguagem de sistema (spec 056, T3).

Caso de 2026-12-17: a IA disse ao cliente "O preto ficou confirmado: iPhone 17 256GB novo" e, na
primeira resposta, "Ainda faltam algumas informacoes pra eu consultar o preco". Ela repete o que
as ferramentas escrevem ("item do estoque confirmado", "Pedido confirmado pelo cliente"): o
texto das ferramentas tem de estar na voz de loja, sobre o cliente e o aparelho.

A varredura e dupla: roda as ferramentas nos cenarios de teste (o que a IA le de verdade) e olha
toda frase escrita no codigo das ferramentas (o que nenhum cenario alcanca). So o texto conta:
as chaves do JSON (`confirmado`, `pedido_confirmado`, `nao_registrado`) sao contrato interno.
"""

from __future__ import annotations

import ast
import re
import unicodedata
from pathlib import Path
from typing import Any

import pytest

from app.application.agente.estado import EstadoAtendimento
from app.application.agente.ferramentas import ResultadoFerramenta
from tests.unit.agente.ferramentas.test_negociacao import PEDIR_DESCONTO, PIX_HOJE, SEM_USADO
from tests.unit.application.agente.apoio_ferramentas import (
    COMPRA_HOJE_12X,
    INTERESSE_16,
    USADO_EXEMPLO,
    Ambiente,
    agendar,
    confirmar,
    criar_ambiente,
    na_rodada,
)

# Lista local desta subtarefa (a do dominio, `linguagem_de_sistema`, e da T4). Por palavra, sem
# acento; "bateria confirmada na loja" e fato do aparelho e nao entra.
EXPRESSOES_DE_SISTEMA = re.compile(
    r"ficou confirmad|foi confirmad|foi registrad|ficou registrad|no sistema"
    r"|faltam (algumas )?informacoes (para|pra) (eu )?consultar|item do estoque confirmado"
)

FERRAMENTAS_DIR = Path(__file__).parents[3] / "app/application/agente/ferramentas"


def _sem_acento(texto: str) -> str:
    return unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode().lower()


def _achados(texto: str) -> list[str]:
    return [m.group(0) for m in EXPRESSOES_DE_SISTEMA.finditer(_sem_acento(texto))]


def _textos(valor: Any) -> list[str]:
    """Todo texto do resultado (valores, nao chaves), em qualquer profundidade."""
    if isinstance(valor, str):
        return [valor]
    if isinstance(valor, dict):
        return [t for v in valor.values() for t in _textos(v)]
    if isinstance(valor, (list, tuple)):
        return [t for v in valor for t in _textos(v)]
    return []


def _conferir(resultados: list[ResultadoFerramenta]) -> None:
    ruins = {
        achado: texto
        for r in resultados
        for texto in _textos(r.conteudo)
        if (achado := ", ".join(_achados(texto)))
    }
    assert not ruins, f"linguagem de sistema devolvida para a IA: {ruins}"


async def _venda_completa(amb: Ambiente) -> list[ResultadoFerramenta]:
    """Do interesse ao acordo fechado, com a troca e o desconto no caminho."""
    vistos: list[ResultadoFerramenta] = []
    estado = EstadoAtendimento()
    for nome, entrada in (
        ("registrar_cliente", {"nome": None, "tratamento": None, "perfil": None}),
        ("registrar_interesse", INTERESSE_16),
        ("consultar_estoque", INTERESSE_16),
        ("consultar_estoque", {**INTERESSE_16, "capacidade": None}),
        ("consultar_estoque", {"modelo": "iPhone 16", "capacidade": "128GB", "cor": "Preto"}),
        ("confirmar_item", {"sku": "IP16-128-PRETO"}),
        ("registrar_usado", USADO_EXEMPLO),
        ("registrar_compra", COMPRA_HOJE_12X),
        ("consultar_preco", {"modelo": "iPhone 16", "capacidade": "128GB", "condicao": "novo"}),
        ("calcular_proposta", {}),
        ("liberar_desconto", PEDIR_DESCONTO),
    ):
        r = await amb.rodar(nome, entrada, estado)
        vistos.append(r)
        estado = r.estado
    vistos.append(await amb.rodar("confirmar_pedido", {}, estado))  # recusa: sem a rodada nova
    return vistos


async def test_venda_completa_sem_linguagem_de_sistema() -> None:
    _conferir(await _venda_completa(await criar_ambiente()))


async def test_confirmar_pedido_e_fechar_acordo_sem_linguagem_de_sistema() -> None:
    amb = await criar_ambiente()
    estado, vistos = await amb.seq(
        EstadoAtendimento(),
        ("registrar_interesse", INTERESSE_16),
        ("consultar_estoque", INTERESSE_16),
        ("registrar_usado", SEM_USADO),
        ("registrar_compra", PIX_HOJE),
        ("calcular_proposta", {}),
    )
    estado = await confirmar(amb, estado)
    estado = await agendar(amb, estado)
    fim, depois = await amb.seq(
        estado, ("fechar_acordo", {}), ("chamar_vendedor", {"motivo": "acordo_fechado"})
    )
    confirmado = await amb.rodar("confirmar_pedido", {}, fim)
    _conferir([*vistos, *depois, confirmado])


async def test_confirmar_pedido_devolve_o_proximo_passo_em_linguagem_de_loja() -> None:
    amb = await criar_ambiente()
    estado, _ = await amb.seq(
        EstadoAtendimento(),
        ("registrar_interesse", INTERESSE_16),
        ("consultar_estoque", INTERESSE_16),
        ("registrar_usado", SEM_USADO),
        ("registrar_compra", PIX_HOJE),
        ("calcular_proposta", {}),
    )
    r = await na_rodada(amb, "r-confirma", "sim, pode fechar").rodar("confirmar_pedido", {}, estado)
    assert not r.erro
    _conferir([r])
    assert "O cliente aceitou o pedido" in r.conteudo["mensagem"]


async def test_nada_a_registrar_e_a_pendencia_inicial_sem_linguagem_de_sistema() -> None:
    amb = await criar_ambiente()
    vazio = await amb.rodar(
        "registrar_cliente",
        {"nome": None, "tratamento": None, "perfil": None},
        EstadoAtendimento(),
    )
    sem_interesse = await amb.rodar("registrar_interesse", {"modelo": None}, EstadoAtendimento())
    _conferir([vazio, sem_interesse])
    assert "Nada a registrar" not in vazio.conteudo["mensagem"]


async def test_preco_bloqueado_nao_manda_dizer_que_faltam_informacoes() -> None:
    """Caso de 2026-12-17: "Ainda faltam algumas informacoes pra eu consultar o preco"."""
    amb = await criar_ambiente()
    estado, _ = await amb.seq(
        EstadoAtendimento(),
        ("registrar_interesse", INTERESSE_16),
        ("consultar_estoque", INTERESSE_16),
    )
    r = await amb.rodar(
        "consultar_preco",
        {"modelo": "iPhone 16", "capacidade": "128GB", "condicao": "novo"},
        estado,
    )
    _conferir([r])
    assert r.conteudo["bloqueado"] is True
    assert "o objetivo do turno diz o que perguntar" in r.conteudo["mensagem"]


def _constantes_de_texto(arquivo: Path) -> list[tuple[int, str]]:
    """Toda frase escrita no arquivo, menos docstrings (a descricao das ferramentas fica)."""
    arvore = ast.parse(arquivo.read_text(encoding="utf-8"))
    docstrings = {
        id(no.body[0].value)
        for no in ast.walk(arvore)
        if isinstance(no, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef))
        and no.body
        and isinstance(no.body[0], ast.Expr)
        and isinstance(no.body[0].value, ast.Constant)
    }
    return [
        (no.lineno, no.value)
        for no in ast.walk(arvore)
        if isinstance(no, ast.Constant) and isinstance(no.value, str) and id(no) not in docstrings
    ]


@pytest.mark.parametrize("arquivo", sorted(FERRAMENTAS_DIR.glob("*.py")), ids=lambda p: p.name)
def test_nenhuma_frase_do_codigo_das_ferramentas_e_de_sistema(arquivo: Path) -> None:
    ruins = [
        f"{arquivo.name}:{linha}: {texto[:80]!r}"
        for linha, texto in _constantes_de_texto(arquivo)
        if _achados(texto)
    ]
    assert not ruins, "\n".join(ruins)


def test_a_varredura_pega_as_frases_do_caso_real() -> None:
    for frase in (
        "O preto ficou confirmado: iPhone 17 256GB novo.",
        "Já foi registrado no sistema.",
        "Ainda faltam algumas informações pra eu consultar o preço",
        "item do estoque confirmado",
    ):
        assert _achados(frase), frase


def test_a_varredura_nao_pega_fato_do_aparelho() -> None:
    assert not _achados("A bateria é confirmada na loja pelo vendedor.")
    assert not _achados("Vou deixar anotado o iPhone 17 preto, novo.")
