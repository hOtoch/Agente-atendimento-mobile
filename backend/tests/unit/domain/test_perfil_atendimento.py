"""Dominio do perfil de atendimento: validacao, filtros, aceite, transicoes e vigente."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest

from app.domain.perfil_atendimento import (
    TEXTO_ACEITE,
    AceiteAusente,
    Diferencial,
    NovaVersao,
    PerfilAtendimento,
    RespostasAtendimento,
    Ritmo,
    SituacaoPerfil,
    TomPartida,
    TransicaoPerfilInvalida,
    UsoEmoji,
    VersaoPerfil,
    anterior_a_restaurar,
    exigir_aceite,
    expressao_aceitavel,
    frase_aceitavel,
    perfil_vigente,
    recusar,
    sem_repetidos,
    substituir,
    validar_respostas,
)

AGORA = datetime(2026, 12, 3, 12, 0, tzinfo=UTC)


def respostas(**mudancas: object) -> RespostasAtendimento:
    base = RespostasAtendimento(
        tom=TomPartida.NEUTRO,
        emoji=UsoEmoji.POUCOS,
        ritmo=Ritmo.DIRETO,
        diferenciais=frozenset({Diferencial.GARANTIA_PROPRIA}),
    )
    return replace(base, **mudancas)  # type: ignore[arg-type]


def versao(
    numero: int, situacao: SituacaoPerfil, r: RespostasAtendimento | None = None, **extra: object
) -> VersaoPerfil:
    base = VersaoPerfil(
        id=uuid4(),
        loja_id=uuid4(),
        numero=numero,
        situacao=situacao,
        respostas=r or respostas(),
        motivo_recusa=None,
        criado_em=AGORA,
        decidido_em=None,
    )
    return replace(base, **extra)  # type: ignore[arg-type]


# --- validar_respostas -------------------------------------------------------------------------


def test_respostas_validas_sem_erro() -> None:
    r = respostas(
        diferenciais_extras=("Parcelamos no boleto da loja",),
        expressoes=("show", "fechou", "tamo junto"),
    )
    assert validar_respostas(r) == []


def test_ate_3_diferenciais_extras() -> None:
    erros = validar_respostas(respostas(diferenciais_extras=("a", "b", "c", "d")))
    assert [e.campo for e in erros] == ["diferenciais_extras"]


def test_diferencial_extra_acima_de_60_caracteres() -> None:
    erros = validar_respostas(respostas(diferenciais_extras=("x" * 61,)))
    assert [e.campo for e in erros] == ["diferenciais_extras"]
    assert validar_respostas(respostas(diferenciais_extras=("x" * 60,))) == []


@pytest.mark.parametrize("texto", ["Tudo por R$ 99", "Brinde em toda compra", "Frete grátis"])
def test_diferencial_extra_sem_valor_nem_promocao(texto: str) -> None:
    erros = validar_respostas(respostas(diferenciais_extras=(texto,)))
    assert [e.campo for e in erros] == ["diferenciais_extras"]


def test_diferencial_extra_vazio_e_erro() -> None:
    erros = validar_respostas(respostas(diferenciais_extras=("   ",)))
    assert [e.campo for e in erros] == ["diferenciais_extras"]


def test_ate_5_expressoes() -> None:
    erros = validar_respostas(respostas(expressoes=tuple(f"expr{i}" for i in "abcdef")))
    assert [e.campo for e in erros] == ["expressoes"]


def test_expressao_acima_de_30_caracteres() -> None:
    erros = validar_respostas(respostas(expressoes=("y" * 31,)))
    assert [e.campo for e in erros] == ["expressoes"]
    assert validar_respostas(respostas(expressoes=("y" * 30,))) == []


def test_expressao_com_preco_ou_promocao_e_erro() -> None:
    assert validar_respostas(respostas(expressoes=("só hoje",)))
    assert validar_respostas(respostas(expressoes=("R$",)))


# --- frase_aceitavel / expressao_aceitavel -----------------------------------------------------


def test_frase_aceitavel_frase_natural() -> None:
    assert frase_aceitavel("show, já separo pra você") is True


@pytest.mark.parametrize(
    "frase",
    [
        "fica 4.500 no pix",
        "fica R$ 4500 no pix",
        "fica r$4500",
        "só hoje eu faço",
        "so hoje",
        "é grátis",
        "olha a promoção",
        "tem promocao",
        "dou um brinde junto",
        "últimas unidades!",
        "um desconto bom",
        "essa oferta é boa",
        "te mando em 12x",
        "",
        "   ",
        "a" * 141,
    ],
)
def test_frase_aceitavel_recusa(frase: str) -> None:
    assert frase_aceitavel(frase) is False


def test_frase_aceitavel_140_caracteres_passa() -> None:
    assert frase_aceitavel("a" * 140) is True


def test_frase_aceitavel_recusa_nome_proibido() -> None:
    assert frase_aceitavel("oi Marcelo, tudo bem?", nomes_proibidos=["marcelo"]) is False
    assert frase_aceitavel("oi Marcelo, tudo bem?") is True


def test_frase_aceitavel_nome_proibido_sem_acento_nem_caixa() -> None:
    assert frase_aceitavel("oi JOSÉ, tudo bem?", nomes_proibidos=["Jose"]) is False


def test_frase_aceitavel_nome_proibido_so_palavra_inteira() -> None:
    assert frase_aceitavel("Ana banana", nomes_proibidos=["Ana"]) is False
    assert frase_aceitavel("banana madura", nomes_proibidos=["Ana"]) is True


def test_frase_aceitavel_nao_confunde_so_hoje_dentro_de_outra_palavra() -> None:
    assert frase_aceitavel("isso hoje é com a gente") is True


def test_frase_aceitavel_descontraido_nao_e_desconto() -> None:
    assert frase_aceitavel("fica descontraído, a gente conversa") is True


def test_expressao_aceitavel() -> None:
    assert expressao_aceitavel("tamo junto") is True
    assert expressao_aceitavel("y" * 31) is False
    assert expressao_aceitavel("fechou por 100") is False
    assert expressao_aceitavel("só hoje") is False
    assert expressao_aceitavel("  ") is False
    assert expressao_aceitavel("Carlos", nomes_proibidos=["carlos"]) is False


# --- aceite ------------------------------------------------------------------------------------


def test_exigir_aceite() -> None:
    exigir_aceite(True)  # nao levanta
    with pytest.raises(AceiteAusente) as exc:
        exigir_aceite(False)
    assert str(exc.value) == "Marque o aceite para enviar."


def test_texto_do_aceite_diz_que_a_responsabilidade_e_da_loja() -> None:
    assert "responsabilidade da loja" in TEXTO_ACEITE
    assert "como estão" in TEXTO_ACEITE


def test_so_tres_situacoes() -> None:
    assert {s.value for s in SituacaoPerfil} == {"aprovado", "recusado", "substituido"}


def test_nova_versao_nasce_aprovada_com_o_aceite() -> None:
    quem = uuid4()
    nova = NovaVersao(
        respostas=respostas(), enviado_por=quem, aceite_em=AGORA, aceite_texto=TEXTO_ACEITE
    )
    assert nova.situacao is SituacaoPerfil.APROVADO
    assert (nova.enviado_por, nova.aceite_em, nova.aceite_texto) == (quem, AGORA, TEXTO_ACEITE)


# --- transicoes --------------------------------------------------------------------------------


def test_recusar_grava_motivo_e_data() -> None:
    v = versao(2, SituacaoPerfil.APROVADO)
    nova = recusar(v, "  frases pouco naturais ", AGORA)
    assert nova.situacao is SituacaoPerfil.RECUSADO
    assert nova.motivo_recusa == "frases pouco naturais"
    assert nova.decidido_em == AGORA


@pytest.mark.parametrize("situacao", [SituacaoPerfil.RECUSADO, SituacaoPerfil.SUBSTITUIDO])
def test_recusar_so_a_aprovada_em_uso(situacao: SituacaoPerfil) -> None:
    with pytest.raises(TransicaoPerfilInvalida):
        recusar(versao(1, situacao), "tarde demais", AGORA)


def test_recusar_exige_motivo() -> None:
    with pytest.raises(ValueError):
        recusar(versao(2, SituacaoPerfil.APROVADO), "   ", AGORA)


def test_substituir() -> None:
    nova = substituir(versao(1, SituacaoPerfil.APROVADO))
    assert nova.situacao is SituacaoPerfil.SUBSTITUIDO


@pytest.mark.parametrize("situacao", [SituacaoPerfil.RECUSADO, SituacaoPerfil.SUBSTITUIDO])
def test_substituir_estado_final_e_invalido(situacao: SituacaoPerfil) -> None:
    with pytest.raises(TransicaoPerfilInvalida):
        substituir(versao(1, situacao))


# --- perfil_vigente ----------------------------------------------------------------------------


def test_perfil_vigente_e_o_aprovado_mais_recente() -> None:
    v1 = versao(1, SituacaoPerfil.APROVADO, respostas(tom=TomPartida.FORMAL))
    v2 = versao(2, SituacaoPerfil.APROVADO, respostas(tom=TomPartida.DESCONTRAIDO))
    v3 = versao(3, SituacaoPerfil.RECUSADO, respostas(tom=TomPartida.NEUTRO))
    perfil = perfil_vigente([v3, v2, v1], ativo=True)
    assert perfil is not None
    assert perfil.respostas.tom is TomPartida.DESCONTRAIDO
    assert perfil.versao_id == v2.id  # a prova: a mensagem grava essa versao


def test_perfil_vigente_independe_da_ordem_da_lista() -> None:
    v1 = versao(1, SituacaoPerfil.APROVADO, respostas(tom=TomPartida.FORMAL))
    v2 = versao(2, SituacaoPerfil.APROVADO, respostas(tom=TomPartida.DESCONTRAIDO))
    perfil = perfil_vigente([v1, v2], ativo=True)
    assert perfil is not None
    assert perfil.respostas.tom is TomPartida.DESCONTRAIDO


def test_perfil_vigente_desativado_vale_o_padrao() -> None:
    v2 = versao(2, SituacaoPerfil.APROVADO)
    assert perfil_vigente([v2], ativo=False) is None


def test_perfil_vigente_sem_aprovado_e_none() -> None:
    versoes = [
        versao(3, SituacaoPerfil.RECUSADO),
        versao(2, SituacaoPerfil.RECUSADO),
        versao(1, SituacaoPerfil.SUBSTITUIDO),
    ]
    assert perfil_vigente(versoes, ativo=True) is None
    assert perfil_vigente([], ativo=True) is None


# === perfil por formulario (M19) ================================================================


def test_campos_novos_tem_padrao() -> None:
    r = respostas()
    assert (r.cumprimentos, r.despedidas, r.frases, r.rapport) == ((), (), (), True)
    v = versao(1, SituacaoPerfil.APROVADO)
    assert (v.aprovado_em, v.enviado_por, v.aceite_em, v.aceite_texto) == (None, None, None, None)
    assert PerfilAtendimento(respostas=respostas()).versao_id is None


# --- validar_respostas: campos novos -----------------------------------------------------------


def test_campos_novos_validos_sem_erro() -> None:
    r = respostas(
        cumprimentos=("Fala, tudo certo?", "Opa, bom dia!", "E aí!"),
        despedidas=("Valeu, até mais!", "Abraço!", "Qualquer coisa chama"),
        frases=("show, já separo pra você", "bora fechar", "tamo junto", "fechou", "boa"),
        rapport=False,
    )
    assert validar_respostas(r) == []


@pytest.mark.parametrize(
    ("campo", "limite", "maximo"),
    [("cumprimentos", 80, 3), ("despedidas", 80, 3), ("frases", 140, 5)],
)
def test_campos_novos_quantidade_e_tamanho(campo: str, limite: int, maximo: int) -> None:
    muitos = tuple(f"texto {chr(97 + i)}" for i in range(maximo + 1))
    assert [e.campo for e in validar_respostas(respostas(**{campo: muitos}))] == [campo]
    assert validar_respostas(respostas(**{campo: muitos[:maximo]})) == []
    assert [e.campo for e in validar_respostas(respostas(**{campo: ("x" * (limite + 1),)}))] == [
        f"{campo}.0"
    ]
    assert validar_respostas(respostas(**{campo: ("x" * limite,)})) == []


@pytest.mark.parametrize("campo", ["cumprimentos", "despedidas", "frases"])
def test_campos_novos_vazio_e_erro_no_indice(campo: str) -> None:
    erros = validar_respostas(respostas(**{campo: ("ok", "   ")}))
    assert [e.campo for e in erros] == [f"{campo}.1"]


@pytest.mark.parametrize("campo", ["cumprimentos", "despedidas", "frases"])
def test_campos_novos_repetido_conta_uma_vez(campo: str) -> None:
    # 5 itens, mas so 3 distintos: cabe no limite de 3 (e de 5)
    itens = ("Fala!", "fala!", " FALA! ", "Opa", "Eita")
    assert validar_respostas(respostas(**{campo: itens})) == []


@pytest.mark.parametrize(
    ("campo", "maximo"), [("cumprimentos", 3), ("despedidas", 3), ("frases", 5)]
)
def test_sem_repetidos_nunca_passa_do_limite(campo: str, maximo: int) -> None:
    # revisao 1 do PR do M19: a API aceitava 5 itens com 3 distintos e gravava os 5
    itens = ("Fala!", "fala!", " FALA! ", "Opa", "Eita", "Opa", "Olá", "Valeu")[: maximo + 2]
    r = respostas(**{campo: itens})
    assert validar_respostas(r) == []
    limpo = getattr(sem_repetidos(r), campo)
    assert len(limpo) <= maximo
    assert len({t.casefold() for t in limpo}) == len(limpo)


def test_sem_repetidos_tira_o_repetido_do_campo_e_entre_campos() -> None:
    """Revisao 1 do PR do M19 (2026-12-04): o repetido entrava no prompt quantas vezes
    estivesse no formulario. Fica a primeira ocorrencia, na ordem dos campos do formulario."""
    r = respostas(
        expressoes=("show", "Show "),
        cumprimentos=("Opa, tudo certo?", "opa, tudo certo?", " Opa, tudo certo? ", "Olá", "Oi"),
        despedidas=("Valeu!", "olá"),
        frases=("Opa, tudo certo?", "Qualquer coisa me chama"),
    )
    limpo = sem_repetidos(r)
    assert limpo.expressoes == ("show",)
    assert limpo.cumprimentos == ("Opa, tudo certo?", "Olá", "Oi")
    assert limpo.despedidas == ("Valeu!",)
    assert limpo.frases == ("Qualquer coisa me chama",)
    assert (limpo.tom, limpo.emoji, limpo.rapport) == (r.tom, r.emoji, r.rapport)


def test_sem_repetidos_sem_repeticao_devolve_igual() -> None:
    r = respostas(cumprimentos=("Oi",), despedidas=("Até mais",), frases=("Bora fechar?",))
    assert sem_repetidos(r) == r


@pytest.mark.parametrize("campo", ["cumprimentos", "despedidas", "frases"])
@pytest.mark.parametrize(
    "texto",
    [
        "Fica 4.500 no pix",
        "Tudo por R$ 99",
        "Hoje tem promoção",
        "dou um brinde junto",
        "te falo em 12x",
        "que merda de preço",
    ],
)
def test_campos_novos_recusam_valor_promocao_e_palavrao(campo: str, texto: str) -> None:
    itens = ("Tudo certo?", "Oi", texto)
    erros = validar_respostas(respostas(**{campo: itens}))
    assert [e.campo for e in erros] == [f"{campo}.2"]


def test_palavrao_em_expressoes_e_diferenciais_extras() -> None:
    assert [e.campo for e in validar_respostas(respostas(expressoes=("porra",)))] == ["expressoes"]
    erros = validar_respostas(respostas(diferenciais_extras=("Atendimento de caralho",)))
    assert [e.campo for e in erros] == ["diferenciais_extras"]


def test_cuscuz_e_custo_nao_sao_palavrao() -> None:
    r = respostas(
        cumprimentos=("Oi, já comeu cuscuz hoje?",),
        despedidas=("Custo baixo e boa conversa!",),
        frases=("o custo-benefício é ótimo",),
        expressoes=("cuscuz",),
        diferenciais_extras=("Custo justo",),
    )
    assert validar_respostas(r) == []


# --- palavrao e outros filtros nas funcoes antigas continuam como estavam ----------------------


def test_frase_aceitavel_antiga_nao_mudou() -> None:
    assert frase_aceitavel("show, já separo pra você") is True


# --- recusar (derrubar) ------------------------------------------------------------------------


def test_recusar_aprovada_guarda_motivo_e_historico() -> None:
    v = versao(2, SituacaoPerfil.APROVADO, aprovado_em=AGORA)
    nova = recusar(v, "frases ruins", AGORA + timedelta(days=1))
    assert nova.situacao is SituacaoPerfil.RECUSADO
    assert nova.motivo_recusa == "frases ruins"
    assert nova.aprovado_em == AGORA


# --- anterior_a_restaurar ----------------------------------------------------------------------


def test_anterior_a_restaurar_e_a_substituida_mais_recente_com_aprovado_em() -> None:
    v1 = versao(1, SituacaoPerfil.SUBSTITUIDO, aprovado_em=AGORA - timedelta(days=3))
    v2 = versao(2, SituacaoPerfil.SUBSTITUIDO, aprovado_em=AGORA - timedelta(days=2))
    v3 = versao(3, SituacaoPerfil.SUBSTITUIDO)  # nunca foi aprovada
    v4 = versao(4, SituacaoPerfil.RECUSADO, aprovado_em=AGORA - timedelta(days=1))
    atual = versao(5, SituacaoPerfil.RECUSADO, aprovado_em=AGORA)
    assert anterior_a_restaurar([atual, v4, v3, v2, v1]) is v2


def test_anterior_a_restaurar_sem_candidata_e_none() -> None:
    assert anterior_a_restaurar([]) is None
    nunca = versao(1, SituacaoPerfil.SUBSTITUIDO)
    assert anterior_a_restaurar([nunca, versao(2, SituacaoPerfil.APROVADO)]) is None
