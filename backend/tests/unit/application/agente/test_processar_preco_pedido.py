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
from app.application.agente.turno import ganchos_padrao

from .apoio_processar import Cenario, chamada, criar_cenario, resultados_json, texto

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
        ganchos=ganchos_padrao(),
    )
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
    # a ordem: abertura, elogio, valor, pergunta da data
    ordem = [
        saida.index(t) for t in (ABERTURA, "A cor é muito elegante", valor.group(), "Para quando")
    ]
    assert ordem == sorted(ordem)
    assert saida.count("?") == 1
    assert "troca" not in saida
    assert "Ótima escolha" not in saida  # a IA ja elogiou: o codigo nao acrescenta outro
    assert "preco_acrescentado" in c.tipos_de_evento()


async def test_turno_formal_sem_apresentacao_da_ia_o_codigo_poe_depois_do_cumprimento() -> None:
    c = await _cenario(
        "Boa tarde. O *iPhone 13 seminovo de 128 GB* está entre as últimas unidades. "
        "Você vai dar um aparelho usado na troca?"
    )
    await c.turno(PEDIDO)
    saida = c.canal.textos[0]
    assert saida.startswith("Boa tarde. Aqui é Lucas")
    assert saida.index("Aqui é Lucas") < saida.index("sai por")
    assert saida.count("?") == 1
    assert "troca" not in saida


async def test_turno_com_usado_sai_com_a_estimativa_da_troca() -> None:
    """Cliente deu o usado e a IA respondeu sem o valor: o texto enviado traz o da ferramenta."""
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
        ganchos=ganchos_padrao(),
    )
    await c.turno("Boa tarde, tenho um iPhone 13 de 128 GB para dar na troca.")

    ferramenta = resultados_json(c.llm.chamadas[1].mensagens[-1])[0]
    estimativa = ferramenta["estimativa_troca"]
    assert estimativa["tipo"] == "ate"
    saida = c.canal.textos[0]
    assert estimativa["valor"] in saida
    assert "até" in saida and "pré-análise" in saida
    assert saida.count("?") == 1
    assert "estimativa_troca_acrescentada" in c.tipos_de_evento()
