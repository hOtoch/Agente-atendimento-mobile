"""Debounce, reagendamento e trava por conversa, com relogio falso (sem Redis)."""

import asyncio
from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest

from app.application.agendamento import (
    AgendadorEmMemoria,
    ProcessarQuandoQuieto,
    RecuperarTurno,
    SemResposta,
    TravaEmMemoria,
)
from app.application.agente.transcricao import CursorEntrada
from app.application.relogio import RelogioFalso
from app.infra.fila import RelogioParede

JANELA = 4.0


class Cenario:
    def __init__(self) -> None:
        self.relogio = RelogioFalso(inicio=1000.0)
        self.agendador = AgendadorEmMemoria(self.relogio, janela_s=JANELA)
        self.trava = TravaEmMemoria(self.relogio)
        self.chamadas: list[tuple[UUID, float]] = []
        self.caso = self.novo_caso(self._processar)

    def novo_caso(self, processar: "object") -> ProcessarQuandoQuieto:
        return ProcessarQuandoQuieto(
            agendador=self.agendador,
            trava=self.trava,
            relogio=self.relogio,
            processar=processar,  # type: ignore[arg-type]
            janela_s=JANELA,
            trava_ttl_s=60.0,
            espera_trava_s=0.5,
        )

    async def _processar(self, conversa_id: UUID) -> None:
        self.chamadas.append((conversa_id, self.relogio.agora()))

    async def rodar(self) -> None:
        await self.agendador.rodar_ate_ocioso(self.caso)


async def test_tres_mensagens_em_2s_geram_um_processamento_depois_da_janela_da_ultima() -> None:
    c = Cenario()
    conversa = uuid4()
    await c.agendador.agendar(conversa)  # t=1000
    c.relogio.avancar(1.0)
    await c.agendador.agendar(conversa)  # t=1001
    c.relogio.avancar(1.0)
    await c.agendador.agendar(conversa)  # t=1002
    await c.rodar()
    assert c.chamadas == [(conversa, 1002.0 + JANELA)]


async def test_mensagem_apos_a_janela_gera_novo_processamento() -> None:
    c = Cenario()
    conversa = uuid4()
    await c.agendador.agendar(conversa)
    await c.rodar()
    c.relogio.avancar(30.0)
    await c.agendador.agendar(conversa)
    await c.rodar()
    assert len(c.chamadas) == 2


async def test_job_que_dispara_cedo_reagenda_para_o_fim_da_janela() -> None:
    c = Cenario()
    conversa = uuid4()
    await c.agendador.agendar(conversa)  # t=1000
    c.relogio.avancar(3.0)
    await c.agendador.agendar(conversa)  # t=1003 (ultima)
    # dispara na mao o job antigo (devido em 1004): so passou 1s desde a ultima.
    c.relogio.avancar(1.0)
    await c.caso(conversa)
    assert c.chamadas == []
    await c.rodar()
    assert c.chamadas == [(conversa, 1003.0 + JANELA)]


async def test_conversas_independentes_processam_cada_uma_no_seu_tempo() -> None:
    c = Cenario()
    a, b = uuid4(), uuid4()
    await c.agendador.agendar(a)  # 1000
    c.relogio.avancar(2.0)
    await c.agendador.agendar(b)  # 1002
    await c.rodar()
    assert c.chamadas == [(a, 1004.0), (b, 1006.0)]


async def test_trava_ocupada_reagenda_curto_e_processa_depois() -> None:
    c = Cenario()
    conversa = uuid4()
    assert await c.trava.adquirir(conversa, 60.0)  # outro worker processando
    await c.agendador.agendar(conversa)
    c.relogio.avancar(JANELA)
    await c.caso(conversa)
    assert c.chamadas == []
    await c.trava.liberar(conversa)
    await c.rodar()
    assert len(c.chamadas) == 1
    assert c.chamadas[0][1] >= 1000.0 + JANELA


async def test_trava_e_liberada_apos_processar_mesmo_com_erro() -> None:
    c = Cenario()
    conversa = uuid4()

    async def falha(_: UUID) -> None:
        raise RuntimeError("boom")

    caso = c.novo_caso(falha)
    await c.agendador.agendar(conversa)
    c.relogio.avancar(JANELA)
    with pytest.raises(RuntimeError):
        await caso(conversa)
    assert await c.trava.adquirir(conversa, 1.0)


async def test_trava_impede_processamento_concorrente_da_mesma_conversa() -> None:
    c = Cenario()
    conversa = uuid4()
    dentro = 0
    maximo = 0
    liberar_primeiro = asyncio.Event()

    async def lento(_: UUID) -> None:
        nonlocal dentro, maximo
        dentro += 1
        maximo = max(maximo, dentro)
        await liberar_primeiro.wait()
        dentro -= 1

    caso = c.novo_caso(lento)
    await c.agendador.agendar(conversa)
    c.relogio.avancar(JANELA)
    primeiro = asyncio.create_task(caso(conversa))
    await asyncio.sleep(0)
    await caso(conversa)  # segundo worker: trava ocupada, so reagenda
    assert maximo == 1
    liberar_primeiro.set()
    await primeiro


async def test_duas_conversas_processam_em_paralelo() -> None:
    c = Cenario()
    a, b = uuid4(), uuid4()
    ativos: set[UUID] = set()
    simultaneos = 0
    portao = asyncio.Event()

    async def processar(conversa_id: UUID) -> None:
        nonlocal simultaneos
        ativos.add(conversa_id)
        simultaneos = max(simultaneos, len(ativos))
        if len(ativos) == 2:
            portao.set()
        await asyncio.wait_for(portao.wait(), timeout=1)

    caso = c.novo_caso(processar)
    await c.agendador.agendar(a)
    await c.agendador.agendar(b)
    c.relogio.avancar(JANELA)
    await asyncio.gather(caso(a), caso(b))
    assert simultaneos == 2


async def test_trava_expira_pelo_ttl() -> None:
    relogio = RelogioFalso(inicio=0.0)
    trava = TravaEmMemoria(relogio)
    conversa = uuid4()
    assert await trava.adquirir(conversa, 10.0)
    assert not await trava.adquirir(conversa, 10.0)
    relogio.avancar(10.1)
    assert await trava.adquirir(conversa, 10.0)


async def test_job_sem_mensagem_pendente_nao_processa() -> None:
    c = Cenario()
    conversa = uuid4()
    await c.agendador.agendar(conversa)
    await c.rodar()
    await c.caso(conversa)  # job duplicado/atrasado: nada novo desde o ultimo processamento
    assert len(c.chamadas) == 1


async def test_mensagem_durante_o_processamento_nao_se_perde() -> None:
    c = Cenario()
    conversa = uuid4()
    chamadas: list[float] = []

    async def processar(conversa_id: UUID) -> None:
        chamadas.append(c.relogio.agora())
        if len(chamadas) == 1:
            c.relogio.avancar(1.0)
            await c.agendador.agendar(conversa_id)  # chega enquanto processa

    c.caso = c.novo_caso(processar)
    await c.agendador.agendar(conversa)
    await c.rodar()
    assert len(chamadas) == 2


async def test_tres_mensagens_com_6s_de_intervalo_geram_uma_resposta_so_com_a_janela_de_10s() -> (
    None
):
    relogio = RelogioFalso(inicio=1000.0)
    agendador = AgendadorEmMemoria(relogio, janela_s=10.0)
    chamadas: list[tuple[UUID, float]] = []

    async def processar(conversa_id: UUID) -> None:
        chamadas.append((conversa_id, relogio.agora()))

    caso = ProcessarQuandoQuieto(
        agendador=agendador,
        trava=TravaEmMemoria(relogio),
        relogio=relogio,
        processar=processar,
        janela_s=10.0,
    )
    conversa = uuid4()
    await agendador.agendar(conversa)  # t=1000
    relogio.avancar(6.0)
    await agendador.agendar(conversa)  # t=1006
    relogio.avancar(6.0)
    await agendador.agendar(conversa)  # t=1012
    await agendador.rodar_ate_ocioso(caso)
    assert chamadas == [(conversa, 1012.0 + 10.0)]


def test_janela_padrao_do_debounce() -> None:
    """A janela das Settings caiu para 6 s (spec 022); os padroes das classes seguem em 10 s."""
    from app.infra.settings import Settings

    assert Settings(_env_file=None).fila_janela_s == 6.0
    assert Settings(_env_file=None).fila_max_descartes == 2
    assert ProcessarQuandoQuieto.__init__.__kwdefaults__["janela_s"] == 10.0  # type: ignore[index]
    assert AgendadorEmMemoria.__init__.__kwdefaults__["janela_s"] == 10.0  # type: ignore[index]


class _TravaEspia(TravaEmMemoria):
    def __init__(self, relogio: RelogioFalso) -> None:
        super().__init__(relogio)
        self.renovacoes: list[tuple[UUID, float]] = []

    async def renovar(self, conversa_id: UUID, ttl_s: float) -> bool:
        self.renovacoes.append((conversa_id, ttl_s))
        return await super().renovar(conversa_id, ttl_s)


async def test_trava_renovada_durante_o_turno() -> None:
    """Turno mais longo que o ttl da trava: a renovacao impede que outro turno entre (SCRUM-170).

    Tempo real em escala pequena (ttl 0,1 s, renovacao a cada 0,03 s, turno de 0,3 s).
    """
    relogio = RelogioParede()
    trava = TravaEmMemoria(relogio)
    conversa = uuid4()
    agendador = AgendadorEmMemoria(relogio, janela_s=0.0)
    entrou_outro: list[bool] = []

    async def turno_longo(_: UUID) -> None:
        await asyncio.sleep(0.2)
        # passou do ttl original (0,1 s): sem renovacao, a trava ja teria vencido
        entrou_outro.append(await trava.adquirir(conversa, 1.0))
        await asyncio.sleep(0.1)

    caso = ProcessarQuandoQuieto(
        agendador=agendador,
        trava=trava,
        relogio=relogio,
        processar=turno_longo,
        janela_s=0.0,
        trava_ttl_s=0.1,
        renovacao_trava_s=0.03,
    )
    await agendador.agendar(conversa)
    await caso(conversa)

    assert entrou_outro == [False]
    assert await trava.adquirir(conversa, 1.0)  # liberada ao fim do turno


async def test_renovacao_para_ao_fim_do_turno_e_em_erro() -> None:
    relogio = RelogioFalso(inicio=1000.0)
    trava = _TravaEspia(relogio)
    conversa = uuid4()
    agendador = AgendadorEmMemoria(relogio, janela_s=0.0)

    async def falha(_: UUID) -> None:
        await asyncio.sleep(0.1)
        raise RuntimeError("boom")

    caso = ProcessarQuandoQuieto(
        agendador=agendador,
        trava=trava,
        relogio=relogio,
        processar=falha,
        janela_s=0.0,
        trava_ttl_s=60.0,
        renovacao_trava_s=0.02,
    )
    await agendador.agendar(conversa)
    with pytest.raises(RuntimeError):
        await caso(conversa)
    feitas = len(trava.renovacoes)
    assert feitas >= 2
    assert all(ttl == 60.0 for _, ttl in trava.renovacoes)
    await asyncio.sleep(0.1)
    assert len(trava.renovacoes) == feitas  # tarefa de renovacao cancelada


async def test_renovar_trava_em_memoria_so_se_ocupada() -> None:
    relogio = RelogioFalso(inicio=1000.0)
    trava = TravaEmMemoria(relogio)
    conversa = uuid4()
    assert not await trava.renovar(conversa, 10.0)  # ninguem e dono
    assert await trava.adquirir(conversa, 10.0)
    relogio.avancar(8.0)
    assert await trava.renovar(conversa, 10.0)
    relogio.avancar(8.0)
    assert not await trava.adquirir(conversa, 10.0)  # renovada: segue ocupada
    relogio.avancar(3.0)
    assert not await trava.renovar(conversa, 10.0)  # venceu: nao ressuscita


# --- turno que falha, estoura ou e cancelado (spec 031, SCRUM-172) ----------------------------


class _DadosFalsos:
    """`DadosDoTurno` em memoria: o teste diz se a conversa ja tem resposta."""

    def __init__(self, conversa: UUID) -> None:
        self.conversa = conversa
        self.primeira = CursorEntrada(datetime(2026, 12, 12, 10, 0, tzinfo=UTC), uuid4())
        self.ultima_entrada = uuid4()
        self.respondida = False
        self.rebobinados: list[CursorEntrada] = []
        self.falhas: list[tuple[UUID, str]] = []
        self.quebrar_ao_registrar = False

    async def sem_resposta(self, conversa_id: UUID) -> SemResposta | None:
        if self.respondida:
            return None
        return SemResposta(mensagem_id=self.ultima_entrada, primeira=self.primeira)

    async def rebobinar(self, conversa_id: UUID, primeira: CursorEntrada) -> None:
        self.rebobinados.append(primeira)

    async def registrar_falha(self, conversa_id: UUID, mensagem_id: UUID, causa: str) -> int:
        if self.quebrar_ao_registrar:
            raise ConnectionError("banco fora")
        self.falhas.append((mensagem_id, causa))
        return sum(1 for m, _ in self.falhas if m == mensagem_id)


class _Falha:
    """Cenario com recuperacao: `processar` falha as primeiras `falhar_vezes` chamadas."""

    def __init__(self, erro: BaseException, *, falhar_vezes: int = 99) -> None:
        self.relogio = RelogioFalso(inicio=1000.0)
        self.agendador = AgendadorEmMemoria(self.relogio, janela_s=JANELA)
        self.trava = _TravaEspia(self.relogio)
        self.conversa = uuid4()
        self.dados = _DadosFalsos(self.conversa)
        self.vendedor: list[UUID] = []
        self.chamadas = 0
        self._erro = erro
        self._falhar_vezes = falhar_vezes
        self.caso = ProcessarQuandoQuieto(
            agendador=self.agendador,
            trava=self.trava,
            relogio=self.relogio,
            processar=self._processar,
            janela_s=JANELA,
            trava_ttl_s=60.0,
            renovacao_trava_s=0.02,
            recuperacao=RecuperarTurno(dados=self.dados, passar_ao_vendedor=self._vendedor),
        )

    async def _processar(self, conversa_id: UUID) -> None:
        self.chamadas += 1
        if self.chamadas <= self._falhar_vezes:
            await asyncio.sleep(0.05)  # a renovacao da trava roda durante o turno
            raise self._erro

    async def _vendedor(self, conversa_id: UUID) -> None:
        self.vendedor.append(conversa_id)

    async def rodar(self) -> None:
        await self.agendador.agendar(self.conversa)
        await self.agendador.rodar_ate_ocioso(self.caso)

    async def trava_livre_e_sem_renovacao(self) -> bool:
        feitas = len(self.trava.renovacoes)
        await asyncio.sleep(0.1)
        return len(self.trava.renovacoes) == feitas and await self.trava.adquirir(
            self.conversa, 1.0
        )


async def test_turno_estourado_rebobina_e_reagenda() -> None:
    c = _Falha(TimeoutError("turno estourou"), falhar_vezes=1)
    await c.rodar()
    assert c.chamadas == 2  # nova tentativa: o job reagendado roda e responde
    assert c.dados.falhas == [(c.dados.ultima_entrada, "tempo")]
    assert c.dados.rebobinados == [c.dados.primeira]
    assert c.vendedor == []
    assert await c.agendador.pendente(c.conversa) is None  # a 2a rodada concluiu
    assert await c.trava_livre_e_sem_renovacao()


async def test_erro_do_turno_conta_como_causa_erro() -> None:
    c = _Falha(RuntimeError("boom"), falhar_vezes=1)
    await c.rodar()
    assert c.dados.falhas == [(c.dados.ultima_entrada, "erro")]
    assert c.chamadas == 2


async def test_segunda_falha_passa_ao_vendedor() -> None:
    c = _Falha(TimeoutError("turno estourou"))
    await c.rodar()
    assert c.chamadas == 2  # 1a falha: nova tentativa; 2a: vendedor, sem 3a tentativa
    assert [causa for _, causa in c.dados.falhas] == ["tempo", "tempo"]
    assert c.vendedor == [c.conversa]
    assert await c.agendador.pendente(c.conversa) is None  # nada mais a reprocessar
    assert await c.trava_livre_e_sem_renovacao()


async def test_nao_rebobina_nem_reagenda_quando_ja_houve_saida() -> None:
    c = _Falha(RuntimeError("falhou depois de responder"))
    c.dados.respondida = True
    await c.rodar()  # nao levanta: a conversa esta respondida
    assert c.chamadas == 1
    assert c.dados.rebobinados == []
    assert c.dados.falhas == []
    assert c.vendedor == []
    assert await c.agendador.pendente(c.conversa) is None


async def test_cancelado_rebobina_e_repropaga() -> None:
    c = _Falha(asyncio.CancelledError())
    await c.agendador.agendar(c.conversa)
    c.relogio.avancar(JANELA)
    with pytest.raises(asyncio.CancelledError):
        await c.caso(c.conversa)
    assert c.dados.rebobinados == [c.dados.primeira]
    assert c.dados.falhas == []  # deploy nao e falha: sem evento
    assert c.vendedor == []
    assert await c.agendador.pendente(c.conversa) is not None  # o arq roda o job de novo
    assert await c.trava_livre_e_sem_renovacao()


async def test_cancelado_com_conversa_respondida_nao_rebobina() -> None:
    c = _Falha(asyncio.CancelledError())
    c.dados.respondida = True
    await c.agendador.agendar(c.conversa)
    c.relogio.avancar(JANELA)
    with pytest.raises(asyncio.CancelledError):
        await c.caso(c.conversa)
    assert c.dados.rebobinados == []


async def test_falha_ao_recuperar_levanta_o_erro_original() -> None:
    c = _Falha(RuntimeError("erro do turno"))
    c.dados.quebrar_ao_registrar = True
    await c.agendador.agendar(c.conversa)
    c.relogio.avancar(JANELA)
    with pytest.raises(RuntimeError, match="erro do turno"):
        await c.caso(c.conversa)
    assert await c.trava_livre_e_sem_renovacao()


async def test_sem_recuperacao_o_erro_sobe_como_antes() -> None:
    c = Cenario()

    async def falha(_: UUID) -> None:
        raise RuntimeError("boom")

    caso = c.novo_caso(falha)
    conversa = uuid4()
    await c.agendador.agendar(conversa)
    c.relogio.avancar(JANELA)
    with pytest.raises(RuntimeError):
        await caso(conversa)
