"""O "nunca emoji" do perfil vale para TODA mensagem ao cliente (M18, #180, revisao do PR #189).

Antes so o texto da LLM (gancho `validacao_saida`) era filtrado; o aviso da garantia, a mensagem
de espera, o pedido de texto do audio, o vigia e o follow-up ainda mandavam emoji para a loja com
"emojis: nenhum". Tudo em memoria, com `FakeLLM`: nenhuma chamada paga.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from uuid import UUID, uuid4

import pytest

from app.adapters.outbound.audio.stt_fake import STTFake
from app.adapters.outbound.llm.fake import FakeLLM, RespostaRoteirizada, Roteiro
from app.application.agendamento import TravaEmMemoria
from app.application.agente.conversa_portas import EventosEmMemoria
from app.application.agente.emoji_saida import ler_voz
from app.application.agente.processar_conversa import MENSAGEM_ESPERA, MENSAGEM_PEDIR_TEXTO
from app.application.agente.repositorio import RepositorioAtendimentoEmMemoria
from app.application.agente.texto_resposta import sem_emoji
from app.application.agente.turno.invariante import aviso_de_handoff, garantir
from app.application.agente.turno.tipos import ContextoTurno, ResumoRodada
from app.application.audio_entrada import FalhaTranscricao, TranscreverAudio
from app.application.canal import Canal
from app.application.config.modelos import PerfilLoja
from app.application.followup import (
    CandidatoFollowup,
    RedatorFollowupLLM,
)
from app.application.llm import BlocoTexto, ErroLLM
from app.application.midia import ConteudoMidia
from app.application.relogio import RelogioFalso
from app.application.vigia import AVISO_VENDEDOR, MENSAGEM_VIGIA, Vigia
from app.domain.metricas import MotivoHandoff
from app.domain.perfil_atendimento import (
    PerfilAtendimento,
    RespostasAtendimento,
    Ritmo,
    TomPartida,
    UsoEmoji,
)
from tests.unit.application.agente.apoio_processar import (
    CanalEmMemoria,
    Cenario,
    chamada,
    criar_cenario,
    texto,
)
from tests.unit.application.test_followup import (
    Cenario as CenarioFollowup,
)
from tests.unit.application.test_followup import (
    montar as montar_followup,
)
from tests.unit.application.test_vigia import ConversasComHorario

NOME = "c" * 32 + ".ogg"
URL = f"http://api.local/midias/{NOME}"


def _perfil(emoji: UsoEmoji = UsoEmoji.NENHUM, rapport: bool = True) -> PerfilAtendimento:
    return PerfilAtendimento(
        respostas=RespostasAtendimento(
            tom=TomPartida.DESCONTRAIDO,
            emoji=emoji,
            ritmo=Ritmo.CONSULTIVO,
            diferenciais=frozenset(),
            expressoes=(),
            rapport=rapport,
        )
    )


class LeitorFalso:
    def __init__(self, perfil: PerfilAtendimento | None, erro: Exception | None = None) -> None:
        self.perfil = perfil
        self.erro = erro
        self.lidos: list[UUID] = []

    async def perfil_ativo(self, loja_id: UUID) -> PerfilAtendimento | None:
        self.lidos.append(loja_id)
        if self.erro is not None:
            raise self.erro
        return self.perfil


def _tem_emoji(texto: str) -> bool:
    return sem_emoji(texto) != texto


def test_as_mensagens_prontas_de_hoje_tem_emoji() -> None:
    """Guarda: sem emoji no texto pronto, os testes abaixo perderiam o sentido."""
    for pronto in (MENSAGEM_ESPERA, MENSAGEM_PEDIR_TEXTO, MENSAGEM_VIGIA, AVISO_VENDEDOR):
        assert _tem_emoji(pronto)
    for motivo in MotivoHandoff:
        assert _tem_emoji(aviso_de_handoff(motivo.value))


# --- garantia (invariante) -------------------------------------------------------------------

_CTX = ContextoTurno(
    loja_id=uuid4(),
    lead_id=uuid4(),
    conversa_id=uuid4(),
    perfil=PerfilLoja("Loja", "simpatico", "", {}, ""),
    textos=("oi",),
    hoje=date(2026, 11, 30),
    agora=datetime(2026, 11, 30, 12, 0, tzinfo=UTC),
)


def _resumo(**campos: object) -> ResumoRodada:
    from app.application.agente.estado import EstadoAtendimento

    base: dict[str, object] = {
        "entradas": ("oi",),
        "estado_antes": EstadoAtendimento(),
        "estado_depois": EstadoAtendimento(handoff_solicitado=True, motivo_handoff="pediu"),
        "ferramentas": (),
        "chamadas_llm": (),
        "texto_final": None,
        "saidas_enviadas": 0,
        "handoff_solicitado": True,
        "motivo_handoff": "cliente pediu para falar com uma pessoa",
        "eventos": (),
        "erro": None,
    }
    base.update(campos)
    return ResumoRodada(**base)  # type: ignore[arg-type]


@pytest.mark.parametrize("motivo", ["pediu", "acordo fechado", "falha tecnica", "desconto", None])
@pytest.mark.parametrize("rapport", [True, False])
async def test_aviso_da_garantia_sai_sem_emoji_com_perfil_nenhum(
    motivo: str | None, rapport: bool
) -> None:
    from dataclasses import replace

    ctx = replace(_CTX, voz=_perfil(UsoEmoji.NENHUM, rapport))
    aviso = await garantir(ctx, _resumo(motivo_handoff=motivo))
    assert aviso
    assert not _tem_emoji(aviso)
    assert aviso == sem_emoji(aviso_de_handoff(motivo))


async def test_garantia_sem_perfil_ou_com_emoji_permitido_nao_muda() -> None:
    from dataclasses import replace

    esperado = aviso_de_handoff("cliente pediu para falar com uma pessoa")
    assert await garantir(_CTX, _resumo()) == esperado
    permite = replace(_CTX, voz=_perfil(UsoEmoji.POUCOS))
    assert await garantir(permite, _resumo()) == esperado


@pytest.mark.parametrize("rapport", [True, False])
async def test_garantia_na_rodada_inteira_sem_emoji(rapport: bool) -> None:
    roteiro: list[Roteiro] = [
        RespostaRoteirizada(
            chamadas=[chamada("t1", "chamar_vendedor", {"motivo": "cliente quer falar com humano"})]
        ),
        texto(""),
        texto("Cliente pediu para falar com uma pessoa."),
    ]
    c = await criar_cenario(roteiro)
    c.caso._perfis = LeitorFalso(_perfil(rapport=rapport))
    await c.turno("quero falar com uma pessoa")
    assert c.canal.textos == [sem_emoji(aviso_de_handoff("cliente quer falar com humano"))]


# --- mensagem de espera (falha da LLM) e pedido de texto (audio) -----------------------------


@pytest.mark.parametrize("rapport", [True, False])
async def test_mensagem_de_espera_sai_sem_emoji_e_a_transcricao_guarda_o_que_saiu(
    rapport: bool,
) -> None:
    c = await criar_cenario([RespostaRoteirizada(erro=ErroLLM("fora"))])
    c.caso._perfis = LeitorFalso(_perfil(rapport=rapport))
    await c.turno("oi, quero um iphone")
    assert c.canal.textos == [sem_emoji(MENSAGEM_ESPERA)]
    assert not _tem_emoji(c.canal.textos[0])
    gravados = [
        b.texto
        for m in await c.transcricao.listar(c.conversa_id)
        if m.papel == "assistant"
        for b in m.blocos
        if isinstance(b, BlocoTexto)
    ]
    assert gravados == [sem_emoji(MENSAGEM_ESPERA)]


async def test_mensagem_de_espera_sem_perfil_mantem_o_emoji() -> None:
    c = await criar_cenario([RespostaRoteirizada(erro=ErroLLM("fora"))])
    await c.turno("oi, quero um iphone")
    assert c.canal.textos == [MENSAGEM_ESPERA]


class _Armazenamento:
    async def salvar(self, dados: bytes, tipo_mime: str) -> str:
        raise NotImplementedError

    async def ler(self, nome: str) -> ConteudoMidia | None:
        return ConteudoMidia(b"audio", "audio/ogg") if nome == NOME else None


async def _cenario_audio_falho() -> Cenario:
    return await criar_cenario(
        [],
        transcrever=TranscreverAudio(STTFake(erro=FalhaTranscricao("fora")), _Armazenamento()),
    )


@pytest.mark.parametrize("rapport", [True, False])
async def test_pedido_de_texto_do_audio_sai_sem_emoji(rapport: bool) -> None:
    c = await _cenario_audio_falho()
    c.caso._perfis = LeitorFalso(_perfil(rapport=rapport))
    c.conversas.adicionar_entrada(c.conversa_id, None, tipo="audio", midia_url=URL)
    await c.caso(c.conversa_id)
    assert c.canal.textos == [sem_emoji(MENSAGEM_PEDIR_TEXTO)]


async def test_pedido_de_texto_do_audio_sem_perfil_mantem_o_emoji() -> None:
    c = await _cenario_audio_falho()
    c.conversas.adicionar_entrada(c.conversa_id, None, tipo="audio", midia_url=URL)
    await c.caso(c.conversa_id)
    assert c.canal.textos == [MENSAGEM_PEDIR_TEXTO]


# --- vigia -----------------------------------------------------------------------------------

LOJA = uuid4()
LEAD = uuid4()


def _vigia(
    dono: str, perfis: LeitorFalso | None
) -> tuple[Vigia, ConversasComHorario, UUID, CanalEmMemoria]:
    conversas = ConversasComHorario()
    conversa_id = conversas.criar_conversa(
        loja_id=LOJA, lead_id=LEAD, canal=Canal.WEBCHAT, contato="sessao-1", dono=dono
    )
    canal = CanalEmMemoria()
    relogio = RelogioFalso()
    vigia = Vigia(
        conversas=conversas,
        leitura=conversas,
        atendimento=RepositorioAtendimentoEmMemoria(),
        eventos=EventosEmMemoria(),
        canais={Canal.WEBCHAT: canal},
        trava=TravaEmMemoria(relogio),
        agora=conversas.parede.agora,
        perfis=perfis,
    )
    return vigia, conversas, conversa_id, canal


async def _disparar(dono: str, perfis: LeitorFalso | None) -> list[str]:
    vigia, conversas, conversa_id, canal = _vigia(dono, perfis)
    entrada = conversas.adicionar_entrada(conversa_id, "oi")
    conversas.parede.definir(entrada.criado_em + timedelta(seconds=60))
    assert await vigia(conversa_id, entrada.id) is True
    return canal.textos


@pytest.mark.parametrize("rapport", [True, False])
async def test_vigia_da_ia_sai_sem_emoji_com_perfil_nenhum(rapport: bool) -> None:
    assert await _disparar("ia", LeitorFalso(_perfil(rapport=rapport))) == [
        sem_emoji(MENSAGEM_VIGIA)
    ]


@pytest.mark.parametrize("rapport", [True, False])
async def test_vigia_do_vendedor_sai_sem_emoji_com_perfil_nenhum(rapport: bool) -> None:
    assert await _disparar("vendedor", LeitorFalso(_perfil(rapport=rapport))) == [
        sem_emoji(AVISO_VENDEDOR)
    ]


async def test_vigia_sem_perfil_ou_sem_leitor_nao_muda() -> None:
    assert await _disparar("ia", None) == [MENSAGEM_VIGIA]
    assert await _disparar("ia", LeitorFalso(None)) == [MENSAGEM_VIGIA]
    assert await _disparar("ia", LeitorFalso(_perfil(UsoEmoji.BASTANTE))) == [MENSAGEM_VIGIA]


async def test_vigia_com_leitura_do_perfil_falhando_manda_o_padrao() -> None:
    perfis = LeitorFalso(None, erro=RuntimeError("banco fora"))
    assert await _disparar("ia", perfis) == [MENSAGEM_VIGIA]


async def test_ler_voz_sem_leitor_e_none() -> None:
    assert await ler_voz(None, uuid4()) is None


# --- follow-up -------------------------------------------------------------------------------


async def _enviar_followup(
    perfis: LeitorFalso | None, texto: str, **config: object
) -> list[str | None]:
    c: CenarioFollowup = montar_followup(perfis=perfis)
    c.redator.texto = texto
    await c.configurar(**config)
    c.lead()
    assert await c.caso() == 1
    return [m.texto for m in c.canal.enviadas]


@pytest.mark.parametrize("rapport", [True, False])
async def test_followup_redigido_sai_sem_emoji_com_perfil_nenhum(rapport: bool) -> None:
    enviadas = await _enviar_followup(
        LeitorFalso(_perfil(rapport=rapport)), "Oi! Ainda quer o iPhone? 🙂"
    )
    assert enviadas == ["Oi! Ainda quer o iPhone?"]


async def test_followup_com_modelo_fixo_da_loja_tambem_sai_sem_emoji() -> None:
    enviadas = await _enviar_followup(
        LeitorFalso(_perfil()),
        "nao usado",
        textos_etapas={"reabordagem": "Passando para saber se ainda quer o aparelho 😊"},
    )
    assert enviadas == ["Passando para saber se ainda quer o aparelho"]


async def test_followup_sem_perfil_nao_muda() -> None:
    assert await _enviar_followup(None, "Oi! Ainda quer o iPhone? 🙂") == [
        "Oi! Ainda quer o iPhone? 🙂"
    ]
    assert await _enviar_followup(
        LeitorFalso(_perfil(UsoEmoji.POUCOS)), "Oi! Ainda quer o iPhone? 🙂"
    ) == ["Oi! Ainda quer o iPhone? 🙂"]


async def test_followup_com_leitura_do_perfil_falhando_segue_com_o_padrao() -> None:
    perfis = LeitorFalso(None, erro=RuntimeError("banco fora"))
    assert await _enviar_followup(perfis, "Oi! 🙂") == ["Oi! 🙂"]


async def _redator_com_perfil(
    llm: FakeLLM, perfis: LeitorFalso | None
) -> tuple[RedatorFollowupLLM, CandidatoFollowup]:
    from app.application.config.casos_de_uso import CasosDeUsoConfig  # noqa: F401
    from tests.unit.application.test_followup import _redator

    redator, candidato = await _redator(llm)
    redator._perfis = perfis
    return redator, candidato


async def test_redator_leva_a_voz_da_loja_e_nao_manda_usar_emoji_com_perfil_nenhum() -> None:
    llm = FakeLLM([RespostaRoteirizada(texto="Oi! Ainda posso ajudar? 🙂")])
    perfis = LeitorFalso(_perfil())
    redator, cand = await _redator_com_perfil(llm, perfis)
    texto = await redator.redigir(cand, tentativa=1, max_tentativas=2)
    assert texto == "Oi! Ainda posso ajudar?"
    chamada = llm.chamadas[0]
    assert "Voz da loja" in chamada.sistema[1]
    assert "Emojis: nenhum" in chamada.sistema[1] or "emoji" in chamada.sistema[1].lower()
    prompt = " ".join(b.texto for b in chamada.mensagens[0].blocos if isinstance(b, BlocoTexto))
    assert "UM emoji" not in prompt
    assert "👍" not in prompt and "🙂" not in prompt
    assert "não use emoji" in prompt.lower()


async def test_redator_sem_perfil_continua_como_hoje() -> None:
    llm = FakeLLM([RespostaRoteirizada(texto="Oi! 🙂")])
    redator, cand = await _redator_com_perfil(llm, None)
    assert await redator.redigir(cand, tentativa=1, max_tentativas=2) == "Oi! 🙂"
    chamada = llm.chamadas[0]
    assert "Voz da loja" not in chamada.sistema[1]
    prompt = " ".join(b.texto for b in chamada.mensagens[0].blocos if isinstance(b, BlocoTexto))
    assert "UM emoji" in prompt


async def test_redator_com_emoji_poucos_mantem_a_instrucao_de_um_emoji() -> None:
    llm = FakeLLM([RespostaRoteirizada(texto="Oi! 🙂")])
    redator, cand = await _redator_com_perfil(llm, LeitorFalso(_perfil(UsoEmoji.POUCOS)))
    assert await redator.redigir(cand, tentativa=1, max_tentativas=2) == "Oi! 🙂"
    prompt = " ".join(
        b.texto for b in llm.chamadas[0].mensagens[0].blocos if isinstance(b, BlocoTexto)
    )
    assert "UM emoji" in prompt
    assert "Voz da loja" in llm.chamadas[0].sistema[1]


async def test_redator_do_recontato_tambem_sem_emoji_com_perfil_nenhum() -> None:
    llm = FakeLLM([RespostaRoteirizada(texto="Chegou o dia que combinamos 😉")])
    redator, cand = await _redator_com_perfil(llm, LeitorFalso(_perfil()))
    assert await redator.redigir_recontato(cand) == "Chegou o dia que combinamos"
    assert "Voz da loja" in llm.chamadas[0].sistema[1]


# --- composicao ------------------------------------------------------------------------------


def test_o_follow_up_montado_leva_o_leitor_do_perfil() -> None:
    from unittest.mock import MagicMock

    from app.infra.composicao import montar_enviar_followups

    leitor = LeitorFalso(None)
    caso = montar_enviar_followups(MagicMock(), llm=FakeLLM([]), canais={}, perfis=leitor)
    assert caso._perfis is leitor
    assert caso._redator._perfis is leitor  # type: ignore[attr-defined]
    sem = montar_enviar_followups(MagicMock(), llm=FakeLLM([]), canais={})
    assert sem._perfis is None
