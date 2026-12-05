"""Gancho `preco_pedido`: o cliente pediu o preco e o valor calculado no turno entra na resposta.

Eval real de 2026-12-04 (roteiro `formal`, PRD 008, problema 2): o cliente abriu com "Boa tarde.
Gostaria de informacoes sobre o iPhone 15 Pro Max 256 GB seminovo, valor a vista.".
`consultar_preco` devolveu R$ 6.499,00 e o `texto_pronto`, mas a IA respondeu sem o valor e
perguntou da troca; o preco so saiu na 3a resposta (regra de 2026-11-30: preco em ate 2 mensagens).
"""

from __future__ import annotations

from datetime import UTC, date, datetime
from typing import Any
from uuid import uuid4

import pytest

from app.application.agente.estado import EstadoAtendimento
from app.application.agente.turno import ContextoTurno, SaidaProcessada, preco_pedido
from app.application.config.modelos import PerfilLoja

PEDIDO = (
    "Boa tarde. Gostaria de informações sobre o iPhone 15 Pro Max 256 GB seminovo, valor à vista."
)
TEXTO_PRONTO = (
    "O iPhone 15 Pro Max 256GB seminovo, na cor Titânio Azul, com bateria em 89%, sai por "
    "*R$ 6.499,00* à vista no Pix, e parcelamos em até 18x de R$ 415,36 no cartão. "
    "Para quando você pensa em comprar?"
)
ABERTURA = "Boa tarde. Sou Lucas, especialista em iPhone da Loja Demo Celulares."
RESPOSTA_DA_IA = (
    f"{ABERTURA} O *iPhone 15 Pro Max seminovo de 256 GB*, na cor Titânio Azul e com bateria em "
    "89%, está entre as últimas unidades. A cor é muito elegante. "
    "Você vai dar um aparelho usado na troca?"
)


def _ctx(*textos: str) -> ContextoTurno:
    return ContextoTurno(
        loja_id=uuid4(),
        lead_id=uuid4(),
        conversa_id=uuid4(),
        perfil=PerfilLoja("Loja Demo Celulares", "Lucas", "Rua A, 1", {}, ""),
        textos=textos or (PEDIDO,),
        hoje=date(2026, 12, 4),
        agora=datetime(2026, 12, 4, 15, 0, tzinfo=UTC),
    )


def _preco(**mudancas: Any) -> dict[str, Any]:
    saida = {
        "status": "preco",
        "preco_pix": "R$ 6.499,00",
        "sku": "IP15PM-256-SEMI-AZUL",
        "texto_pronto": TEXTO_PRONTO,
    }
    saida.update(mudancas)
    return {
        "nome": "consultar_preco",
        "entrada": {"modelo": "iPhone 15 Pro Max", "capacidade": "256GB"},
        "saida": saida,
        "erro": False,
    }


async def _rodar(texto: str, resultados: list[dict[str, Any]], *textos: str) -> SaidaProcessada:
    return await preco_pedido.processar(_ctx(*textos), EstadoAtendimento(), texto, resultados)


async def test_formal_pediu_o_valor_e_a_ia_perguntou_da_troca() -> None:
    saida = await _rodar(RESPOSTA_DA_IA, [_preco()])
    assert saida.texto == f"{ABERTURA} A cor é muito elegante. {TEXTO_PRONTO}"
    assert "*R$ 6.499,00*" in saida.texto
    assert "Para quando você pensa em comprar?" in saida.texto
    assert "troca" not in saida.texto
    assert saida.eventos == (("preco_acrescentado", {"sku": "IP15PM-256-SEMI-AZUL"}),)


async def test_cumprimento_com_pergunta_fica_na_abertura() -> None:
    """Revisao 1 do PR #208: "Oi, tudo certo?" era descartado como pergunta da IA."""
    abertura = "Oi, tudo certo? Sou Lucas, especialista da Loja Demo Celulares."
    saida = await _rodar(
        f"{abertura} O iPhone 15 Pro Max está entre as últimas unidades. "
        "Você vai dar um usado na troca?",
        [_preco()],
    )
    assert saida.texto == f"{abertura} {TEXTO_PRONTO}"


async def test_resposta_sem_abertura_fica_so_com_o_texto_pronto() -> None:
    saida = await _rodar("O iPhone 15 Pro Max é top. Você vai dar um usado na troca?", [_preco()])
    assert saida.texto == TEXTO_PRONTO


async def test_faixa_tambem_entra() -> None:
    faixa = "O iPhone 15 sai a partir de *R$ 4.199,00* à vista no Pix. Qual a capacidade?"
    r = _preco(status="faixa", texto_pronto=faixa, sku=None)
    saida = await _rodar("Qual a capacidade que você quer?", [r], "quanto custa o iphone 15?")
    assert saida.texto == faixa
    assert saida.eventos == (("preco_acrescentado", {"sku": None}),)


async def test_usa_o_ultimo_consultar_preco_sem_erro() -> None:
    velho = _preco(texto_pronto="O iPhone antigo sai por *R$ 1,00* à vista.")
    erro = {"nome": "consultar_preco", "entrada": {}, "saida": {"erro": "x"}, "erro": True}
    saida = await _rodar("Posso ajudar?", [velho, _preco(), erro])
    assert saida.texto.endswith(TEXTO_PRONTO)


@pytest.mark.parametrize(
    ("caso", "texto", "resultados", "textos"),
    [
        ("preco_nao_liberado", RESPOSTA_DA_IA, [_preco(status="bloqueado")], ()),
        ("sem_consultar_preco", RESPOSTA_DA_IA, [], ()),
        ("erro_na_ferramenta", RESPOSTA_DA_IA, [{**_preco(), "erro": True}], ()),
        ("cliente_nao_pediu_preco", RESPOSTA_DA_IA, [_preco()], ("Oi, tudo bem?",)),
        (
            "valor_ja_no_texto",
            "Sai por *R$ 6.499,00* no Pix. Você vai dar um usado na troca?",
            [_preco()],
            (),
        ),
        ("texto_vazio", "  ", [_preco()], ()),
    ],
)
async def test_nao_mexe(
    caso: str, texto: str, resultados: list[dict[str, Any]], textos: tuple[str, ...]
) -> None:
    assert await _rodar(texto, resultados, *textos) == SaidaProcessada(texto=texto)


async def test_mensagem_pronta_de_ferramenta_nao_mexe() -> None:
    ficha = "Confere seu pedido:\n\niPhone 15 Pro Max 256GB.\n\nEstá tudo certo?"
    pronta = {
        "nome": "calcular_proposta",
        "entrada": {},
        "saida": {"bloqueado": False, "mensagem_ao_cliente": ficha},
        "erro": False,
    }
    assert await _rodar(ficha, [_preco(), pronta]) == SaidaProcessada(texto=ficha)


async def test_frase_com_outro_valor_sai() -> None:
    """Valor inventado pela IA nao fica ao lado do valor da ferramenta."""
    saida = await _rodar("Sai por R$ 5.000,00 hoje. Vai dar um usado?", [_preco()])
    assert saida.texto == TEXTO_PRONTO


# --- estimativa da troca (spec 010, T4) ---

PRONTO_ESTIMATIVA = (
    "Pela nossa tabela, o seu iPhone 13 128GB pode valer até *R$ 2.000,00*, se estiver sem "
    "detalhes. Essa é uma pré-análise: o valor final é confirmado na loja. "
    "A tela dele está trincada ou com algum dano?"
)


def _usado(**mudancas: Any) -> dict[str, Any]:
    estimativa = {
        "tipo": "ate",
        "valor": "R$ 2.000,00",
        "diferenca": None,
        "texto_pronto": PRONTO_ESTIMATIVA,
    }
    estimativa.update(mudancas)
    return {
        "nome": "registrar_usado",
        "entrada": {"tem_troca": True, "modelo": "iPhone 13", "capacidade": "128GB"},
        "saida": {"status": "ok", "estimativa_troca": estimativa},
        "erro": False,
    }


async def test_garante_estimativa_da_troca_no_texto() -> None:
    """O cliente deu o usado e a IA respondeu sem o valor da troca: entra o texto da ferramenta."""
    resposta = (
        f"{ABERTURA} Anotei o seu iPhone 13 de 128 GB. A tela dele está trincada ou com algum dano?"
    )
    saida = await _rodar(resposta, [_usado()], "tenho um iphone 13 128gb pra dar na troca")
    assert saida.texto == f"{ABERTURA} {PRONTO_ESTIMATIVA}"
    assert saida.eventos[0][0] == "estimativa_troca_acrescentada"


async def test_estimativa_ja_no_texto_nao_mexe() -> None:
    texto = "O seu iPhone 13 vale até R$ 2.000,00. A tela dele está trincada?"
    assert await _rodar(texto, [_usado()], "troca") == SaidaProcessada(texto=texto)


async def test_estimativa_sem_texto_pronto_ou_com_erro_nao_mexe() -> None:
    texto = "Anotei. A tela dele está trincada?"
    sem_pronto = _usado(texto_pronto="")
    assert await _rodar(texto, [sem_pronto], "troca") == SaidaProcessada(texto=texto)
    assert await _rodar(texto, [{**_usado(), "erro": True}], "troca") == SaidaProcessada(
        texto=texto
    )
    sem_estimativa = {**_usado(), "saida": {"status": "ok"}}
    assert await _rodar(texto, [sem_estimativa], "troca") == SaidaProcessada(texto=texto)


async def test_preco_e_estimativa_no_mesmo_turno_saem_juntos_com_uma_pergunta() -> None:
    saida = await _rodar(
        "Anotei o seu usado. Qual a saúde da bateria?", [_preco(), _usado()], PEDIDO
    )
    assert "*R$ 6.499,00*" in saida.texto and "*R$ 2.000,00*" in saida.texto
    assert saida.texto.count("?") == 1
    assert saida.texto.endswith("A tela dele está trincada ou com algum dano?")
    assert saida.texto.index("R$ 6.499,00") < saida.texto.index("R$ 2.000,00")
    assert "Para quando você pensa em comprar?" not in saida.texto
