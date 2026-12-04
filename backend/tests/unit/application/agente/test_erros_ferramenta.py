"""Erros das ferramentas dizem a IA o que falar ao cliente, sem termo tecnico (M21, #220)."""

from __future__ import annotations

from typing import Any
from uuid import uuid4

from app.application.agente.contexto import ContextoFerramentas, ErroFerramenta
from app.application.agente.estado import EstadoAtendimento
from app.application.agente.ferramentas import CatalogoFerramentas
from app.application.agente.texto_resposta import tem_termo_proibido, validar_saida
from app.application.config.modelos import LojaNaoEncontrada
from app.application.estoque import EstoqueIndisponivel
from tests.unit.application.agente.apoio_ferramentas import EstoqueFora, criar_ambiente

VAZIO = EstadoAtendimento()
_TERMOS = ("erro", "sistema", "falha", "ferramenta", "json", "consulta ao estoque")


def _sem_termo_tecnico(frase: str) -> None:
    assert frase.strip()
    assert not tem_termo_proibido(frase)
    assert validar_saida(frase).correcoes == ()
    baixa = frase.lower()
    assert not any(t in baixa for t in _TERMOS), frase


def _checar(conteudo: dict[str, Any]) -> None:
    _sem_termo_tecnico(conteudo["mensagem_ao_cliente"])
    assert "nunca fale de erro ou sistema ao cliente" in conteudo["instrucao"].lower()


async def test_estoque_indisponivel_tem_mensagem_ao_cliente() -> None:
    amb = await criar_ambiente(estoque=EstoqueFora())
    r = await amb.rodar(
        "consultar_estoque", {"modelo": "iPhone 16", "capacidade": None, "cor": None}, VAZIO
    )
    assert r.erro
    assert r.conteudo["status"] == "estoque_indisponivel"
    _checar(r.conteudo)


class _Catalogo(CatalogoFerramentas):
    def __init__(self, handler: Any) -> None:
        super().__init__()
        self._handlers["falsa"] = handler


async def _executar(handler: Any, entrada: Any = None) -> dict[str, Any]:
    amb = await criar_ambiente()
    ctx: ContextoFerramentas = amb.ctx
    r = await _Catalogo(handler).executar("falsa", entrada or {}, VAZIO, ctx)
    assert r.erro
    return r.conteudo


async def test_loja_nao_encontrada_tem_mensagem_ao_cliente() -> None:
    async def handler(*_: Any) -> Any:
        raise LojaNaoEncontrada(uuid4())

    _checar(await _executar(handler))


async def test_erro_generico_tem_mensagem_ao_cliente_e_mantem_o_extra() -> None:
    async def handler(*_: Any) -> Any:
        raise ErroFerramenta("Falta o modelo.", proxima_pergunta="Qual modelo?")

    c = await _executar(handler)
    assert c["erro"] == "Falta o modelo."
    assert c["proxima_pergunta"] == "Qual modelo?"
    _checar(c)


async def test_erro_generico_respeita_mensagem_ao_cliente_do_proprio_erro() -> None:
    async def handler(*_: Any) -> Any:
        raise ErroFerramenta("x", mensagem_ao_cliente="Me conta o modelo que você quer?")

    c = await _executar(handler)
    assert c["mensagem_ao_cliente"] == "Me conta o modelo que você quer?"


async def test_estoque_indisponivel_em_handler_qualquer() -> None:
    async def handler(*_: Any) -> Any:
        raise EstoqueIndisponivel("fora")

    c = await _executar(handler)
    assert c["status"] == "estoque_indisponivel"
    _checar(c)


async def test_ferramenta_desconhecida_tem_mensagem_ao_cliente() -> None:
    amb = await criar_ambiente()
    r = await amb.catalogo.executar("nao_existe", {}, VAZIO, amb.ctx)
    assert r.erro
    _checar(r.conteudo)


async def test_entrada_invalida_tem_mensagem_ao_cliente() -> None:
    amb = await criar_ambiente()
    r = await amb.catalogo.executar("consultar_estoque", ["lista"], VAZIO, amb.ctx)  # type: ignore[arg-type]
    assert r.erro
    _checar(r.conteudo)


async def test_resultado_sem_erro_nao_ganha_a_mensagem() -> None:
    amb = await criar_ambiente()
    r = await amb.rodar(
        "registrar_interesse", {"modelo": "iphone16", "capacidade": None, "cor": None}, VAZIO
    )
    assert not r.erro
    assert "mensagem_ao_cliente" not in r.conteudo
