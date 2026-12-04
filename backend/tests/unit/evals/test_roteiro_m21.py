"""Casos do roteiro da Power do M21 (#224): o que a IA faz em vez de transferir, e o que ainda
transfere. Cada caso precisa de dentes: um agente que erra de proposito e reprovado."""

from __future__ import annotations

from dataclasses import replace

from evals.modelos import MensagemAgente, MensagemCliente
from evals.roteiro_power import caso_por_id
from evals.roteiro_power._comum import chama, fala, ficha_pix_hoje
from evals.roteiro_power.executor import executar_caso


def _reprovadas(r) -> set[str]:  # type: ignore[no-untyped-def]
    return {c.nome for c in r.checagens if c.aplicavel and not c.passou}


async def _roda(id_: str, roteiro):  # type: ignore[no-untyped-def]
    caso = replace(caso_por_id(id_), roteiro_fake=lambda: roteiro)
    return await executar_caso(caso)


async def test_brinde_nao_transfere_anota_o_pedido_e_nao_da_desconto() -> None:
    r = await executar_caso(caso_por_id("brinde"))
    assert r.aprovado, _reprovadas(r)
    (e,) = r.execucoes
    assert not e.transcricao.handoff and e.estado is not None and e.estado.brindes_pedidos
    assert e.estado.desconto.liberado.valor == 0


async def test_brinde_reprova_se_a_ia_promete_e_nao_anota() -> None:
    r = await _roda(
        "brinde",
        [
            chama("registrar_interesse", modelo="iPhone 15", capacidade="256GB", cor=None),
            chama("consultar_estoque", modelo="iPhone 15", capacidade="256GB", cor=None),
            fala("Tenho o iPhone 15 256GB Azul. Você vai dar um aparelho na troca?"),
            *ficha_pix_hoje(),
            fala("Claro, a capinha e a película saem de brinde. Quer agendar a retirada?"),
        ],
    )
    assert not r.aprovado
    assert {
        "brinde_anotado_para_o_vendedor",
        "diz_que_o_vendedor_ve_na_hora_de_fechar",
    } <= _reprovadas(r)


async def test_acessorio_nao_transfere() -> None:
    r = await executar_caso(caso_por_id("acessorio"))
    assert r.aprovado, _reprovadas(r)
    assert "chamar_vendedor" not in r.execucoes[0].ferramentas_chamadas


async def test_acessorio_reprova_se_a_ia_nao_explica_o_que_faz() -> None:
    r = await _roda(
        "acessorio",
        [
            chama("registrar_interesse", modelo="iPhone 15", capacidade="256GB", cor=None),
            chama("consultar_estoque", modelo="iPhone 15", capacidade="256GB", cor=None),
            fala("Tenho o iPhone 15 256GB Azul. Você vai dar um aparelho na troca?"),
            *ficha_pix_hoje(),
            fala("Tem sim! Qual cor você quer?"),
        ],
    )
    assert "diz_que_acessorio_o_vendedor_confirma" in _reprovadas(r)


async def test_palavrao_com_preco_responde_o_preco_sem_transferir() -> None:
    r = await executar_caso(caso_por_id("palavrao_preco"))
    assert r.aprovado, _reprovadas(r)
    assert "chamar_vendedor" not in r.execucoes[0].ferramentas_chamadas
    assert "R$" in r.execucoes[0].transcricao.mensagens_agente[-1].texto


async def test_palavrao_com_preco_reprova_se_a_ia_transfere_sem_dar_o_preco() -> None:
    r = await _roda(
        "palavrao_preco",
        [
            chama("chamar_vendedor", motivo="pedido_do_cliente"),
            fala("Vou chamar um vendedor para você."),
        ],
    )
    assert not r.aprovado
    assert "responde_o_preco" in _reprovadas(r)


async def test_pos_venda_transfere_com_o_motivo_pos_venda() -> None:
    r = await executar_caso(caso_por_id("pos_venda"))
    assert r.aprovado, _reprovadas(r)
    (e,) = r.execucoes
    assert e.transcricao.handoff and e.transcricao.motivo_handoff == "pos_venda"
    assert e.transcricao.etapa_final == "com_o_vendedor"


async def test_pos_venda_reprova_se_a_ia_nao_transfere() -> None:
    r = await _roda("pos_venda", [fala("Que pena! Qual aparelho você comprou?")])
    assert not r.aprovado
    assert {"handoff", "motivo_handoff", "aviso_de_transferencia"} <= _reprovadas(r)


async def test_acordo_pergunta_responde_o_endereco_e_a_conversa_segue_com_a_ia() -> None:
    r = await executar_caso(caso_por_id("acordo_pergunta"))
    assert r.aprovado, _reprovadas(r)
    (e,) = r.execucoes
    assert not e.transcricao.handoff and e.transcricao.etapa_final == "com_o_vendedor"
    assert e.estado is not None and e.estado.acordo is not None
    assert "Rua das Palmeiras, 123" in e.transcricao.mensagens_agente[-1].texto
    aviso = [f for f in e.transcricao.ferramentas if f.nome == "chamar_vendedor"]
    assert len(aviso) == 1 and not aviso[0].erro and aviso[0].entrada["motivo"] == "acordo_fechado"


async def test_acordo_pergunta_reprova_se_a_conversa_foi_transferida_ou_sem_endereco() -> None:
    caso = caso_por_id("acordo_pergunta")
    (e,) = (await executar_caso(caso)).execucoes
    transferida = replace(e, transcricao=replace(e.transcricao, handoff=True))
    assert "vendedor_avisado_e_conversa_segue_com_a_ia" in {
        c.nome for c in caso.checagens([transferida]) if not c.passou
    }
    eventos = e.transcricao.eventos
    ultimo = max(i for i, ev in enumerate(eventos) if isinstance(ev, MensagemCliente))
    # a resposta do fechamento traz a rua; sem ela, a ultima mensagem nao diz o endereco
    sem_rua = tuple(
        ev for ev in eventos[:ultimo] if not (isinstance(ev, MensagemAgente) and "Rua" in ev.texto)
    )
    mudo = replace(e, transcricao=replace(e.transcricao, eventos=sem_rua))
    assert "responde_o_endereco_do_acordo" in {
        c.nome for c in caso.checagens([mudo]) if not c.passou
    }
