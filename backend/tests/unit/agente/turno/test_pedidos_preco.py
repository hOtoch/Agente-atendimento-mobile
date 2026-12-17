"""Gancho `pedidos_preco`: o CODIGO conta os pedidos de preco e avisa quando o preco sai."""

from __future__ import annotations

from dataclasses import replace
from datetime import date, datetime
from uuid import uuid4

from app.adapters.outbound.llm.fake import RespostaRoteirizada
from app.application.agente.estado import EstadoAtendimento
from app.application.agente.turno import ContextoTurno, ganchos_padrao
from app.application.agente.turno.pedidos_preco import processar
from app.application.config.modelos import PerfilLoja
from app.application.llm import BlocoTexto, MensagemLLM
from tests.unit.application.agente.apoio_processar import (
    INTERESSE_16,
    chamada,
    criar_cenario,
    texto,
)

PERFIL = PerfilLoja("loja", "simpático", "", {}, "")


def _ctx(*textos: str) -> ContextoTurno:
    return ContextoTurno(
        loja_id=uuid4(),
        lead_id=uuid4(),
        conversa_id=uuid4(),
        perfil=PERFIL,
        textos=textos,
        hoje=date(2026, 12, 1),
        agora=datetime(2026, 12, 1, 12, 0),
    )


async def test_mensagem_sem_pedido_de_preco_nao_muda_nada() -> None:
    estado = EstadoAtendimento()
    r = await processar(_ctx("oi, boa tarde"), estado)
    assert r.estado is estado
    assert r.notas == ()


async def test_cada_mensagem_com_pedido_de_preco_soma_um() -> None:
    textos = ("quanto tá o iPhone?", "e o valor do 15?", "sou o João")
    r = await processar(_ctx(*textos), EstadoAtendimento())
    assert r.estado.pedidos_de_preco == 2


async def test_qualquer_pedido_avisa_para_chamar_a_ferramenta_sem_liberar() -> None:
    """Spec 023: o 2o pedido nao libera mais o preco; a nota e a mesma em todos os pedidos."""
    primeiro = await processar(_ctx("quanto tá o iPhone?"), EstadoAtendimento())
    segundo = await processar(_ctx("e o preço?"), EstadoAtendimento(pedidos_de_preco=1))
    assert segundo.estado.pedidos_de_preco == 2
    (nota,) = primeiro.notas
    assert segundo.notas == (nota,)
    assert "consultar_preco" in nota
    assert "liberado" not in nota and "2 vezes" not in nota and "faixa" not in nota.lower()


async def test_produto_confirmado_tambem_manda_chamar_a_ferramenta() -> None:
    ficha = EstadoAtendimento().ficha.com_interesse(sku_estoque_confirmado="IP16-128-PRETO")
    r = await processar(_ctx("quanto custa?"), replace(EstadoAtendimento(), ficha=ficha))
    assert r.estado.pedidos_de_preco == 1
    (nota,) = r.notas
    assert "consultar_preco" in nota


def _blocos(m: MensagemLLM) -> str:
    return "\n".join(b.texto for b in m.blocos if isinstance(b, BlocoTexto))


async def test_orquestrador_conta_pelo_codigo_e_persiste_sem_o_llm_tocar() -> None:
    c = await criar_cenario(
        [
            texto("Qual capacidade você prefere?"),
            texto("Qual a data?"),
            texto("Certo."),
        ],
        ganchos=ganchos_padrao(),
    )
    await c.turno("quanto tá o iPhone 16?")
    assert (await c.atendimento.obter(c.loja_id, c.lead_id)).pedidos_de_preco == 1
    await c.turno("e o valor dele?")
    assert (await c.atendimento.obter(c.loja_id, c.lead_id)).pedidos_de_preco == 2
    await c.turno("blz, obrigado")  # mensagem sem pedido: nao soma
    assert (await c.atendimento.obter(c.loja_id, c.lead_id)).pedidos_de_preco == 2
    estado_2 = [m for m in c.llm.chamadas[1].mensagens if m.papel == "system"][-1]
    assert "consultar_preco" in _blocos(estado_2)
    assert "já pediu preço 2 vezes" not in _blocos(estado_2)


async def test_o_llm_nao_consegue_mexer_no_contador() -> None:
    """`registrar_interesse` e outras ferramentas nao tocam em `pedidos_de_preco`."""
    c = await criar_cenario(
        [
            RespostaRoteirizada(chamadas=[chamada("c1", "registrar_interesse", INTERESSE_16)]),
            texto("Ok."),
        ],
        ganchos=ganchos_padrao(),
    )
    await c.turno("oi")
    assert (await c.atendimento.obter(c.loja_id, c.lead_id)).pedidos_de_preco == 0


# --- preco pedido que nao se perde (spec 026) ---------------------------------------------


async def test_pedido_de_preco_nao_liga_a_pendencia_na_entrada() -> None:
    """Revisao do PR #433: quem liga a pendencia e a saida, quando a `consultar_preco` bloqueia
    ("qual o valor do frete?" tambem e `pede_preco` e nao pode deixar pendencia)."""
    r = await processar(_ctx("quanto custa o iPhone 15?"), EstadoAtendimento())
    assert r.estado.preco_pendente is False


async def test_pendencia_sem_novo_pedido_manda_a_mesma_nota_com_o_aviso() -> None:
    """Caso de 2026-12-11: o cliente so disse a data; o pedido de antes continua valendo."""
    novo = await processar(_ctx("quanto custa o iPhone 15?"), EstadoAtendimento())
    (nota_do_pedido,) = novo.notas
    estado = replace(EstadoAtendimento(), preco_pendente=True, pedidos_de_preco=1)
    r = await processar(_ctx("Queria ainda essa semana se possível"), estado)
    (nota,) = r.notas
    assert nota == f"O cliente pediu o preço antes e ainda não recebeu: {nota_do_pedido}"
    assert r.estado.pedidos_de_preco == 1  # o contador so conta pedidos novos
    assert r.estado.preco_pendente is True


async def test_pendencia_apagada_nao_manda_nota() -> None:
    estado = replace(EstadoAtendimento(), preco_pendente=False, pedidos_de_preco=1)
    r = await processar(_ctx("Queria ainda essa semana se possível"), estado)
    assert r.notas == ()
    assert r.estado is estado


async def test_nota_do_preco_nao_fala_mais_em_dois_precos() -> None:
    # spec 037 (EQ-251, caso de 2026-12-14): a ferramenta bloqueia na condicao e devolve uma
    # pergunta so; a nota antiga ("com a condicao nao dita, os dois precos") a contradizia
    resultado = await processar(_ctx("quanto ta o iphone 15 de 256?"), EstadoAtendimento())
    nota = resultado.notas[0]
    assert "dois preços" not in nota
    assert "condição" in nota
    # spec 052: a ferramenta devolve o que falta (fato); a pergunta e a do objetivo do turno
    assert "o que falta" in nota and "próxima pergunta" not in nota
