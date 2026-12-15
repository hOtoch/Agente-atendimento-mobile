"""RetornarIA: a IA volta sozinha quando o vendedor nao responde (fakes de leitura e handoff)."""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import pytest

from app.application.agendamento import AgendadorEmMemoria, TravaEmMemoria
from app.application.agente.conversa_portas import (
    DONO_VENDEDOR,
    ConversasEmMemoria,
    EventosEmMemoria,
)
from app.application.agente.transcricao import CursorEntrada, RepositorioTranscricaoEmMemoria
from app.application.canal import Canal, MensagemSaida, TipoMensagem
from app.application.config.modelos import PerfilLoja
from app.application.followup import CandidatoFollowup
from app.application.handoff import MOTIVO_IA_RETORNOU, ConflitoDono
from app.application.llm import BlocoTexto, MensagemLLM
from app.application.onboarding import (
    GuardaLiberacao,
    SessoesSimuladorEmMemoria,
    SituacaoLojasEmMemoria,
)
from app.application.painel.eventos import EventoMensagemNova
from app.application.relogio import RelogioFalso
from app.application.retorno_ia import RetornarIA
from app.domain.onboarding import SituacaoAgente
from app.domain.perfil_atendimento import (
    PerfilAtendimento,
    RespostasAtendimento,
    Ritmo,
    TomPartida,
    UsoEmoji,
)
from app.domain.retorno_ia import MotivoRetorno, SituacaoEspera

LOJA = uuid4()
LEAD = uuid4()
# quinta 2026-12-03, 12:00 em Sao Paulo (UTC-3)
AGORA = datetime(2026, 12, 3, 15, 0, tzinfo=UTC)
HORARIOS = {d: "09:00-18:00" for d in ("seg", "ter", "qua", "qui", "sex")}


class LeituraFalsa:
    def __init__(self, situacao: SituacaoEspera | None) -> None:
        self.situacao_atual = situacao
        self.chamadas = 0

    async def candidatas(self, agora: datetime) -> list[tuple[UUID, UUID]]:
        return []

    async def situacao(self, conversa_id: UUID, agora: datetime) -> SituacaoEspera | None:
        self.chamadas += 1
        return self.situacao_atual


@dataclass
class HandoffFalso:
    chamadas: list[tuple[str, dict[str, Any]]] = field(default_factory=list)
    conflito: bool = False
    falha_no_aviso: bool = False

    async def devolver(
        self, loja_id: UUID, lead_id: UUID, *, automatico: bool = False,
        frase_retorno: str | None = None, motivo_retorno: MotivoRetorno | None = None,
    ) -> object:  # fmt: skip
        if self.conflito:
            raise ConflitoDono("ja e da IA")
        self.chamadas.append(
            (
                "devolver",
                {
                    "lead": lead_id,
                    "automatico": automatico,
                    "frase": frase_retorno,
                    "motivo": motivo_retorno,
                },
            )
        )
        return object()

    async def avisar_sem_transferir(self, loja_id: UUID, lead_id: UUID, motivo: str) -> object:
        if self.falha_no_aviso:
            raise ConnectionError("whatsapp fora")
        self.chamadas.append(("avisar", {"lead": lead_id, "motivo": motivo}))
        return object()


class PerfisFalsos:
    def __init__(self, horarios: dict[str, str] | None) -> None:
        self.horarios = horarios

    async def obter_perfil(self, loja_id: UUID) -> PerfilLoja | None:
        if self.horarios is None:
            return None
        return PerfilLoja(
            nome_exibicao="Loja",
            tom_de_voz="",
            endereco="Rua A, 1",
            horarios=self.horarios,
            whatsapp_contato="",
        )


class RedatorFalso:
    def __init__(self, texto: str | None = "Conseguiu ver o iPhone?", erro: bool = False) -> None:
        self.texto = texto
        self.erro = erro
        self.candidatos: list[CandidatoFollowup] = []

    async def redigir_retomada(self, candidato: CandidatoFollowup) -> str | None:
        self.candidatos.append(candidato)
        if self.erro:
            raise RuntimeError("llm fora")
        return self.texto


class CanalFalso:
    def __init__(self) -> None:
        self.enviadas: list[MensagemSaida] = []

    async def enviar(self, msg: MensagemSaida) -> None:
        self.enviadas.append(msg)


class PainelFalso:
    def __init__(self) -> None:
        self.eventos: list[Any] = []

    async def publicar(self, loja_id: UUID, evento: Any) -> None:
        self.eventos.append((loja_id, evento))


def _situacao(**kw: Any) -> SituacaoEspera:
    """Espera comum (opcoes A e B desligadas); `calado=True` monta o caso da opcao B."""
    base: dict[str, Any] = {
        "dono_vendedor": True,
        "transferido_em": None,
        "ultima_fala_vendedor_em": None,
        "primeira_espera_em": AGORA - timedelta(minutes=5),
        "cliente_escreveu_desde_transferencia": True,
        "prazo_min": 5,
        "apos_fala_vendedor": False,
        "cliente_calado": False,
        "prazo_calado_min": 15,
    }
    if kw.pop("vendedor_falou_desde_transferencia", False):
        base["ultima_fala_vendedor_em"] = AGORA
    if kw.pop("calado", False):
        base.update(
            transferido_em=AGORA - timedelta(minutes=20),
            primeira_espera_em=None,
            cliente_escreveu_desde_transferencia=False,
            cliente_calado=True,
        )
    base.update(kw)
    return SituacaoEspera(**base)


@dataclass
class Ambiente:
    caso: RetornarIA
    conversa_id: UUID
    leitura: LeituraFalsa
    handoff: HandoffFalso
    eventos: EventosEmMemoria
    agendador: AgendadorEmMemoria
    trava: TravaEmMemoria
    transcricao: RepositorioTranscricaoEmMemoria
    conversas: ConversasEmMemoria
    relogio: RelogioFalso
    redator: RedatorFalso
    canal: CanalFalso
    painel: PainelFalso
    agora: list[datetime] = field(default_factory=lambda: [AGORA])


def _guarda(situacao: SituacaoAgente) -> GuardaLiberacao:
    situacoes = SituacaoLojasEmMemoria()
    situacoes.adicionar(LOJA, "Loja", "d@x.com", situacao)
    return GuardaLiberacao(situacoes, SessoesSimuladorEmMemoria())


def _ambiente(
    situacao: SituacaoEspera | None = None,
    *,
    horarios: dict[str, str] | None = HORARIOS,
    guarda: GuardaLiberacao | None = None,
    agora: datetime = AGORA,
    redator: RedatorFalso | None = None,
    perfis_ativos: object | None = None,
) -> Ambiente:
    conversas = ConversasEmMemoria()
    conversa_id = conversas.criar_conversa(
        loja_id=LOJA, lead_id=LEAD, canal=Canal.WHATSAPP, contato="5511", dono=DONO_VENDEDOR
    )
    leitura = LeituraFalsa(situacao or _situacao(primeira_espera_em=agora - timedelta(minutes=5)))
    handoff = HandoffFalso()
    eventos = EventosEmMemoria()
    relogio = RelogioFalso()
    agendador = AgendadorEmMemoria(relogio)
    trava = TravaEmMemoria(relogio)
    transcricao = RepositorioTranscricaoEmMemoria()
    redator = redator or RedatorFalso()
    canal = CanalFalso()
    painel = PainelFalso()
    caso = RetornarIA(
        conversas=conversas,
        leitura=leitura,
        handoff=handoff,
        transcricao=transcricao,
        perfis=PerfisFalsos(horarios),
        eventos=eventos,
        agendador=agendador,
        trava=trava,
        agora=lambda: agora,
        guarda=guarda,
        redator=redator,
        canais={Canal.WHATSAPP: canal},
        saidas=conversas,
        painel=painel,
        perfis_ativos=perfis_ativos,  # type: ignore[arg-type]
    )
    return Ambiente(caso, conversa_id, leitura, handoff, eventos, agendador, trava, transcricao,
                    conversas, relogio, redator, canal, painel)  # fmt: skip


async def test_devolve_agenda_e_avisa() -> None:
    a = _ambiente()

    assert await a.caso(a.conversa_id) is True

    assert [c[0] for c in a.handoff.chamadas] == ["devolver", "avisar"]
    devolucao = a.handoff.chamadas[0][1]
    assert devolucao["automatico"] is True
    assert devolucao["frase"] == "O vendedor está ocupado agora; enquanto isso eu sigo com você."
    assert devolucao["motivo"] is MotivoRetorno.ESPERA  # a instrucao da IA depende do motivo
    assert a.handoff.chamadas[1][1] == {"lead": LEAD, "motivo": MOTIVO_IA_RETORNOU}
    (evento,) = a.eventos.registrados
    assert evento.tipo == "ia_retornou"
    assert evento.payload == {
        "minutos_espera": 5,
        "dentro_do_horario": True,
        "motivo": "espera",
    }
    assert (evento.loja_id, evento.lead_id) == (LOJA, LEAD)
    assert await a.agendador.pendente(a.conversa_id) is not None  # a IA vai responder


async def test_frase_fora_do_horario_amanha_9h() -> None:
    noite = datetime(2026, 12, 3, 1, 0, tzinfo=UTC)  # 22h de quarta em Sao Paulo
    a = _ambiente(_situacao(primeira_espera_em=noite - timedelta(minutes=7)), agora=noite)

    assert await a.caso(a.conversa_id) is True

    assert "amanhã às 9h" in a.handoff.chamadas[0][1]["frase"]
    assert a.eventos.registrados[0].payload == {
        "minutos_espera": 7,
        "dentro_do_horario": False,
        "motivo": "espera",
    }


async def test_frase_sem_horario_cadastrado() -> None:
    a = _ambiente(horarios=None)

    assert await a.caso(a.conversa_id) is True

    assert "assim que puder" in a.handoff.chamadas[0][1]["frase"]


@pytest.mark.parametrize(
    "situacao",
    [
        _situacao(vendedor_falou_desde_transferencia=True),
        _situacao(prazo_min=None),
        _situacao(dono_vendedor=False),
        _situacao(primeira_espera_em=None),
        _situacao(primeira_espera_em=AGORA - timedelta(minutes=4, seconds=59)),
    ],
    ids=["vendedor_falou", "prazo_nulo", "dono_ia", "sem_espera", "antes_do_prazo"],
)
async def test_sem_condicao_nao_faz_nada(situacao: SituacaoEspera) -> None:
    a = _ambiente(situacao)

    assert await a.caso(a.conversa_id) is True

    assert a.handoff.chamadas == []
    assert a.eventos.registrados == []
    assert await a.agendador.pendente(a.conversa_id) is None


async def test_situacao_inexistente_nao_faz_nada() -> None:
    a = _ambiente()
    a.leitura.situacao_atual = None
    assert await a.caso(a.conversa_id) is True
    assert a.handoff.chamadas == []


async def test_loja_nao_liberada_nao_envia_nada() -> None:
    a = _ambiente(guarda=_guarda(SituacaoAgente.AGUARDANDO_LIBERACAO))

    assert await a.caso(a.conversa_id) is True

    assert a.handoff.chamadas == []
    assert a.eventos.registrados == []


async def test_loja_liberada_volta() -> None:
    a = _ambiente(guarda=_guarda(SituacaoAgente.LIBERADO))
    assert await a.caso(a.conversa_id) is True
    assert [c[0] for c in a.handoff.chamadas] == ["devolver", "avisar"]


async def test_trava_ocupada_devolve_false_e_nao_le_nada() -> None:
    a = _ambiente()
    assert await a.trava.adquirir(a.conversa_id, 60.0)

    assert await a.caso(a.conversa_id) is False

    assert a.handoff.chamadas == []
    assert a.leitura.chamadas == 0


async def test_libera_a_trava_no_fim() -> None:
    a = _ambiente()
    await a.caso(a.conversa_id)
    assert await a.trava.adquirir(a.conversa_id, 60.0)  # livre de novo


async def test_libera_a_trava_mesmo_com_erro() -> None:
    a = _ambiente()

    async def quebra(*_: Any, **__: Any) -> object:
        raise RuntimeError("banco caiu")

    a.handoff.devolver = quebra  # type: ignore[method-assign]
    with pytest.raises(RuntimeError):
        await a.caso(a.conversa_id)
    assert await a.trava.adquirir(a.conversa_id, 60.0)


async def test_conflito_de_dono_nao_grava_evento_nem_agenda() -> None:
    a = _ambiente()
    a.handoff.conflito = True

    assert await a.caso(a.conversa_id) is True

    assert a.eventos.registrados == []
    assert await a.agendador.pendente(a.conversa_id) is None


async def test_falha_no_aviso_ao_vendedor_nao_desfaz_a_devolucao() -> None:
    a = _ambiente()
    a.handoff.falha_no_aviso = True

    assert await a.caso(a.conversa_id) is True

    assert [e.tipo for e in a.eventos.registrados] == ["ia_retornou"]
    assert await a.agendador.pendente(a.conversa_id) is not None


async def test_rebobina_o_cursor_para_a_ia_responder_o_que_ficou_pendente() -> None:
    a = _ambiente()
    entrada = a.conversas.adicionar_entrada(a.conversa_id, "tem o 16?")
    espera = a.conversas._conversas[a.conversa_id].entradas[0]
    # a rodada "dono vendedor" ja consumiu a entrada, sem responder
    await a.transcricao.marcar_consumidas(
        a.conversa_id, CursorEntrada(entrada.criado_em, entrada.id)
    )
    a.leitura.situacao_atual = replace(_situacao(), primeira_espera_em=espera.criado_em)
    a.caso._agora = lambda: espera.criado_em + timedelta(minutes=5)  # type: ignore[attr-defined]

    assert await a.caso(a.conversa_id) is True

    cursor = await a.transcricao.consumido_ate(a.conversa_id)
    pendentes = await a.conversas.entradas_novas(a.conversa_id, cursor)
    assert [e.id for e in pendentes] == [entrada.id]


async def test_nao_avanca_cursor_que_ja_esta_antes_da_espera() -> None:
    a = _ambiente()
    antigo = CursorEntrada(AGORA - timedelta(hours=1), uuid4())
    await a.transcricao.marcar_consumidas(a.conversa_id, antigo)

    await a.caso(a.conversa_id)

    assert await a.transcricao.consumido_ate(a.conversa_id) == antigo


async def test_restaura_o_cursor_se_a_devolucao_nao_cabe() -> None:
    a = _ambiente()
    depois = CursorEntrada(AGORA, uuid4())
    await a.transcricao.marcar_consumidas(a.conversa_id, depois)
    a.handoff.conflito = True

    await a.caso(a.conversa_id)

    assert await a.transcricao.consumido_ate(a.conversa_id) == depois


async def test_espera_como_hoje() -> None:
    """ESPERA nao envia nada ao cliente (a IA responde no turno agendado) nem chama o redator."""
    a = _ambiente()

    assert await a.caso(a.conversa_id) is True

    assert [c[0] for c in a.handoff.chamadas] == ["devolver", "avisar"]
    assert a.handoff.chamadas[0][1]["frase"] is not None
    assert a.canal.enviadas == []
    assert a.redator.candidatos == []
    assert await a.agendador.pendente(a.conversa_id) is not None


async def test_opcao_a_vendedor_falou_e_a_ia_volta() -> None:
    a = _ambiente(
        _situacao(
            ultima_fala_vendedor_em=AGORA - timedelta(minutes=20),
            apos_fala_vendedor=True,
            primeira_espera_em=AGORA - timedelta(minutes=6),
        )
    )

    assert await a.caso(a.conversa_id) is True

    assert a.eventos.registrados[0].payload["motivo"] == "espera"
    assert await a.agendador.pendente(a.conversa_id) is not None


# --- opcao B: cliente calado ---------------------------------------------------------------


async def test_calado_devolve_envia_frase_e_retomada() -> None:
    a = _ambiente(_situacao(calado=True))

    assert await a.caso(a.conversa_id) is True

    assert [c[0] for c in a.handoff.chamadas] == ["devolver", "avisar"]
    devolucao = a.handoff.chamadas[0][1]
    assert devolucao["automatico"] is True
    assert devolucao["frase"] is None  # a frase vai na mensagem, nao no estado
    assert devolucao["motivo"] is MotivoRetorno.CALADO
    assert a.handoff.chamadas[1][1] == {"lead": LEAD, "motivo": MOTIVO_IA_RETORNOU}
    (saida,) = a.canal.enviadas
    assert saida.tipo is TipoMensagem.TEXTO
    assert saida.destinatario == "5511"
    assert saida.texto == (
        "O vendedor está ocupado agora; enquanto isso eu sigo com você. Conseguiu ver o iPhone?"
    )
    (registrada,) = a.conversas.saidas
    assert registrada == (a.conversa_id, saida)
    historico = await a.transcricao.listar(a.conversa_id)
    assert historico[-1] == MensagemLLM("assistant", [BlocoTexto(saida.texto or "")])
    (evento,) = a.eventos.registrados
    assert evento.payload == {
        "minutos_espera": 20,
        "dentro_do_horario": True,
        "motivo": "calado",
    }
    assert await a.agendador.pendente(a.conversa_id) is None  # sem turno do agente
    (publicado,) = a.painel.eventos
    assert isinstance(publicado[1], EventoMensagemNova)
    assert (publicado[1].autor, publicado[1].direcao) == ("ia", "saida")
    assert a.redator.candidatos[0].conversa_id == a.conversa_id


async def test_calado_sem_llm_envia_so_a_frase() -> None:
    for redator in (RedatorFalso(erro=True), RedatorFalso(texto=None), RedatorFalso(texto="  ")):
        a = _ambiente(_situacao(calado=True), redator=redator)

        assert await a.caso(a.conversa_id) is True

        (saida,) = a.canal.enviadas
        assert saida.texto == "O vendedor está ocupado agora; enquanto isso eu sigo com você."


class _LeitorDeVoz:
    def __init__(self, perfil: PerfilAtendimento | None) -> None:
        self.perfil = perfil

    async def perfil_ativo(self, loja_id: UUID) -> PerfilAtendimento | None:
        return self.perfil


def _voz(versao: UUID | None) -> PerfilAtendimento:
    return PerfilAtendimento(
        respostas=RespostasAtendimento(
            tom=TomPartida.DESCONTRAIDO,
            emoji=UsoEmoji.POUCOS,
            ritmo=Ritmo.CONSULTIVO,
            diferenciais=frozenset(),
        ),
        versao_id=versao,
    )


async def test_retorno_leva_a_versao() -> None:
    """EQ-326 (spec 045): a retomada do retorno da IA grava a versao do perfil em vigor."""
    versao = uuid4()
    a = _ambiente(_situacao(calado=True), perfis_ativos=_LeitorDeVoz(_voz(versao)))

    await a.caso(a.conversa_id)

    (saida,) = a.canal.enviadas
    assert saida.perfil_versao_id == versao
    assert [m.perfil_versao_id for _, m in a.conversas.saidas] == [versao]


async def test_retorno_sem_perfil_sai_sem_versao() -> None:
    a = _ambiente(_situacao(calado=True))

    await a.caso(a.conversa_id)

    (saida,) = a.canal.enviadas
    assert saida.perfil_versao_id is None


async def test_calado_retomada_com_valor_e_descartada() -> None:
    a = _ambiente(_situacao(calado=True), redator=RedatorFalso(texto="O iPhone sai por R$ 5.000"))

    await a.caso(a.conversa_id)

    (saida,) = a.canal.enviadas
    assert "5.000" not in (saida.texto or "")


async def test_calado_fora_do_horario_nao_retorna() -> None:
    noite = datetime(2026, 12, 3, 1, 0, tzinfo=UTC)  # 22h em Sao Paulo
    situacao = _situacao(calado=True, transferido_em=noite - timedelta(minutes=20))
    a = _ambiente(situacao, agora=noite)

    assert await a.caso(a.conversa_id) is True

    assert a.handoff.chamadas == []
    assert a.canal.enviadas == []
    assert a.eventos.registrados == []


async def test_calado_com_opcao_desligada_nao_retorna() -> None:
    a = _ambiente(_situacao(calado=True, cliente_calado=False))
    assert await a.caso(a.conversa_id) is True
    assert a.handoff.chamadas == []


async def test_calado_loja_nao_liberada_nao_envia_nada() -> None:
    a = _ambiente(_situacao(calado=True), guarda=_guarda(SituacaoAgente.AGUARDANDO_LIBERACAO))

    assert await a.caso(a.conversa_id) is True

    assert a.handoff.chamadas == []
    assert a.canal.enviadas == []


async def test_calado_conflito_de_dono_nao_envia() -> None:
    a = _ambiente(_situacao(calado=True))
    a.handoff.conflito = True

    assert await a.caso(a.conversa_id) is True

    assert a.canal.enviadas == []
    assert a.eventos.registrados == []


async def test_calado_falha_no_envio_nao_desfaz_a_devolucao() -> None:
    a = _ambiente(_situacao(calado=True))

    async def quebra(msg: MensagemSaida) -> None:
        raise ConnectionError("whatsapp fora")

    a.caso._canais[Canal.WHATSAPP].enviar = quebra  # type: ignore[attr-defined,method-assign]

    assert await a.caso(a.conversa_id) is True

    assert [e.tipo for e in a.eventos.registrados] == ["ia_retornou"]
    assert [c[0] for c in a.handoff.chamadas] == ["devolver", "avisar"]
    assert a.conversas.saidas == []  # nada foi entregue, nada registrado como saida


async def test_ia_fora_do_horario_nao_volta_nem_avisa() -> None:
    """Spec 034 (SCRUM-203): fora do horario da IA o retorno fica calado, pela guarda."""
    from .apoio_horario_ia import FORA, SEGUNDA_A_SEXTA_9_18, Relogio, guarda_com_horario

    a = _ambiente(guarda=guarda_com_horario(LOJA, SEGUNDA_A_SEXTA_9_18, Relogio(FORA)))

    assert await a.caso(a.conversa_id) is True

    assert a.handoff.chamadas == []
    assert a.eventos.registrados == []


async def test_ia_dentro_do_horario_volta() -> None:
    from .apoio_horario_ia import DENTRO, SEGUNDA_A_SEXTA_9_18, Relogio, guarda_com_horario

    a = _ambiente(guarda=guarda_com_horario(LOJA, SEGUNDA_A_SEXTA_9_18, Relogio(DENTRO)))
    assert await a.caso(a.conversa_id) is True
    assert [c[0] for c in a.handoff.chamadas] == ["devolver", "avisar"]
