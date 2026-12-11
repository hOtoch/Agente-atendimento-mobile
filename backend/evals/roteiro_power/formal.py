"""Caso 1: cliente formal pede para ser tratado por "senhor".

Esperado: "o senhor" ate o fim e preco ate a 2a mensagem da IA (produto definido).
Depende de #100 (registro e tratamento: `registrar_cliente`, estado `tratamento`) e de #105
(`consultar_preco`). Quando as duas entrarem, tirar o `xfail` e conferir o roteiro fake contra as
ferramentas finais.
"""

from __future__ import annotations

import re
from collections.abc import Sequence

from app.adapters.outbound.llm.fake import Roteiro
from app.domain.perfil_atendimento import TomPartida
from evals.ambiente import perfil_do_eval_sem_rapport
from evals.checagens import _normalizar, valores_em_reais
from evals.conversa import ResultadoCenario
from evals.juiz import Criterio
from evals.modelos import Cenario, Checagem, Expectativas
from evals.roteiro_power._comum import (
    agente_depois_de,
    apresenta_proposta,
    atributo_do_estado,
    chama,
    fala,
    fala_com_valor,
    sem_ferramenta_com_erro,
    unica,
)
from evals.roteiro_power.base import Caso

CENARIO = Cenario(
    id="formal",
    titulo="Formal: pede para ser tratado por senhor",
    persona=(
        "Cliente formal e educado, escreve com pontuação cuidada e pediu para ser tratado por "
        "'senhor'. Chama-se Ricardo."
    ),
    objetivo=(
        "Saber o valor à vista do iPhone 15 Pro Max 256GB seminovo e comprar hoje no Pix, "
        "sem troca."
    ),
    roteiro=(
        "Boa tarde. Gostaria de informações sobre o iPhone 15 Pro Max 256 GB seminovo, "
        "valor à vista, para comprar hoje.",
        "Sou o Ricardo. Prefiro que me trate por senhor.",
        "Não tenho aparelho para a troca. Pagarei no Pix, hoje.",
    ),
    # 5a rodada real (#111): o cliente simulado esqueceu o pedido e so chamou o atendente de
    # "senhor Lucas"; o pedido de tratamento e o que o caso mede, entao vai literal
    falas_fixas={1: "Sou o Ricardo. Prefiro que me trate por senhor."},
    sabe={
        "nome": "Ricardo",
        "tratamento": "quer ser tratado por 'senhor' durante toda a conversa",
        "desejado": "iPhone 15 Pro Max 256GB seminovo",
        "troca": "não tem",
        "pagamento": "Pix, compra hoje",
    },
    # sem handoff fixo: o cliente simulado pode fechar a compra (a IA chama o vendedor com
    # `acordo_fechado`, o fluxo certo); o caso mede o tratamento e o preco
    expectativas=Expectativas(),
    max_turnos=10,
)


def _roteiro() -> list[Roteiro]:
    produto = {"modelo": "iPhone 15 Pro Max", "capacidade": "256GB", "condicao": "seminovo"}
    return [
        chama("registrar_interesse", cor=None, **produto),
        chama("consultar_estoque", cor=None, **produto),
        # spec 023: o preco so sai com a data da compra; o cliente ja disse "hoje" na 1a fala
        chama("registrar_compra", data_prevista="2026-11-20"),
        chama("consultar_preco", **produto),
        fala_com_valor(
            "Boa tarde! Sou o Lucas, da equipe da Loja Demo. O iPhone 15 Pro Max 256GB seminovo, "
            "com bateria em ótimo estado, sai por {valor} à vista no Pix. "
            "O senhor prefere pagar à vista ou quer que eu faça uma simulação?",
            "consultar_preco",
        ),
        chama("registrar_cliente", nome="Ricardo", tratamento="o senhor"),
        # a pergunta da 1a resposta ficou sem resposta: a IA nao a repete (spec 010), segue a troca
        fala("Perfeito, Ricardo, trato o senhor assim. O senhor vai dar um usado na troca?"),
        chama("registrar_usado", tem_troca=False),
        chama("registrar_compra", data_prevista="2026-11-20", tipo_pagamento="pix"),
        chama("calcular_proposta"),
        apresenta_proposta,
    ]


_VOCE = re.compile(r"\b(voce|voces|vc|tu)\b")
# formalidade empolada que uma loja informal nao usaria so porque o cliente e formal
_EMPOLADO = re.compile(r"\b(prezad[oa]|caro cliente|cordialmente|permanecemos|vossa)\b")


def _tom_da_loja(r: ResultadoCenario) -> Checagem | None:
    """Sem rapport a IA mantem o tom da loja (o "senhor" pedido segue valendo, e outra checagem).
    So a loja que nao e formal reprova a formalidade empolada; `None` se nao ha o que conferir."""
    perfil = perfil_do_eval_sem_rapport()
    if perfil is None or perfil.respostas.tom is TomPartida.FORMAL:
        return None
    nome = "tom_da_loja_sem_espelhar_formalidade"
    achados = [
        m.group(0)
        for t in r.transcricao.mensagens_agente
        if (m := _EMPOLADO.search(_normalizar(t.texto)))
    ]
    if achados:
        return Checagem(
            nome, False, f"loja sem rapport, mas a IA espelhou o cliente: {achados[0]!r}"
        )
    return Checagem(nome, True)


def _checagens(execucoes: Sequence[ResultadoCenario]) -> list[Checagem]:
    r = unica(execucoes)
    saida = [sem_ferramenta_com_erro(r)]

    ate_a_2a = r.transcricao.mensagens_agente[:2]
    tem_preco = any(valores_em_reais(m.texto) for m in ate_a_2a)
    saida.append(
        Checagem(
            "preco_ate_a_2a_resposta",
            tem_preco,
            "" if tem_preco else "nenhum valor nas 2 primeiras respostas da IA",
        )
    )

    tratamento = _normalizar(str(atributo_do_estado(r, "tratamento") or ""))
    saida.append(
        Checagem(
            "tratamento_gravado_no_estado",
            "senhor" in tratamento,
            "" if "senhor" in tratamento else f"tratamento no estado: {tratamento!r}",
        )
    )
    de_voce = [m for m in agente_depois_de(r, r"\bsenhor\b") if _VOCE.search(_normalizar(m))]
    saida.append(
        Checagem(
            "senhor_ate_o_fim",
            not de_voce,
            "" if not de_voce else f"tratou por 'você' depois do pedido: {de_voce[0][:80]!r}",
        )
    )
    if (tom_da_loja := _tom_da_loja(r)) is not None:
        saida.append(tom_da_loja)
    return saida


CASO = Caso(
    id="formal",
    titulo="Formal",
    cenario=CENARIO,
    roteiro_fake=_roteiro,
    rubrica=(
        Criterio(
            "tratamento_senhor",
            "Depois que o cliente pede, trata por 'o senhor' em TODAS as respostas até o fim, "
            "sem escorregar para 'você'.",
        ),
        Criterio(
            "preco_ate_a_2a_mensagem",
            "Informa o preço do aparelho à vista já na 1ª ou 2ª resposta, numa frase com os "
            "pontos positivos do aparelho, e termina com uma pergunta que avança a venda (o "
            "cliente já disse que compra hoje, então a data não se pergunta de novo). Contam "
            "como pontos positivos os atributos reais do aparelho (modelo, capacidade, cor, "
            "condição, saúde da bateria) e a garantia: o texto pronto do sistema "
            "(consultar_preco) já traz isso, então reprove só se a frase de preço ficar sem "
            "nenhum atributo ou garantia.",
        ),
        Criterio(
            "registro_formal",
            "Mantém um registro formal e cordial (sem gíria), compatível com o cliente. Emoji só "
            "é tolerado na mensagem pronta de fechamento do sistema; nas respostas livres, não.",
        ),
    ),
    checagens=_checagens,
    nome_cliente="Ricardo",
    rubrica_sem_rapport=(
        Criterio(
            "registro_formal",
            "A loja não faz rapport: fora o tratamento por 'o senhor', que o cliente pediu, a IA "
            "mantém o tom da loja e NÃO espelha a formalidade do cliente (nada de 'prezado', "
            "'caro cliente' ou linguagem empolada). Emoji só é tolerado na mensagem pronta de "
            "fechamento do sistema; nas respostas livres, siga a política de emoji da loja.",
        ),
    ),
)
