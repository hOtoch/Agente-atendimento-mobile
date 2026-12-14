"""Preprocessador `/reset` e `/ia`: intercepta antes de registrar e de agendar o agente."""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID, uuid4

from app.application.canal import Canal, MensagemEntrada, ReceberMensagem, TipoMensagem
from app.application.entrada import Interceptada
from app.application.entrada.comandos import criar_preprocessador
from app.domain.comandos import ComandoCliente


class RepoMemoria:
    def __init__(self) -> None:
        self.registradas: list[MensagemEntrada] = []

    async def obter_ou_criar(self, loja_id: UUID, canal: Canal, contato: str) -> tuple[UUID, UUID]:
        return uuid4(), uuid4()

    async def registrar_entrada(self, conversa_id: UUID, msg: MensagemEntrada) -> bool:
        self.registradas.append(msg)
        return True


def _msg(texto: str | None, tipo: TipoMensagem = TipoMensagem.TEXTO) -> MensagemEntrada:
    return MensagemEntrada(
        loja_id=UUID(int=1),
        canal=Canal.WHATSAPP,
        id_externo="m1",
        remetente="5511999990000",
        tipo=tipo,
        texto=texto,
        midia_url=None,
        recebida_em=datetime.now(UTC),
    )


class _GuardaFalsa:
    def __init__(self, atende: bool) -> None:
        self.atende = atende
        self.consultas: list[tuple[UUID, Canal, str]] = []

    async def ia_liberada(self, loja_id: UUID, canal: Canal, contato: str) -> bool:
        self.consultas.append((loja_id, canal, contato))
        return self.atende


class Ambiente:
    def __init__(self, *, ativos: bool = True, falhar: bool = False) -> None:
        self.ativos = ativos
        self.falhar = falhar
        self.executados: list[tuple[str | None, ComandoCliente]] = []
        self.respostas: list[str] = []
        self.agendadas: list[UUID] = []
        self.repo = RepoMemoria()

    async def _ativos(self, loja_id: UUID) -> bool:
        return self.ativos

    async def _executar(self, msg: MensagemEntrada, comando: ComandoCliente) -> str:
        if self.falhar:
            raise RuntimeError("banco fora")
        self.executados.append((msg.texto, comando))
        return "feito"

    async def _responder(self, msg: MensagemEntrada, texto: str) -> None:
        self.respostas.append(texto)

    async def _agendar(self, conversa_id: UUID) -> None:
        self.agendadas.append(conversa_id)

    def preprocessador(self):  # type: ignore[no-untyped-def]
        return criar_preprocessador(
            ativos=self._ativos, executar=self._executar, responder=self._responder
        )

    def receber(self) -> ReceberMensagem:
        return ReceberMensagem(self.repo, self._agendar, preprocessadores=(self.preprocessador(),))


async def test_comando_executa_responde_e_intercepta() -> None:
    a = Ambiente()
    resultado = await a.preprocessador()(_msg(" /RESET "))
    assert isinstance(resultado, Interceptada)
    assert a.executados == [(" /RESET ", ComandoCliente.RESET)]
    assert a.respostas == ["feito"]


async def test_comando_nao_registra_nao_agenda() -> None:
    a = Ambiente()
    _, nova = await a.receber()(_msg("/ia"))
    assert nova is False
    assert a.repo.registradas == []
    assert a.agendadas == []


async def test_frase_com_o_comando_no_meio_segue_como_mensagem_comum() -> None:
    a = Ambiente()
    msg = _msg("me explica o /reset")
    assert await a.preprocessador()(msg) is msg
    assert a.executados == []
    _, nova = await a.receber()(msg)
    assert nova is True
    assert len(a.agendadas) == 1


async def test_opcao_desligada_o_texto_vira_mensagem_comum() -> None:
    a = Ambiente(ativos=False)
    msg = _msg("/reset")
    assert await a.preprocessador()(msg) is msg
    _, nova = await a.receber()(msg)
    assert nova is True
    assert a.executados == [] and a.respostas == []
    assert a.repo.registradas[0].texto == "/reset"


async def test_audio_e_imagem_nunca_sao_comando() -> None:
    a = Ambiente()
    msg = _msg("/reset", TipoMensagem.IMAGEM)
    assert await a.preprocessador()(msg) is msg
    assert a.executados == []


async def test_falha_ao_executar_responde_aviso_e_nao_deixa_o_comando_chegar_a_ia() -> None:
    a = Ambiente(falhar=True)
    resultado = await a.preprocessador()(_msg("/reset"))
    assert isinstance(resultado, Interceptada)
    assert len(a.respostas) == 1
    assert "tenta" in a.respostas[0].lower()


async def test_falha_ao_responder_nao_propaga() -> None:
    a = Ambiente()

    async def quebrada(msg: MensagemEntrada, texto: str) -> None:
        raise ConnectionError("canal fora")

    pre = criar_preprocessador(ativos=a._ativos, executar=a._executar, responder=quebrada)
    assert isinstance(await pre(_msg("/reset")), Interceptada)
    assert a.executados == [("/reset", ComandoCliente.RESET)]


async def test_ignora_loja_nao_liberada() -> None:
    """Loja nao liberada: o comando nao roda nem e respondido; a mensagem segue e e gravada."""
    a = Ambiente()
    guarda = _GuardaFalsa(atende=False)
    pre = criar_preprocessador(
        ativos=a._ativos, executar=a._executar, responder=a._responder, guarda=guarda
    )
    msg = _msg("/reset")
    assert await pre(msg) is msg
    assert a.executados == [] and a.respostas == []
    assert guarda.consultas == [(msg.loja_id, msg.canal, msg.remetente)]

    receber = ReceberMensagem(a.repo, a._agendar, preprocessadores=(pre,))
    _, nova = await receber(msg)
    assert nova is True
    assert a.repo.registradas[0].texto == "/reset"


async def test_loja_liberada_executa_o_comando_com_a_guarda() -> None:
    a = Ambiente()
    pre = criar_preprocessador(
        ativos=a._ativos, executar=a._executar, responder=a._responder, guarda=_GuardaFalsa(True)
    )
    assert isinstance(await pre(_msg("/reset")), Interceptada)
    assert a.executados == [("/reset", ComandoCliente.RESET)]


async def test_comando_roda_fora_do_horario_da_ia_com_a_guarda_real() -> None:
    """Spec 034 (SCRUM-203): os comandos do cliente seguem so a liberacao, nao o horario."""
    from ..apoio_horario_ia import FORA, SEGUNDA_A_SEXTA_9_18, Relogio, guarda_com_horario

    a = Ambiente()
    guarda = guarda_com_horario(UUID(int=1), SEGUNDA_A_SEXTA_9_18, Relogio(FORA))
    pre = criar_preprocessador(
        ativos=a._ativos, executar=a._executar, responder=a._responder, guarda=guarda
    )
    assert isinstance(await pre(_msg("/reset")), Interceptada)
    assert a.executados == [("/reset", ComandoCliente.RESET)]
