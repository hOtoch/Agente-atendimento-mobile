"""Registro do cliente (formal / neutro / informal / giria), emoji e perfil comportamental."""

from __future__ import annotations

import pytest
from hypothesis import given
from hypothesis import strategies as st

from app.domain.registro import (
    LIMITE_CONFIANCA,
    MIN_MENSAGENS_PERFIL,
    PerfilCliente,
    Registro,
    VocativoDaResposta,
    aplicar_perfil,
    detectar_registro,
    instrucao_perfil,
    linha_de_registro,
    usa_emoji,
    vocativo,
    vocativo_da_resposta,
)

F, N, G = Registro.FORMAL, Registro.NEUTRO, Registro.GIRIA
INF = Registro.INFORMAL

# --- detecção: frases do roteiro e casos neutros ------------------------------------------------


@pytest.mark.parametrize(
    ("texto", "esperado"),
    [
        # caso Formal do roteiro
        (
            "Boa tarde. Gostaria de informações sobre o iPhone 15 Pro Max 256 GB seminovo, "
            "valor à vista.",
            F,
        ),
        ("Sou o Ricardo. Prefiro que me trate por senhor.", F),
        ("Bom dia, a senhora poderia me informar o valor?", F),
        ("Prezado, gostaria de saber se há desconto.", F),
        # caso Gíria do roteiro
        ("salve mano, qnt ta o 16 pro max, parcela no cartão da mina mulher?", G),
        ("e ai mlk, tem o 15 pro?", G),
        ("fala mano blz? bora fechar esse 14", G),
        # informal (abreviações, sem pontuação) sem gíria forte
        ("oi vc tem iphone 15 128gb? qnt fica", INF),
        ("tá, e no pix? compro hj, sem troca", INF),
        ("pq o 15 ta tao caro", INF),
    ],
)
def test_deteccao_sem_historico(texto: str, esperado: Registro) -> None:
    assert detectar_registro(texto, None) is esperado


@pytest.mark.parametrize("texto", ["ok", "128", "sim", "Pix", "?", "iPhone 15", ""])
def test_mensagem_curta_e_neutra_sem_historico_e_neutro(texto: str) -> None:
    assert detectar_registro(texto, None) is N


def test_pergunta_comum_bem_escrita_e_neutra() -> None:
    assert detectar_registro("Quanto custa o iPhone 15 de 128 GB?", None) is N


# --- histerese -----------------------------------------------------------------------------------


@pytest.mark.parametrize("anterior", list(Registro))
@pytest.mark.parametrize("texto", ["ok", "128", "sim", "Pix", "256gb", "pode ser"])
def test_mensagem_curta_e_neutra_mantem_o_anterior(texto: str, anterior: Registro) -> None:
    assert detectar_registro(texto, anterior) is anterior


def test_informal_nao_rebaixa_giria() -> None:
    # 2a fala do caso Gíria do roteiro: so abreviacao, o cliente continua no mesmo tom
    assert detectar_registro("tá, e no pix? compro hj, sem troca", G) is G


def test_formal_forte_vence_o_anterior() -> None:
    assert detectar_registro("Gostaria de falar com o senhor gerente.", G) is F
    assert detectar_registro("Poderia me enviar o valor, por gentileza?", INF) is F


def test_giria_forte_vence_o_formal_anterior() -> None:
    assert detectar_registro("mano, e o 16?", F) is G


def test_informal_troca_o_formal_anterior() -> None:
    assert detectar_registro("vc tem o 15 hj?", F) is INF


def test_pontuacao_cuidada_mantem_o_formal_do_roteiro() -> None:
    # 3a fala do caso Formal: sem marcador, so pontuacao cuidada
    texto = "Não tenho aparelho para a troca. Pagarei no Pix, hoje."
    assert detectar_registro(texto, F) is F


_REGISTROS = st.sampled_from(list(Registro))


@given(texto=st.sampled_from(["ok", "sim", "128", "pix", "256gb", "pode ser", "👍"]), a=_REGISTROS)
def test_histerese_neutro_curto_nunca_oscila(texto: str, a: Registro) -> None:
    assert detectar_registro(texto, a) is a


@given(texto=st.text(max_size=80), a=st.none() | _REGISTROS)
def test_deteccao_e_total_e_deterministica(texto: str, a: Registro | None) -> None:
    r = detectar_registro(texto, a)
    assert isinstance(r, Registro)
    assert r is detectar_registro(texto, a)


@given(a=st.none() | _REGISTROS, curtas=st.lists(st.sampled_from(["ok", "sim", "128"]), max_size=5))
def test_neutros_depois_de_uma_deteccao_mantem_o_resultado(
    a: Registro | None, curtas: list[str]
) -> None:
    atual = detectar_registro("salve mano, qnt ta o 16?", a)
    for t in curtas:
        atual = detectar_registro(t, atual)
    assert atual is G


# --- emoji ---------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("texto", "esperado"),
    [
        ("opa 😀 quanto fica", True),
        ("beleza 👍", True),
        ("fechou 🤝🔥", True),
        ("quanto fica o 15?", False),
        ("Boa tarde, gostaria de informações.", False),
        ("ok :)", False),  # so emoji de verdade
        ("", False),
    ],
)
def test_usa_emoji(texto: str, esperado: bool) -> None:
    assert usa_emoji(texto) is esperado


# --- linha do registro (mensagem de estado) ------------------------------------------------------


def test_linha_giria_e_concreta() -> None:
    linha = linha_de_registro(G, tratamento=None, usa_emoji=False)
    assert "gíria" in linha
    assert "espelhe" in linha
    assert "sem palavrão" in linha
    assert "sem saudação formal" in linha


def test_linha_formal_traz_o_tratamento() -> None:
    linha = linha_de_registro(F, tratamento="o senhor", usa_emoji=False)
    assert "o senhor" in linha
    assert "sem gíria" in linha


def test_linha_formal_sem_tratamento_orienta_registrar() -> None:
    linha = linha_de_registro(F, tratamento=None, usa_emoji=False)
    assert "registrar_cliente" in linha


def test_linha_informal_e_neutra_existem() -> None:
    assert "informal" in linha_de_registro(INF, tratamento=None, usa_emoji=False)
    assert linha_de_registro(N, tratamento=None, usa_emoji=False)


def test_tratamento_vale_em_qualquer_registro() -> None:
    linha = linha_de_registro(N, tratamento="Sr. Ricardo", usa_emoji=False)
    assert "Sr. Ricardo" in linha


@pytest.mark.parametrize(
    ("registro", "emoji", "libera"),
    [
        (F, True, False),  # formal: nenhum, mesmo que ele use
        (F, False, False),
        (G, True, True),
        (G, False, False),
        (INF, True, True),
        (N, True, True),
        (N, False, False),
    ],
)
def test_emoji_so_quando_o_cliente_usa(registro: Registro, emoji: bool, libera: bool) -> None:
    linha = linha_de_registro(registro, tratamento=None, usa_emoji=emoji)
    if libera:
        assert "emoji pontual" in linha
    else:
        assert "Não use emoji" in linha


# --- perfil comportamental -----------------------------------------------------------------------


def test_constantes_do_perfil() -> None:
    assert LIMITE_CONFIANCA == 0.7
    assert MIN_MENSAGENS_PERFIL == 2


def test_instrucao_por_perfil() -> None:
    assert "objetivo" in (instrucao_perfil(PerfilCliente.DIRETO) or "")
    assert "prazo" in (instrucao_perfil(PerfilCliente.DIRETO) or "")
    assert "relação" in (instrucao_perfil(PerfilCliente.COMUNICATIVO) or "")
    assert "garantia" in (instrucao_perfil(PerfilCliente.CAUTELOSO) or "")
    assert "especificações" in (instrucao_perfil(PerfilCliente.DETALHISTA) or "")
    assert instrucao_perfil(PerfilCliente.INDEFINIDO) is None
    assert instrucao_perfil(None) is None


def test_perfil_so_com_confianca_minima() -> None:
    r = aplicar_perfil(None, 0, 5, PerfilCliente.DIRETO, 0.69)
    assert r.perfil is None and not r.gravado
    r = aplicar_perfil(None, 0, 5, PerfilCliente.DIRETO, 0.7)
    assert r.perfil is PerfilCliente.DIRETO and r.gravado and r.trocas == 0


def test_perfil_sem_confianca_informada_nao_grava() -> None:
    assert not aplicar_perfil(None, 0, 5, PerfilCliente.DIRETO, None).gravado


def test_perfil_so_depois_de_duas_mensagens() -> None:
    assert not aplicar_perfil(None, 0, 1, PerfilCliente.DIRETO, 0.9).gravado
    assert aplicar_perfil(None, 0, 2, PerfilCliente.DIRETO, 0.9).gravado


def test_perfil_indefinido_nao_grava() -> None:
    assert not aplicar_perfil(None, 0, 5, PerfilCliente.INDEFINIDO, 0.9).gravado


def test_uma_troca_de_perfil_por_conversa() -> None:
    primeira = aplicar_perfil(PerfilCliente.DIRETO, 0, 6, PerfilCliente.CAUTELOSO, 0.9)
    assert primeira.gravado and primeira.perfil is PerfilCliente.CAUTELOSO and primeira.trocas == 1
    segunda = aplicar_perfil(
        PerfilCliente.CAUTELOSO, primeira.trocas, 8, PerfilCliente.DETALHISTA, 0.95
    )
    assert not segunda.gravado
    assert segunda.perfil is PerfilCliente.CAUTELOSO and segunda.trocas == 1


def test_mesmo_perfil_nao_conta_como_troca() -> None:
    r = aplicar_perfil(PerfilCliente.DIRETO, 1, 9, PerfilCliente.DIRETO, 0.9)
    assert r.perfil is PerfilCliente.DIRETO and r.trocas == 1


@given(
    sugestoes=st.lists(
        st.tuples(st.sampled_from(list(PerfilCliente)), st.floats(0, 1)), max_size=12
    )
)
def test_nunca_mais_de_uma_troca(sugestoes: list[tuple[PerfilCliente, float]]) -> None:
    perfil: PerfilCliente | None = None
    trocas = 0
    mudancas_de_valor = 0
    for n, (sugerido, conf) in enumerate(sugestoes, start=1):
        r = aplicar_perfil(perfil, trocas, n, sugerido, conf)
        if perfil is not None and r.perfil is not perfil:
            mudancas_de_valor += 1
        perfil, trocas = r.perfil, r.trocas
    assert trocas <= 1
    assert mudancas_de_valor <= 1


# --- vocativo (como o cliente chama a IA) -------------------------------------------------------


@pytest.mark.parametrize(
    ("texto", "esperado"),
    [
        ("salve irmaozinho, to querendo comprar um celular", "irmão"),
        ("acho que uns 3 mil no maximo irmao", "irmão"),
        ("fala irmão, beleza?", "irmão"),
        ("e aí mano, quanto tá o 15", "mano"),
        ("valeu parceiro", "parceiro"),
        ("opa brother", "brother"),
        ("oi amiga, tudo bem?", "amiga"),
        ("bom dia chefe", "chefe"),
        ("fechou meu patrão", "patrão"),
        ("quero o 16 pro", None),
        ("é pro meu irmão, ele faz aniversário", None),  # irmao como pessoa, nao vocativo
        ("minha amiga indicou a loja", None),
    ],
)
def test_vocativo_do_cliente(texto: str, esperado: str | None) -> None:
    assert vocativo(texto) == esperado


def test_linha_de_registro_com_a_vez_manda_chamar_pela_palavra() -> None:
    linha = linha_de_registro(
        G, tratamento=None, usa_emoji=False, vocativo=VocativoDaResposta("irmão")
    )
    assert "Nesta resposta" in linha
    assert "'irmão'" in linha
    assert "Fechou, irmão" not in linha


def test_linha_de_registro_sem_a_vez_proibe_o_apelido() -> None:
    linha = linha_de_registro(
        G, tratamento=None, usa_emoji=False, vocativo=VocativoDaResposta(None)
    )
    assert "nenhum apelido" in linha
    assert "irmão" in linha  # so como exemplo do que nao usar
    assert "chame-o de" not in linha


def test_linha_de_registro_sem_vocativo_do_cliente_nao_fala_de_apelido() -> None:
    linha = linha_de_registro(G, tratamento=None, usa_emoji=False)
    assert "apelido" not in linha


@pytest.mark.parametrize("registro", [Registro.INFORMAL, Registro.GIRIA])
def test_linha_de_gíria_e_informal_pedem_para_variar_o_comeco(registro: Registro) -> None:
    linha = linha_de_registro(registro, tratamento=None, usa_emoji=False)
    assert "Varie o começo" in linha
    assert "'Fechou'" in linha and "'Beleza'" in linha


@pytest.mark.parametrize("vez", [VocativoDaResposta("mano"), VocativoDaResposta(None)])
def test_tratamento_tem_prioridade_sobre_o_vocativo(vez: VocativoDaResposta) -> None:
    linha = linha_de_registro(G, tratamento="o senhor", usa_emoji=False, vocativo=vez)
    assert "'o senhor'" in linha
    assert "apelido" not in linha
    assert "Nesta resposta" not in linha


@pytest.mark.parametrize(
    ("usado", "esperado"),
    [
        ("irmão", ["irmão", "mano", "parceiro", "brother", "cara", "irmão"]),
        ("mano", ["mano", "irmão", "parceiro", "brother", "cara", "mano"]),
        ("parça", ["parça", "irmão", "mano", "parceiro", "brother", "cara", "parça"]),
        ("bro", ["bro", "irmão", "mano", "parceiro", "brother", "cara", "bro"]),
        ("irmã", ["irmã", "mana", "parceira", "irmã"]),
        ("mana", ["mana", "irmã", "parceira", "mana"]),
        ("chefe", ["chefe", "patrão", "chefe"]),
        ("patrão", ["patrão", "chefe", "patrão"]),
        ("patroa", ["patroa", "chefe", "patroa"]),
        ("amigo", ["amigo", "meu amigo", "amigo"]),
        ("amiga", ["amiga", "minha amiga", "amiga"]),
        ("outro", ["outro", "outro"]),  # fora das familias: so a palavra do cliente
    ],
)
def test_vocativo_da_resposta_alterna_a_familia_comecando_pela_palavra_do_cliente(
    usado: str, esperado: list[str]
) -> None:
    sequencia = [vocativo_da_resposta(usado, i * 3) for i in range(len(esperado))]
    assert sequencia == esperado


def test_vocativo_da_resposta_so_na_vez_de_cada_tres() -> None:
    resultado = [vocativo_da_resposta("irmão", i) for i in range(10)]
    assert resultado == [
        "irmão", None, None, "mano", None, None, "parceiro", None, None, "brother"
    ]  # fmt: skip
    assert vocativo_da_resposta("irmão", 12) == "cara"
    assert vocativo_da_resposta("irmão", 15) == "irmão"


@pytest.mark.parametrize("usado", ["irmão", "mano", "parça", "irmã", "chefe", "amiga", "x"])
def test_vocativo_da_resposta_nunca_em_duas_respostas_seguidas(usado: str) -> None:
    anterior = None
    for i in range(60):
        atual = vocativo_da_resposta(usado, i)
        assert not (atual and anterior)
        anterior = atual


def test_vocativo_nao_vale_para_cliente_formal() -> None:
    linha = linha_de_registro(F, tratamento=None, usa_emoji=False, vocativo="chefe")
    assert "chefe" not in linha


@pytest.mark.parametrize("registro", [Registro.INFORMAL, Registro.GIRIA])
def test_linha_informal_da_exemplos_concretos_do_jeito_de_escrever(registro: Registro) -> None:
    """6a rodada real (2026-12-01): o juiz reprovou o rapport com cliente informal por frases como
    "Olá, sou Lucas..." e "A única opção disponível é..."."""
    linha = linha_de_registro(registro, tratamento=None, usa_emoji=False)
    assert "'pra'" in linha and "'tá'" in linha
    assert "'Olá'" in linha  # o que evitar vem escrito
