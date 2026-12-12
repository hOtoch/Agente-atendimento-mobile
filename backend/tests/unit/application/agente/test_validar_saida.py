"""`validar_saida`: a ultima barreira antes do cliente (campo vazio, erro, chave Pix).

Spec 017: a frase ruim e APAGADA; a frase fixa so entra se o texto ficar vazio. O codigo nao cola
mais a lista de opcoes (estilo e da IA)."""

from __future__ import annotations

import pytest

from app.application.agente.texto_resposta import (
    CHAVE_PIX,
    FALHA_TECNICA,
    FRASE_FALHA,
    FRASE_NEUTRA,
    FRASE_PIX_NEUTRA,
    PROMESSA,
    SEM_PONTO_E_VIRGULA,
    TERMO_PROIBIDO,
    ContextoSaida,
    tem_campo_vazio_no_texto,
    validar_saida,
)

CHAVE = "pix@lojademo.exemplo"
FECHAMENTO = (
    "Fechado! 🎉 Resumo do seu pedido: iPhone 16 128GB.\n\n"
    f"Para pagar no Pix:\nChave: {CHAVE}\nFavorecido: Loja Demo\n\n"
    "Obrigado pela preferência!"
)


# --- termos proibidos ----------------------------------------------------------------------


@pytest.mark.parametrize(
    "texto",
    [
        "Esse aparelho não tem percentual cadastrado.",
        "A bateria está sem percentual cadastrado.",
        "O horário não está cadastrado.",
        "A loja não cadastrou os horários.",
        "A bateria é null.",
        "O valor veio None.",
        "O campo ficou undefined.",
        "Ocorreu um erro interno, tente de novo.",
        "Deu erro no cálculo.",
        "Chamei a calcular_proposta e voltou vazio.",
        "O JSON veio vazio.",
        "O sistema informou que não achou.",
        "Falhou com ValueError agora.",
    ],
)
def test_frase_com_termo_proibido_e_trocada_pela_neutra(texto: str) -> None:
    r = validar_saida(texto)
    assert r.texto == FRASE_NEUTRA
    assert r.correcoes == (TERMO_PROIBIDO,)


def test_so_a_frase_ruim_e_apagada_e_o_resto_fica() -> None:
    r = validar_saida(
        "Temos o *iPhone 16* em preto. A bateria não tem percentual cadastrado.\n\n"
        "Outra linha normal. Quer fechar?"
    )
    assert r.texto == "Temos o *iPhone 16* em preto.\n\nOutra linha normal. Quer fechar?"
    assert r.correcoes == (TERMO_PROIBIDO,)


def test_frases_ruins_seguidas_somem_sem_frase_fixa() -> None:
    r = validar_saida("Sem percentual cadastrado. O JSON veio vazio. Posso ajudar em algo?")
    assert r.texto == "Posso ajudar em algo?"


def test_apaga_frase_proibida_caso_2026_12_08() -> None:
    """Caso real de 2026-12-08 (anonimizado): a IA ja tinha dito que o vendedor confirma a bateria
    e a frase "sem percentual cadastrado" foi trocada pela frase fixa, que duplicava a ideia
    ("O vendedor confirma esse detalhe na loja."). Agora a frase some e nada a substitui."""
    entrada = (
        "Tem sim: achei o iPhone 15 Plus azul, mas a saúde da bateria precisa ser confirmada "
        "pelo vendedor na loja. Esse aparelho está sem percentual cadastrado. "
        "Qual dessas opções você prefere?"
    )
    r = validar_saida(entrada)
    assert r.texto == (
        "Tem sim: achei o iPhone 15 Plus azul, mas a saúde da bateria precisa ser confirmada "
        "pelo vendedor na loja. Qual dessas opções você prefere?"
    )
    assert FRASE_NEUTRA not in r.texto
    assert r.correcoes == (TERMO_PROIBIDO,)


def test_linha_inteira_ruim_some_sem_deixar_linha_em_branco_a_mais() -> None:
    r = validar_saida("Temos o preto.\n\nA bateria está sem percentual cadastrado.\n\nQuer ver?")
    assert r.texto == "Temos o preto.\n\nQuer ver?"


def test_frase_fixa_so_se_vazio() -> None:
    # termo proibido
    r = validar_saida("O JSON veio vazio.")
    assert r.texto == FRASE_NEUTRA and r.correcoes == (TERMO_PROIBIDO,)
    # falha tecnica
    r = validar_saida("O sistema caiu aqui.")
    assert r.texto == FRASE_FALHA and r.correcoes == (FALHA_TECNICA,)
    # Pix
    r = validar_saida("Chave Pix: 12.345.678/0001-99")
    assert r.texto == FRASE_PIX_NEUTRA and r.correcoes == (CHAVE_PIX,)
    # com outra frase sobrando, nenhuma frase fixa
    for ruim in ("O JSON veio vazio.", "O sistema caiu aqui.", "Chave Pix: 12.345.678/0001-99."):
        r = validar_saida(f"{ruim} Quer ver outro?")
        assert r.texto == "Quer ver outro?"
        assert not {FRASE_NEUTRA, FRASE_FALHA, FRASE_PIX_NEUTRA} & {r.texto}


@pytest.mark.parametrize(
    "texto",
    [
        "O iPhone 15 custa R$ 4.199,00 no Pix.",
        "Não temos esse modelo no momento.",
        "O vendedor confirma a bateria na loja.",
        "Segue o *iPhone 16* em *preto*, tudo certo?",
        "Nenhum desconto por enquanto.",
        "Escreva para contato_loja@exemplo.com se quiser.",
        "Quando você pretende fazer a compra?",
        "Anonimato é importante e nada é nulo aqui.",
        "Cadastrado com sucesso no seu nome.",
    ],
)
def test_texto_normal_nao_muda(texto: str) -> None:
    r = validar_saida(texto)
    assert r.texto == texto
    assert r.correcoes == ()


def test_negrito_do_whatsapp_e_preservado() -> None:
    texto = "*iPhone 16* - *128GB*"
    assert validar_saida(texto).texto == texto


def test_detector_de_campo_vazio_para_a_varredura_das_ferramentas() -> None:
    assert tem_campo_vazio_no_texto("Há 1 seminovo sem bateria cadastrada.")
    assert tem_campo_vazio_no_texto("A loja não cadastrou chave Pix.")
    assert not tem_campo_vazio_no_texto("Chame calcular_proposta e envie a ficha.")


# --- o codigo nao cola lista de opcoes (spec 017) ---------------------------------------------


def test_nao_cola_lista_caso_2026_12_08() -> None:
    """Caso real de 2026-12-08 (anonimizado): a IA escreveu "Qual dessas opções você prefere?" sem
    listar; o codigo colava duas linhas "* 128GB Pink ..." no topo. Estilo e da IA: nada colado."""
    texto = (
        "Boa escolha! A cor blue é muito bonita. Tem sim: achei o iPhone 15 Plus azul.\n"
        "Qual dessas opções você prefere?"
    )
    r = validar_saida(texto)
    assert r.texto == texto
    assert r.correcoes == ()


# --- chave Pix ------------------------------------------------------------------------------


def test_chave_conhecida_fora_do_fechamento_e_removida() -> None:
    ctx = ContextoSaida(chaves_pix=(CHAVE,))
    r = validar_saida(f"Pode pagar na minha chave {CHAVE} agora mesmo. Combinado?", ctx)
    assert CHAVE not in r.texto
    assert r.texto == "Combinado?"
    assert r.correcoes == (CHAVE_PIX,)


def test_chave_com_formato_diferente_tambem_e_achada() -> None:
    ctx = ContextoSaida(chaves_pix=("12345678000199",))
    r = validar_saida("Chave Pix: 12.345.678/0001-99", ctx)
    assert r.texto == FRASE_PIX_NEUTRA


def test_chave_desconhecida_com_cara_de_chave_e_removida() -> None:
    r = validar_saida("Faça o Pix para joao@email.com e me avise.")
    assert "joao@email.com" not in r.texto
    assert r.correcoes == (CHAVE_PIX,)


def test_linhas_chave_e_favorecido_somem() -> None:
    r = validar_saida("Para pagar no Pix:\nChave: 11999998888\nFavorecido: Fulano de Tal")
    assert r.texto == "Para pagar no Pix:"
    assert "11999998888" not in r.texto


def test_fechamento_mantem_a_chave() -> None:
    ctx = ContextoSaida(chaves_pix=(CHAVE,), fechamento=FECHAMENTO)
    r = validar_saida(FECHAMENTO, ctx)
    assert r.texto == FECHAMENTO
    assert r.correcoes == ()


def test_email_sem_falar_de_pix_nao_e_tocado() -> None:
    texto = "Fale com a gente em contato@loja.com para dúvidas."
    assert validar_saida(texto).texto == texto


def test_varias_correcoes_na_mesma_saida() -> None:
    ctx = ContextoSaida(chaves_pix=(CHAVE,))
    r = validar_saida(f"O JSON veio vazio. Chave Pix: {CHAVE}\nQual delas você prefere?", ctx)
    assert r.correcoes == (TERMO_PROIBIDO, CHAVE_PIX)
    assert r.texto == "Qual delas você prefere?"


def test_pergunta_no_meio_fica_onde_a_ia_pos_e_nao_gera_correcao() -> None:
    texto = "Qual é a saúde da bateria? Você encontra em Ajustes > Bateria."
    r = validar_saida(texto)
    assert r.texto == texto
    assert r.correcoes == ()


# --- sem ponto e virgula (pedido do dono, 2026-12-01) ---------------------------------------


@pytest.mark.parametrize(
    ("texto", "esperado"),
    [
        (
            "Temos o 128GB novo; o 256GB está entre as últimas unidades. Qual você prefere?",
            "Temos o 128GB novo. O 256GB está entre as últimas unidades. Qual você prefere?",
        ),
        (
            "A cor é linda; você vai dar um usado na troca?",
            "A cor é linda. Você vai dar um usado na troca?",
        ),
        ("Sem ponto e vírgula aqui. Tudo certo?", "Sem ponto e vírgula aqui. Tudo certo?"),
        (
            "Fica *R$ 4.699,00*;\nqual a forma de pagamento?",
            "Fica *R$ 4.699,00*.\nQual a forma de pagamento?",
        ),
    ],
)
def test_ponto_e_virgula_vira_ponto_final(texto: str, esperado: str) -> None:
    v = validar_saida(texto)
    assert v.texto == esperado
    assert (SEM_PONTO_E_VIRGULA in v.correcoes) is (texto != esperado)


# --- falha tecnica (M21, #220): o cliente nao ouve falar de erro, consulta ou sistema ---------


@pytest.mark.parametrize(
    ("texto", "esperado"),
    [
        (
            "Opa, a consulta ao estoque apresentou um erro. Pode repetir a cor?",
            "Pode repetir a cor?",
        ),
        ("O sistema caiu aqui.", FRASE_FALHA),
        ("Deu problema na busca, desculpa.", FRASE_FALHA),
        ("Estamos com instabilidade no sistema.", FRASE_FALHA),
        ("A consulta deu erro agora.", FRASE_FALHA),
        ("Estamos com um problema técnico.", FRASE_FALHA),
        ("O sistema está fora do ar.", FRASE_FALHA),
        ("A ferramenta falhou na consulta.", FRASE_FALHA),
        ("O sistema travou. O sistema caiu de novo.", FRASE_FALHA),
        # #252 (spec 011, item 9): "indisponivel" e afins junto de estoque/consulta/sistema/busca
        ("Nosso estoque está indisponível agora.", FRASE_FALHA),
        ("A consulta ao estoque está indisponível no momento.", FRASE_FALHA),
        ("O estoque está fora do ar.", FRASE_FALHA),
        ("A busca ficou indisponível, desculpa.", FRASE_FALHA),
        ("Nosso sistema está com instabilidade.", FRASE_FALHA),
        ("O sistema está indisponível agora.", FRASE_FALHA),
    ],
)
def test_falha_tecnica_vira_frase_nossa(texto: str, esperado: str) -> None:
    r = validar_saida(texto)
    assert r.texto == esperado
    assert r.correcoes == (FALHA_TECNICA,)


def test_frase_de_falha_nao_e_a_neutra() -> None:
    assert FRASE_FALHA == "O vendedor confirma isso pra você."
    assert FRASE_FALHA != FRASE_NEUTRA


@pytest.mark.parametrize(
    "texto",
    [
        "O iPhone 16 vem com o sistema iOS 18.",
        "Ele chega sem erro nenhum na tela.",
        "O sistema de câmera é ótimo.",
        "Sem problema nenhum, eu te ajudo.",
        "Esse aparelho não tem problema de bateria.",
        "O sistema operacional é o iOS.",
        "A consulta não apresentou erro nenhum, tá tudo certo.",
        "Não tem problema no sistema iOS desse aparelho.",
        "Esse modelo está indisponível no estoque, mas tenho um parecido.",
        "O iPhone 15 Pro Max está indisponível no momento.",
        "O estoque desse modelo está indisponível.",
    ],
)
def test_sistema_ios_passa(texto: str) -> None:
    r = validar_saida(texto)
    assert r.texto == texto
    assert r.correcoes == ()


def test_erro_interno_continua_na_frase_neutra() -> None:
    r = validar_saida("Ocorreu um erro interno. A consulta ao estoque apresentou um erro.")
    assert r.texto == FRASE_NEUTRA  # tudo apagado: so entao a frase fixa
    assert set(r.correcoes) == {TERMO_PROIBIDO, FALHA_TECNICA}


# --- promessa sem dono (spec 029, T7): a IA nao promete retorno que ninguem cumpre -------------


@pytest.mark.parametrize(
    "promessa",
    [
        "Já te confirmo.",
        "Vou verificar e te retorno.",
        "Vou confirmar e te aviso.",
        "Te retorno em instantes.",
        "Vou verificar isso com o estoque e já te retorno.",
        "Só um instante que já te confirmo isso.",
        "Já te retorno.",
        "Em breve te aviso.",
        "Vou ver isso e já te falo.",
        "Vou olhar no estoque e te mando já.",
    ],
)
def test_promessa_sai_do_texto(promessa: str) -> None:
    r = validar_saida(f"Temos o iPhone 16 sim. {promessa} Quer ver as cores?")
    assert r.texto == "Temos o iPhone 16 sim. Quer ver as cores?"
    assert r.correcoes == (PROMESSA,)


def test_promessa_sozinha_vira_a_frase_do_vendedor() -> None:
    r = validar_saida("Vou verificar e te retorno.")
    assert r.texto == FRASE_FALHA == "O vendedor confirma isso pra você."
    assert r.correcoes == (PROMESSA,)


@pytest.mark.parametrize(
    "texto",
    [
        "O vendedor confirma isso pra você.",
        "Vou pedir pro vendedor confirmar isso pra você, ele já te chama.",
        "Pode confirmar a cor pra mim?",
        "Vou confirmar a ficha: iPhone 16 128GB.",
        "Te respondo aqui mesmo, é só falar.",
    ],
)
def test_promessa_nao_pega_frase_normal(texto: str) -> None:
    r = validar_saida(texto)
    assert r.texto == texto and r.correcoes == ()


@pytest.mark.parametrize(
    "texto",
    [
        "Claro! Já te mando o endereço: Rua A, 1, Centro.",
        "Já te falo: sai por R$ 4.000 à vista.",
        "Já te mando as fotos!",
        "Já te digo o valor: R$ 3.500.",
        "Te mando o link já.",
    ],
)
def test_entrega_com_mando_falo_digo_nao_e_promessa(texto: str) -> None:
    """Caso de 2026-12-12 (revisao do PR #461, SCRUM-153): "Já te falo: sai por R$ 4.000 à
    vista." virava "O vendedor confirma isso pra você." (o preço sumia) e "Claro! Já te mando o
    endereço: Rua A, 1, Centro." virava "Claro!". "Mando/falo/digo" entregam o conteúdo na
    mesma frase; só "retorno/aviso/confirmo/volto" prometem voltar depois."""
    r = validar_saida(texto)
    assert r.texto == texto and r.correcoes == ()
