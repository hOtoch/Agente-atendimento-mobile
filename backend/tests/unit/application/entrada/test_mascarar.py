"""Preprocessador `mascarar`: o numero do cartao nao chega ao registro nem ao agente."""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime
from uuid import UUID, uuid4

from app.application.canal import Canal, MensagemEntrada, ReceberMensagem, TipoMensagem
from app.application.entrada import mascarar


def _msg(texto: str | None, tipo: TipoMensagem = TipoMensagem.TEXTO) -> MensagemEntrada:
    return MensagemEntrada(
        loja_id=UUID(int=1),
        canal=Canal.WEBCHAT,
        id_externo="m1",
        remetente="s1",
        tipo=tipo,
        texto=texto,
        midia_url=None,
        recebida_em=datetime.now(UTC),
    )


class RepoMemoria:
    def __init__(self) -> None:
        self.registradas: list[MensagemEntrada] = []

    async def obter_ou_criar(self, loja_id: UUID, canal: Canal, contato: str) -> tuple[UUID, UUID]:
        return uuid4(), uuid4()

    async def registrar_entrada(self, conversa_id: UUID, msg: MensagemEntrada) -> bool:
        self.registradas.append(msg)
        return True


async def _agenda(conversa_id: UUID) -> None:
    return None


async def test_mascara_o_cartao_do_texto() -> None:
    msg = _msg("meu cartao 4111 1111 1111 1111 cvv 321")
    r = await mascarar.processar(msg)
    assert isinstance(r, MensagemEntrada)
    assert r.texto is not None
    assert "4111 1111 1111 1111" not in r.texto
    assert "•••• 1111" in r.texto
    assert "321" not in r.texto
    assert r == replace(msg, texto=r.texto)  # so o texto muda


async def test_mensagem_sem_cartao_volta_a_mesma() -> None:
    msg = _msg("oi, quero o iphone 16 de 128, tel 11987654321")
    assert await mascarar.processar(msg) is msg


async def test_sem_texto_volta_a_mesma() -> None:
    msg = _msg(None, TipoMensagem.AUDIO)
    assert await mascarar.processar(msg) is msg


async def test_legenda_de_imagem_tambem_e_mascarada() -> None:
    r = await mascarar.processar(_msg("4111111111111111", TipoMensagem.IMAGEM))
    assert isinstance(r, MensagemEntrada) and r.texto == "•••• 1111"


async def test_registro_grava_o_texto_mascarado_em_todos_os_canais() -> None:
    for canal in Canal:
        repo = RepoMemoria()
        caso = ReceberMensagem(repo, _agenda, preprocessadores=(mascarar.processar,))
        await caso(replace(_msg("cartao 4111-1111-1111-1111"), canal=canal))
        assert [m.texto for m in repo.registradas] == ["cartao •••• 1111"]
        assert repo.registradas[0].canal is canal
