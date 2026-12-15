"""Casos de uso do onboarding e da liberacao (fakes em memoria, sem IO)."""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import uuid4

import pytest

from app.application.auth.contas import UsuarioNaoEncontrado
from app.application.config.modelos import ErrosDeValidacao, LojaNaoEncontrada
from app.application.onboarding import (
    CasosLiberacao,
    CasosOnboarding,
    ChecklistFalso,
    ConexaoWhatsappFalsa,
    RepositorioOnboardingEmMemoria,
    SituacaoLojasEmMemoria,
)
from app.application.onboarding.portas import SituacaoAtual
from app.application.relogio import RelogioParedeFalso
from app.domain.onboarding import (
    ABAS_ADIAVEIS,
    Aba,
    CanalAtendimento,
    Condicao,
    Erp,
    FaixaAtendimentos,
    FaixaTicket,
    FaixaVendedores,
    LiberacaoSemEnvio,
    Marca,
    Objetivo,
    OnboardingIncompleto,
    RespostasNegocio,
    SituacaoAgente,
    TransicaoInvalida,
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
AGORA = datetime(2026, 12, 2, 12, 0, tzinfo=UTC)


def _negocio() -> RespostasNegocio:
    return RespostasNegocio(
        atendimentos_mes=FaixaAtendimentos.DE_100_A_500,
        vendedores=FaixaVendedores.DE_2_A_5,
        condicao=Condicao.AMBOS,
        marcas=frozenset({Marca.APPLE}),
        aceita_troca=True,
        ticket_medio=FaixaTicket.DE_1500_A_3000,
        erp=Erp.NENHUM,
        canais=frozenset({CanalAtendimento.WHATSAPP}),
        objetivos=frozenset({Objetivo.QUALIFICAR}),
    )


class Cenario:
    def __init__(self, situacao: SituacaoAgente = SituacaoAgente.AGUARDANDO_ONBOARDING) -> None:
        self.loja = uuid4()
        self.repo = RepositorioOnboardingEmMemoria()
        self.situacoes = SituacaoLojasEmMemoria()
        self.situacoes.adicionar(self.loja, "Loja X", "dono@x.com", situacao)
        self.checklist = ChecklistFalso({c: True for c in CHAVES})
        self.whatsapp = ConexaoWhatsappFalsa(True)
        self.casos = CasosOnboarding(
            self.repo, self.situacoes, self.checklist, self.whatsapp, RelogioParedeFalso(AGORA)
        )
        self.liberacao = CasosLiberacao(self.situacoes, self.repo)


async def _completo(c: Cenario) -> None:
    await c.casos.salvar_negocio(c.loja, _negocio())


async def test_estado_inicial() -> None:
    c = Cenario()
    e = await c.casos.estado(c.loja)
    assert e.situacao == SituacaoAgente.AGUARDANDO_ONBOARDING
    assert e.total == 10
    assert e.concluidas == 8  # tudo menos Negocio e Revisao
    assert not e.pode_enviar
    assert e.negocio_editavel
    assert any(p.startswith("Sobre o seu negócio") for p in e.pendencias_envio)


async def test_loja_inexistente() -> None:
    c = Cenario()
    with pytest.raises(LojaNaoEncontrada):
        await c.casos.estado(uuid4())


async def test_salvar_negocio() -> None:
    c = Cenario()
    e = await c.casos.salvar_negocio(c.loja, _negocio())
    assert e.negocio == _negocio()
    assert e.pode_enviar
    assert e.concluidas == 9
    assert (await c.repo.obter(c.loja))[0] == _negocio()


async def test_salvar_negocio_parcial_e_permitido() -> None:
    c = Cenario()
    e = await c.casos.salvar_negocio(c.loja, RespostasNegocio(aceita_troca=False))
    assert not e.pode_enviar


async def test_salvar_negocio_invalido_vira_erro_de_validacao() -> None:
    c = Cenario()
    with pytest.raises(ErrosDeValidacao) as exc:
        await c.casos.salvar_negocio(c.loja, RespostasNegocio(erp=Erp.OUTRO))
    (erro,) = exc.value.erros
    assert erro.caminho == "erp_outro"
    assert erro.mensagem == "Diga qual sistema a loja usa"
    assert (await c.repo.obter(c.loja))[0] == RespostasNegocio()


@pytest.mark.parametrize("situacao", [SituacaoAgente.LIBERADO, SituacaoAgente.SUSPENSO])
async def test_negocio_so_leitura_depois_de_liberado(situacao: SituacaoAgente) -> None:
    c = Cenario(situacao)
    with pytest.raises(TransicaoInvalida):
        await c.casos.salvar_negocio(c.loja, _negocio())
    assert not (await c.casos.estado(c.loja)).negocio_editavel


async def test_adiar_completa_aba() -> None:
    c = Cenario()
    c.checklist.itens["taxas"] = False
    c.whatsapp.estado = False
    antes = await c.casos.estado(c.loja)
    assert antes.concluidas == 6
    e = await c.casos.salvar_adiadas(c.loja, frozenset({Aba.TAXAS, Aba.WHATSAPP}))
    assert e.concluidas == 8
    taxas = next(a for a in e.abas if a.aba == Aba.TAXAS)
    assert taxas.completa and taxas.adiada


async def test_aba_nao_adiavel_recusada() -> None:
    c = Cenario()
    with pytest.raises(ErrosDeValidacao) as exc:
        await c.casos.salvar_adiadas(c.loja, frozenset({Aba.LOJA, Aba.TAXAS}))
    assert exc.value.erros[0].caminho == "abas"
    assert (await c.repo.obter(c.loja))[1] == frozenset()
    for aba in (Aba.NEGOCIO, Aba.VENDEDORES, Aba.PRECO, Aba.PAGAMENTO, Aba.REVISAO):
        with pytest.raises(ErrosDeValidacao):
            await c.casos.salvar_adiadas(c.loja, frozenset({aba}))
    await c.casos.salvar_adiadas(c.loja, ABAS_ADIAVEIS)


async def test_whatsapp_fora_do_ar_pendencia() -> None:
    c = Cenario()
    await _completo(c)
    c.whatsapp.estado = None
    e = await c.casos.estado(c.loja)
    assert not e.pode_enviar
    assert "não foi possível conferir o WhatsApp agora" in e.pendencias_envio[0]


async def test_enviar_incompleto() -> None:
    c = Cenario()
    with pytest.raises(OnboardingIncompleto) as exc:
        await c.casos.enviar(c.loja)
    assert exc.value.pendencias
    atual = await c.situacoes.obter(c.loja)
    assert atual == SituacaoAtual(SituacaoAgente.AGUARDANDO_ONBOARDING, None)


async def test_enviar_grava_data_e_situacao() -> None:
    c = Cenario()
    await _completo(c)
    e = await c.casos.enviar(c.loja)
    assert e.situacao == SituacaoAgente.AGUARDANDO_LIBERACAO
    assert e.enviado_em == AGORA
    assert not e.pode_enviar
    assert await c.situacoes.obter(c.loja) == SituacaoAtual(
        SituacaoAgente.AGUARDANDO_LIBERACAO, AGORA
    )
    revisao = next(a for a in e.abas if a.aba == Aba.REVISAO)
    assert revisao.completa
    assert e.concluidas == 10


async def test_enviar_duas_vezes_e_invalido() -> None:
    c = Cenario()
    await _completo(c)
    await c.casos.enviar(c.loja)
    with pytest.raises(TransicaoInvalida):
        await c.casos.enviar(c.loja)


# --- liberacao ----------------------------------------------------------------------------------


async def test_listar_e_ver() -> None:
    c = Cenario()
    await _completo(c)
    (resumo,) = await c.liberacao.listar()
    assert resumo.loja_id == c.loja
    assert resumo.nome == "Loja X"
    assert resumo.email_dono == "dono@x.com"
    ver, respostas = await c.liberacao.ver("dono@x.com")
    assert ver == resumo
    assert respostas == _negocio()


async def test_ver_email_inexistente() -> None:
    c = Cenario()
    with pytest.raises(UsuarioNaoEncontrado):
        await c.liberacao.ver("ninguem@x.com")
    with pytest.raises(UsuarioNaoEncontrado):
        await c.liberacao.liberar("ninguem@x.com")
    with pytest.raises(UsuarioNaoEncontrado):
        await c.liberacao.suspender("ninguem@x.com")


async def test_liberar_exige_envio_ou_forcar() -> None:
    c = Cenario()
    with pytest.raises(LiberacaoSemEnvio):
        await c.liberacao.liberar("dono@x.com")
    assert (await c.situacoes.obter(c.loja))[0] == SituacaoAgente.AGUARDANDO_ONBOARDING  # type: ignore[index]
    assert await c.liberacao.liberar("dono@x.com", forcar=True) == SituacaoAgente.LIBERADO


async def test_liberar_e_suspender_depois_do_envio() -> None:
    c = Cenario()
    await _completo(c)
    await c.casos.enviar(c.loja)
    assert await c.liberacao.liberar("dono@x.com") == SituacaoAgente.LIBERADO
    # a data de envio nao se perde
    assert await c.situacoes.obter(c.loja) == SituacaoAtual(SituacaoAgente.LIBERADO, AGORA)
    assert await c.liberacao.suspender("dono@x.com") == SituacaoAgente.SUSPENSO
    assert await c.liberacao.liberar("dono@x.com") == SituacaoAgente.LIBERADO


async def test_suspender_antes_de_liberar_e_invalido() -> None:
    c = Cenario()
    with pytest.raises(TransicaoInvalida):
        await c.liberacao.suspender("dono@x.com")


async def test_sem_garantia_nao_envia_e_lista_a_pendencia() -> None:
    """Spec 029: loja sem garantia cadastrada nao envia o onboarding."""
    c = Cenario()
    c.checklist.garantia = None
    await _completo(c)
    e = await c.casos.estado(c.loja)
    assert not e.pode_enviar
    assert e.pendencias_envio == ["Loja: Garantia"]
    with pytest.raises(OnboardingIncompleto):
        await c.casos.enviar(c.loja)


async def test_garantia_por_tipo_completa_o_perfil() -> None:
    c = Cenario()
    c.checklist.garantia = None
    c.checklist.garantia_novo = "1 ano"
    c.checklist.garantia_seminovo = "90 dias"
    await _completo(c)
    assert (await c.casos.estado(c.loja)).pode_enviar
