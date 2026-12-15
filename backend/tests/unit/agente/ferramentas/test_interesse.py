"""`registrar_interesse` não aceita como desejado o aparelho que o cliente disse ter (SCRUM-139)."""

from __future__ import annotations

from dataclasses import replace

from app.application.agente.estado import EstadoAtendimento
from app.domain.valores import Capacidade, ModeloAparelho
from tests.unit.application.agente.apoio_ferramentas import criar_ambiente, item

ITENS = [
    item("IP11-128", "iPhone 11", 128, "Preto", 1800),
    item("IP13-128", "iPhone 13", 128, "Azul", 2399),
]
VAZIO = EstadoAtendimento()


async def test_recusa_modelo_do_usado() -> None:
    """O cliente registrou o iPhone 11 como aparelho da troca; registrá-lo também como o desejado
    faria a IA vender o aparelho que ele já tem (casos #418 e #424)."""
    amb = await criar_ambiente(ITENS)
    ficha = VAZIO.ficha.com(tem_troca=True).com_usado(
        modelo=ModeloAparelho.de("iPhone 11"), capacidade=Capacidade(64)
    )
    estado = replace(VAZIO, ficha=ficha)

    r = await amb.rodar("registrar_interesse", {"modelo": "iPhone 11"}, estado)

    assert r.erro
    assert "registre como usado" in r.conteudo["erro"]
    assert r.estado.ficha.interesse.modelo is None


async def test_recusa_aparelho_que_ele_disse_ter_na_fala_do_turno() -> None:
    amb = await criar_ambiente(ITENS)
    amb.ctx = replace(amb.ctx, fala_do_cliente="meu celular é um iphone 11, quero trocar")

    r = await amb.rodar("registrar_interesse", {"modelo": "iPhone 11"}, VAZIO)

    assert r.erro and "registre como usado" in r.conteudo["erro"]


async def test_aceita_outro_modelo_da_mesma_marca() -> None:
    amb = await criar_ambiente(ITENS)
    amb.ctx = replace(amb.ctx, fala_do_cliente="tenho um iphone 11 e quero um iphone 13")
    usado = ModeloAparelho.de("iPhone 11")
    estado = replace(VAZIO, ficha=VAZIO.ficha.com(tem_troca=True).com_usado(modelo=usado))

    r = await amb.rodar("registrar_interesse", {"modelo": "iPhone 13"}, estado)

    assert not r.erro
    assert r.estado.ficha.interesse.modelo == ModeloAparelho.de("iPhone 13")


async def test_aceita_so_a_marca_na_posse() -> None:
    amb = await criar_ambiente(ITENS)
    amb.ctx = replace(amb.ctx, fala_do_cliente="tenho um iphone, quero um iphone 13")

    r = await amb.rodar("registrar_interesse", {"modelo": "iPhone 13"}, VAZIO)

    assert not r.erro


async def test_tanto_faz_da_condicao_e_registrado_pela_ia() -> None:
    """Spec 037: "tanto faz" para novo ou seminovo vai em `sem_preferencia` (a IA registra; o
    codigo assume a opcao mais cara)."""
    from app.domain.preferencia import CampoPreferencia

    amb = await criar_ambiente(ITENS)
    definicao = next(d for d in amb.catalogo.definicoes() if d.nome == "registrar_interesse")
    enum = definicao.esquema_json["properties"]["sem_preferencia"]["items"]["enum"]
    assert "condicao" in enum

    r = await amb.rodar(
        "registrar_interesse", {"modelo": "iPhone 13", "sem_preferencia": ["condicao"]}, VAZIO
    )

    assert not r.erro, r.conteudo
    assert CampoPreferencia.CONDICAO in r.estado.ficha.interesse.sem_preferencia
