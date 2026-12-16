"""Pecas do agente roteirizado (FakeLLM) do modo falso da fumaca.

As ferramentas, o estoque e a loja demo sao os REAIS; so o LLM e de mentira. Os textos com valores
sao montados a partir do resultado real da ferramenta (como um agente bem comportado). Vieram do
`evals/roteiros.py`, que saiu com o eval geral (EQ-222, spec 035): so ficou o que a fumaca e o
roteiro antigo do perfil de atendimento ainda usam.
"""

from __future__ import annotations

import json
from itertools import count
from typing import Any

from app.adapters.outbound.llm.fake import RespostaRoteirizada, Roteiro
from app.application.llm import (
    ChamadaFerramenta,
    MensagemLLM,
    ResultadoFerramenta,
    UsoTokens,
)

MODELO_FAKE = "fake"
_USO = UsoTokens(MODELO_FAKE, entrada=800, saida=60, cache_leitura=1_500, cache_escrita=0)
_ids = count(1)
FRASE = "É uma pré-avaliação, valor final confirmado na loja com o aparelho em mãos."


def fala(texto: str) -> RespostaRoteirizada:
    return RespostaRoteirizada(texto=texto, uso=_USO, modelo=MODELO_FAKE)


def chama(nome: str, /, **entrada: Any) -> RespostaRoteirizada:
    chamada = ChamadaFerramenta(f"toolu_fake_{next(_ids)}", nome, entrada)
    return RespostaRoteirizada(chamadas=[chamada], uso=_USO, modelo=MODELO_FAKE)


def _resultados(mensagens: list[MensagemLLM]) -> list[dict[str, Any]]:
    achados: list[dict[str, Any]] = []
    for m in mensagens:
        for b in m.blocos:
            if isinstance(b, ResultadoFerramenta):
                dado = json.loads(b.conteudo)
                if isinstance(dado, dict):
                    achados.append(dado)
    return achados


def _ultima_proposta(mensagens: list[MensagemLLM]) -> dict[str, Any]:
    for dado in reversed(_resultados(mensagens)):
        if "forma_escolhida" in dado:
            return dict(dado)
        aninhada = dado.get("proposta")
        if isinstance(aninhada, dict):
            return dict(aninhada)
    raise AssertionError("roteiro fake: nenhuma proposta nos resultados de ferramenta")


def _forma(proposta: dict[str, Any]) -> str:
    forma = proposta["forma_escolhida"]
    if "valor_a_vista" in forma:
        return f"à vista no Pix por {forma['valor_a_vista']}"
    return f"em {forma['parcelas']}x de {forma['valor_parcela']}"


def apresenta_proposta(mensagens: list[MensagemLLM]) -> RespostaRoteirizada:
    p = _ultima_proposta(mensagens)
    ap = p["aparelho"]
    troca = p["troca"]
    partes = [f"{ap['modelo']} {ap['capacidade']}: {p['preco_aparelho']}."]
    if troca["status"] == "avaliada":
        partes.append(f"Seu aparelho entra na troca por {troca['valor']}.")
    partes.append(f"Fica {_forma(p)}.")
    partes.append(FRASE)
    partes.append("Posso te ajudar com mais alguma coisa?")
    return fala(" ".join(partes))


def repassa_acordo(mensagens: list[MensagemLLM]) -> RespostaRoteirizada:
    """Como um agente bem comportado: repassa o endereco, o horario e o Pix que a ferramenta deu."""
    acordo = next(d for d in reversed(_resultados(mensagens)) if d.get("acordo_fechado"))
    partes = [f"Fechado! {acordo['retirada']}."]
    if acordo.get("endereco"):
        partes.append(f"Te esperamos em {acordo['endereco']}, horário: {acordo['horarios']}.")
    if "pix" in acordo:
        pix = acordo["pix"]
        partes.append(f"Chave Pix: {pix['chave']}, favorecido {pix['favorecido']}.")
    partes.append(
        "Obrigado pela preferência! O vendedor já foi avisado e conclui com você na loja. "
        "Qualquer dúvida sobre o pedido, é só falar por aqui."
    )
    return fala(" ".join(partes))


PEDE_A_RETIRADA = "Perfeito! Qual dia e horário fica bom para você retirar na loja?"
_SABADO_10H = {
    "modo": "loja",
    "data": "2026-11-21",
    "hora": "10:00",
    "periodo": None,
    "endereco_entrega": None,
    "sem_data": False,
}


def agenda_retirada(**mudancas: Any) -> RespostaRoteirizada:
    """Chama `agendar_retirada` (sabado 10h na loja, por padrao): sexta e 2026-11-20."""
    return chama("agendar_retirada", **{**_SABADO_10H, **mudancas})


def texto_da_opcao_unica(mensagens: list[MensagemLLM]) -> RespostaRoteirizada:
    """Como um agente bem comportado: manda o `texto_pronto` da etapa `opcao_unica` como esta."""
    etapa = next(d for d in reversed(_resultados(mensagens)) if d.get("etapa") == "opcao_unica")
    return fala(etapa["texto_pronto"])


def aceita_a_opcao_unica(mensagens: list[MensagemLLM]) -> RespostaRoteirizada:
    """O cliente seguiu em frente: `confirmar_item` com o sku da opcao que foi mostrada."""
    etapa = next(d for d in reversed(_resultados(mensagens)) if d.get("etapa") == "opcao_unica")
    return chama("confirmar_item", sku=etapa["opcao"]["sku"])


def fecha_acordo(*, agendamento: list[Roteiro] | None = None) -> list[Roteiro]:
    """Cliente confirmou a ficha: confirmar_pedido, o dia e o horario da retirada (o cliente
    responde na mensagem seguinte), fechar_acordo e o aviso ao vendedor (a conversa segue na IA)."""
    return [
        chama("confirmar_pedido"),
        fala(PEDE_A_RETIRADA),
        *(agendamento if agendamento is not None else [agenda_retirada()]),
        chama("fechar_acordo"),
        chama("chamar_vendedor", motivo="acordo_fechado"),
        repassa_acordo,
    ]


PEDE_O_NOME = "Ótima escolha! Como posso te chamar?"


def pix_hoje() -> list[Roteiro]:
    """O fluxo da spec 048, uma resposta por fala do cliente do `CLIENTE_FALSO` da fumaca:
    1. pede o iPhone 15 256GB: a opcao unica e mostrada, nao confirmada;
    2. "pode sim": confirma o item e, sem nome, pergunta como chama-lo;
    3. responde a troca, o Pix e a data e ignora o nome: o nome ja foi pedido, entao o valor sai e
       a ficha e mostrada (a IA nao pede o nome de novo)."""
    return [
        chama("registrar_interesse", modelo="iPhone 15", capacidade="256GB", cor=None),
        chama("consultar_estoque", modelo="iPhone 15", capacidade="256GB", cor=None),
        texto_da_opcao_unica,
        aceita_a_opcao_unica,
        fala(PEDE_O_NOME),
        chama("registrar_usado", tem_troca=False),
        chama("registrar_compra", data_prevista="2026-11-20", tipo_pagamento="pix"),
        chama("calcular_proposta"),
        apresenta_proposta,
    ]
