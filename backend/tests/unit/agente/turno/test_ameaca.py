"""Gancho `ameaca` (spec 024): "se nao der desconto eu vou embora" vira contraproposta ou vendedor.

Caso da rodada 4 (2026-12-09): o cliente escreveu "se nao der desconto eu vou embora" com o preco
do iPhone ja mostrado e a IA respondeu com outra pergunta de cadastro ("para quando pensa em
comprar?"). O codigo garante a contraproposta (proximo degrau) ou, sem degrau, o vendedor.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any
from uuid import uuid4

from app.application.agente.estado import EstadoAtendimento
from app.application.agente.turno import ContextoTurno, ameaca, ganchos_padrao
from app.application.config.modelos import PerfilLoja
from app.domain.valores import Dinheiro
from tests.unit.application.agente.apoio_ferramentas import (
    HOJE,
    ITENS_PADRAO,
    Ambiente,
    criar_ambiente,
    item,
)

AMEACA = "se nao der desconto eu vou embora"
MOSTRADO = {"sku": "IP16-128-PRETO", "preco_pix": "4830.00"}
PERGUNTA_DE_CADASTRO = "Para quando você pensa em comprar o aparelho?"
ROSA_MAIS_BARATA = item("IP16-128-ROSA", "iPhone 16", 128, "Rosa", 4630)


async def _amb(itens: Any = None) -> Ambiente:
    return await criar_ambiente(itens, hoje=HOJE)


def _ctx(amb: Ambiente | None, *textos: str) -> ContextoTurno:
    return ContextoTurno(
        loja_id=amb.loja_id if amb else uuid4(),
        lead_id=amb.lead_id if amb else uuid4(),
        conversa_id=uuid4(),
        perfil=PerfilLoja("Loja Demo Celulares", "Lucas", "Rua A, 1", {}, ""),
        textos=textos or (AMEACA,),
        hoje=HOJE,
        agora=datetime(2026, 12, 10, 15, 0, tzinfo=UTC),
        estoque=amb.ctx.estoque if amb else None,
        config=amb.casos if amb else None,
    )


def _estado(mostrado: dict[str, Any] | None = MOSTRADO, **mudancas: Any) -> EstadoAtendimento:
    return replace(EstadoAtendimento(), preco_mostrado=mostrado, **mudancas)


def _rodou(nome: str, **extra: Any) -> dict[str, Any]:
    return {"nome": nome, "entrada": {}, "saida": {}, "erro": False, "latencia_ms": None, **extra}


# --- antes: a nota para a IA ---------------------------------------------------------------------


async def test_ameaca_com_preco_mostrado_manda_chamar_liberar_desconto() -> None:
    r = await ameaca.antes(_ctx(None), _estado())
    assert len(r.notas) == 1
    assert "liberar_desconto" in r.notas[0] and "cadastro" not in r.notas[0]
    assert "comparar_concorrente" in r.notas[0]
    assert r.estado == _estado() and r.forcar_handoff is None


async def test_ameaca_sem_preco_mostrado_nao_ha_nota() -> None:
    r = await ameaca.antes(_ctx(None), _estado(None))
    assert r.notas == ()


async def test_sem_ameaca_nao_ha_nota() -> None:
    r = await ameaca.antes(_ctx(None, "tem desconto?"), _estado())
    assert r.notas == ()


async def test_vendedor_ja_chamado_nao_ha_nota() -> None:
    r = await ameaca.antes(_ctx(None), _estado(handoff_solicitado=True))
    assert r.notas == ()


async def test_vou_embora_sem_contexto_de_compra_nao_e_ameaca() -> None:
    r = await ameaca.antes(_ctx(None, "tenho que ir, vou embora as 18h"), _estado())
    assert r.notas == ()


# --- falta: o verificador pede a reescrita com a ferramenta --------------------------------------


async def test_falta_pede_chamar_liberar_desconto() -> None:
    nota = await ameaca.falta(_ctx(None), _estado(), "Qual a data da compra?", [])
    assert nota is not None and "liberar_desconto" in nota


async def test_falta_nao_pede_se_a_ferramenta_ja_rodou() -> None:
    for nome in ("liberar_desconto", "comparar_concorrente", "chamar_vendedor"):
        nota = await ameaca.falta(_ctx(None), _estado(), "ok", [_rodou(nome)])
        assert nota is None, nome


async def test_falta_pede_de_novo_se_a_ferramenta_deu_erro() -> None:
    nota = await ameaca.falta(_ctx(None), _estado(), "ok", [_rodou("liberar_desconto", erro=True)])
    assert nota is not None


async def test_falta_nao_age_sem_ameaca_nem_preco() -> None:
    assert await ameaca.falta(_ctx(None, "oi"), _estado(), "oi", []) is None
    assert await ameaca.falta(_ctx(None), _estado(None), "oi", []) is None


# --- processar: a garantia em codigo -------------------------------------------------------------


async def test_ameaca_sem_ferramenta_vira_a_contraproposta_do_proximo_degrau() -> None:
    amb = await _amb()
    saida = await ameaca.processar(_ctx(amb), _estado(), PERGUNTA_DE_CADASTRO, [])
    assert saida.texto.startswith(
        f"Consigo {Dinheiro.de(50)} de desconto: sai por *{Dinheiro.de(4780)}* à vista ou até "
    )
    assert PERGUNTA_DE_CADASTRO not in saida.texto
    assert saida.estado is not None and saida.estado.desconto.liberado == Dinheiro.de(50)
    assert [e[0] for e in saida.eventos] == ["contraproposta_acrescentada"]


async def test_ameaca_com_teto_atingido_passa_ao_vendedor() -> None:
    amb = await _amb()
    estado = _estado(desconto=replace(EstadoAtendimento().desconto, liberado=Dinheiro.de(100)))
    saida = await ameaca.processar(_ctx(amb), estado, PERGUNTA_DE_CADASTRO, [])
    assert saida.estado is not None
    assert saida.estado.handoff_solicitado and saida.estado.motivo_handoff == "negociacao"
    assert saida.estado.negociacao is not None
    assert saida.estado.negociacao["motivo"] == "acima_do_teto"
    assert "vendedor" in saida.texto and PERGUNTA_DE_CADASTRO not in saida.texto
    assert "handoff" in [e[0] for e in saida.eventos]


async def test_ameaca_com_cor_mais_barata_oferece_a_cor_antes() -> None:
    amb = await _amb([*ITENS_PADRAO, ROSA_MAIS_BARATA])
    saida = await ameaca.processar(_ctx(amb), _estado(), PERGUNTA_DE_CADASTRO, [])
    assert "Rosa" in saida.texto and f"*{Dinheiro.de(4630)}*" in saida.texto
    assert saida.estado is not None and saida.estado.oferta_cor_barata_feita
    assert saida.estado.desconto.liberado == Dinheiro.zero()


async def test_com_a_ferramenta_ja_chamada_o_texto_fica() -> None:
    amb = await _amb()
    texto = "Consigo R$ 50,00 de desconto. Fechamos?"
    saida = await ameaca.processar(_ctx(amb), _estado(), texto, [_rodou("liberar_desconto")])
    assert saida.texto == texto and saida.estado is None and saida.eventos == ()


async def test_sem_ameaca_ou_sem_preco_o_texto_fica() -> None:
    amb = await _amb()
    texto = "Para quando você pensa em comprar?"
    assert (await ameaca.processar(_ctx(amb, "oi"), _estado(), texto, [])).texto == texto
    assert (await ameaca.processar(_ctx(amb), _estado(None), texto, [])).texto == texto


async def test_com_vendedor_ja_chamado_o_texto_fica() -> None:
    amb = await _amb()
    texto = "Um vendedor vai te atender."
    estado = _estado(handoff_solicitado=True)
    assert (await ameaca.processar(_ctx(amb), estado, texto, [])).texto == texto


async def test_ficha_na_tela_nao_e_trocada_pelo_codigo() -> None:
    """Com a ficha de confirmacao no ar, so a reescrita da IA (verificador) refaz a ficha."""
    amb = await _amb()
    estado = _estado(confirmacao={"proposta": {}, "rodada": "r1"})
    texto = "Posso ver com o vendedor."
    assert (await ameaca.processar(_ctx(amb), estado, texto, [])).texto == texto


async def test_sem_estoque_ou_config_o_texto_fica() -> None:
    texto = "Posso ver isso."
    assert (await ameaca.processar(_ctx(None), _estado(), texto, [])).texto == texto


async def test_o_teto_percentual_vale_na_garantia() -> None:
    amb = await _amb()
    original = amb.casos.obter_preco

    async def obter(loja_id: Any) -> Any:
        config = await original(loja_id)
        return replace(config, politica=replace(config.politica, teto_pct=Decimal("1")))

    amb.casos.obter_preco = obter  # type: ignore[method-assign]
    # 1% de R$ 4.830 = R$ 48,30: o primeiro degrau e parcial
    saida = await ameaca.processar(_ctx(amb), _estado(), PERGUNTA_DE_CADASTRO, [])
    assert saida.estado is not None and saida.estado.desconto.liberado == Dinheiro.de("48.30")


def test_ordem_do_gancho_entre_o_preco_e_a_cor_mais_barata() -> None:
    g = ganchos_padrao()
    nomes = [x.__module__.rsplit(".", 1)[-1] for x in g.depois]
    assert nomes.index("preco_pedido") < nomes.index("ameaca") < nomes.index("cor_mais_barata")
    assert g.antes[-1].__module__.rsplit(".", 1)[-1] == "ameaca"
    assert "ameaca" in [v.__module__.rsplit(".", 1)[-1] for v in g.verificadores]
