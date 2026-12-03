"""Onboarding com a aba opcional "Como sua loja atende" (M18, #184)."""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID, uuid4

from app.application.onboarding import (
    CasosOnboarding,
    ChecklistFalso,
    ConexaoWhatsappFalsa,
    RepositorioOnboardingEmMemoria,
    SituacaoLojasEmMemoria,
)
from app.application.relogio import RelogioParedeFalso
from app.domain.onboarding import (
    Aba,
    CanalAtendimento,
    Condicao,
    Erp,
    FaixaAtendimentos,
    FaixaTicket,
    FaixaVendedores,
    Marca,
    Objetivo,
    RespostasNegocio,
    SituacaoAgente,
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


class PerfisFalsos:
    def __init__(self, com_versao: bool = False) -> None:
        self.com_versao = com_versao

    async def tem_versao(self, loja_id: UUID) -> bool:
        return self.com_versao


async def _cenario(
    perfis: PerfisFalsos | None,
) -> tuple[CasosOnboarding, UUID]:
    loja = uuid4()
    repo = RepositorioOnboardingEmMemoria()
    situacoes = SituacaoLojasEmMemoria()
    situacoes.adicionar(loja, "Loja X", "dono@x.com", SituacaoAgente.AGUARDANDO_ONBOARDING)
    casos = CasosOnboarding(
        repo,
        situacoes,
        ChecklistFalso({c: True for c in CHAVES}),
        ConexaoWhatsappFalsa(True),
        RelogioParedeFalso(datetime(2026, 12, 3, tzinfo=UTC)),
        perfis,
    )
    await casos.salvar_negocio(
        loja,
        RespostasNegocio(
            atendimentos_mes=FaixaAtendimentos.DE_100_A_500,
            vendedores=FaixaVendedores.DE_2_A_5,
            condicao=Condicao.AMBOS,
            marcas=frozenset({Marca.APPLE}),
            aceita_troca=True,
            ticket_medio=FaixaTicket.DE_1500_A_3000,
            erp=Erp.NENHUM,
            canais=frozenset({CanalAtendimento.WHATSAPP}),
            objetivos=frozenset({Objetivo.QUALIFICAR}),
        ),
    )
    return casos, loja


async def test_envia_normalmente_sem_nenhuma_versao_do_perfil() -> None:
    casos, loja = await _cenario(PerfisFalsos(False))
    estado = await casos.estado(loja)
    aba = next(a for a in estado.abas if a.aba is Aba.ATENDIMENTO)
    assert not aba.completa and estado.pode_enviar
    assert (await casos.enviar(loja)).situacao is SituacaoAgente.AGUARDANDO_LIBERACAO


async def test_aba_fica_completa_quando_existe_versao() -> None:
    casos, loja = await _cenario(PerfisFalsos(True))
    aba = next(a for a in (await casos.estado(loja)).abas if a.aba is Aba.ATENDIMENTO)
    assert aba.completa


async def test_progresso_nao_conta_a_aba_opcional() -> None:
    casos, loja = await _cenario(PerfisFalsos(False))
    estado = await casos.estado(loja)
    assert (estado.concluidas, estado.total) == (9, 10)


async def test_sem_a_porta_a_aba_fica_incompleta_e_nao_quebra() -> None:
    casos, loja = await _cenario(None)
    estado = await casos.estado(loja)
    assert estado.pode_enviar
