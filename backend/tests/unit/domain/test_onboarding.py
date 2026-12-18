"""Regras puras do onboarding e da liberacao do agente."""

from __future__ import annotations

from dataclasses import replace

import pytest

from app.domain.onboarding import (
    ABAS_ADIAVEIS,
    ABAS_OBRIGATORIAS,
    ABAS_OPCIONAIS,
    Aba,
    CanalAtendimento,
    Condicao,
    Erp,
    ErroCampo,
    EstadoAba,
    FaixaAtendimentos,
    FaixaTicket,
    FaixaVendedores,
    FatosOnboarding,
    LiberacaoSemEnvio,
    Marca,
    Objetivo,
    OnboardingIncompleto,
    RespostasNegocio,
    SituacaoAgente,
    TransicaoInvalida,
    avaliar_abas,
    enviar,
    faltantes_negocio,
    ia_pode_responder,
    liberar,
    negocio_editavel,
    pendencias_envio,
    suspender,
    validar_respostas,
)

CHAVES = (
    "perfil",
    "vendedores",
    "regras_preco",
    "pagamento",
    "taxas",
    "tabela_troca",
    "estoque",
    "mapeamento_sku",
)


def _negocio_completo(**extra: object) -> RespostasNegocio:
    base: dict[str, object] = {
        "atendimentos_mes": FaixaAtendimentos.DE_100_A_500,
        "vendedores": FaixaVendedores.DE_2_A_5,
        "condicao": Condicao.AMBOS,
        "marcas": frozenset({Marca.APPLE}),
        "aceita_troca": True,
        "ticket_medio": FaixaTicket.DE_1500_A_3000,
        "erp": Erp.NENHUM,
        "canais": frozenset({CanalAtendimento.WHATSAPP}),
        "objetivos": frozenset({Objetivo.RESPONDER_RAPIDO}),
    }
    base.update(extra)
    return RespostasNegocio(**base)  # type: ignore[arg-type]


def _fatos(
    *,
    checklist: dict[str, bool] | None = None,
    negocio: RespostasNegocio | None = None,
    adiadas: frozenset[Aba] = frozenset(),
    whatsapp: bool | None = True,
    situacao: SituacaoAgente = SituacaoAgente.AGUARDANDO_ONBOARDING,
    perfil_enviado: bool = False,
    garantia: bool = True,
    detalhes: dict[str, str | None] | None = None,
) -> FatosOnboarding:
    completo = {c: True for c in CHAVES}
    completo.update(checklist or {})
    return FatosOnboarding(
        checklist=completo,
        detalhes={**{c: None for c in CHAVES}, **(detalhes or {})},
        negocio=negocio if negocio is not None else _negocio_completo(),
        adiadas=adiadas,
        whatsapp_conectado=whatsapp,
        situacao=situacao,
        perfil_atendimento_enviado=perfil_enviado,
        garantia_cadastrada=garantia,
    )


def _aba(abas: list[EstadoAba], aba: Aba) -> EstadoAba:
    return next(a for a in abas if a.aba == aba)


# --- validacao do negocio ---------------------------------------------------------------------


def test_erp_outro_exige_nome() -> None:
    erros = validar_respostas(RespostasNegocio(erp=Erp.OUTRO))
    assert erros == [ErroCampo("erp_outro", "Diga qual sistema a loja usa")]
    assert validar_respostas(RespostasNegocio(erp=Erp.OUTRO, erp_outro="   ")) == erros
    assert validar_respostas(RespostasNegocio(erp=Erp.OUTRO, erp_outro="Bling")) == []


def test_parcial_vazio_nao_tem_erro() -> None:
    assert validar_respostas(RespostasNegocio()) == []


def test_tamanhos_maximos() -> None:
    erros = validar_respostas(
        RespostasNegocio(erp=Erp.OUTRO, erp_outro="x" * 101, desafio="y" * 501)
    )
    assert {e.campo for e in erros} == {"erp_outro", "desafio"}
    ok = RespostasNegocio(erp=Erp.OUTRO, erp_outro="x" * 100, desafio="y" * 500)
    assert validar_respostas(ok) == []


def test_faltantes_negocio_lista_rotulos() -> None:
    assert faltantes_negocio(_negocio_completo()) == []
    faltam = faltantes_negocio(RespostasNegocio())
    assert len(faltam) == 9
    assert all(isinstance(r, str) and r for r in faltam)
    # conjuntos vazios e False contam de forma diferente: False e resposta, vazio nao
    parcial = _negocio_completo(marcas=frozenset(), aceita_troca=False)
    assert len(faltantes_negocio(parcial)) == 1


# --- abas ---------------------------------------------------------------------------------------


def test_onze_abas_em_ordem() -> None:
    abas = avaliar_abas(_fatos())
    assert [a.aba for a in abas] == list(Aba)
    assert len(abas) == 11
    assert list(Aba)[-2:] == [Aba.ATENDIMENTO, Aba.REVISAO]
    assert tuple(a for a in Aba if a not in (Aba.REVISAO, Aba.ATENDIMENTO)) == ABAS_OBRIGATORIAS
    assert frozenset({Aba.ATENDIMENTO}) == ABAS_OPCIONAIS
    assert frozenset({Aba.TAXAS, Aba.TROCA, Aba.ESTOQUE, Aba.WHATSAPP}) == ABAS_ADIAVEIS


def test_tudo_completo_sem_pendencias_de_envio() -> None:
    abas = avaliar_abas(_fatos())
    assert all(a.completa for a in abas if a.aba not in (Aba.REVISAO, Aba.ATENDIMENTO))
    assert not _aba(abas, Aba.REVISAO).completa
    assert pendencias_envio(abas) == []


def test_mapeamento_das_abas_com_o_checklist() -> None:
    casos = {
        Aba.LOJA: "perfil",
        Aba.VENDEDORES: "vendedores",
        Aba.PRECO: "regras_preco",
        Aba.PAGAMENTO: "pagamento",
        Aba.TAXAS: "taxas",
        Aba.TROCA: "tabela_troca",
        Aba.ESTOQUE: "estoque",
    }
    for aba, chave in casos.items():
        estado = _aba(avaliar_abas(_fatos(checklist={chave: False})), aba)
        assert not estado.completa
        assert estado.pendencias


def test_estoque_exige_so_o_item_estoque() -> None:
    """Spec 058: o mapeamento de SKU sai da aba (o item continua no checklist antigo)."""
    estado = _aba(avaliar_abas(_fatos(checklist={"mapeamento_sku": False})), Aba.ESTOQUE)
    assert estado.completa
    assert estado.pendencias == ()
    estado = _aba(avaliar_abas(_fatos(checklist={"estoque": False})), Aba.ESTOQUE)
    assert not estado.completa


def test_estoque_pendente_usa_o_detalhe_do_checklist() -> None:
    texto = "confirme os aparelhos pendentes na tela Estoque"
    fatos = _fatos(checklist={"estoque": False}, detalhes={"estoque": texto})
    estado = _aba(avaliar_abas(fatos), Aba.ESTOQUE)
    assert estado.pendencias == (texto,)


def test_negocio_incompleto_ou_incoerente() -> None:
    abas = avaliar_abas(_fatos(negocio=RespostasNegocio()))
    assert not _aba(abas, Aba.NEGOCIO).completa
    abas = avaliar_abas(_fatos(negocio=_negocio_completo(erp=Erp.OUTRO)))
    estado = _aba(abas, Aba.NEGOCIO)
    assert not estado.completa
    assert "Diga qual sistema a loja usa" in estado.pendencias


def test_adiada_completa_aba() -> None:
    fatos = _fatos(
        checklist={"taxas": False, "tabela_troca": False, "estoque": False},
        whatsapp=False,
        adiadas=ABAS_ADIAVEIS,
    )
    abas = avaliar_abas(fatos)
    for aba in ABAS_ADIAVEIS:
        estado = _aba(abas, aba)
        assert estado.completa and estado.adiada and estado.adiavel
        assert estado.pendencias == ()
    assert pendencias_envio(abas) == []


def test_aba_adiada_ja_preenchida_deixa_de_contar_como_adiada() -> None:
    fatos = _fatos(checklist={"tabela_troca": True}, adiadas=frozenset({Aba.TROCA}))
    estado = _aba(avaliar_abas(fatos), Aba.TROCA)
    assert estado.completa
    assert not estado.adiada
    assert estado.adiavel
    assert estado.pendencias == ()


def test_adiar_aba_obrigatoria_nao_vale() -> None:
    fatos = _fatos(checklist={"perfil": False}, adiadas=frozenset({Aba.LOJA, Aba.NEGOCIO}))
    estado = _aba(avaliar_abas(fatos), Aba.LOJA)
    assert not estado.completa
    assert not estado.adiada
    assert not estado.adiavel


def test_whatsapp_pendencias() -> None:
    off = _aba(avaliar_abas(_fatos(whatsapp=False)), Aba.WHATSAPP)
    assert not off.completa
    assert pendencias_envio(avaliar_abas(_fatos(whatsapp=False))) == [
        "WhatsApp: conecte ou marque 'vou ver isso na reunião'"
    ]
    sem_consulta = avaliar_abas(_fatos(whatsapp=None))
    assert not _aba(sem_consulta, Aba.WHATSAPP).completa
    assert "não foi possível conferir o WhatsApp agora" in pendencias_envio(sem_consulta)[0]
    adiado = _fatos(whatsapp=None, adiadas=frozenset({Aba.WHATSAPP}))
    assert _aba(avaliar_abas(adiado), Aba.WHATSAPP).completa


def test_pendencias_envio() -> None:
    fatos = _fatos(checklist={"perfil": False, "pagamento": False}, whatsapp=False)
    fatos = replace(fatos, detalhes={**fatos.detalhes, "perfil": "Falta preencher: endereço."})
    pend = pendencias_envio(avaliar_abas(fatos))
    assert len(pend) == 3
    assert pend[0] == "Loja: Falta preencher: endereço"
    assert pend[1].startswith("Pagamento:")
    assert pend[2].startswith("WhatsApp:")


def test_revisao_completa_depois_do_envio() -> None:
    for sit in (
        SituacaoAgente.AGUARDANDO_LIBERACAO,
        SituacaoAgente.LIBERADO,
        SituacaoAgente.SUSPENSO,
    ):
        assert _aba(avaliar_abas(_fatos(situacao=sit)), Aba.REVISAO).completa


# --- transicoes ---------------------------------------------------------------------------------

AO = SituacaoAgente.AGUARDANDO_ONBOARDING
AL = SituacaoAgente.AGUARDANDO_LIBERACAO
LB = SituacaoAgente.LIBERADO
SP = SituacaoAgente.SUSPENSO


def test_transicoes() -> None:
    # enviar
    assert enviar(AO, []) == AL
    for sit in (AL, LB, SP):
        with pytest.raises(TransicaoInvalida) as exc:
            enviar(sit, [])
        assert exc.value.situacao == sit
        assert exc.value.acao == "enviar"
    with pytest.raises(OnboardingIncompleto) as inc:
        enviar(AO, ["Loja: falta"])
    assert inc.value.pendencias == ["Loja: falta"]
    # liberar
    with pytest.raises(LiberacaoSemEnvio):
        liberar(AO, forcar=False)
    assert liberar(AO, forcar=True) == LB
    assert liberar(AL, forcar=False) == LB
    assert liberar(LB, forcar=False) == LB
    assert liberar(SP, forcar=False) == LB
    # suspender
    for sit in (AO, AL):
        with pytest.raises(TransicaoInvalida) as exc:
            suspender(sit)
        assert exc.value.acao == "suspender"
    assert suspender(LB) == SP
    assert suspender(SP) == SP


def test_ia_pode_responder() -> None:
    for sit in SituacaoAgente:
        assert ia_pode_responder(sit, e_simulador=True)
        assert ia_pode_responder(sit, e_simulador=False) is (sit is LB)


def test_ia_pausada_pelo_dono_cala_menos_no_simulador() -> None:
    for sit in SituacaoAgente:
        assert ia_pode_responder(sit, e_simulador=True, pausada=True)
        assert not ia_pode_responder(sit, e_simulador=False, pausada=True)
        assert ia_pode_responder(sit, e_simulador=False, pausada=False) is (sit is LB)


def test_negocio_editavel() -> None:
    assert negocio_editavel(AO) and negocio_editavel(AL)
    assert not negocio_editavel(LB) and not negocio_editavel(SP)


# --- aba opcional "Como sua loja atende" (M18) ---------------------------------------------------


def test_aba_atendimento_so_fica_completa_com_alguma_versao() -> None:
    sem = _aba(avaliar_abas(_fatos()), Aba.ATENDIMENTO)
    com = _aba(avaliar_abas(_fatos(perfil_enviado=True)), Aba.ATENDIMENTO)
    assert not sem.completa and com.completa
    assert not sem.adiavel and not sem.adiada


def test_aba_atendimento_nunca_e_pendencia() -> None:
    """Sem nenhuma versao do perfil o onboarding continua podendo ser enviado."""
    abas = avaliar_abas(_fatos(perfil_enviado=False))
    assert _aba(abas, Aba.ATENDIMENTO).pendencias == ()
    assert pendencias_envio(abas) == []
    assert enviar(SituacaoAgente.AGUARDANDO_ONBOARDING, pendencias_envio(abas)) is (
        SituacaoAgente.AGUARDANDO_LIBERACAO
    )


def test_aba_atendimento_nao_e_adiavel() -> None:
    assert Aba.ATENDIMENTO not in ABAS_ADIAVEIS
    abas = avaliar_abas(_fatos(adiadas=frozenset({Aba.ATENDIMENTO})))
    assert not _aba(abas, Aba.ATENDIMENTO).adiada


def test_perfil_sem_garantia_pendente() -> None:
    """Spec 029: o perfil so completa com a garantia; a pendencia se chama "Garantia"."""
    abas = avaliar_abas(_fatos(garantia=False))
    loja = _aba(abas, Aba.LOJA)
    assert not loja.completa
    assert loja.pendencias == ("Garantia",)
    assert pendencias_envio(abas) == ["Loja: Garantia"]
    assert _aba(avaliar_abas(_fatos(garantia=True)), Aba.LOJA).completa


def test_perfil_sem_garantia_e_sem_dados_lista_as_duas_pendencias() -> None:
    abas = avaliar_abas(_fatos(checklist={"perfil": False}, garantia=False))
    assert _aba(abas, Aba.LOJA).pendencias == ("preencha o perfil da loja", "Garantia")
