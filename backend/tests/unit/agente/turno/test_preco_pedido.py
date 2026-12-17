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
# o `texto_pronto` sem a pergunta final: a pergunta do turno e a da IA (spec 052), nao a colada
CORPO = TEXTO_PRONTO.removesuffix(" Para quando você pensa em comprar?")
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
    """Spec 054 (rede minima): o codigo so acrescenta a frase do valor, antes da pergunta da IA,
    sem a pergunta que vinha no `texto_pronto`; nenhuma frase da IA sai nem muda de lugar."""
    saida = await _rodar(RESPOSTA_DA_IA, [_preco()])
    ate_a_pergunta, pergunta = RESPOSTA_DA_IA.rsplit(" Você vai", 1)
    assert saida.texto == f"{ate_a_pergunta} {CORPO} Você vai{pergunta}"
    assert "*R$ 6.499,00*" in saida.texto
    assert "Para quando você pensa em comprar?" not in saida.texto
    assert saida.texto.count("?") == 1
    assert saida.eventos == (
        ("saida_corrigida", {"tipo": "preco_acrescentado", "sku": "IP15PM-256-SEMI-AZUL"}),
    )


async def test_cumprimento_com_pergunta_fica_na_abertura() -> None:
    """Revisao 1 do PR #208: "Oi, tudo certo?" era descartado como pergunta da IA."""
    abertura = "Oi, tudo certo? Sou Lucas, especialista da Loja Demo Celulares."
    saida = await _rodar(
        f"{abertura} O iPhone 15 Pro Max está entre as últimas unidades. "
        "Você vai dar um usado na troca?",
        [_preco()],
    )
    assert saida.texto == (
        f"{abertura} O iPhone 15 Pro Max está entre as últimas unidades. "
        f"{CORPO} Você vai dar um usado na troca?"
    )


async def test_resposta_sem_abertura_fica_so_com_o_texto_pronto() -> None:
    saida = await _rodar("O iPhone 15 Pro Max é top. Você vai dar um usado na troca?", [_preco()])
    assert saida.texto == f"O iPhone 15 Pro Max é top. {CORPO} Você vai dar um usado na troca?"


async def test_todas_as_frases_da_ia_ficam_na_mesma_ordem_e_so_a_do_valor_entra() -> None:
    """Spec 054: a rede minima nao tira frase que cita o aparelho nem reordena a abertura."""
    saida = await _rodar(RESPOSTA_DA_IA, [_preco()])
    sem_o_valor = saida.texto.replace(f" {CORPO}", "", 1)
    assert sem_o_valor == RESPOSTA_DA_IA
    assert "O *iPhone 15 Pro Max seminovo de 256 GB*" in saida.texto


async def test_a_ia_perguntou_a_data_e_o_codigo_cola_o_preco_a_pergunta_continua() -> None:
    """Spec 052 (criterio de aceite): a pergunta da IA (aqui, a data) nao e descartada ao colar."""
    saida = await _rodar("Anotei! Para quando você pensa em comprar?", [_preco()])
    assert saida.texto == f"Anotei! {CORPO} Para quando você pensa em comprar?"
    assert saida.texto.count("?") == 1


async def test_sem_pergunta_da_ia_o_texto_pronto_vai_inteiro() -> None:
    """Sem pergunta da IA, nada muda: o `texto_pronto` segue como a ferramenta devolveu."""
    saida = await _rodar("Boa escolha, esse modelo é muito pedido.", [_preco()])
    assert saida.texto == f"Boa escolha, esse modelo é muito pedido. {TEXTO_PRONTO}"


PRECO_NOVO = (
    "O iPhone 15 128GB novo, na cor rosa, sai por *R$ 5.499,00* à vista no Pix, e parcelamos em "
    "até 18x de R$ 356,34 no cartão. Você prefere pagar à vista ou quer que eu faça uma simulação?"
)
CORPO_NOVO = PRECO_NOVO.removesuffix(
    " Você prefere pagar à vista ou quer que eu faça uma simulação?"
)


async def test_preco_entra_se_a_ia_nao_trouxe_o_valor() -> None:
    """Spec 037: o `dois_precos` saiu; o gancho cola o `texto_pronto` do `preco` da condicao
    escolhida."""
    r = _preco(texto_pronto=PRECO_NOVO, sku=None)
    saida = await _rodar("Qual a capacidade que você quer?", [r], "quanto custa o iphone 15?")
    assert saida.texto == f"{CORPO_NOVO} Qual a capacidade que você quer?"
    assert saida.eventos == (("saida_corrigida", {"tipo": "preco_acrescentado", "sku": None}),)


async def test_status_dois_precos_antigo_nao_entra_mais() -> None:
    r = _preco(status="dois_precos", texto_pronto=PRECO_NOVO, sku=None)
    saida = await _rodar("Qual a capacidade que você quer?", [r], "quanto custa o iphone 15?")
    assert saida.texto == "Qual a capacidade que você quer?"


async def test_preco_com_o_valor_ja_na_resposta_nao_cola() -> None:
    r = _preco(texto_pronto=PRECO_NOVO, sku=None)
    resposta = "O novo sai por R$ 5.499,00 à vista. Você tem algum aparelho para dar na troca?"
    saida = await _rodar(resposta, [r], "quanto custa o iphone 15?")
    assert saida.texto == resposta


async def test_faixa_antiga_nao_entra_mais() -> None:
    faixa = "O iPhone 15 sai a partir de *R$ 4.199,00* à vista no Pix. Qual a capacidade?"
    r = _preco(status="faixa", texto_pronto=faixa, sku=None)
    saida = await _rodar("Qual a capacidade que você quer?", [r], "quanto custa o iphone 15?")
    assert saida.texto == "Qual a capacidade que você quer?"


async def test_pedir_cor_nao_entra() -> None:
    r = _preco(status="pedir_cor", texto_pronto="Temos:\n- Preto\n- Rosa\nQual cor?", sku=None)
    saida = await _rodar("Qual cor você quer?", [r], "quanto custa o iphone 15?")
    assert saida.texto == "Qual cor você quer?"


async def test_usa_o_ultimo_consultar_preco_sem_erro() -> None:
    velho = _preco(texto_pronto="O iPhone antigo sai por *R$ 1,00* à vista.")
    erro = {"nome": "consultar_preco", "entrada": {}, "saida": {"erro": "x"}, "erro": True}
    saida = await _rodar("Posso ajudar?", [velho, _preco(), erro])
    assert saida.texto == f"{CORPO} Posso ajudar?"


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
    saida = await _rodar(texto, resultados, *textos)
    assert saida.texto == texto and saida.eventos == ()
    # bloqueado com o preco pedido: o texto fica, mas a pendencia liga (revisao do PR #433)
    esperado = caso == "preco_nao_liberado"
    assert (saida.estado is not None and saida.estado.preco_pendente) is esperado


async def test_mensagem_pronta_de_ferramenta_nao_mexe() -> None:
    ficha = "Confere seu pedido:\n\niPhone 15 Pro Max 256GB.\n\nEstá tudo certo?"
    pronta = {
        "nome": "calcular_proposta",
        "entrada": {},
        "saida": {"bloqueado": False, "mensagem_ao_cliente": ficha},
        "erro": False,
    }
    assert await _rodar(ficha, [_preco(), pronta]) == SaidaProcessada(texto=ficha)


async def test_frase_com_outro_valor_nao_e_cortada() -> None:
    """Spec 054: o codigo nao corta mais nada do texto da IA; a conferencia do valor e da
    `validacao_saida`, fora deste gancho."""
    saida = await _rodar("Sai por R$ 5.000,00 hoje. Vai dar um usado?", [_preco()])
    assert saida.texto == f"Sai por R$ 5.000,00 hoje. {CORPO} Vai dar um usado?"


# --- estimativa da troca (spec 010, T4; spec 015, T3) ---

PRONTO_ESTIMATIVA = (
    "Pela nossa tabela, o seu iPhone 13 128GB sai por cerca de *R$ 2.000,00*. Essa é uma "
    "pré-análise: o valor final é confirmado na loja, com o aparelho em mãos. "
    "Quando você pretende fazer a compra?"
)
ABERTA = {
    "maximo_sem_avarias": "R$ 2.000,00",
    "instrucao": "Não diga este valor; use só se o cliente perguntar.",
}


def _usado(**mudancas: Any) -> dict[str, Any]:
    estimativa = {
        "tipo": "estimado",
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


def _usado_aberto() -> dict[str, Any]:
    return {
        "nome": "registrar_usado",
        "entrada": {"tem_troca": True, "modelo": "iPhone 11", "capacidade": "256GB"},
        "saida": {"status": "ok", "estimativa_troca": dict(ABERTA)},
        "erro": False,
    }


async def test_garante_a_estimativa_final_da_troca_e_marca_como_dita() -> None:
    """Fim da avaliacao: a IA respondeu sem o valor da troca, entra o texto da ferramenta."""
    resposta = f"{ABERTURA} Anotei a bateria. Quando você pretende fazer a compra?"
    saida = await _rodar(resposta, [_usado()], "bateria em 90%")
    corpo = PRONTO_ESTIMATIVA.removesuffix(" Quando você pretende fazer a compra?")
    assert saida.texto == (
        f"{ABERTURA} Anotei a bateria. {corpo} Quando você pretende fazer a compra?"
    )
    assert saida.eventos[0][0] == "estimativa_troca_acrescentada"
    assert saida.estado is not None and saida.estado.estimativa_troca_dita is True


async def test_estimativa_ja_no_texto_nao_mexe_no_texto_mas_marca_como_dita() -> None:
    texto = "O seu iPhone 13 vale cerca de R$ 2.000,00. Quando você pretende comprar?"
    saida = await _rodar(texto, [_usado()], "bateria em 90%")
    assert saida.texto == texto and saida.eventos == ()
    assert saida.estado is not None and saida.estado.estimativa_troca_dita is True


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
    assert saida.texto.endswith("Qual a saúde da bateria?")  # a pergunta e a da IA (spec 052)
    assert saida.texto.index("R$ 6.499,00") < saida.texto.index("R$ 2.000,00")
    assert saida.texto.startswith("Anotei o seu usado. ")
    assert "Para quando você pensa em comprar?" not in saida.texto
    assert "Quando você pretende fazer a compra?" not in saida.texto


# --- caso real de 2026-12-07: as respostas 14 a 20 repetiam a estimativa -------------------

# respostas reais da IA (transcricao do caso, sem dado de cliente), como entrada do gancho
RESPOSTAS_REAIS_DA_IA = {
    14: (
        "Pela tabela, seu iPhone 11 256GB vale até R$ 1.050,00 se estiver sem detalhes. É só uma "
        "pré-análise, a loja confirma o valor com o aparelho em mãos. Com a troca, o iPhone 16 "
        "Pro Max 256GB novo fica a partir de R$ 3.950,00 no Pix ou 18x a partir de R$ 255,96 no "
        "cartão. A tela dele está trincada ou com algum dano?"
    ),
    16: (
        "Beleza, a tela tá sem danos. Pela tabela, seu iPhone 11 256GB vale até R$ 1.050,00 se "
        "estiver sem detalhes, como pré-análise, e a loja confirma com o aparelho em mãos. Com a "
        "troca, o iPhone 16 Pro Max 256GB novo fica a partir de R$ 3.950,00 no Pix ou 18x a "
        "partir de R$ 255,96 no cartão. O vidro traseiro tá trincado ou danificado?"
    ),
    20: (
        "A carcaça também tá sem marcas ou amassados. Pela tabela, seu iPhone 11 256GB vale até "
        "R$ 1.050,00 se estiver sem detalhes, como pré-análise, e a loja confirma com o "
        "aparelho em mãos. Com a troca, o iPhone 16 Pro Max 256GB novo fica a partir de "
        "R$ 3.950,00 no Pix ou 18x a partir de R$ 255,96 no cartão. Qual a saúde da bateria dele "
        "em Ajustes > Bateria > Saúde da Bateria?"
    ),
}


@pytest.mark.parametrize("n", sorted(RESPOSTAS_REAIS_DA_IA))
async def test_caso_real_2026_12_07_avaliacao_aberta_nao_cola_nada(n: int) -> None:
    """Caso de 2026-12-07 (simulador, loja demo): do "256gb" a carcaca, `registrar_usado`
    devolvia o `texto_pronto` e o gancho o colava a cada resposta. Agora a avaliacao aberta so
    traz o maximo sem avarias, sem `texto_pronto`: o gancho nao acrescenta nada, e o estado nao
    marca a estimativa como dita."""
    resposta = RESPOSTAS_REAIS_DA_IA[n]
    saida = await _rodar(resposta, [_usado_aberto()], "Nao")
    assert saida == SaidaProcessada(texto=resposta)
    assert saida.estado is None


async def test_caso_real_2026_12_07_sem_valor_da_ia_nada_e_colado() -> None:
    """Mesmo quando a IA responde so a pergunta (sem valor), a avaliacao aberta fica sem valor."""
    resposta = "Beleza, a tela tá sem danos. O vidro traseiro tá trincado ou danificado?"
    saida = await _rodar(resposta, [_usado_aberto()], "Nao")
    assert saida.texto == resposta
    assert "R$" not in saida.texto


# --- verificador `falta` (spec 017, T3): o que faltou, para a IA reescrever ---


async def _falta(texto: str, resultados: list[dict[str, Any]], *textos: str) -> str | None:
    return await preco_pedido.falta(_ctx(*textos), EstadoAtendimento(), texto, resultados)


async def test_falta_o_valor_pedido_devolve_a_nota_com_o_texto_pronto() -> None:
    nota = await _falta(RESPOSTA_DA_IA, [_preco()])
    assert nota is not None
    assert "R$ 6.499,00" in nota
    assert TEXTO_PRONTO in nota


async def test_falta_none_com_o_valor_no_texto() -> None:
    texto = "Sai por *R$ 6.499,00* no Pix. Você vai dar um usado na troca?"
    assert await _falta(texto, [_preco()]) is None


async def test_falta_a_estimativa_da_troca() -> None:
    nota = await _falta("Anotei a bateria. Quando pretende comprar?", [_usado()], "bateria em 90%")
    assert nota is not None and "R$ 2.000,00" in nota


async def test_falta_com_preco_e_estimativa_cita_so_o_que_nao_veio() -> None:
    texto = "Sai por *R$ 6.499,00* no Pix. Você vai dar um usado na troca?"
    nota = await _falta(texto, [_preco(), _usado()])
    assert nota is not None and "R$ 2.000,00" in nota and "6.499" not in nota


@pytest.mark.parametrize(
    ("caso", "texto", "resultados", "textos"),
    [
        ("preco_nao_liberado", RESPOSTA_DA_IA, [_preco(status="bloqueado")], ()),
        ("sem_consultar_preco", RESPOSTA_DA_IA, [], ()),
        ("erro_na_ferramenta", RESPOSTA_DA_IA, [{**_preco(), "erro": True}], ()),
        ("cliente_nao_pediu_preco", RESPOSTA_DA_IA, [_preco()], ("Oi, tudo bem?",)),
        ("texto_vazio", "  ", [_preco()], ()),
        ("avaliacao_aberta", "Anotei. Qual a bateria?", [_usado_aberto()], ()),
    ],
)
async def test_falta_none_quando_o_gancho_nao_age(
    caso: str, texto: str, resultados: list[dict[str, Any]], textos: tuple[str, ...]
) -> None:
    assert await _falta(texto, resultados, *textos) is None


async def test_falta_none_com_mensagem_pronta_de_ferramenta() -> None:
    ficha = "Confere seu pedido:\n\niPhone 15 Pro Max 256GB.\n\nEstá tudo certo?"
    pronta = {
        "nome": "calcular_proposta",
        "entrada": {},
        "saida": {"bloqueado": False, "mensagem_ao_cliente": ficha},
        "erro": False,
    }
    assert await _falta(ficha, [_preco(), pronta]) is None


async def test_cola_grava_saida_corrigida_preco_acrescentado() -> None:
    saida = await _rodar(RESPOSTA_DA_IA, [_preco()])
    assert saida.eventos == (
        ("saida_corrigida", {"tipo": "preco_acrescentado", "sku": "IP15PM-256-SEMI-AZUL"}),
    )


# --- caso real de 2026-12-11: o preco pedido nao se perde (spec 026) ------------------------

# A cliente pediu o valor de dois iPhone 15 ("Ai, rosa e minha cor! Quanto fica cada um?"), a
# `consultar_preco` bloqueou por falta da data da compra e a IA perguntou a data. No turno seguinte
# ela respondeu so "Queria ainda essa semana se possivel": sem novo "quanto fica?" o pedido se
# perdia e a IA elogiou de novo a cor e a capacidade e perguntou da troca, sem passar o valor.
RESPOSTA_REAL_DA_IA_2026_12_11 = (
    "A cor rosa e os 256GB são uma ótima combinação para guardar muitas fotos e vídeos. "
    "Você vai dar um aparelho usado na troca?"
)
SO_A_DATA = "Queria ainda essa semana se possível"
PENDENTE = EstadoAtendimento(preco_pendente=True)


def _preco_novo() -> dict[str, Any]:
    return _preco(texto_pronto=PRECO_NOVO, sku=None)


async def _rodar_pendente(
    texto: str, resultados: list[dict[str, Any]], estado: EstadoAtendimento = PENDENTE
) -> SaidaProcessada:
    return await preco_pedido.processar(_ctx(SO_A_DATA), estado, texto, resultados)


async def test_regressao_2026_12_11_pendencia_cola_o_preco_e_apaga() -> None:
    saida = await _rodar_pendente(RESPOSTA_REAL_DA_IA_2026_12_11, [_preco_novo()])
    assert CORPO_NOVO in saida.texto
    assert saida.texto.endswith("Você vai dar um aparelho usado na troca?")
    assert "simulação?" not in saida.texto  # so a pergunta da IA (spec 052)
    assert saida.estado is not None and saida.estado.preco_pendente is False


async def test_pendencia_com_o_valor_ja_no_texto_apaga_sem_colar() -> None:
    resposta = "Essa semana dá. O novo sai por R$ 5.499,00 à vista. Qual a bateria do seu usado?"
    saida = await _rodar_pendente(resposta, [_preco_novo()])
    assert saida.texto == resposta
    assert saida.estado is not None and saida.estado.preco_pendente is False


async def test_preco_simples_tambem_apaga_a_pendencia() -> None:
    saida = await _rodar_pendente(RESPOSTA_REAL_DA_IA_2026_12_11, [_preco()])
    assert CORPO in saida.texto
    assert saida.estado is not None and saida.estado.preco_pendente is False


@pytest.mark.parametrize(
    "resultado",
    [
        _preco(status="bloqueado", texto_pronto="", sku=None),
        _preco(status="pedir_cor", texto_pronto="Temos:\n- Preto\n- Rosa\nQual cor?", sku=None),
    ],
)
async def test_bloqueado_ou_pedir_cor_mantem_a_pendencia(resultado: dict[str, Any]) -> None:
    saida = await _rodar_pendente("Qual a data da compra?", [resultado])
    assert saida.texto == "Qual a data da compra?"
    assert saida.estado is None or saida.estado.preco_pendente is True


async def test_sem_a_ferramenta_a_pendencia_fica() -> None:
    saida = await _rodar_pendente(RESPOSTA_REAL_DA_IA_2026_12_11, [])
    assert saida.estado is None or saida.estado.preco_pendente is True


async def test_pendencia_apagada_com_estimativa_no_mesmo_turno_guarda_os_dois() -> None:
    saida = await _rodar_pendente("Anotei. Qual a saúde da bateria?", [_preco_novo(), _usado()])
    assert saida.estado is not None
    assert saida.estado.preco_pendente is False
    assert saida.estado.estimativa_troca_dita is True


async def test_falta_pendencia_sem_consultar_preco_manda_chamar_a_ferramenta() -> None:
    nota = await preco_pedido.falta(_ctx(SO_A_DATA), PENDENTE, RESPOSTA_REAL_DA_IA_2026_12_11, [])
    assert nota is not None
    assert "consultar_preco" in nota and "texto_pronto" in nota


async def test_falta_pendencia_com_a_ferramenta_chamada_nao_cobra_a_chamada() -> None:
    # bloqueado/pedir_cor: a IA seguiu a ferramenta (pergunta ou lista de cores)
    bloqueado = _preco(status="bloqueado", texto_pronto="", sku=None)
    assert await preco_pedido.falta(_ctx(SO_A_DATA), PENDENTE, "Qual a data?", [bloqueado]) is None


async def test_falta_com_preco_na_ferramenta_e_fora_do_texto_cobra_o_valor_pela_pendencia() -> None:
    nota = await preco_pedido.falta(
        _ctx(SO_A_DATA), PENDENTE, RESPOSTA_REAL_DA_IA_2026_12_11, [_preco_novo()]
    )
    assert nota is not None and PRECO_NOVO in nota


async def test_falta_sem_pendencia_e_sem_pedido_nao_cobra() -> None:
    assert (
        await preco_pedido.falta(
            _ctx(SO_A_DATA), EstadoAtendimento(), RESPOSTA_REAL_DA_IA_2026_12_11, []
        )
        is None
    )


async def test_falta_pedido_do_proprio_turno_sem_ferramenta_fica_so_com_a_nota_de_entrada() -> None:
    """O pedido novo ja recebe a nota de entrada; a cobranca da ferramenta e so para a pendencia
    que vem de um turno anterior (evita reescrita a cada "quanto custa o frete?")."""
    assert (
        await preco_pedido.falta(_ctx(PEDIDO), PENDENTE, RESPOSTA_REAL_DA_IA_2026_12_11, []) is None
    )


async def test_falta_mensagem_pronta_nao_cobra() -> None:
    ficha = "Confere seu pedido:\n\niPhone 15 Pro Max 256GB.\n\nEstá tudo certo?"
    pronta = {
        "nome": "calcular_proposta",
        "entrada": {},
        "saida": {"bloqueado": False, "mensagem_ao_cliente": ficha},
        "erro": False,
    }
    assert await preco_pedido.falta(_ctx(SO_A_DATA), PENDENTE, ficha, [pronta]) is None


async def test_bloqueado_com_pedido_no_turno_liga_a_pendencia() -> None:
    """Revisao do PR #433: a pendencia so liga quando a `consultar_preco` do turno bloqueia ou
    pede a cor, com o cliente pedindo o preco."""
    bloqueado = _preco(status="bloqueado", texto_pronto="", sku=None)
    saida = await preco_pedido.processar(
        _ctx(PEDIDO), EstadoAtendimento(), "Para quando é a compra?", [bloqueado]
    )
    assert saida.estado is not None and saida.estado.preco_pendente is True


async def test_pedido_sem_consultar_preco_nao_liga_a_pendencia() -> None:
    saida = await preco_pedido.processar(
        _ctx("qual o valor do frete?"), EstadoAtendimento(), "A entrega é grátis.", []
    )
    assert saida.estado is None or saida.estado.preco_pendente is False


async def test_ficha_da_proposta_apaga_a_pendencia() -> None:
    """Revisao do PR #433: a ficha (`calcular_proposta`) ja traz o valor; a pendencia acaba."""
    ficha = {
        "nome": "calcular_proposta",
        "entrada": {},
        "saida": {"mensagem_ao_cliente": "Ficha: total R$ 5.000,00"},
        "erro": False,
    }
    saida = await _rodar_pendente("Ficha: total R$ 5.000,00", [ficha])
    assert saida.estado is not None and saida.estado.preco_pendente is False
