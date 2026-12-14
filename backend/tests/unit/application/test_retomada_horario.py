"""RetomarAposHorario (spec 034, SCRUM-205): na abertura, a IA responde o que calou fora do horario.

Relogio falso e fakes das portas. A guarda e a real (`GuardaLiberacao` com horario falso), para
cobrir "ainda fora do horario nao retoma" e "loja que passou para 24h retoma no minuto seguinte".
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from app.application.agendamento import AgendadorEmMemoria, SemResposta, TravaEmMemoria
from app.application.agente.conversa_portas import (
    DONO_VENDEDOR,
    ConversasEmMemoria,
    EventosEmMemoria,
)
from app.application.agente.transcricao import CursorEntrada, RepositorioTranscricaoEmMemoria
from app.application.canal import Canal
from app.application.llm import BlocoTexto
from app.application.onboarding import SessoesSimuladorEmMemoria, SituacaoLojasEmMemoria
from app.application.onboarding.guarda import GuardaLiberacao
from app.application.relogio import RelogioFalso
from app.application.retomada_horario import (
    INSTRUCAO_RETOMADA,
    LIMITE_POR_RODADA,
    CandidataRetomada,
    RetomarAposHorario,
)
from app.domain.horario_ia import (
    EVENTO_RETOMOU_HORARIO,
    RETOMADA_MAXIMA,
    HorarioIa,
)
from app.domain.onboarding import SituacaoAgente

from .apoio_horario_ia import (
    DENTRO,
    FORA,
    SEGUNDA_A_SEXTA_9_18,
    HorariosFalsos,
    Relogio,
)

LOJA = uuid4()


class LeituraFalsa:
    def __init__(self, candidatas: list[CandidataRetomada]) -> None:
        self.candidatas_lidas = candidatas
        self.chamadas: list[tuple[datetime, int]] = []

    async def candidatas(
        self,
        *,
        agora: datetime,
        limite: int,
        excluir_lojas: frozenset[UUID] = frozenset(),
        excluir_conversas: frozenset[UUID] = frozenset(),
    ) -> list[CandidataRetomada]:
        """Como o SQL: a mais antiga primeiro (ordem da lista), sem as excluidas, ate `limite`."""
        self.chamadas.append((agora, limite))
        return [
            c
            for c in self.candidatas_lidas
            if c.loja_id not in excluir_lojas and c.conversa_id not in excluir_conversas
        ][:limite]


class DadosFalsos:
    """`DadosDoTurno` falso: a espera de cada conversa e o que foi rebobinado."""

    def __init__(self) -> None:
        self.esperas: dict[UUID, SemResposta | None] = {}
        self.rebobinadas: list[tuple[UUID, CursorEntrada]] = []

    async def sem_resposta(self, conversa_id: UUID) -> SemResposta | None:
        return self.esperas.get(conversa_id)

    async def rebobinar(self, conversa_id: UUID, primeira: CursorEntrada) -> None:
        self.rebobinadas.append((conversa_id, primeira))

    async def registrar_falha(self, conversa_id: UUID, mensagem_id: UUID, causa: str) -> int:
        raise AssertionError("a retomada nao conta falha")


class Cenario:
    def __init__(
        self,
        *,
        agora: datetime = DENTRO,
        horario: HorarioIa | None = SEGUNDA_A_SEXTA_9_18,
        situacao: SituacaoAgente = SituacaoAgente.LIBERADO,
    ) -> None:
        self.agora = Relogio(agora)
        self.relogio = RelogioFalso()
        self.horarios = HorariosFalsos(horario)
        situacoes = SituacaoLojasEmMemoria()
        situacoes.adicionar(LOJA, "Loja", "d@x.com", situacao)
        self.situacoes = situacoes
        self.guarda = GuardaLiberacao(
            situacoes, SessoesSimuladorEmMemoria(), self.horarios, agora=self.agora
        )
        self.conversas = ConversasEmMemoria()
        self.dados = DadosFalsos()
        self.transcricao = RepositorioTranscricaoEmMemoria()
        self.eventos = EventosEmMemoria()
        self.agendador = AgendadorEmMemoria(self.relogio)
        self.trava = TravaEmMemoria(self.relogio)
        self.candidatas: list[CandidataRetomada] = []
        self.leitura = LeituraFalsa(self.candidatas)

    def conversa(
        self,
        *,
        espera_ha: timedelta = timedelta(hours=3),
        dono: str = "ia",
        respondida: bool = False,
        loja: UUID = LOJA,
    ) -> CandidataRetomada:
        """Uma conversa calada pelo horario: o cliente escreveu `espera_ha` antes de `agora`."""
        lead_id = uuid4()
        conversa_id = self.conversas.criar_conversa(
            loja_id=loja, lead_id=lead_id, canal=Canal.WHATSAPP, contato="5511999990000", dono=dono
        )
        primeira_em = self.agora() - espera_ha
        self.dados.esperas[conversa_id] = (
            None if respondida else SemResposta(uuid4(), CursorEntrada(primeira_em, uuid4()))
        )
        candidata = CandidataRetomada(loja, lead_id, conversa_id, Canal.WHATSAPP, "5511999990000")
        self.candidatas.append(candidata)
        return candidata

    def caso(self, limite: int = LIMITE_POR_RODADA) -> RetomarAposHorario:
        return RetomarAposHorario(
            leitura=self.leitura,
            guarda=self.guarda,
            dados=self.dados,
            conversas=self.conversas,
            transcricao=self.transcricao,
            eventos=self.eventos,
            agendador=self.agendador,
            trava=self.trava,
            agora=self.agora,
            limite=limite,
        )


async def test_na_abertura_retoma_uma_vez_com_a_desculpa() -> None:
    c = Cenario()
    candidata = c.conversa()
    espera = c.dados.esperas[candidata.conversa_id]
    assert espera is not None

    assert await c.caso().executar() == 1

    transcricao = await c.transcricao.listar(candidata.conversa_id)
    assert len(transcricao) == 1
    assert transcricao[0].papel == "system"
    assert isinstance(transcricao[0].blocos[0], BlocoTexto)
    assert transcricao[0].blocos[0].texto == INSTRUCAO_RETOMADA
    assert "desculpa" in INSTRUCAO_RETOMADA
    assert c.dados.rebobinadas == [(candidata.conversa_id, espera.primeira)]
    assert [(e.tipo, e.lead_id) for e in c.eventos.registrados] == [
        (EVENTO_RETOMOU_HORARIO, candidata.lead_id)
    ]
    assert await c.agendador.pendente(candidata.conversa_id) is not None


async def test_pede_as_candidatas_com_agora_e_o_limite_de_20() -> None:
    c = Cenario()
    await c.caso().executar()
    assert c.leitura.chamadas == [(DENTRO, 20)]
    assert LIMITE_POR_RODADA == 20


async def test_respeita_o_limite_do_lote() -> None:
    c = Cenario()
    await c.caso(limite=7).executar()
    assert c.leitura.chamadas[0][1] == 7


async def test_ainda_fora_do_horario_nao_retoma() -> None:
    c = Cenario(agora=FORA)
    candidata = c.conversa()
    assert await c.caso().executar() == 0
    assert await c.transcricao.listar(candidata.conversa_id) == []
    assert c.dados.rebobinadas == []
    assert c.eventos.registrados == []
    assert await c.agendador.pendente(candidata.conversa_id) is None


async def test_loja_que_passou_para_24h_retoma_no_minuto_seguinte() -> None:
    c = Cenario(agora=FORA)
    candidata = c.conversa()
    caso = c.caso()
    assert await caso.executar() == 0  # fechada

    c.horarios.horario = HorarioIa.vinte_e_quatro_horas()
    c.agora.valor = FORA + timedelta(minutes=1)
    assert await caso.executar() == 1
    assert await c.agendador.pendente(candidata.conversa_id) is not None


async def test_loja_nao_liberada_nao_retoma() -> None:
    c = Cenario(situacao=SituacaoAgente.AGUARDANDO_LIBERACAO)
    c.conversa()
    assert await c.caso().executar() == 0
    assert c.eventos.registrados == []


async def test_mais_de_72h_sem_resposta_fica_de_fora() -> None:
    c = Cenario()
    velha = c.conversa(espera_ha=RETOMADA_MAXIMA + timedelta(minutes=1))
    assert await c.caso().executar() == 0
    assert await c.transcricao.listar(velha.conversa_id) == []
    assert c.eventos.registrados == []


async def test_exatamente_72h_ainda_retoma() -> None:
    c = Cenario()
    c.conversa(espera_ha=RETOMADA_MAXIMA)
    assert await c.caso().executar() == 1


async def test_respondida_pela_equipe_no_meio_do_caminho_fica_de_fora() -> None:
    c = Cenario()
    candidata = c.conversa(respondida=True)  # ha saida depois da ultima entrada
    assert await c.caso().executar() == 0
    assert await c.transcricao.listar(candidata.conversa_id) == []
    assert c.dados.rebobinadas == []
    assert c.eventos.registrados == []
    assert await c.agendador.pendente(candidata.conversa_id) is None


async def test_conversa_que_o_vendedor_assumiu_fica_de_fora() -> None:
    c = Cenario()
    candidata = c.conversa(dono=DONO_VENDEDOR)
    assert await c.caso().executar() == 0
    assert c.eventos.registrados == []
    assert await c.agendador.pendente(candidata.conversa_id) is None


async def test_conversa_com_turno_rodando_fica_para_o_proximo_minuto() -> None:
    c = Cenario()
    candidata = c.conversa()
    assert await c.trava.adquirir(candidata.conversa_id, 300)  # o turno esta rodando
    assert await c.caso().executar() == 0
    assert c.eventos.registrados == []
    assert await c.transcricao.listar(candidata.conversa_id) == []


async def test_libera_a_trava_no_fim() -> None:
    c = Cenario()
    candidata = c.conversa()
    await c.caso().executar()
    assert await c.trava.adquirir(candidata.conversa_id, 10)


async def test_uma_conversa_que_falha_nao_derruba_as_outras() -> None:
    c = Cenario()
    ruim, boa = c.conversa(), c.conversa()

    class Quebra(DadosFalsos):
        async def rebobinar(self, conversa_id: UUID, primeira: CursorEntrada) -> None:
            if conversa_id == ruim.conversa_id:
                raise RuntimeError("banco fora")
            await super().rebobinar(conversa_id, primeira)

    quebra = Quebra()
    quebra.esperas = c.dados.esperas
    c.dados = quebra
    assert await c.caso().executar() == 1
    assert await c.agendador.pendente(boa.conversa_id) is not None
    assert await c.trava.adquirir(ruim.conversa_id, 10)  # a trava da que falhou foi liberada


async def test_nao_conta_falha_nem_usa_a_recuperacao_do_turno() -> None:
    """`DadosFalsos.registrar_falha` levanta: se a retomada contasse falha, o teste quebraria."""
    c = Cenario()
    c.conversa()
    assert await c.caso().executar() == 1


def test_a_data_do_relogio_falso_e_utc() -> None:
    assert DENTRO.tzinfo is UTC


async def test_loja_que_nao_atende_nao_prende_o_lote_das_outras() -> None:
    """Revisao do PR #469 (2026-12-14): o lote era cortado antes de saber se a IA atende. Com as
    candidatas mais antigas de uma loja suspensa (ou ainda fechada) ocupando o lote inteiro, a
    retomada das outras lojas nao andava em nenhuma rodada."""
    c = Cenario()
    suspensa = uuid4()
    c.situacoes.adicionar(suspensa, "Suspensa", "s@x.com", SituacaoAgente.SUSPENSO)
    c.conversa(loja=suspensa, espera_ha=timedelta(hours=10))
    c.conversa(loja=suspensa, espera_ha=timedelta(hours=9))
    aberta = c.conversa(espera_ha=timedelta(hours=3))

    assert await c.caso(limite=2).executar() == 1
    assert await c.agendador.pendente(aberta.conversa_id) is not None


async def test_conversa_com_turno_rodando_nao_prende_o_lote() -> None:
    c = Cenario()
    ocupada = c.conversa(espera_ha=timedelta(hours=5))
    livre = c.conversa(espera_ha=timedelta(hours=3))
    assert await c.trava.adquirir(ocupada.conversa_id, 60)

    assert await c.caso(limite=1).executar() == 1
    assert await c.agendador.pendente(livre.conversa_id) is not None
    assert await c.agendador.pendente(ocupada.conversa_id) is None
