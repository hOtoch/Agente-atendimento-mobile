"""`validar_saida`: a ultima barreira antes do cliente (campo vazio, erro, escolha, chave Pix)."""

from __future__ import annotations

import pytest

from app.application.agente.texto_resposta import (
    CHAVE_PIX,
    ESCOLHA_SEM_OPCOES,
    FALHA_TECNICA,
    FRASE_FALHA,
    FRASE_NEUTRA,
    FRASE_PIX_NEUTRA,
    PERGUNTA_NO_FIM,
    SEM_PONTO_E_VIRGULA,
    TERMO_PROIBIDO,
    ContextoSaida,
    Opcao,
    tem_campo_vazio_no_texto,
    validar_saida,
)

CHAVE = "pix@lojademo.exemplo"
FECHAMENTO = (
    "Fechado! 🎉 Resumo do seu pedido: iPhone 16 128GB.\n\n"
    f"Para pagar no Pix:\nChave: {CHAVE}\nFavorecido: Loja Demo\n\n"
    "Obrigado pela preferência!"
)

SEIS = tuple(
    Opcao(f"128GB {cor} (novo)", ("128GB", cor))
    for cor in ("Preto", "Branco", "Azul", "Rosa", "Verde", "Roxo")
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


def test_so_a_frase_ruim_e_trocada_e_o_resto_fica() -> None:
    r = validar_saida(
        "Temos o *iPhone 16* em preto. A bateria não tem percentual cadastrado.\n\n"
        "Outra linha normal. Quer fechar?"
    )
    assert r.texto == (
        f"Temos o *iPhone 16* em preto. {FRASE_NEUTRA}\n\nOutra linha normal. Quer fechar?"
    )


def test_frases_ruins_seguidas_viram_uma_neutra_so() -> None:
    r = validar_saida("Sem percentual cadastrado. O JSON veio vazio. Posso ajudar em algo?")
    assert r.texto == f"{FRASE_NEUTRA} Posso ajudar em algo?"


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


# --- escolha sem opcoes ----------------------------------------------------------------------


def test_qual_delas_sem_as_opcoes_recebe_a_lista_de_ate_3() -> None:
    r = validar_saida("Temos várias cores.\nQual delas você prefere?", ContextoSaida(opcoes=SEIS))
    assert r.correcoes == (ESCOLHA_SEM_OPCOES,)
    assert r.texto == (
        "Temos várias cores.\n\n• 128GB Preto (novo)\n• 128GB Branco (novo)\n"
        "• 128GB Azul (novo)\n\nQual delas você prefere?"
    )
    assert "Rosa" not in r.texto


@pytest.mark.parametrize(
    "pergunta",
    ["Qual prefere?", "Qual você quer?", "Qual cor você prefere?", "E qual dessas capacidades?"],
)
def test_variacoes_da_pergunta_de_escolha(pergunta: str) -> None:
    r = validar_saida(pergunta, ContextoSaida(opcoes=SEIS))
    assert r.correcoes == (ESCOLHA_SEM_OPCOES,)
    assert r.texto.endswith(pergunta)
    assert "• 128GB Preto (novo)" in r.texto


def test_escolha_com_as_opcoes_no_texto_nao_muda() -> None:
    texto = "Temos 128GB Preto, 128GB Branco e 128GB Azul. Qual delas você prefere?"
    assert validar_saida(texto, ContextoSaida(opcoes=SEIS)).texto == texto


def test_escolha_sem_opcoes_da_ferramenta_nao_muda() -> None:
    assert validar_saida("Qual delas você prefere?").texto == "Qual delas você prefere?"


def test_pergunta_que_nao_e_de_escolha_nao_ganha_lista() -> None:
    texto = "Quando você pretende fazer a compra?"
    assert validar_saida(texto, ContextoSaida(opcoes=SEIS)).texto == texto


def test_uma_opcao_so_nao_gera_lista() -> None:
    texto = "Qual delas você prefere?"
    assert validar_saida(texto, ContextoSaida(opcoes=SEIS[:1])).texto == texto


# --- chave Pix ------------------------------------------------------------------------------


def test_chave_conhecida_fora_do_fechamento_e_removida() -> None:
    ctx = ContextoSaida(chaves_pix=(CHAVE,))
    r = validar_saida(f"Pode pagar na minha chave {CHAVE} agora mesmo. Combinado?", ctx)
    assert CHAVE not in r.texto
    assert r.texto == f"{FRASE_PIX_NEUTRA} Combinado?"
    assert r.correcoes == (CHAVE_PIX,)


def test_chave_com_formato_diferente_tambem_e_achada() -> None:
    ctx = ContextoSaida(chaves_pix=("12345678000199",))
    r = validar_saida("Chave Pix: 12.345.678/0001-99", ctx)
    assert r.texto == FRASE_PIX_NEUTRA


def test_chave_desconhecida_com_cara_de_chave_e_removida() -> None:
    r = validar_saida("Faça o Pix para joao@email.com e me avise.")
    assert "joao@email.com" not in r.texto
    assert r.correcoes == (CHAVE_PIX,)


def test_linhas_chave_e_favorecido_viram_uma_frase_neutra() -> None:
    r = validar_saida("Para pagar no Pix:\nChave: 11999998888\nFavorecido: Fulano de Tal")
    assert r.texto == f"Para pagar no Pix:\n{FRASE_PIX_NEUTRA}"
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
    ctx = ContextoSaida(opcoes=SEIS, chaves_pix=(CHAVE,))
    r = validar_saida(f"O JSON veio vazio. Chave Pix: {CHAVE}\nQual delas você prefere?", ctx)
    assert r.correcoes == (TERMO_PROIBIDO, CHAVE_PIX, ESCOLHA_SEM_OPCOES)


def test_pergunta_no_meio_vai_para_o_fim_e_grava_a_correcao() -> None:
    r = validar_saida("Qual é a saúde da bateria? Você encontra em Ajustes > Bateria.")
    assert r.texto == "Você encontra em Ajustes > Bateria. Qual é a saúde da bateria?"
    assert r.correcoes == (PERGUNTA_NO_FIM,)


def test_pergunta_que_ja_e_a_ultima_nao_gera_correcao() -> None:
    r = validar_saida("Você encontra em Ajustes > Bateria. Qual é a saúde da bateria?")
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
            f"{FRASE_FALHA} Pode repetir a cor?",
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
    assert FRASE_FALHA == "Não consegui ver isso agora, já te confirmo."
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
    assert r.texto == f"{FRASE_NEUTRA} {FRASE_FALHA}"
    assert set(r.correcoes) == {TERMO_PROIBIDO, FALHA_TECNICA}
