"""Turno inteiro da troca (spec 015): o valor sai uma vez, no fim da avaliacao, e nunca se repete.

Caso real de 2026-12-07 (simulador, loja demo): cliente quer o iPhone 16 Pro Max 256GB e da um
iPhone 11 256GB na troca. Da capacidade a carcaca, 5 respostas seguidas repetiram "Pela tabela,
seu iPhone 11 256GB vale ate R$ 1.050,00 [...] Com a troca, o iPhone 16 Pro Max fica a partir de
R$ 3.950,00 [...]" porque `registrar_usado` devolvia o `texto_pronto` e o gancho o colava a cada
resposta. Aqui, ferramentas reais, FakeLLM e os ganchos padrao; o estoque tem o iPhone 16 128GB.
"""

from __future__ import annotations

from decimal import Decimal

from app.adapters.outbound.llm.fake import RespostaRoteirizada
from app.application.agente.estado import EstadoAtendimento
from app.application.config.entradas import EntradaLinhaTroca
from app.domain.ficha import Ficha
from app.domain.valores import Capacidade, ModeloAparelho

from .apoio_ferramentas import mostrar_valor_da_troca
from .apoio_processar import Cenario, chamada, criar_cenario, resultados_json, texto

VALOR_TROCA = "R$ 1.050,00"
PRECO_COM_TROCA = "R$ 3.780,00"  # iPhone 16 128GB (R$ 4.830,00) menos a troca
USADO = {"tem_troca": True, "modelo": "iPhone 11", "capacidade": "256GB"}


def _usado(**campos: object) -> RespostaRoteirizada:
    return RespostaRoteirizada(chamadas=[chamada("u", "registrar_usado", {**USADO, **campos})])


async def _cenario() -> Cenario:
    roteiro = [
        # 1. "Um iphone 11" (so o modelo)
        RespostaRoteirizada(
            chamadas=[chamada("u0", "registrar_usado", {"tem_troca": True, "modelo": "iPhone 11"})]
        ),
        texto("Beleza, você vai dar um iPhone 11 na troca. Qual a capacidade dele?"),
        # 2. "256gb": o caso real colava o valor aqui
        _usado(),
        texto("Fechou, iPhone 11 de 256GB. A tela dele está trincada ou com algum dano?"),
        # 3-5. tela, traseira e carcaca: "Nao"
        _usado(tela_danificada=False),
        texto("Beleza, a tela tá sem danos. O vidro traseiro tá trincado ou danificado?"),
        _usado(traseira_danificada=False),
        texto("Fechou, o vidro traseiro tá sem danos. A carcaça tem marcas ou amassados?"),
        _usado(carcaca_marcada=False),
        texto("A carcaça também tá sem marcas. Qual a saúde da bateria dele?"),
        # 6. "92%": fim da avaliacao; a IA esquece o valor (o gancho garante)
        _usado(bateria_pct=92),
        texto("Com a bateria em 92%, anotei tudo. Quando você pretende fazer a compra?"),
        # 7. "mes que vem": a IA repete o valor por conta propria (como a LLM real repetia)
        texto(
            "Fechou, janeiro como referência. Pela tabela, seu iPhone 11 256GB vale R$ 1.050,00, "
            "como pré-análise, e a loja confirma com o aparelho em mãos. Com a troca, o iPhone 16 "
            "128GB fica R$ 3.780,00 no Pix. Como você prefere pagar?"
        ),
    ]
    c = await criar_cenario(roteiro)
    await mostrar_valor_da_troca(c.amb)  # opcao da loja ligada (spec 028): o valor do usado sai
    await c.amb.casos.atualizar_troca(
        c.loja_id,
        (
            EntradaLinhaTroca(
                marca="Apple",
                modelo="iPhone 11",
                capacidade_gb=256,
                valor_sem_detalhes=Decimal(1050),
                desconto_tela=Decimal(380),
                desconto_tela_sem=False,
                desconto_traseira=Decimal(200),
                desconto_traseira_sem=False,
                desconto_carcaca=Decimal(150),
                desconto_carcaca_sem=False,
                desconto_bateria=Decimal(100),
                desconto_bateria_sem=False,
                limite_bateria_pct=80,
            ),
        ),
    )
    ficha = Ficha().com_interesse(
        modelo=ModeloAparelho.de("iPhone 16"),
        capacidade=Capacidade(128),
        sku_estoque_confirmado="IP16-128-PRETO",
    )
    await c.atendimento.salvar(
        c.loja_id,
        c.lead_id,
        EstadoAtendimento(nome_cliente="Ana", ficha=ficha, troca_perguntada=True),
    )
    return c


async def test_valor_da_troca_so_na_resposta_da_bateria_e_nunca_repetido() -> None:
    c = await _cenario()
    for fala in ("Um iphone 11", "256gb", "Nao", "Nao", "Nao", "92%", "Mes que vem"):
        await c.turno(fala)

    respostas = c.canal.textos
    assert len(respostas) == 7
    # da capacidade a carcaca: nenhum valor da troca nem preco com troca
    for r in respostas[:5]:
        assert "R$" not in r, r
    # fim da avaliacao: valor estimado, uma vez, como pre-analise; o preco com troca so sai depois
    # da data da compra (spec 028, caso de 2026-12-11)
    final = respostas[5]
    assert VALOR_TROCA in final and PRECO_COM_TROCA not in final
    assert "pré-análise" in final
    assert final.rstrip().endswith("?") and final.count("?") == 1
    # a resposta seguinte (data) nao repete o valor nem o aviso, mesmo que a LLM os repita; o preco
    # com a troca e informacao nova (so sai depois da data) e fica
    seguinte = respostas[6]
    assert VALOR_TROCA not in seguinte and PRECO_COM_TROCA in seguinte
    assert "pré-análise" not in seguinte and "em mãos" not in seguinte
    assert seguinte == (
        "Fechou, janeiro como referência. Com a troca, o iPhone 16 128GB fica R$ 3.780,00 no Pix. "
        "Como você prefere pagar?"
    )


async def test_estimativa_marcada_como_dita_so_no_fim_e_ferramenta_para_de_colar() -> None:
    c = await _cenario()
    for fala in ("Um iphone 11", "256gb", "Nao", "Nao", "Nao"):
        await c.turno(fala)
        estado = await c.atendimento.obter(c.loja_id, c.lead_id)
        assert estado.estimativa_troca_dita is False

    await c.turno("92%")
    estado = await c.atendimento.obter(c.loja_id, c.lead_id)
    assert estado.estimativa_troca_dita is True
    assert "estimativa_troca_acrescentada" in c.tipos_de_evento()


async def test_o_resultado_da_ferramenta_na_avaliacao_aberta_nao_tem_texto_pronto() -> None:
    c = await _cenario()
    await c.turno("Um iphone 11")
    await c.turno("256gb")
    ferramenta = resultados_json(c.llm.chamadas[3].mensagens[-1])[0]
    est = ferramenta["estimativa_troca"]
    assert est["maximo_sem_avarias"] == VALOR_TROCA
    assert "texto_pronto" not in est
