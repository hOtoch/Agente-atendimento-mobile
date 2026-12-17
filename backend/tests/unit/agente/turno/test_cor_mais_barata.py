"""Gancho `cor_mais_barata` (spec 023, PRD 023): depois do preco, o cliente pede desconto ou mostra
desinteresse e existe a mesma opcao (modelo, capacidade e condicao) em cor mais barata: o codigo a
oferece UMA vez por aparelho, antes de qualquer degrau de desconto.

Caso de origem (rodada 4, 2026-12-09): o cliente viu o preco da cor mais cara, disse que achou caro,
e a IA foi direto aos degraus de desconto sem avisar que outra cor saia por menos.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

from app.application.agente.estado import EstadoAtendimento
from app.application.agente.ferramentas.preco import _a_vista
from app.application.agente.turno import ContextoTurno, SaidaProcessada, cor_mais_barata
from app.application.config.modelos import PerfilLoja
from app.domain.estoque import Condicao
from app.domain.valores import Dinheiro
from tests.unit.application.agente.apoio_ferramentas import (
    HOJE,
    Ambiente,
    criar_ambiente,
    item,
)

ITENS = [
    item("IP15-128-PRETO", "iPhone 15", 128, "Preto", 4299),
    item("IP15-128-ROSA", "iPhone 15", 128, "Rosa", 4199),
    item("IP15-128-AZUL", "iPhone 15", 128, "Azul", 4249),
    item("IP15-256-ROSA", "iPhone 15", 256, "Rosa", 4999),
    item(
        "IP15-128-VERDE-SEMI",
        "iPhone 15",
        128,
        "Verde",
        3500,
        condicao=Condicao.SEMINOVO,
        bateria=90,
    ),
]
CHAVE = "iPhone 15|128GB|novo"
MOSTRADO_PRETO = {"sku": "IP15-128-PRETO", "preco_pix": "4299.00"}
MOSTRADO_ROSA = {"sku": "IP15-128-ROSA", "preco_pix": "4199.00"}
RESPOSTA = "Entendo, é um investimento mesmo. Posso ver isso com você. Quer seguir com ele?"


async def _amb() -> Ambiente:
    return await criar_ambiente(ITENS, hoje=HOJE)


def _ctx(amb: Ambiente | None, *textos: str) -> ContextoTurno:
    return ContextoTurno(
        loja_id=amb.loja_id if amb else uuid4(),
        lead_id=amb.lead_id if amb else uuid4(),
        conversa_id=uuid4(),
        perfil=PerfilLoja("Loja Demo Celulares", "Lucas", "Rua A, 1", {}, ""),
        textos=textos or ("achei caro",),
        hoje=HOJE,
        agora=datetime(2026, 12, 10, 15, 0, tzinfo=UTC),
        estoque=amb.ctx.estoque if amb else None,
        config=amb.casos if amb else None,
    )


def _estado(mostrado: dict[str, Any] | None = None, **mudancas: Any) -> EstadoAtendimento:
    return replace(EstadoAtendimento(), preco_mostrado=mostrado or MOSTRADO_PRETO, **mudancas)


async def _pronto(amb: Ambiente, preco: int = 4199) -> str:
    a_vista = await _a_vista(amb.ctx, Dinheiro.de(preco))
    return f"Na cor Rosa ele sai por *{a_vista}* à vista."


async def _rodar(
    amb: Ambiente | None,
    estado: EstadoAtendimento,
    *textos: str,
    texto: str = RESPOSTA,
    resultados: list[dict[str, Any]] | None = None,
) -> SaidaProcessada:
    return await cor_mais_barata.processar(_ctx(amb, *textos), estado, texto, resultados or [])


async def test_achei_caro_oferece_a_cor_mais_barata_com_o_valor() -> None:
    amb = await _amb()
    saida = await _rodar(amb, _estado(), "achei caro")
    pronto = await _pronto(amb)
    abertura = "Entendo, é um investimento mesmo. Posso ver isso com você."
    assert saida.texto == f"{abertura} {pronto} Quer seguir com ele?"
    assert saida.estado is not None and saida.estado.oferta_cor_barata_feita == (CHAVE,)
    assert saida.eventos == (
        (
            "cor_mais_barata_oferecida",
            {"sku": "IP15-128-ROSA", "cor": "Rosa", "chave": CHAVE},
        ),
    )


async def test_pedido_de_desconto_tambem_oferece() -> None:
    amb = await _amb()
    saida = await _rodar(amb, _estado(), "tem desconto?")
    assert await _pronto(amb) in saida.texto


async def test_so_a_frase_da_oferta_entra_e_o_resto_fica_igual() -> None:
    """Spec 054: a oferta e acrescentada antes da pergunta; nada da resposta da IA muda."""
    amb = await _amb()
    saida = await _rodar(amb, _estado(), "achei caro")
    assert saida.texto.replace(f" {await _pronto(amb)}", "", 1) == RESPOSTA


async def test_pergunta_no_meio_nao_e_o_lugar_da_oferta() -> None:
    amb = await _amb()
    texto = "Qual cor você tinha em mente? Entendo o seu ponto. Quer seguir com ele?"
    saida = await _rodar(amb, _estado(), "achei caro", texto=texto)
    pronto = await _pronto(amb)
    assert saida.texto == (
        f"Qual cor você tinha em mente? Entendo o seu ponto. {pronto} Quer seguir com ele?"
    )


async def test_oferta_sem_pergunta_final_vai_no_fim() -> None:
    amb = await _amb()
    saida = await _rodar(amb, _estado(), "vou pensar", texto="Sem problema, fico à disposição.")
    assert saida.texto == f"Sem problema, fico à disposição. {await _pronto(amb)}"


async def test_a_ia_ja_trouxe_o_valor_nao_cola_mas_marca_como_feita() -> None:
    amb = await _amb()
    pronto = await _pronto(amb)
    texto = f"Olha, no Rosa ele sai por {pronto.split('*')[1]} à vista. Quer ele?"
    saida = await _rodar(amb, _estado(), "achei caro", texto=texto)
    assert saida.texto == texto
    assert saida.estado is not None and saida.estado.oferta_cor_barata_feita == (CHAVE,)
    assert [e[0] for e in saida.eventos] == ["cor_mais_barata_oferecida"]


async def test_segunda_vez_para_o_mesmo_aparelho_nao_oferece() -> None:
    amb = await _amb()
    estado = _estado(oferta_cor_barata_feita=(CHAVE,))
    saida = await _rodar(amb, estado, "ainda está caro")
    assert saida.texto == RESPOSTA and saida.estado is None and saida.eventos == ()


async def test_preco_ja_da_cor_mais_barata_nao_oferece() -> None:
    amb = await _amb()
    saida = await _rodar(amb, _estado(MOSTRADO_ROSA), "achei caro")
    assert saida.texto == RESPOSTA and saida.estado is None and saida.eventos == ()


async def test_sem_preco_mostrado_o_gancho_nao_age() -> None:
    amb = await _amb()
    saida = await cor_mais_barata.processar(
        _ctx(amb, "achei caro"), EstadoAtendimento(), RESPOSTA, []
    )
    assert saida.texto == RESPOSTA and saida.estado is None and saida.eventos == ()


async def test_sem_desinteresse_nem_pedido_de_desconto_nao_age() -> None:
    amb = await _amb()
    saida = await _rodar(amb, _estado(), "qual a cor que mais vende?")
    assert saida.texto == RESPOSTA and saida.estado is None and saida.eventos == ()


async def test_so_cores_do_mesmo_modelo_capacidade_e_condicao_contam() -> None:
    """O Rosa 256GB e o Verde seminovo sao mais baratos que o Preto 128GB novo? Nao: so o Rosa
    128GB novo (mesma capacidade e condicao) entra."""
    amb = await _amb()
    saida = await _rodar(amb, _estado(), "achei caro")
    assert "Rosa" in saida.texto and "Verde" not in saida.texto and "4.999" not in saida.texto


async def test_a_cor_mais_barata_entre_varias() -> None:
    amb = await criar_ambiente(
        [*ITENS, item("IP15-128-AMARELO", "iPhone 15", 128, "Amarelo", 4099)], hoje=HOJE
    )
    saida = await _rodar(amb, _estado(), "achei caro")
    assert "Na cor Amarelo ele sai por" in saida.texto


async def test_oferta_feita_pela_ferramenta_entra_na_resposta_se_a_ia_esqueceu() -> None:
    """`liberar_desconto` ja ofereceu (e marcou) no turno: o gancho garante o texto na resposta."""
    amb = await _amb()
    pronto = await _pronto(amb)
    resultados = [
        {
            "nome": "liberar_desconto",
            "entrada": {"pedido": "mais_desconto", "motivo": "achou caro"},
            "saida": {
                "status": "ok",
                "cor_mais_barata_oferecida": True,
                "chave": CHAVE,
                "sku": "IP15-128-ROSA",
                "cor": "Rosa",
                "texto_pronto": pronto,
            },
            "erro": False,
        }
    ]
    marcado = _estado(oferta_cor_barata_feita=(CHAVE,))
    saida = await _rodar(amb, marcado, "tem desconto?", resultados=resultados)
    assert pronto in saida.texto
    assert saida.estado is None  # a ferramenta ja marcou
    assert [e[0] for e in saida.eventos] == ["cor_mais_barata_oferecida"]


async def test_ficha_de_ferramenta_nunca_e_tocada() -> None:
    amb = await _amb()
    ficha = "Resumo do pedido: iPhone 15."
    resultados = [{"nome": "calcular_proposta", "saida": {"mensagem_ao_cliente": ficha}}]
    saida = await _rodar(amb, _estado(), "achei caro", texto=ficha, resultados=resultados)
    assert saida.texto == ficha and saida.estado is None


async def test_sem_estoque_no_contexto_nao_age() -> None:
    saida = await _rodar(None, _estado(), "achei caro")
    assert saida.texto == RESPOSTA and saida.estado is None


async def test_verificador_pede_a_oferta_quando_a_ia_nao_trouxe() -> None:
    amb = await _amb()
    nota = await cor_mais_barata.falta(_ctx(amb, "achei caro"), _estado(), RESPOSTA, [])
    assert nota is not None and await _pronto(amb) in nota


async def test_verificador_calado_quando_o_texto_traz_o_valor_ou_nao_ha_oferta() -> None:
    amb = await _amb()
    com_valor = f"{RESPOSTA} {await _pronto(amb)}"
    assert await cor_mais_barata.falta(_ctx(amb, "achei caro"), _estado(), com_valor, []) is None
    ja = _estado(oferta_cor_barata_feita=(CHAVE,))
    assert await cor_mais_barata.falta(_ctx(amb, "achei caro"), ja, RESPOSTA, []) is None
    assert (
        await cor_mais_barata.falta(_ctx(amb, "achei caro"), EstadoAtendimento(), RESPOSTA, [])
        is None
    )


async def test_cor_recusada_nao_e_oferecida() -> None:
    """Revisao do PR #393 (2026-12-10): a cor mais barata (Rosa) foi recusada pelo cliente ("nada
    de rosa"): a oferta vai para a proxima mais barata que ele aceita (Azul)."""
    amb = await _amb()
    saida = await _rodar(amb, _estado(cores_recusadas=("rosa",)), "achei caro")
    assert "Na cor Azul" in saida.texto
    assert "Rosa" not in saida.texto


async def test_todas_as_mais_baratas_recusadas_nao_ha_oferta() -> None:
    amb = await _amb()
    saida = await _rodar(amb, _estado(cores_recusadas=("rosa", "azul")), "achei caro")
    assert saida.texto == RESPOSTA
    assert saida.eventos == ()


async def test_com_o_handoff_da_ameaca_a_oferta_nao_e_colada_no_aviso() -> None:
    """Revisao do PR #492 (rodada 1, 2026-12-17): "achei caro, se nao der desconto eu vou embora"
    mostra desinteresse e ameaca ao mesmo tempo; a `ameaca` troca o texto pelo aviso fixo de
    handoff e a cor mais barata colava "Na cor X ele sai por R$ Y" no fim do aviso."""
    from app.application.agente.turno import ameaca

    amb = await _amb()
    ctx = _ctx(amb, "achei caro, se não der desconto eu vou embora")
    s1 = await ameaca.processar(ctx, _estado(), "Para quando você pensa em comprar?", ())
    assert s1.estado is not None and s1.estado.handoff_solicitado
    s2 = await cor_mais_barata.processar(ctx, s1.estado, s1.texto, ())
    assert s2.texto == s1.texto
    assert "Na cor" not in s2.texto
