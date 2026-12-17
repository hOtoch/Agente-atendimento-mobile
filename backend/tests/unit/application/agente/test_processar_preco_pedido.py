"""Turno inteiro do roteiro `formal`: ferramentas reais, FakeLLM e os ganchos na ordem padrao.

Eval real de 2026-12-04 (PRD 008, problemas 2 e 3): o cliente abriu pedindo o valor a vista; a IA
chamou `consultar_preco` (o valor veio) e respondeu sem ele, perguntando da troca; o elogio do
codigo entrou antes do "Boa tarde" e "A cor e muito elegante" nao foi reconhecido como elogio.
O estoque de teste tem o iPhone 13 128GB seminovo (o do caso real era o 15 Pro Max 256GB).
"""

from __future__ import annotations

import re
from dataclasses import replace

from app.adapters.outbound.llm.fake import RespostaRoteirizada

from .apoio_ferramentas import mostrar_valor_da_troca
from .apoio_processar import (
    Cenario,
    chamada,
    criar_cenario,
    ganchos_padrao_sem_abertura,
    resultados_json,
    texto,
)

PEDIDO = "Boa tarde. Gostaria de informações sobre o iPhone 13 128 GB seminovo, valor à vista."
PRECO = {"modelo": "iPhone 13", "capacidade": "128GB", "condicao": "seminovo"}
ABERTURA = "Boa tarde. Sou Lucas, especialista em iPhone da Loja Demo Celulares."
RESPOSTA_DA_IA = (
    f"{ABERTURA} O *iPhone 13 seminovo de 128 GB*, na cor Azul e com bateria em 88%, está entre "
    "as últimas unidades. A cor é muito elegante. Você vai dar um aparelho usado na troca?"
)


async def _cenario(resposta: str) -> Cenario:
    c = await criar_cenario(
        [
            RespostaRoteirizada(chamadas=[chamada("t1", "consultar_preco", PRECO)]),
            texto(resposta),
        ],
        ganchos=ganchos_padrao_sem_abertura(),
    )
    await c.com_data_da_compra()
    perfil = await c.amb.casos.obter_perfil(c.loja_id)
    assert perfil is not None
    await c.amb.casos.atualizar_perfil(
        c.loja_id,
        replace(perfil, nome_atendente="Lucas", papel_atendente="especialista em iPhone"),
    )
    return c


async def test_turno_formal_sai_com_o_valor() -> None:
    c = await _cenario(RESPOSTA_DA_IA)
    await c.turno(PEDIDO)

    ferramenta = resultados_json(c.llm.chamadas[1].mensagens[-1])[0]
    assert ferramenta["status"] == "preco"
    valor = re.search(r"R\$\s*[\d.,]+", ferramenta["texto_pronto"])
    assert valor is not None

    assert len(c.canal.textos) == 1
    saida = c.canal.textos[0]
    assert saida.startswith(ABERTURA)
    # a ordem: abertura, elogio da IA, valor, a pergunta da IA (spec 052: o texto pronto do preco
    # nao traz mais pergunta; a pergunta da IA, que e a do objetivo, fica e vai para o fim)
    ordem = [
        saida.index(t) for t in (ABERTURA, "A cor é muito elegante", valor.group(), "na troca?")
    ]
    assert ordem == sorted(ordem)
    assert saida.count("?") == 1
    assert saida.endswith("Você vai dar um aparelho usado na troca?")
    assert "Ótima escolha" not in saida
    assert any(
        e.tipo == "saida_corrigida" and e.payload["tipo"] == "preco_acrescentado"
        for e in c.eventos.registrados
    )


async def test_turno_formal_sem_apresentacao_da_ia_o_codigo_nao_cola_nenhuma() -> None:
    """Spec 017: apresentacao e da IA (prompt); o codigo so poe o valor depois do cumprimento."""
    c = await _cenario(
        "Boa tarde. O *iPhone 13 seminovo de 128 GB* está entre as últimas unidades. "
        "Você vai dar um aparelho usado na troca?"
    )
    await c.turno(PEDIDO)
    saida = c.canal.textos[0]
    assert saida.startswith("Boa tarde.")
    assert "Aqui é" not in saida and "Lucas" not in saida
    assert saida.index("Boa tarde.") < saida.index("sai por")
    assert saida.count("?") == 1
    assert saida.endswith("Você vai dar um aparelho usado na troca?")


async def test_turno_com_usado_completo_sai_com_a_estimativa_da_troca() -> None:
    """Spec 015: so o fim da avaliacao (tela, traseira, carcaca e bateria) traz o valor da troca;
    a IA respondeu sem ele e o texto enviado traz o da ferramenta, uma vez."""
    c = await criar_cenario(
        [
            RespostaRoteirizada(
                chamadas=[
                    chamada(
                        "t1",
                        "registrar_usado",
                        {
                            "tem_troca": True,
                            "modelo": "iPhone 13",
                            "capacidade": "128GB",
                            "tela_danificada": False,
                            "traseira_danificada": False,
                            "carcaca_marcada": False,
                            "bateria_pct": 90,
                        },
                    )
                ]
            ),
            texto("Boa tarde. Anotei o seu iPhone 13. Quando você pretende fazer a compra?"),
        ],
        ganchos=ganchos_padrao_sem_abertura(),
    )
    await mostrar_valor_da_troca(c.amb)  # opcao da loja ligada (spec 028)
    await c.turno("Boa tarde, tenho um iPhone 13 de 128 GB, tudo perfeito, bateria em 90%.")

    ferramenta = resultados_json(c.llm.chamadas[1].mensagens[-1])[0]
    estimativa = ferramenta["estimativa_troca"]
    assert estimativa["tipo"] == "estimado"
    saida = c.canal.textos[0]
    assert estimativa["valor"] in saida
    assert "pré-análise" in saida
    assert saida.count("?") == 1
    assert "estimativa_troca_acrescentada" in c.tipos_de_evento()
    estado = await c.atendimento.obter(c.loja_id, c.lead_id)
    assert estado.estimativa_troca_dita is True


async def test_opcao_desmarcada_a_estimativa_sem_valor_nao_e_colada_nem_traz_o_valor() -> None:
    """Spec 028: com a opcao da loja desmarcada a estimativa nao tem R$ (o usado entra como
    desconto no valor final); o gancho nao cola de novo um texto que nao traz valor e a resposta
    enviada e a da IA, sem o valor do usado."""
    c = await criar_cenario(
        [
            RespostaRoteirizada(
                chamadas=[
                    chamada(
                        "t1",
                        "registrar_usado",
                        {
                            "tem_troca": True,
                            "modelo": "iPhone 13",
                            "capacidade": "128GB",
                            "tela_danificada": False,
                            "traseira_danificada": False,
                            "carcaca_marcada": False,
                            "bateria_pct": 90,
                        },
                    )
                ]
            ),
            texto("Boa tarde. Anotei o seu iPhone 13. Quando você pretende fazer a compra?"),
        ],
        ganchos=ganchos_padrao_sem_abertura(),
    )
    await c.turno("Boa tarde, tenho um iPhone 13 de 128 GB, tudo perfeito, bateria em 90%.")

    ferramenta = resultados_json(c.llm.chamadas[1].mensagens[-1])[0]
    estimativa = ferramenta["estimativa_troca"]
    assert estimativa["tipo"] == "estimado" and "valor" not in estimativa
    assert c.canal.textos == [
        "Boa tarde. Anotei o seu iPhone 13. Quando você pretende fazer a compra?"
    ]
    assert "estimativa_troca_acrescentada" not in c.tipos_de_evento()
    estado = await c.atendimento.obter(c.loja_id, c.lead_id)
    assert estado.estimativa_troca_dita is True


async def test_turno_com_usado_aberto_nao_cola_valor_da_troca() -> None:
    """Spec 015: so modelo e capacidade (avaliacao aberta): nenhum valor da troca na resposta."""
    c = await criar_cenario(
        [
            RespostaRoteirizada(
                chamadas=[
                    chamada(
                        "t1",
                        "registrar_usado",
                        {"tem_troca": True, "modelo": "iPhone 13", "capacidade": "128GB"},
                    )
                ]
            ),
            texto(
                "Boa tarde. Anotei o seu iPhone 13. A tela dele está trincada ou com algum dano?"
            ),
        ],
        ganchos=ganchos_padrao_sem_abertura(),
    )
    await c.turno("Boa tarde, tenho um iPhone 13 de 128 GB para dar na troca.")

    ferramenta = resultados_json(c.llm.chamadas[1].mensagens[-1])[0]
    assert "texto_pronto" not in ferramenta["estimativa_troca"]
    assert "R$" not in c.canal.textos[0]
    assert "estimativa_troca_acrescentada" not in c.tipos_de_evento()
