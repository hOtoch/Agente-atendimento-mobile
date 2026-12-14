"""Varredura de mensagens sem resposta (spec 031, SCRUM-173): a rede de seguranca da fila."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from app.application.agendamento import AgendadorEmMemoria, TravaEmMemoria
from app.application.canal import Canal
from app.application.relogio import RelogioFalso
from app.application.varredura_sem_resposta import (
    CAUSA_SEM_RESPOSTA,
    IDADE_MAXIMA,
    CandidataSemResposta,
    VarrerSemResposta,
)
from app.domain.resiliencia import SEM_RESPOSTA_APOS, AposFalha

AGORA = datetime(2026, 12, 12, 15, 0, tzinfo=UTC)


class LeituraFalsa:
    def __init__(self, candidatas: list[CandidataSemResposta]) -> None:
        self._candidatas = candidatas
        self.chamadas: list[tuple[datetime, datetime, int]] = []

    async def candidatas(
        self, *, antes_de: datetime, depois_de: datetime, limite: int
    ) -> list[CandidataSemResposta]:
        self.chamadas.append((antes_de, depois_de, limite))
        return self._candidatas


class GuardaFalsa:
    def __init__(self, atendem: set[UUID]) -> None:
        self._atendem = atendem

    async def ia_atende(self, loja_id: UUID, canal: Canal, contato: str) -> bool:
        return loja_id in self._atendem


class RecuperacaoFalsa:
    def __init__(self, decisao: AposFalha | None) -> None:
        self._decisao = decisao
        self.chamadas: list[tuple[UUID, str]] = []

    async def apos_falha(self, conversa_id: UUID, causa: str) -> AposFalha | None:
        self.chamadas.append((conversa_id, causa))
        return self._decisao


def _candidata(loja_id: UUID | None = None) -> CandidataSemResposta:
    return CandidataSemResposta(loja_id or uuid4(), uuid4(), Canal.WHATSAPP, "5511999990000")


def _varredura(
    candidatas: list[CandidataSemResposta],
    decisao: AposFalha | None = AposFalha.NOVA_TENTATIVA,
    *,
    liberadas: set[UUID] | None = None,
    trava: TravaEmMemoria | None = None,
    limite: int = 20,
) -> tuple[VarrerSemResposta, RecuperacaoFalsa, AgendadorEmMemoria, LeituraFalsa]:
    relogio = RelogioFalso()
    agendador = AgendadorEmMemoria(relogio)
    recuperacao = RecuperacaoFalsa(decisao)
    leitura = LeituraFalsa(candidatas)
    if liberadas is None:
        liberadas = {c.loja_id for c in candidatas}
    caso = VarrerSemResposta(
        leitura=leitura,
        guarda=GuardaFalsa(liberadas),
        recuperacao=recuperacao,
        agendador=agendador,
        trava=trava or TravaEmMemoria(relogio),
        agora=lambda: AGORA,
        limite=limite,
    )
    return caso, recuperacao, agendador, leitura


async def test_pergunta_pelas_mensagens_paradas_ha_mais_de_5_minutos() -> None:
    caso, _, _, leitura = _varredura([])
    await caso()
    assert leitura.chamadas == [(AGORA - SEM_RESPOSTA_APOS, AGORA - IDADE_MAXIMA, 20)]
    assert timedelta(minutes=5) == SEM_RESPOSTA_APOS


async def test_sem_resposta_chama_a_ia_de_novo() -> None:
    c = _candidata()
    caso, recuperacao, agendador, _ = _varredura([c], AposFalha.NOVA_TENTATIVA)
    assert await caso() == 1
    assert recuperacao.chamadas == [(c.conversa_id, CAUSA_SEM_RESPOSTA)]
    assert await agendador.pendente(c.conversa_id) is not None  # o turno foi agendado


async def test_ja_teve_nova_tentativa_vai_ao_vendedor_sem_agendar() -> None:
    c = _candidata()
    caso, recuperacao, agendador, _ = _varredura([c], AposFalha.VENDEDOR)
    assert await caso() == 1
    assert recuperacao.chamadas == [(c.conversa_id, CAUSA_SEM_RESPOSTA)]  # a regra unica decidiu
    assert await agendador.pendente(c.conversa_id) is None  # ja transferida: ninguem agenda


async def test_loja_com_a_ia_desligada_nao_age() -> None:
    c = _candidata()
    caso, recuperacao, agendador, _ = _varredura([c], liberadas=set())
    assert await caso() == 0
    assert recuperacao.chamadas == []
    assert await agendador.pendente(c.conversa_id) is None


async def test_ja_respondida_no_meio_do_caminho_nao_agenda() -> None:
    c = _candidata()
    caso, recuperacao, agendador, _ = _varredura([c], None)
    assert await caso() == 0
    assert len(recuperacao.chamadas) == 1  # a regra unica conferiu e viu que ja foi respondida
    assert await agendador.pendente(c.conversa_id) is None


async def test_conversa_com_turno_rodando_fica_para_o_proximo_minuto() -> None:
    c = _candidata()
    relogio = RelogioFalso()
    trava = TravaEmMemoria(relogio)
    assert await trava.adquirir(c.conversa_id, 300)  # o turno esta rodando
    caso, recuperacao, _, _ = _varredura([c], trava=trava)
    assert await caso() == 0
    assert recuperacao.chamadas == []


async def test_libera_a_trava_no_fim() -> None:
    c = _candidata()
    trava = TravaEmMemoria(RelogioFalso())
    caso, _, _, _ = _varredura([c], trava=trava)
    await caso()
    assert await trava.adquirir(c.conversa_id, 10)


async def test_uma_conversa_que_falha_nao_derruba_as_outras() -> None:
    ruim, boa = _candidata(), _candidata()

    class Quebra(RecuperacaoFalsa):
        async def apos_falha(self, conversa_id: UUID, causa: str) -> AposFalha | None:
            if conversa_id == ruim.conversa_id:
                raise RuntimeError("banco fora")
            return await super().apos_falha(conversa_id, causa)

    relogio = RelogioFalso()
    recuperacao = Quebra(AposFalha.NOVA_TENTATIVA)
    agendador = AgendadorEmMemoria(relogio)
    trava = TravaEmMemoria(relogio)
    caso = VarrerSemResposta(
        leitura=LeituraFalsa([ruim, boa]),
        guarda=GuardaFalsa({ruim.loja_id, boa.loja_id}),
        recuperacao=recuperacao,
        agendador=agendador,
        trava=trava,
        agora=lambda: AGORA,
    )
    assert await caso() == 1
    assert await agendador.pendente(boa.conversa_id) is not None
    assert await trava.adquirir(ruim.conversa_id, 10)  # a trava da que falhou foi liberada


async def test_respeita_o_limite_do_lote() -> None:
    caso, _, _, leitura = _varredura([], limite=7)
    await caso()
    assert leitura.chamadas[0][2] == 7


async def test_com_a_ia_fora_do_horario_a_varredura_nao_age() -> None:
    """Spec 034 (SCRUM-203): a guarda real, fora do horario, cala a varredura."""
    from .apoio_horario_ia import (
        DENTRO,
        FORA,
        SEGUNDA_A_SEXTA_9_18,
        Relogio,
        guarda_com_horario,
    )

    c = _candidata()
    for agora, esperado in ((FORA, 0), (DENTRO, 1)):
        relogio = RelogioFalso()
        agendador = AgendadorEmMemoria(relogio)
        recuperacao = RecuperacaoFalsa(AposFalha.NOVA_TENTATIVA)
        caso = VarrerSemResposta(
            leitura=LeituraFalsa([c]),
            guarda=guarda_com_horario(c.loja_id, SEGUNDA_A_SEXTA_9_18, Relogio(agora)),
            recuperacao=recuperacao,
            agendador=agendador,
            trava=TravaEmMemoria(relogio),
            agora=lambda: AGORA,
        )
        assert await caso() == esperado
        assert len(recuperacao.chamadas) == esperado
