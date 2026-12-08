"""Resposta em audio no orquestrador: audio so quando o cliente mandou audio e a loja quer.

Quando vai em audio, vai SO em audio; o texto so sai se o audio nao puder ser gerado ou enviado.
"""

from __future__ import annotations

from app.adapters.outbound.audio.tts_fake import TTSFake
from app.application.audio_saida import ErroTTS, ResponderEmAudio
from app.application.canal import MensagemSaida, TipoMensagem
from app.application.config.modelos import PerfilLoja

from ..test_audio_saida import ArmazenamentoMemoria
from .apoio_processar import CanalEmMemoria, Cenario, criar_cenario, texto

BASE = "http://api.local"
RESPOSTA = "O iPhone 16 128GB sai por R$ 4.599,00 no Pix. Quer ver outra cor?"


async def _cenario(tts: TTSFake | None = None, *, com_audio: bool = True) -> Cenario:
    audio = ResponderEmAudio(tts or TTSFake(), ArmazenamentoMemoria(), base_midia=BASE)
    return await criar_cenario([texto(RESPOSTA)], audio_saida=audio if com_audio else None)


async def _audio_do_cliente(c: Cenario) -> None:
    c.conversas.adicionar_entrada(
        c.conversa_id, None, tipo="audio", midia_url="http://api.local/midias/x.webm"
    )
    await c.caso(c.conversa_id)


async def test_cliente_manda_audio_resposta_so_em_audio() -> None:
    tts = TTSFake()
    c = await _cenario(tts)

    await _audio_do_cliente(c)

    assert [m.tipo for m in c.canal.enviadas] == [TipoMensagem.AUDIO]
    (audio_msg,) = c.canal.enviadas
    assert audio_msg.texto is None
    assert audio_msg.midia_url == f"{BASE}/midias/a0"
    assert tts.textos == [RESPOSTA]
    # a saida fica registrada na conversa e no painel
    assert [m.tipo for _, m in c.conversas.saidas] == [TipoMensagem.AUDIO]
    eventos = [e for _, e in c.painel.publicados if getattr(e, "direcao", None) == "saida"]
    assert [getattr(e, "tipo", None) for e in eventos] == ["audio"]


class CanalQueRecusaAudio(CanalEmMemoria):
    async def enviar(self, msg: MensagemSaida) -> None:
        if msg.tipo is TipoMensagem.AUDIO:
            raise RuntimeError("canal fora do ar para audio")
        await super().enviar(msg)


async def test_falha_ao_enviar_o_audio_manda_o_texto() -> None:
    c = await _cenario()
    canal = CanalQueRecusaAudio()
    c.canal.enviar = canal.enviar  # type: ignore[method-assign]
    c.canal.enviadas = canal.enviadas

    await _audio_do_cliente(c)

    assert [m.tipo for m in c.canal.enviadas] == [TipoMensagem.TEXTO]
    assert c.canal.textos == [RESPOSTA]
    assert [m.tipo for _, m in c.conversas.saidas] == [TipoMensagem.TEXTO]


async def test_cliente_escreve_so_texto() -> None:
    tts = TTSFake()
    c = await _cenario(tts)
    await c.turno("Quanto custa o iPhone 16?")
    assert [m.tipo for m in c.canal.enviadas] == [TipoMensagem.TEXTO]
    assert tts.textos == []


async def test_configuracao_desligada_so_texto() -> None:
    tts = TTSFake()
    c = await _cenario(tts)
    await c.amb.casos.atualizar_perfil(
        c.loja_id, PerfilLoja("Loja", "", "", {}, "", responder_em_audio=False)
    )

    await _audio_do_cliente(c)

    assert [m.tipo for m in c.canal.enviadas] == [TipoMensagem.TEXTO]
    assert tts.textos == []


async def test_a_configuracao_vale_na_proxima_mensagem() -> None:
    c = await criar_cenario(
        [texto("um"), texto("dois")],
        audio_saida=ResponderEmAudio(TTSFake(), ArmazenamentoMemoria(), base_midia=BASE),
    )
    await _audio_do_cliente(c)
    await c.amb.casos.atualizar_perfil(
        c.loja_id, PerfilLoja("Loja", "", "", {}, "", responder_em_audio=False)
    )
    await _audio_do_cliente(c)
    assert [m.tipo for m in c.canal.enviadas] == [TipoMensagem.AUDIO, TipoMensagem.TEXTO]


async def test_sem_tts_configurado_so_texto() -> None:
    c = await _cenario(com_audio=False)
    await _audio_do_cliente(c)
    assert [m.tipo for m in c.canal.enviadas] == [TipoMensagem.TEXTO]


async def test_falha_do_tts_nao_quebra_a_resposta_em_texto() -> None:
    c = await _cenario(TTSFake(erro=ErroTTS("fora do ar")))
    await _audio_do_cliente(c)
    assert c.canal.textos == [RESPOSTA]
    assert [m.tipo for m in c.canal.enviadas] == [TipoMensagem.TEXTO]


async def test_ultima_mensagem_decide_audio_seguido_de_texto_nao_gera_audio() -> None:
    tts = TTSFake()
    c = await _cenario(tts)
    c.conversas.adicionar_entrada(c.conversa_id, None, tipo="audio", midia_url="http://x/a.webm")
    c.conversas.adicionar_entrada(c.conversa_id, "e o preço?")
    await c.caso(c.conversa_id)
    assert [m.tipo for m in c.canal.enviadas] == [TipoMensagem.TEXTO]
