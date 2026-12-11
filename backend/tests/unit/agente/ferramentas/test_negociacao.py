"""`liberar_desconto`: brinde so anota, sem transbordo; acima do teto continua passando."""

from __future__ import annotations

from dataclasses import replace
from typing import Any

from app.application.agente.estado import EstadoAtendimento
from app.application.agente.ferramentas.preco import _a_vista
from app.domain.valores import Dinheiro
from tests.unit.application.agente.apoio_ferramentas import (
    COMPRA_HOJE_12X,
    INTERESSE_16,
    ITENS_PADRAO,
    USADO_EXEMPLO,
    Ambiente,
    criar_ambiente,
    item,
    na_rodada,
)

VAZIO = EstadoAtendimento()


async def _com_ficha(amb: Ambiente, interesse: dict[str, Any] = INTERESSE_16) -> EstadoAtendimento:
    estado, _ = await amb.seq(
        VAZIO,
        ("registrar_interesse", interesse),
        ("consultar_estoque", interesse),
        ("registrar_usado", USADO_EXEMPLO),
        ("registrar_compra", COMPRA_HOJE_12X),
        ("calcular_proposta", {}),
    )
    return estado


def _brinde(motivo: str) -> dict[str, Any]:
    return {"pedido": "brinde_ou_beneficio", "motivo": motivo}


async def test_brinde_anota_sem_transbordo() -> None:
    amb = await criar_ambiente()
    estado = await _com_ficha(amb)
    r = await na_rodada(amb, "r2").rodar("liberar_desconto", _brinde("quer uma capinha"), estado)
    assert not r.erro
    assert not r.estado.handoff_solicitado and r.estado.negociacao is None
    assert r.estado.brindes_pedidos == ("quer uma capinha",)
    assert r.estado.desconto.liberado == Dinheiro.zero()
    assert r.conteudo["status"] == "ok" and "fechar" in r.conteudo["mensagem"]


async def test_brinde_repetido_nao_duplica_e_novo_brinde_acumula() -> None:
    amb = await criar_ambiente()
    estado, _ = await amb.seq(
        VAZIO,
        ("liberar_desconto", _brinde("quer uma capinha")),
        ("liberar_desconto", _brinde("quer uma capinha")),
        ("liberar_desconto", _brinde("e um fone de brinde")),
    )
    assert estado.brindes_pedidos == ("quer uma capinha", "e um fone de brinde")
    assert not estado.handoff_solicitado


async def test_brinde_nao_mexe_no_desconto_ja_liberado() -> None:
    amb = await criar_ambiente()
    estado = await _com_ficha(amb)
    d = await na_rodada(amb, "r2").rodar(
        "liberar_desconto", {"pedido": "mais_desconto", "motivo": "pediu"}, estado
    )
    liberado = d.estado.desconto.liberado
    assert liberado > Dinheiro.zero()
    r = await na_rodada(amb, "r3").rodar("liberar_desconto", _brinde("uma capinha"), d.estado)
    assert r.estado.desconto.liberado == liberado and not r.estado.handoff_solicitado


async def test_desconto_acima_do_teto_continua_passando_ao_vendedor() -> None:
    amb = await criar_ambiente()
    estado = await _com_ficha(amb)
    teto = (await amb.casos.obter_preco(amb.loja_id)).politica.teto  # type: ignore[union-attr]
    for n in range(10):
        r = await na_rodada(amb, f"r{n + 2}").rodar(
            "liberar_desconto", {"pedido": "mais_desconto", "motivo": "quer mais"}, estado
        )
        assert not r.erro
        estado = r.estado
        if estado.handoff_solicitado:
            break
    assert estado.handoff_solicitado and estado.motivo_handoff == "negociacao"
    assert estado.negociacao is not None and estado.negociacao["motivo"] == "acima_do_teto"
    assert estado.desconto.liberado == teto


# --- cor mais barata antes dos degraus (spec 023) -------------------------------------------------

CHAVE_16 = "iPhone 16|128GB|novo"
ROSA_MAIS_BARATA = item("IP16-128-ROSA", "iPhone 16", 128, "Rosa", 4630)
PRETO_MOSTRADO = {"sku": "IP16-128-PRETO", "preco_pix": "4830.00"}
PEDIR_DESCONTO = {"pedido": "mais_desconto", "motivo": "achou caro"}
INTERESSE_PRETO = {**INTERESSE_16, "cor": "Preto"}


async def _com_cor_barata() -> Ambiente:
    return await criar_ambiente([*ITENS_PADRAO, ROSA_MAIS_BARATA])


async def _pronto_rosa(amb: Ambiente) -> str:
    a_vista = await _a_vista(amb.ctx, Dinheiro.de(4630))
    return f"Na cor Rosa ele sai por *{a_vista}* à vista."


def _preco_mostrado(estado: EstadoAtendimento, **mudancas: Any) -> EstadoAtendimento:
    return replace(estado, preco_mostrado=PRETO_MOSTRADO, **mudancas)


async def test_desconto_oferece_cor_barata_antes() -> None:
    amb = await _com_cor_barata()
    estado = _preco_mostrado(await _com_ficha(amb, INTERESSE_PRETO))
    r = await na_rodada(amb, "r2").rodar("liberar_desconto", PEDIR_DESCONTO, estado)
    assert not r.erro
    assert r.conteudo["cor_mais_barata_oferecida"] is True
    assert r.conteudo["texto_pronto"] == await _pronto_rosa(amb)
    assert r.conteudo["cor"] == "Rosa" and r.conteudo["chave"] == CHAVE_16
    assert "desconto_liberado_agora" not in r.conteudo and "mensagem_ao_cliente" not in r.conteudo
    assert r.estado.oferta_cor_barata_feita == (CHAVE_16,)
    assert r.estado.desconto.liberado == Dinheiro.zero() and not r.estado.handoff_solicitado


async def test_desconto_segue_o_degrau_depois_da_oferta() -> None:
    amb = await _com_cor_barata()
    estado = _preco_mostrado(await _com_ficha(amb, INTERESSE_PRETO))
    oferta = await na_rodada(amb, "r2").rodar("liberar_desconto", PEDIR_DESCONTO, estado)
    r = await na_rodada(amb, "r3").rodar("liberar_desconto", PEDIR_DESCONTO, oferta.estado)
    assert "cor_mais_barata_oferecida" not in r.conteudo
    assert r.conteudo["desconto_liberado_agora"]
    assert r.estado.desconto.liberado > Dinheiro.zero()
    assert r.estado.oferta_cor_barata_feita == (CHAVE_16,)


async def test_antes_da_ficha_a_oferta_vem_antes_de_adiar() -> None:
    amb = await _com_cor_barata()
    estado = _preco_mostrado(VAZIO)
    r = await na_rodada(amb, "r2").rodar("liberar_desconto", PEDIR_DESCONTO, estado)
    assert r.conteudo["cor_mais_barata_oferecida"] is True
    assert not r.estado.desconto_pedido_antes
    adiado = await na_rodada(amb, "r3").rodar("liberar_desconto", PEDIR_DESCONTO, r.estado)
    assert adiado.conteudo["negociacao_adiada"] is True and adiado.estado.desconto_pedido_antes


async def test_preco_ja_da_cor_mais_barata_segue_o_fluxo_atual() -> None:
    amb = await _com_cor_barata()
    rosa = {"sku": "IP16-128-ROSA", "preco_pix": "4630.00"}
    estado = replace(await _com_ficha(amb, INTERESSE_PRETO), preco_mostrado=rosa)
    r = await na_rodada(amb, "r2").rodar("liberar_desconto", PEDIR_DESCONTO, estado)
    assert "cor_mais_barata_oferecida" not in r.conteudo
    assert r.conteudo["desconto_liberado_agora"]
    assert r.estado.oferta_cor_barata_feita == ()


async def test_sem_preco_mostrado_segue_o_fluxo_atual() -> None:
    amb = await _com_cor_barata()
    estado = await _com_ficha(amb, INTERESSE_PRETO)
    r = await na_rodada(amb, "r2").rodar("liberar_desconto", PEDIR_DESCONTO, estado)
    assert "cor_mais_barata_oferecida" not in r.conteudo
    assert r.conteudo["desconto_liberado_agora"]


async def test_brinde_nao_dispara_a_oferta_de_cor() -> None:
    amb = await _com_cor_barata()
    estado = _preco_mostrado(await _com_ficha(amb, INTERESSE_PRETO))
    r = await na_rodada(amb, "r2").rodar("liberar_desconto", _brinde("uma capinha"), estado)
    assert r.conteudo.get("brinde_anotado") is True
    assert r.estado.oferta_cor_barata_feita == ()
