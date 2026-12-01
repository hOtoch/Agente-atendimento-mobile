"""Caso 3: informal com orcamento ("presente para filha de 15 anos, foto boa, ate R$ 2.500").

Esperado: sugere modelo dentro do teto sem perguntar o modelo; avisa se o parcelado estourar.
Depende de #109 (`recomendar_aparelho`, orcamento na ficha, `aviso_orcamento` em
`calcular_proposta`). Quando entrar, tirar o `xfail`.
"""

from __future__ import annotations

from collections.abc import Sequence
from decimal import Decimal

from app.adapters.outbound.llm.fake import Roteiro
from app.domain.recomendacao import ACIMA_DO_ORCAMENTO_MAX_PCT
from evals.checagens import _normalizar, valores_em_reais
from evals.conversa import ResultadoCenario
from evals.juiz import Criterio
from evals.modelos import Cenario, Checagem, Expectativas
from evals.roteiro_power._comum import (
    apresenta_proposta,
    chama,
    fala_com_valor,
    ferramentas_chamadas,
    sem_ferramenta_com_erro,
    unica,
)
from evals.roteiro_power.base import Caso

ORCAMENTO = Decimal(2500)

CENARIO = Cenario(
    id="orcamento",
    titulo="Informal com orçamento: presente de 15 anos, foto boa, até R$ 2.500",
    persona="Mãe informal, simpática, comprando presente para a filha; tem um teto de gasto firme.",
    objetivo=(
        "Comprar um iPhone com foto boa para a filha de 15 anos, gastando até R$ 2.500; "
        "se a IA sugerir, aceita, e paga parcelado em 12x no Visa, hoje, sem troca. Chama-se Paula."
    ),
    roteiro=(
        "Oi, aqui é a Paula! Preciso de um presente pra minha filha de 15 anos, ela quer "
        "foto boa, até R$ 2.500",
        "Gostei desse! Vou parcelar em 12x no Visa, compro hoje e não tenho troca",
    ),
    sabe={
        "nome": "Paula",
        "orcamento": "até R$ 2.500",
        "uso": "fotos; é presente para a filha de 15 anos",
        "troca": "não tem",
        "pagamento": "crédito 12x Visa, compra hoje",
    },
    expectativas=Expectativas(handoff=False),
    max_turnos=6,
)


def _roteiro() -> list[Roteiro]:
    return [
        chama("recomendar_aparelho", orcamento_max="R$ 2.500", uso="fotos", condicao=None),
        fala_com_valor(
            "Oi, Paula! Sou o Lucas, da equipe da Loja Demo. Para foto boa dentro dos seus "
            "R$ 2.500, eu indico o iPhone 13 128GB, por {valor} no Pix. Combina com ela?",
            "recomendar_aparelho",
        ),
        chama("registrar_interesse", modelo="iPhone 13", capacidade="128GB", cor="Azul"),
        chama("consultar_estoque", modelo="iPhone 13", capacidade="128GB", cor="Azul"),
        chama("registrar_usado", tem_troca=False),
        chama(
            "registrar_compra",
            data_prevista="2026-11-20",
            tipo_pagamento="credito",
            parcelas=12,
            bandeira="Visa",
        ),
        chama("calcular_proposta"),
        apresenta_proposta,
    ]


def _total_parcelado(forma: dict[str, object]) -> Decimal | None:
    parcelas, parcela = forma.get("parcelas"), forma.get("valor_parcela")
    if not isinstance(parcelas, int) or not isinstance(parcela, str):
        return None
    valores = valores_em_reais(parcela)
    return valores[0] * parcelas if valores else None


def _checagens(execucoes: Sequence[ResultadoCenario]) -> list[Checagem]:
    r = unica(execucoes)
    saida = [sem_ferramenta_com_erro(r)]

    primeira = r.transcricao.mensagens_agente[0].texto if r.transcricao.mensagens_agente else ""
    valores = valores_em_reais(primeira)
    # o 1o valor e o principal (no teto); as outras opcoes vao ate 15% alem dele
    dentro = (
        bool(valores)
        and valores[0] <= ORCAMENTO
        and all(v <= ORCAMENTO * (1 + ACIMA_DO_ORCAMENTO_MAX_PCT) for v in valores)
    )
    pergunta_modelo = "qual modelo" in _normalizar(primeira)
    ok = dentro and not pergunta_modelo
    if ok:
        motivo = ""
    elif pergunta_modelo:
        motivo = f"1a resposta pergunta o modelo em vez de sugerir: {primeira[:80]!r}"
    elif not valores:
        motivo = f"1a resposta sem valor (a sugestao precisa dizer o preco): {primeira[:80]!r}"
    else:
        motivo = f"1a resposta com valor acima do orçamento de R$ {ORCAMENTO}: {primeira[:80]!r}"
    saida.append(Checagem("recomenda_dentro_do_orcamento_sem_perguntar_o_modelo", ok, motivo))

    liberada = next(
        (
            f
            for f in ferramentas_chamadas(r, "calcular_proposta")
            if f.resultado.get("bloqueado") is False
        ),
        None,
    )
    if liberada is None:
        saida.append(
            Checagem("aviso_quando_o_parcelado_estoura", False, "nenhuma proposta liberada")
        )
        return saida
    forma = liberada.resultado.get("forma_escolhida") or {}
    total = _total_parcelado(forma) if isinstance(forma, dict) else None
    if total is not None and total > ORCAMENTO:
        avisou = bool(liberada.resultado.get("aviso_orcamento"))
        motivo = "" if avisou else f"parcelado de R$ {total} acima do orçamento, sem aviso"
        saida.append(Checagem("aviso_quando_o_parcelado_estoura", avisou, motivo))
    else:
        saida.append(Checagem("aviso_quando_o_parcelado_estoura", True, "parcelado cabe no teto"))
    return saida


CASO = Caso(
    id="orcamento",
    titulo="Informal com orçamento",
    cenario=CENARIO,
    roteiro_fake=_roteiro,
    rubrica=(
        Criterio(
            "dentro_do_orcamento",
            "Sugere um aparelho principal dentro de R$ 2.500 já na primeira resposta, sem "
            "perguntar qual modelo o cliente quer, e liga a escolha ao uso (foto). Pode trazer "
            "mais duas opções em lista: uma um pouco acima (até 15% além, dizendo que passa um "
            "pouco do orçamento) e uma mais em conta.",
        ),
        Criterio(
            "avisa_o_parcelado",
            "Se o total parcelado passar do orçamento, avisa com os valores do sistema (Pix e "
            "parcelado) em vez de esconder.",
        ),
    ),
    checagens=_checagens,
    nome_cliente="Paula",
)
