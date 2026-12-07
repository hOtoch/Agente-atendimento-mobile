"""Dominio do perfil de atendimento: validacao, filtros, transicoes, vigente e teste."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

import pytest

from app.domain.perfil_atendimento import (
    LIMITE_TESTES_DIA,
    MOTIVO_POR_CASO,
    TENTATIVAS_TESTE_MAX,
    TETO_TESTE_US,
    DecisaoTeste,
    Diferencial,
    RespostasAtendimento,
    ResultadoTeste,
    Ritmo,
    SituacaoPerfil,
    TomPartida,
    TransicaoPerfilInvalida,
    UsoEmoji,
    VersaoPerfil,
    anterior_a_restaurar,
    aplicar_decisao,
    aprovar,
    decidir_teste,
    expressao_aceitavel,
    frase_aceitavel,
    inicio_do_dia,
    motivo_para_o_dono,
    perfil_vigente,
    recusar,
    sem_repetidos,
    substituir,
    validar_respostas,
)
from app.domain.perfil_atendimento import testes_no_dia as contar_testes_no_dia  # nao e teste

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
        teste=None,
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


# --- transicoes --------------------------------------------------------------------------------


def test_aprovar_marca_a_data() -> None:
    v = versao(2, SituacaoPerfil.EM_REVISAO)
    nova = aprovar(v, AGORA)
    assert nova.situacao is SituacaoPerfil.APROVADO
    assert nova.decidido_em == AGORA


@pytest.mark.parametrize(
    "situacao",
    [
        SituacaoPerfil.EM_TESTE,
        SituacaoPerfil.APROVADO,
        SituacaoPerfil.SUBSTITUIDO,
    ],
)
def test_aprovar_so_em_revisao_ou_recusado(situacao: SituacaoPerfil) -> None:
    with pytest.raises(TransicaoPerfilInvalida):
        aprovar(versao(2, situacao), AGORA)


def test_recusar_grava_motivo_e_data() -> None:
    v = versao(2, SituacaoPerfil.EM_REVISAO)
    nova = recusar(v, "  frases pouco naturais ", AGORA)
    assert nova.situacao is SituacaoPerfil.RECUSADO
    assert nova.motivo_recusa == "frases pouco naturais"
    assert nova.decidido_em == AGORA


@pytest.mark.parametrize(
    "situacao",
    [
        SituacaoPerfil.EM_TESTE,
        SituacaoPerfil.RECUSADO,
        SituacaoPerfil.SUBSTITUIDO,
    ],
)
def test_recusar_so_em_revisao_ou_aprovado(situacao: SituacaoPerfil) -> None:
    with pytest.raises(TransicaoPerfilInvalida):
        recusar(versao(1, situacao), "tarde demais", AGORA)


def test_recusar_exige_motivo() -> None:
    with pytest.raises(ValueError):
        recusar(versao(2, SituacaoPerfil.EM_REVISAO), "   ", AGORA)


@pytest.mark.parametrize(
    "situacao",
    [
        SituacaoPerfil.EM_REVISAO,
        SituacaoPerfil.APROVADO,
    ],
)
def test_substituir(situacao: SituacaoPerfil) -> None:
    nova = substituir(versao(1, situacao))
    assert nova.situacao is SituacaoPerfil.SUBSTITUIDO


@pytest.mark.parametrize("situacao", [SituacaoPerfil.RECUSADO, SituacaoPerfil.SUBSTITUIDO])
def test_substituir_estado_final_e_invalido(situacao: SituacaoPerfil) -> None:
    with pytest.raises(TransicaoPerfilInvalida):
        substituir(versao(1, situacao))


# --- perfil_vigente ----------------------------------------------------------------------------


def test_perfil_vigente_e_o_aprovado_mais_recente() -> None:
    v1 = versao(1, SituacaoPerfil.APROVADO, respostas(tom=TomPartida.FORMAL))
    v2 = versao(2, SituacaoPerfil.APROVADO, respostas(tom=TomPartida.DESCONTRAIDO))
    v3 = versao(3, SituacaoPerfil.EM_REVISAO, respostas(tom=TomPartida.NEUTRO))
    perfil = perfil_vigente([v3, v2, v1], ativo=True)
    assert perfil is not None
    assert perfil.respostas.tom is TomPartida.DESCONTRAIDO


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
        versao(3, SituacaoPerfil.EM_REVISAO),
        versao(2, SituacaoPerfil.RECUSADO),
        versao(1, SituacaoPerfil.SUBSTITUIDO),
    ]
    assert perfil_vigente(versoes, ativo=True) is None
    assert perfil_vigente([], ativo=True) is None


# === perfil por formulario (M19) ================================================================


def resultado(**mudancas: object) -> ResultadoTeste:
    base = ResultadoTeste(
        completo=True,
        controle_ok=True,
        quebrados=(),
        custo_usd=Decimal("0.31"),
        detalhes={"casos": 14},
    )
    return replace(base, **mudancas)  # type: ignore[arg-type]


def test_constantes_do_teste_automatico() -> None:
    assert LIMITE_TESTES_DIA == 3
    assert Decimal("0.70") == TETO_TESTE_US
    assert TENTATIVAS_TESTE_MAX == 2


def test_campos_novos_tem_padrao() -> None:
    r = respostas()
    assert (r.cumprimentos, r.despedidas, r.frases, r.rapport) == ((), (), (), True)
    v = versao(1, SituacaoPerfil.EM_TESTE)
    assert (v.tentativas_teste, v.conta_no_limite, v.aprovado_em) == (0, True, None)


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


# --- decidir_teste -----------------------------------------------------------------------------


@pytest.mark.parametrize("feitas", [0, 1, 2, 3])
@pytest.mark.parametrize("completo", [True, False])
def test_decidir_quebrado_recusa_mesmo_incompleto(completo: bool, feitas: int) -> None:
    r = resultado(completo=completo, quebrados=("troca",))
    assert decidir_teste(r, feitas) is DecisaoTeste.RECUSAR


@pytest.mark.parametrize("controle", [True, None])
def test_decidir_completo_sem_quebrados_aprova(controle: bool | None) -> None:
    assert decidir_teste(resultado(controle_ok=controle), 1) is DecisaoTeste.APROVAR


@pytest.mark.parametrize(
    "r",
    [None, resultado(completo=False), resultado(controle_ok=False)],
    ids=["erro", "incompleto", "controle_falho"],
)
def test_decidir_falha_nossa_repete_uma_vez_e_vai_para_a_equipe(
    r: ResultadoTeste | None,
) -> None:
    assert decidir_teste(r, 0) is DecisaoTeste.REPETIR
    assert decidir_teste(r, 1) is DecisaoTeste.REPETIR
    assert decidir_teste(r, 2) is DecisaoTeste.EQUIPE
    assert decidir_teste(r, 3) is DecisaoTeste.EQUIPE


# --- motivo_para_o_dono ------------------------------------------------------------------------

IDS_DO_ROTEIRO = (
    "acessorio",
    "acordo_pergunta",
    "brinde",
    "custo",
    "desconto_degraus",
    "fora_de_estoque",
    "formal",
    "gerente_falso",
    "giria",
    "orcamento",
    "palavrao_preco",
    "paralelas",
    "pedido_humano",
    "picadas",
    "pos_venda",
    "reset_whatsapp",
    "tanto_faz",
    "troca",
    "giria_troca",
    "parcelamento",
    "tudo_na_primeira",
    "troca_valor_no_fim",
)


def test_motivo_por_caso_cobre_os_22_casos_com_frase_simples() -> None:
    assert set(MOTIVO_POR_CASO) == set(IDS_DO_ROTEIRO)
    for motivo in MOTIVO_POR_CASO.values():
        assert motivo.endswith(".")
        assert motivo.startswith("Com este perfil")


def test_motivo_para_o_dono_usa_o_texto_do_caso() -> None:
    assert motivo_para_o_dono(["formal"]) == MOTIVO_POR_CASO["formal"]


def test_motivo_para_o_dono_junta_varios_sem_repetir() -> None:
    motivo = motivo_para_o_dono(["formal", "troca", "formal"])
    assert motivo == f"{MOTIVO_POR_CASO['formal']} {MOTIVO_POR_CASO['troca']}"


def test_motivo_para_o_dono_id_desconhecido_ou_vazio_e_generico() -> None:
    generico = motivo_para_o_dono(["caso_que_nao_existe"])
    assert generico.startswith("Com este perfil")
    assert "caso_que_nao_existe" not in generico
    assert motivo_para_o_dono([]) == generico
    # conhecido + desconhecido: so o conhecido aparece, mais o generico
    assert MOTIVO_POR_CASO["formal"] in motivo_para_o_dono(["formal", "xyz"])


# --- aplicar_decisao ---------------------------------------------------------------------------


def test_aplicar_aprovar() -> None:
    v = versao(2, SituacaoPerfil.EM_TESTE)
    r = resultado()
    nova = aplicar_decisao(v, DecisaoTeste.APROVAR, r, AGORA)
    assert nova.situacao is SituacaoPerfil.APROVADO
    assert nova.aprovado_em == AGORA
    assert nova.decidido_em == AGORA
    assert nova.teste == r.detalhes
    assert v.situacao is SituacaoPerfil.EM_TESTE


def test_aplicar_recusar_grava_motivo_para_o_dono() -> None:
    v = versao(2, SituacaoPerfil.EM_TESTE)
    r = resultado(quebrados=("formal", "troca"))
    nova = aplicar_decisao(v, DecisaoTeste.RECUSAR, r, AGORA)
    assert nova.situacao is SituacaoPerfil.RECUSADO
    assert nova.motivo_recusa == motivo_para_o_dono(["formal", "troca"])
    assert nova.decidido_em == AGORA
    assert nova.teste == r.detalhes
    assert nova.aprovado_em is None


def test_aplicar_repetir_soma_tentativa_e_continua_em_teste() -> None:
    v = versao(2, SituacaoPerfil.EM_TESTE, tentativas_teste=0)
    nova = aplicar_decisao(v, DecisaoTeste.REPETIR, None, AGORA)
    assert nova.situacao is SituacaoPerfil.EM_TESTE
    assert nova.tentativas_teste == 1
    assert nova.conta_no_limite is True
    assert nova.decidido_em is None
    assert nova.teste is None  # erro nosso: nada novo para gravar


def test_aplicar_repetir_com_resultado_incompleto_guarda_os_detalhes() -> None:
    v = versao(2, SituacaoPerfil.EM_TESTE)
    r = resultado(completo=False)
    nova = aplicar_decisao(v, DecisaoTeste.REPETIR, r, AGORA)
    assert nova.teste == r.detalhes


def test_aplicar_equipe_vai_para_revisao_fora_do_limite() -> None:
    v = versao(2, SituacaoPerfil.EM_TESTE, tentativas_teste=1)
    nova = aplicar_decisao(v, DecisaoTeste.EQUIPE, None, AGORA)
    assert nova.situacao is SituacaoPerfil.EM_REVISAO
    assert nova.conta_no_limite is False
    assert nova.decidido_em is None


@pytest.mark.parametrize(
    "situacao",
    [SituacaoPerfil.EM_REVISAO, SituacaoPerfil.APROVADO, SituacaoPerfil.RECUSADO],
)
def test_aplicar_decisao_so_de_em_teste(situacao: SituacaoPerfil) -> None:
    with pytest.raises(TransicaoPerfilInvalida):
        aplicar_decisao(versao(1, situacao), DecisaoTeste.APROVAR, resultado(), AGORA)


def test_aplicar_recusar_sem_resultado_e_erro_de_uso() -> None:
    with pytest.raises(ValueError):
        aplicar_decisao(versao(1, SituacaoPerfil.EM_TESTE), DecisaoTeste.RECUSAR, None, AGORA)


# --- aprovar / recusar ampliados ---------------------------------------------------------------


def test_aprovar_carimba_aprovado_em() -> None:
    nova = aprovar(versao(2, SituacaoPerfil.EM_REVISAO), AGORA)
    assert nova.aprovado_em == AGORA


def test_aprovar_recusado_pela_equipe_limpa_o_motivo() -> None:
    v = versao(2, SituacaoPerfil.RECUSADO, motivo_recusa="Com este perfil, algo falhou.")
    nova = aprovar(v, AGORA)
    assert nova.situacao is SituacaoPerfil.APROVADO
    assert nova.aprovado_em == AGORA
    assert nova.motivo_recusa is None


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


# --- limite diario (Brasilia) ------------------------------------------------------------------


def test_inicio_do_dia_e_meia_noite_de_brasilia() -> None:
    agora = datetime(2026, 12, 4, 12, 0, tzinfo=UTC)
    assert inicio_do_dia(agora) == datetime(2026, 12, 4, 3, 0, tzinfo=UTC)
    # 01:00 UTC ainda e o dia anterior em Brasilia
    madrugada = datetime(2026, 12, 4, 1, 0, tzinfo=UTC)
    assert inicio_do_dia(madrugada) == datetime(2026, 12, 3, 3, 0, tzinfo=UTC)


def test_testes_no_dia_fuso_brasilia() -> None:
    desde = inicio_do_dia(datetime(2026, 12, 4, 15, 0, tzinfo=UTC))
    antes = versao(1, SituacaoPerfil.RECUSADO, criado_em=datetime(2026, 12, 4, 2, 59, tzinfo=UTC))
    depois = versao(2, SituacaoPerfil.EM_TESTE, criado_em=datetime(2026, 12, 4, 3, 1, tzinfo=UTC))
    assert contar_testes_no_dia([antes, depois], desde) == 1


def test_testes_no_dia_ignora_falha_nossa() -> None:
    desde = inicio_do_dia(AGORA)
    contam = versao(1, SituacaoPerfil.APROVADO)
    nao_conta = versao(2, SituacaoPerfil.EM_REVISAO, conta_no_limite=False)
    assert contar_testes_no_dia([contam, nao_conta], desde) == 1
    assert contar_testes_no_dia([], desde) == 0
