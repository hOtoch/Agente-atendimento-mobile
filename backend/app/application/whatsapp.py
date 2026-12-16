"""WhatsApp (Evolution API): portas e caso de uso do webhook de entrada.

O adaptador de entrada so normaliza o payload em `EventoMensagemWhatsApp`; quem decide o que
fazer com ele (cliente falou, vendedor digitou no celular, eco da propria API) e
`ProcessarMensagemWhatsApp`, que reaproveita `ReceberMensagem` do chat web.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Protocol
from uuid import UUID

from app.application.canal import (
    Canal,
    MensagemEntrada,
    ReceberMensagem,
    RepositorioConversas,
    TipoMensagem,
)
from app.application.midia import MidiaGrandeDemais, ReceberMidia, TipoMidiaNaoSuportado
from app.application.painel.eventos import EventoMensagemNova
from app.application.painel.portas import (
    AUTOR_CLIENTE,
    DONO_IA,
    LeadRegistro,
    MensagemRegistro,
)
from app.application.painel.publicador import (
    PublicadorPainel,
    PublicadorPainelNulo,
    publicar_sem_falhar,
)
from app.domain.metricas import MOTIVO_MIDIA_NAO_SUPORTADA
from app.domain.midia import AcaoMidia, TipoNaoSuportado, acao_para_midia, marcador

log = logging.getLogger(__name__)

PREFIXO_INSTANCIA = "loja-"


def nome_instancia(loja_id: UUID) -> str:
    """Nome da instancia da Evolution de uma loja (deterministico: nada para persistir)."""
    return f"{PREFIXO_INSTANCIA}{loja_id}"


def loja_da_instancia(nome: str) -> UUID | None:
    """Inverso de `nome_instancia`; None se o nome nao for de uma instancia nossa."""
    if not nome.startswith(PREFIXO_INSTANCIA):
        return None
    try:
        loja_id = UUID(nome[len(PREFIXO_INSTANCIA) :])
    except ValueError:
        return None
    return loja_id if nome_instancia(loja_id) == nome else None


def id_externo_whatsapp(loja_id: UUID, id_whatsapp: str) -> str:
    """Chave de idempotencia em `mensagens.id_externo` (unica por canal)."""
    return f"{loja_id}:{id_whatsapp}"


class EstadoConexao(StrEnum):
    CONECTADO = "conectado"
    CONECTANDO = "conectando"
    DESCONECTADO = "desconectado"
    INEXISTENTE = "inexistente"
    """A loja ainda nao tem instancia na Evolution."""


@dataclass(frozen=True, slots=True)
class QrWhatsApp:
    qr_base64: str | None
    """Imagem do QR (`data:image/png;base64,...`); None se ja conectado ou ainda sem QR."""
    status: EstadoConexao


@dataclass(frozen=True, slots=True)
class SituacaoConexao:
    """Estado da conexao e, so quando conectada, o numero dono da instancia (so digitos)."""

    status: EstadoConexao
    numero: str | None


@dataclass(frozen=True, slots=True)
class MidiaBaixada:
    dados: bytes
    tipo_mime: str


class ErroGateway(Exception):
    """Falha ao falar com a Evolution (rede, HTTP != 2xx ou resposta inesperada)."""

    def __init__(self, mensagem: str, status: int | None = None) -> None:
        super().__init__(mensagem)
        self.status = status


class WhatsAppGateway(Protocol):
    """Cliente da API da Evolution. `numero` e so digitos (DDI+DDD+numero).

    Os `enviar_*` devolvem o id da mensagem no WhatsApp (None se a resposta nao trouxer),
    usado para ignorar o eco `fromMe`. `audio`/`imagem` aceitam URL ou base64.
    """

    async def criar_instancia(self, loja_id: UUID) -> None:
        """Idempotente: cria a instancia da loja e aponta o webhook dela para a nossa API."""
        ...

    async def obter_qr(self, loja_id: UUID) -> QrWhatsApp: ...

    async def status_conexao(self, loja_id: UUID) -> EstadoConexao: ...

    async def desconectar(self, loja_id: UUID) -> None:
        """Idempotente: tira o numero da instancia (logout). Instancia ja desconectada ou
        inexistente nao e erro. Evolution fora: `ErroGateway`."""
        ...

    async def numero_conectado(self, loja_id: UUID) -> str | None:
        """Digitos do numero dono da instancia (DDI+DDD+numero), ou None se a Evolution nao
        informar. A Evolution guarda o ultimo numero mesmo desconectada: quem chama so usa
        este valor com o status `CONECTADO`."""
        ...

    async def enviar_texto(self, loja_id: UUID, numero: str, texto: str) -> str | None: ...

    async def enviar_audio(self, loja_id: UUID, numero: str, audio: str) -> str | None: ...

    async def enviar_imagem(
        self,
        loja_id: UUID,
        numero: str,
        imagem: str,
        legenda: str | None = None,
        tipo_mime: str = "image/jpeg",
    ) -> str | None: ...

    async def digitando(self, loja_id: UUID, numero: str, duracao_ms: int = 1500) -> None: ...

    async def baixar_midia(self, loja_id: UUID, id_mensagem: str) -> MidiaBaixada: ...


class RegistroEnviadas(Protocol):
    """Ids de mensagens que a PROPRIA API enviou: o eco `fromMe` delas nao e o vendedor."""

    async def registrar(self, loja_id: UUID, id_whatsapp: str) -> None: ...

    async def foi_enviada(self, loja_id: UUID, id_whatsapp: str) -> bool: ...


class PausarIA(Protocol):
    """O vendedor falou direto no celular da loja: a IA para de responder esse lead."""

    async def pausar_por_vendedor(self, loja_id: UUID, lead_id: UUID) -> None: ...


class RepositorioMensagensDoCelular(Protocol):
    async def registrar_saida_vendedor(
        self,
        conversa_id: UUID,
        *,
        loja_id: UUID,
        canal: Canal,
        id_externo: str,
        tipo: TipoMensagem,
        texto: str | None,
        midia_url: str | None,
    ) -> bool:
        """Grava `autor=vendedor`, `direcao=saida`. Idempotente: False se ja existia."""
        ...


class NomesDeContatos(Protocol):
    async def definir_nome_se_vazio(
        self, loja_id: UUID, canal: Canal, contato: str, nome: str
    ) -> None: ...


@dataclass(frozen=True, slots=True)
class EventoMensagemWhatsApp:
    """Mensagem do webhook ja normalizada (a midia ainda nao foi baixada)."""

    loja_id: UUID
    id_whatsapp: str
    de_mim: bool
    """`fromMe`: digitada pelo celular da loja (ou eco de algo que a API enviou)."""
    contato: str
    """Telefone do cliente (so digitos)."""
    nome: str | None
    tipo: TipoMensagem
    texto: str | None
    tipo_mime: str | None
    baixar_midia: bool
    recebida_em: datetime


@dataclass(frozen=True, slots=True)
class NaoSuportada:
    """Mensagem do cliente que a IA nao abre (video, localizacao, contato, figurinha, reacao).

    O normalizador a devolve em vez de descartar (spec 031): quem decide o que fazer e o dominio.
    """

    loja_id: UUID
    id_whatsapp: str
    contato: str
    """Telefone do cliente (so digitos)."""
    nome: str | None
    tipo: TipoNaoSuportado
    recebida_em: datetime


class LeituraDaConversa(Protocol):
    """O que a decisao da midia precisa saber do lead (o `RepositorioPainel` ja serve)."""

    async def obter_lead(self, loja_id: UUID, lead_id: UUID) -> LeadRegistro | None: ...

    async def listar_mensagens(self, loja_id: UUID, lead_id: UUID) -> list[MensagemRegistro]: ...


class AvisarVendedor(Protocol):
    """Aviso ao vendedor sem mudar o dono da conversa (o `CasosHandoff` ja serve)."""

    async def avisar_sem_transferir(self, loja_id: UUID, lead_id: UUID, motivo: str) -> object: ...


class ResultadoWebhook(StrEnum):
    PROCESSADA = "processada"
    DUPLICADA = "duplicada"
    ECO = "eco"
    IGNORADA = "ignorada"


class ProcessarMensagemWhatsApp:
    def __init__(
        self,
        *,
        receber: ReceberMensagem,
        mensagens_do_celular: RepositorioMensagensDoCelular,
        nomes: NomesDeContatos,
        gateway: WhatsAppGateway,
        receber_midia: ReceberMidia,
        url_midia: Callable[[str], str],
        registro: RegistroEnviadas,
        pausar: PausarIA,
        repo_conversas: RepositorioConversas,
        painel: PublicadorPainel | None = None,
        graca_eco_s: float = 0.5,
        leitura: LeituraDaConversa | None = None,
        avisar: AvisarVendedor | None = None,
    ) -> None:
        self._receber = receber
        self._celular = mensagens_do_celular
        self._nomes = nomes
        self._gateway = gateway
        self._receber_midia = receber_midia
        self._url_midia = url_midia
        self._registro = registro
        self._pausar = pausar
        self._conversas = repo_conversas
        self._painel = painel or PublicadorPainelNulo()
        self._graca_eco_s = graca_eco_s
        self._leitura = leitura
        self._avisar = avisar

    async def __call__(self, evento: EventoMensagemWhatsApp | NaoSuportada) -> ResultadoWebhook:
        if isinstance(evento, NaoSuportada):
            return await self._nao_suportada(evento)
        if evento.de_mim:
            return await self._do_celular(evento)
        return await self._do_cliente(evento)

    async def _do_cliente(self, evento: EventoMensagemWhatsApp) -> ResultadoWebhook:
        midia_url = await self._guardar_midia(evento)
        _, nova = await self._receber(
            MensagemEntrada(
                loja_id=evento.loja_id,
                canal=Canal.WHATSAPP,
                id_externo=id_externo_whatsapp(evento.loja_id, evento.id_whatsapp),
                remetente=evento.contato,
                tipo=evento.tipo,
                texto=evento.texto,
                midia_url=midia_url,
                recebida_em=evento.recebida_em,
            )
        )
        if evento.nome:
            await self._nomes.definir_nome_se_vazio(
                evento.loja_id, Canal.WHATSAPP, evento.contato, evento.nome
            )
        return ResultadoWebhook.PROCESSADA if nova else ResultadoWebhook.DUPLICADA

    async def _nao_suportada(self, evento: NaoSuportada) -> ResultadoWebhook:
        """Video, localizacao e contato vao ao vendedor; figurinha e reacao so abrem a conversa.

        A entrada vira texto-marcador (`domain/midia`). Com a IA atendendo, o turno normal roda e o
        gancho `midia_nao_suportada` transfere sem LLM; com o vendedor atendendo, so o avisa (sem
        agendar turno); figurinha/reacao fora da 1a mensagem nao sao gravadas nem agendadas.
        """
        if (
            self._leitura is None
            and acao_para_midia(evento.tipo, primeira_mensagem=False, dono_ia=True)
            is AcaoMidia.IGNORAR
        ):
            return ResultadoWebhook.IGNORADA  # sem leitura nao ha como saber da 1a mensagem
        lead_id, conversa_id = await self._conversas.obter_ou_criar(
            evento.loja_id, Canal.WHATSAPP, evento.contato
        )
        dono_ia, primeira = await self._situacao(evento.loja_id, lead_id)
        acao = acao_para_midia(evento.tipo, primeira_mensagem=primeira, dono_ia=dono_ia)
        if acao is AcaoMidia.IGNORAR:
            return ResultadoWebhook.IGNORADA
        msg = MensagemEntrada(
            loja_id=evento.loja_id,
            canal=Canal.WHATSAPP,
            id_externo=id_externo_whatsapp(evento.loja_id, evento.id_whatsapp),
            remetente=evento.contato,
            tipo=TipoMensagem.TEXTO,
            texto=marcador(evento.tipo),
            midia_url=None,
            recebida_em=evento.recebida_em,
        )
        if acao is AcaoMidia.AVISAR:
            nova = await self._registrar_e_avisar(evento, lead_id, conversa_id, msg)
        else:
            _, nova = await self._receber(msg)
        if evento.nome:
            await self._nomes.definir_nome_se_vazio(
                evento.loja_id, Canal.WHATSAPP, evento.contato, evento.nome
            )
        return ResultadoWebhook.PROCESSADA if nova else ResultadoWebhook.DUPLICADA

    async def _situacao(self, loja_id: UUID, lead_id: UUID) -> tuple[bool, bool]:
        """`(dono_ia, primeira_mensagem)`. Sem leitura montada: a IA atende e nao e a 1a."""
        if self._leitura is None:
            return True, False
        lead = await self._leitura.obter_lead(loja_id, lead_id)
        dono_ia = lead is None or lead.dono == DONO_IA
        mensagens = await self._leitura.listar_mensagens(loja_id, lead_id)
        primeira = not any(m.autor == AUTOR_CLIENTE for m in mensagens)
        return dono_ia, primeira

    async def _registrar_e_avisar(
        self, evento: NaoSuportada, lead_id: UUID, conversa_id: UUID, msg: MensagemEntrada
    ) -> bool:
        """Conversa com o vendedor: grava, mostra no painel e o avisa, sem agendar turno."""
        nova = await self._conversas.registrar_entrada(conversa_id, msg)
        if not nova:
            return False
        await publicar_sem_falhar(
            self._painel,
            evento.loja_id,
            EventoMensagemNova(
                lead_id=lead_id,
                conversa_id=conversa_id,
                autor="cliente",
                direcao="entrada",
                tipo=msg.tipo.value,
                texto=msg.texto,
                midia_url=None,
                em=msg.recebida_em,
            ),
        )
        if self._avisar is not None:
            try:
                await self._avisar.avisar_sem_transferir(
                    evento.loja_id, lead_id, MOTIVO_MIDIA_NAO_SUPORTADA
                )
            except Exception:
                log.exception("falha ao avisar o vendedor da midia do lead %s", lead_id)
        return True

    async def _do_celular(self, evento: EventoMensagemWhatsApp) -> ResultadoWebhook:
        if await self._e_eco(evento):
            return ResultadoWebhook.ECO
        midia_url = await self._guardar_midia(evento)
        lead_id, conversa_id = await self._conversas.obter_ou_criar(
            evento.loja_id, Canal.WHATSAPP, evento.contato
        )
        nova = await self._celular.registrar_saida_vendedor(
            conversa_id,
            loja_id=evento.loja_id,
            canal=Canal.WHATSAPP,
            id_externo=id_externo_whatsapp(evento.loja_id, evento.id_whatsapp),
            tipo=evento.tipo,
            texto=evento.texto,
            midia_url=midia_url,
        )
        if not nova:
            return ResultadoWebhook.DUPLICADA
        await publicar_sem_falhar(
            self._painel,
            evento.loja_id,
            EventoMensagemNova(
                lead_id=lead_id,
                conversa_id=conversa_id,
                autor="vendedor",
                direcao="saida",
                tipo=evento.tipo.value,
                texto=evento.texto,
                midia_url=midia_url,
                em=evento.recebida_em,
            ),
        )
        await self._pausar.pausar_por_vendedor(evento.loja_id, lead_id)
        return ResultadoWebhook.PROCESSADA

    async def _e_eco(self, evento: EventoMensagemWhatsApp) -> bool:
        if await self._registro.foi_enviada(evento.loja_id, evento.id_whatsapp):
            return True
        if self._graca_eco_s <= 0:
            return False
        # O webhook pode chegar antes de o envio devolver o id: espera um instante e repete.
        await asyncio.sleep(self._graca_eco_s)
        return await self._registro.foi_enviada(evento.loja_id, evento.id_whatsapp)

    async def _guardar_midia(self, evento: EventoMensagemWhatsApp) -> str | None:
        """Baixa e guarda a midia; falhar aqui nao pode perder a mensagem."""
        if not evento.baixar_midia:
            return None
        try:
            midia = await self._gateway.baixar_midia(evento.loja_id, evento.id_whatsapp)
            nome = await self._receber_midia(midia.dados, midia.tipo_mime)
        except (ErroGateway, TipoMidiaNaoSuportado, MidiaGrandeDemais):
            log.warning(
                "midia %s da loja %s nao foi guardada", evento.id_whatsapp, evento.loja_id,
                exc_info=True,
            )  # fmt: skip
            return None
        return self._url_midia(nome)


class ConectarWhatsApp:
    """Onboarding: devolve o QR para a loja conectar o numero (cria a instancia se preciso)."""

    def __init__(self, gateway: WhatsAppGateway) -> None:
        self._gateway = gateway

    async def __call__(self, loja_id: UUID) -> QrWhatsApp:
        if await self._gateway.status_conexao(loja_id) is EstadoConexao.CONECTADO:
            return QrWhatsApp(qr_base64=None, status=EstadoConexao.CONECTADO)
        # Idempotente: tambem reaplica o webhook se a instancia ja existir.
        await self._gateway.criar_instancia(loja_id)
        return await self._gateway.obter_qr(loja_id)


class SituacaoWhatsApp:
    """Estado da conexao com o numero (so quando conectado: a Evolution guarda o ultimo numero)."""

    def __init__(self, gateway: WhatsAppGateway) -> None:
        self._gateway = gateway

    async def __call__(self, loja_id: UUID) -> SituacaoConexao:
        status = await self._gateway.status_conexao(loja_id)
        if status is not EstadoConexao.CONECTADO:
            return SituacaoConexao(status=status, numero=None)
        return SituacaoConexao(status=status, numero=await self._gateway.numero_conectado(loja_id))


class DesvincularWhatsApp:
    """Tira o numero da loja (logout): a instancia e o webhook ficam, o proximo QR sai na hora."""

    def __init__(self, gateway: WhatsAppGateway) -> None:
        self._gateway = gateway

    async def __call__(self, loja_id: UUID) -> SituacaoConexao:
        await self._gateway.desconectar(loja_id)
        return SituacaoConexao(status=EstadoConexao.DESCONECTADO, numero=None)
