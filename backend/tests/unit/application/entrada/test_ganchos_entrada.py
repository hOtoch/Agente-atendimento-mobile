"""Ganchos da entrada: preprocessadores antes de registrar e AposRegistrar depois."""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable
from dataclasses import replace
from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest

from app.application.canal import Canal, MensagemEntrada, ReceberMensagem, TipoMensagem
from app.application.entrada import Interceptada, comandos, mascarar
from app.application.entrada import vigia as vigia_entrada


class RepoMemoria:
    def __init__(self) -> None:
        self.leads: dict[tuple[UUID, Canal, str], tuple[UUID, UUID]] = {}
        self.registradas: list[MensagemEntrada] = []
        self.ids: set[tuple[Canal, str]] = set()

    async def obter_ou_criar(self, loja_id: UUID, canal: Canal, contato: str) -> tuple[UUID, UUID]:
        return self.leads.setdefault((loja_id, canal, contato), (uuid4(), uuid4()))

    async def registrar_entrada(self, conversa_id: UUID, msg: MensagemEntrada) -> bool:
        chave = (msg.canal, msg.id_externo)
        if chave in self.ids:
            return False
        self.ids.add(chave)
        self.registradas.append(msg)
        return True


def _msg(texto: str = "oi", id_externo: str = "m1") -> MensagemEntrada:
    return MensagemEntrada(
        loja_id=UUID(int=1),
        canal=Canal.WEBCHAT,
        id_externo=id_externo,
        remetente="s1",
        tipo=TipoMensagem.TEXTO,
        texto=texto,
        midia_url=None,
        recebida_em=datetime.now(UTC),
    )


class Agenda:
    def __init__(self) -> None:
        self.agendadas: list[UUID] = []

    async def __call__(self, conversa_id: UUID) -> None:
        self.agendadas.append(conversa_id)


async def test_modulos_no_op_devolvem_a_mensagem_e_nao_fazem_nada() -> None:
    msg = _msg()
    assert await comandos.processar(msg) is msg
    assert await mascarar.processar(msg) is msg
    assert await vigia_entrada.processar(uuid4(), msg) is None


async def test_ordem_dos_preprocessadores_e_cada_um_ve_o_resultado_do_anterior() -> None:
    vistos: list[str] = []

    async def p1(msg: MensagemEntrada) -> MensagemEntrada:
        vistos.append(f"p1:{msg.texto}")
        return replace(msg, texto="mascarado")

    async def p2(msg: MensagemEntrada) -> MensagemEntrada:
        vistos.append(f"p2:{msg.texto}")
        return msg

    repo, agenda = RepoMemoria(), Agenda()
    caso = ReceberMensagem(repo, agenda, preprocessadores=(p1, p2))
    await caso(_msg("cpf 123"))
    assert vistos == ["p1:cpf 123", "p2:mascarado"]
    assert repo.registradas[0].texto == "mascarado"  # registra a mensagem ja tratada


async def test_interceptada_nao_registra_nem_agenda_nem_publica() -> None:
    from app.application.painel.memoria import PublicadorEmMemoria

    async def comando(msg: MensagemEntrada) -> Interceptada:
        return Interceptada(resposta="Conversa reiniciada.")

    async def nao_deve_rodar(msg: MensagemEntrada) -> MensagemEntrada:
        raise AssertionError("a cadeia para na interceptacao")

    respostas: list[tuple[str, str]] = []

    async def responder(msg: MensagemEntrada, texto: str) -> None:
        respostas.append((msg.id_externo, texto))

    repo, agenda, painel = RepoMemoria(), Agenda(), PublicadorEmMemoria()
    caso = ReceberMensagem(
        repo,
        agenda,
        painel=painel,
        preprocessadores=(comando, nao_deve_rodar),
        responder_interceptada=responder,
    )
    conversa_id, nova = await caso(_msg("/reiniciar"))

    assert nova is False
    assert isinstance(conversa_id, UUID)
    assert repo.registradas == []
    assert agenda.agendadas == []
    assert painel.publicados == []
    assert respostas == [("m1", "Conversa reiniciada.")]


async def test_interceptada_sem_resposta_nao_responde_nada() -> None:
    async def silencio(msg: MensagemEntrada) -> Interceptada:
        return Interceptada(resposta=None)

    respostas: list[str] = []

    async def responder(msg: MensagemEntrada, texto: str) -> None:
        respostas.append(texto)

    caso = ReceberMensagem(
        RepoMemoria(), Agenda(), preprocessadores=(silencio,), responder_interceptada=responder
    )
    _, nova = await caso(_msg())
    assert nova is False and respostas == []


async def test_apos_registrar_so_para_mensagem_nova_e_na_ordem() -> None:
    chamadas: list[tuple[str, UUID, str | None]] = []

    def gancho(nome: str) -> Callable[[UUID, MensagemEntrada], Awaitable[None]]:
        async def _(conversa_id: UUID, msg: MensagemEntrada) -> None:
            chamadas.append((nome, conversa_id, msg.texto))

        return _

    repo, agenda = RepoMemoria(), Agenda()
    caso = ReceberMensagem(repo, agenda, apos_registrar=(gancho("a"), gancho("b")))
    conversa_id, _ = await caso(_msg("oi"))
    await caso(_msg("oi"))  # duplicada: nao roda de novo
    assert chamadas == [("a", conversa_id, "oi"), ("b", conversa_id, "oi")]


async def test_falha_nos_ganchos_da_entrada_nao_perde_a_mensagem(
    caplog: pytest.LogCaptureFixture,
) -> None:
    async def pre_quebra(msg: MensagemEntrada) -> MensagemEntrada:
        raise RuntimeError("pre quebrou")

    async def pos_quebra(conversa_id: UUID, msg: MensagemEntrada) -> None:
        raise RuntimeError("pos quebrou")

    repo, agenda = RepoMemoria(), Agenda()
    caso = ReceberMensagem(
        repo, agenda, preprocessadores=(pre_quebra,), apos_registrar=(pos_quebra,)
    )
    with caplog.at_level(logging.ERROR):
        conversa_id, nova = await caso(_msg("oi"))
    assert nova is True
    assert [m.texto for m in repo.registradas] == ["oi"]
    assert agenda.agendadas == [conversa_id]
    texto_log = " ".join(r.getMessage() + str(r.exc_info) for r in caplog.records)
    assert "pre quebrou" in texto_log and "pos quebrou" in texto_log


async def test_sem_ganchos_o_comportamento_e_o_de_sempre() -> None:
    repo, agenda = RepoMemoria(), Agenda()
    caso = ReceberMensagem(repo, agenda)
    conversa_id, nova = await caso(_msg())
    assert nova is True and agenda.agendadas == [conversa_id]
