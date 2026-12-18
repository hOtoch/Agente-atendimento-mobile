"""Lacuna entre colchetes ("[preco a vista]") nao chega ao cliente (spec 063, T1).

As conversas modelo do prompt usam colchetes para o que so as ferramentas trazem; se a IA copiar
o colchete literal, a validacao da saida apaga a frase e registra a correcao `lacuna`. A ficha de
confirmacao e a mensagem de fechamento da loja demo nao usam colchetes e passam intactas.
"""

from __future__ import annotations

import pytest

from app.application.agente.acordo import mensagem_fechamento
from app.application.agente.estado import EstadoAtendimento
from app.application.agente.texto_resposta import (
    FRASE_NEUTRA,
    LACUNA,
    ContextoSaida,
    validar_saida,
)
from app.domain.ficha import TipoPagamento
from tests.unit.application.agente.apoio_ferramentas import (
    COMPRA_HOJE_12X,
    INTERESSE_16,
    USADO_EXEMPLO,
    criar_ambiente,
)

VAZIO = EstadoAtendimento()


def test_frase_com_lacuna_e_apagada_e_o_resto_fica() -> None:
    r = validar_saida(
        "Ótima escolha, Rafael! Sai por [preço à vista] no Pix. Qual cor você prefere?"
    )
    assert r.texto == "Ótima escolha, Rafael! Qual cor você prefere?"
    assert r.correcoes == (LACUNA,)


def test_lacuna_so_com_fixa_se_o_texto_ficar_vazio() -> None:
    r = validar_saida("Sai por [preço à vista].")
    assert r.texto == FRASE_NEUTRA
    assert r.correcoes == (LACUNA,)


@pytest.mark.parametrize("lacuna", ["[garantia]", "[parcelas]", "[valor da parcela]", "[x]"])
def test_varias_lacunas(lacuna: str) -> None:
    r = validar_saida(f"Tudo certo. Tem {lacuna} de garantia.")
    assert r.texto == "Tudo certo."
    assert LACUNA in r.correcoes


def test_colchete_longo_ou_com_quebra_de_linha_nao_e_lacuna() -> None:
    longo = "[" + "a" * 41 + "]"
    assert validar_saida(f"Veja {longo} aqui.").correcoes == ()
    assert validar_saida("Veja [uma\nlinha] aqui.").correcoes == ()
    assert validar_saida("Veja [] aqui.").correcoes == ()


def test_texto_sem_colchetes_passa_intacto() -> None:
    r = validar_saida("Tem sim, Rafael! Qual capacidade você prefere?")
    assert r.texto == "Tem sim, Rafael! Qual capacidade você prefere?"
    assert r.correcoes == ()


def test_mensagem_de_fechamento_da_loja_demo_passa_intacta() -> None:
    acordo = {
        "aparelho": {
            "sku": "IP15-256-ROSA",
            "modelo": "iPhone 15",
            "capacidade": "256GB",
            "cor": "Rosa",
            "condicao": "novo",
        },
        "troca": {"status": "sem_troca", "aparelho_usado": "Sem aparelho na troca"},
        "forma_escolhida": {"rotulo": "Pix ou dinheiro à vista", "valor_a_vista": "R$ 3.100,00"},
        "pagamento": {"tipo": "pix", "parcelas": None, "bandeira": None, "entrada": None},
        "data_prevista": None,
        "informado": {
            "endereco": "Rua das Palmeiras, 123, Centro, Cidade Exemplo - UF, CEP 00000-000",
            "horarios": "seg: 09:00-18:00; sab: 09:00-14:00",
            "chave_pix": {
                "tipo": "email",
                "chave": "pix@lojademo.exemplo",
                "favorecido": "Loja Demo Celulares",
            },
        },
    }
    msg = mensagem_fechamento(acordo, TipoPagamento.PIX)
    assert "[" not in msg and "]" not in msg
    r = validar_saida(msg, ContextoSaida(fechamento=msg, chaves_pix=("pix@lojademo.exemplo",)))
    assert r.texto == msg
    assert r.correcoes == ()


async def test_ficha_de_confirmacao_da_loja_demo_passa_intacta() -> None:
    amb = await criar_ambiente()
    estado, _ = await amb.seq(
        VAZIO,
        ("registrar_interesse", INTERESSE_16),
        ("consultar_estoque", INTERESSE_16),
        ("registrar_usado", USADO_EXEMPLO),
        ("registrar_compra", COMPRA_HOJE_12X),
    )
    r = await amb.rodar("calcular_proposta", {}, estado)
    ficha = r.conteudo["mensagem_ao_cliente"]
    assert "[" not in ficha and "]" not in ficha
    saida = validar_saida(ficha)
    assert saida.texto == ficha
    assert saida.correcoes == ()
