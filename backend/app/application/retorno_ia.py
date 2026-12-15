"""Retorno automatico da IA (M21, #222; opcoes A e B no M42): a IA volta a atender sozinha.

O cron `retorno_ia_cron` (worker, a cada minuto) pede as `candidatas` (conversas com o vendedor em
que o cliente espera, ou foi esquecido) e roda `RetornarIA` para cada uma. O caso de uso roda sob a
trava da conversa, como o `Vigia`, relê a situacao e deixa o dominio decidir
(`domain.retorno_ia.decidir_retorno`, com os horarios da loja): o vendedor pode ter falado, ou
assumido, no meio do caminho. Respeita a `GuardaLiberacao` (loja fora do simulador: nada e
enviado). Dois motivos (`MotivoRetorno`):

- `ESPERA` (o cliente escreveu e ficou sem resposta; opcao A inclui quem teve fala do vendedor
  antes): devolve a conversa a IA em modo automatico com a frase de retorno montada pelo dominio,
  avisa o vendedor sem transferir nada (`avisar_sem_transferir`, motivo `ia_retornou`), grava o
  evento `ia_retornou` e agenda a conversa, para a IA responder o que ficou pendente. Enquanto o
  dono era o vendedor, as mensagens do cliente foram marcadas como consumidas (a IA ficava em
  silencio): o cursor da transcricao volta para antes da primeira mensagem sem resposta;
- `CALADO` (opcao B: o cliente nao escreveu depois da transferencia): devolve a conversa (sem a
  frase no estado), avisa o vendedor e ENVIA ao cliente a frase de retorno + a retomada do assunto
  redigida pelo `RedatorFollowup` (LLM sem ferramentas; se falhar ou citar valor, vai so a frase).
  Nao agenda turno (o agente precisa de entrada nova do cliente). A mensagem e gravada como saida
  da IA, como no follow-up. Uma vez por transferencia: o dono vira IA.

O evento `ia_retornou` leva `minutos_espera`, `dentro_do_horario` e `motivo` (`espera` | `calado`).
O dominio usa hora LOCAL da loja (datetime sem fuso, UTC-3); a conversao fica aqui.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Mapping
from dataclasses import replace
from datetime import UTC, datetime, timedelta, timezone
from typing import Protocol
from uuid import UUID

from app.application.agendamento import AgendadorConversas, TravaConversa
from app.application.agente.conversa_portas import (
    DONO_IA,
    ConversaLead,
    RegistroEventos,
    RepositorioProcessamento,
)
from app.application.agente.emoji_saida import ler_voz
from app.application.agente.transcricao import CursorEntrada, RepositorioTranscricao
from app.application.canal import Canal, CanalPort, MensagemSaida, TipoMensagem
from app.application.config.modelos import PerfilLoja
from app.application.followup import CandidatoFollowup, RegistroSaida
from app.application.handoff import MOTIVO_IA_RETORNOU, ConflitoDono
from app.application.llm import BlocoTexto, MensagemLLM
from app.application.onboarding.guarda import GuardaLiberacao
from app.application.painel.eventos import EventoMensagemNova
from app.application.painel.publicador import (
    PublicadorPainel,
    PublicadorPainelNulo,
    publicar_sem_falhar,
)
from app.application.perfil_atendimento.portas import LeitorPerfilAtivo
from app.domain.followup import texto_tem_valor
from app.domain.retirada import HorarioFuncionamento
from app.domain.retorno_ia import (
    MotivoRetorno,
    SituacaoEspera,
    decidir_retorno,
    frase_retorno,
    loja_aberta,
)

log = logging.getLogger(__name__)

EVENTO_IA_RETORNOU = "ia_retornou"
TRAVA_TTL_S = 60.0
_FUSO_LOJA = timezone(timedelta(hours=-3))  # sem horario de verao desde 2019


class LeituraRetorno(Protocol):
    async def candidatas(self, agora: datetime) -> list[tuple[UUID, UUID]]:
        """`(loja_id, conversa_id)` das conversas com o vendedor cujo prazo de espera venceu."""
        ...

    async def situacao(self, conversa_id: UUID, agora: datetime) -> SituacaoEspera | None:
        """O que o banco sabe da espera em `agora` (mesma janela de `candidatas`); None se a
        conversa nao existe. Horarios com fuso."""
        ...


class DevolucaoAutomatica(Protocol):
    """O que o `RetornarIA` usa do `CasosHandoff`."""

    async def devolver(
        self,
        loja_id: UUID,
        lead_id: UUID,
        *,
        automatico: bool = False,
        frase_retorno: str | None = None,
        motivo_retorno: MotivoRetorno | None = None,
    ) -> object: ...

    async def avisar_sem_transferir(self, loja_id: UUID, lead_id: UUID, motivo: str) -> object: ...


class LeitorPerfil(Protocol):
    async def obter_perfil(self, loja_id: UUID) -> PerfilLoja | None: ...


def _agora_utc() -> datetime:
    return datetime.now(UTC)


def _local_ou_none(momento: datetime | None) -> datetime | None:
    return None if momento is None else _local(momento)


def _local(momento: datetime) -> datetime:
    """Hora de parede da loja (UTC-3), sem fuso, como o dominio espera."""
    return momento.astimezone(_FUSO_LOJA).replace(tzinfo=None)


class RedatorRetomada(Protocol):
    """O que o `RetornarIA` usa do `RedatorFollowup`."""

    async def redigir_retomada(self, candidato: CandidatoFollowup) -> str | None: ...


class RetornarIA:
    """Corpo do retorno de UMA conversa. Devolve False se a trava estava ocupada."""

    def __init__(
        self,
        *,
        conversas: RepositorioProcessamento,
        leitura: LeituraRetorno,
        handoff: DevolucaoAutomatica,
        transcricao: RepositorioTranscricao,
        perfis: LeitorPerfil,
        eventos: RegistroEventos,
        agendador: AgendadorConversas,
        trava: TravaConversa,
        canais: Mapping[Canal, CanalPort],
        saidas: RegistroSaida,
        redator: RedatorRetomada | None = None,
        painel: PublicadorPainel | None = None,
        agora: Callable[[], datetime] = _agora_utc,
        guarda: GuardaLiberacao | None = None,
        trava_ttl_s: float = TRAVA_TTL_S,
        perfis_ativos: LeitorPerfilAtivo | None = None,
    ) -> None:
        """`canais`, `saidas` e `redator` servem ao envio do `CALADO`; sem `redator` vai so a
        frase fixa. `perfis_ativos`: a voz da loja em vigor, so para gravar na saida a versao
        do perfil que valia (sem ele, a saida fica sem versao)."""
        self._conversas = conversas
        self._leitura = leitura
        self._handoff = handoff
        self._transcricao = transcricao
        self._perfis = perfis
        self._eventos = eventos
        self._agendador = agendador
        self._trava = trava
        self._canais = canais
        self._saidas = saidas
        self._redator = redator
        self._painel = painel or PublicadorPainelNulo()
        self._agora = agora
        self._guarda = guarda
        self._trava_ttl_s = trava_ttl_s
        self._perfis_ativos = perfis_ativos

    async def __call__(self, conversa_id: UUID) -> bool:
        if not await self._trava.adquirir(conversa_id, self._trava_ttl_s):
            return False  # uma rodada da IA esta rodando: o proximo minuto tenta de novo
        try:
            await self._retornar(conversa_id)
        finally:
            await self._trava.liberar(conversa_id)
        return True

    async def _retornar(self, conversa_id: UUID) -> None:
        conversa = await self._conversas.obter_conversa(conversa_id)
        agora = self._agora()
        situacao = await self._leitura.situacao(conversa_id, agora)
        if conversa is None or situacao is None:
            return
        agora_local = _local(agora)
        local = replace(
            situacao,
            transferido_em=_local_ou_none(situacao.transferido_em),
            ultima_fala_vendedor_em=_local_ou_none(situacao.ultima_fala_vendedor_em),
            primeira_espera_em=_local_ou_none(situacao.primeira_espera_em),
        )
        perfil = await self._perfis.obter_perfil(conversa.loja_id)
        horarios = HorarioFuncionamento.de_mapa(perfil.horarios if perfil else {})
        motivo = decidir_retorno(local, agora_local, horarios)
        if motivo is None:
            return
        if self._guarda is not None and not await self._guarda.ia_atende(
            conversa.loja_id, conversa.canal, conversa.contato
        ):
            return  # loja nao liberada (fora do simulador): nenhum envio automatico
        if motivo is MotivoRetorno.ESPERA and situacao.primeira_espera_em is not None:
            desde = situacao.primeira_espera_em
            anterior = await self._rebobinar_cursor(conversa_id, desde)
            frase: str | None = frase_retorno(horarios, agora_local)
        else:
            desde = situacao.transferido_em or agora
            anterior = None
            frase = None
        try:
            await self._handoff.devolver(
                conversa.loja_id,
                conversa.lead_id,
                automatico=True,
                frase_retorno=frase,
                motivo_retorno=motivo,
            )
        except ConflitoDono:
            await self._restaurar_cursor(conversa_id, anterior)
            return  # o vendedor devolveu (ou outro caminho) antes de nos
        try:
            await self._handoff.avisar_sem_transferir(
                conversa.loja_id, conversa.lead_id, MOTIVO_IA_RETORNOU
            )
        except Exception:
            log.exception("falha ao avisar o vendedor do retorno da IA (conversa %s)", conversa_id)
        await self._eventos.registrar(
            conversa.loja_id,
            conversa.lead_id,
            EVENTO_IA_RETORNOU,
            {
                "minutos_espera": int((agora_local - _local(desde)).total_seconds() // 60),
                "dentro_do_horario": loja_aberta(horarios, agora_local),
                "motivo": motivo.value,
            },
        )
        if motivo is MotivoRetorno.ESPERA:
            await self._agendador.agendar(conversa_id)
        else:
            await self._retomar(conversa, frase_retorno(horarios, agora_local), agora)

    async def _retomar(self, conversa: ConversaLead, frase: str, agora: datetime) -> None:
        """Opcao B: manda ao cliente a frase de retorno e a retomada do assunto (como o follow-up:
        canal, saida gravada, transcricao e painel). Falha aqui so vira log: a conversa ja e da IA
        e o proximo cliente escrito recebe o turno normal."""
        canal = self._canais.get(conversa.canal)
        if canal is None:
            log.warning(
                "retorno da IA sem canal para %s (conversa %s)",
                conversa.canal,
                conversa.conversa_id,
            )
            return
        try:
            voz = await ler_voz(self._perfis_ativos, conversa.loja_id)
            retomada = await self._redigir_retomada(conversa, agora)
            texto = f"{frase} {retomada}" if retomada else frase
            saida = MensagemSaida(
                loja_id=conversa.loja_id,
                canal=conversa.canal,
                destinatario=conversa.contato,
                tipo=TipoMensagem.TEXTO,
                texto=texto,
                midia_url=None,
                perfil_versao_id=voz.versao_id if voz is not None else None,
            )
            await canal.enviar(saida)
            await self._saidas.registrar_saida(conversa.conversa_id, saida)
            await self._transcricao.acrescentar(
                conversa.conversa_id, [MensagemLLM("assistant", [BlocoTexto(texto)])]
            )
            await publicar_sem_falhar(
                self._painel,
                conversa.loja_id,
                EventoMensagemNova(
                    lead_id=conversa.lead_id,
                    conversa_id=conversa.conversa_id,
                    autor="ia",
                    direcao="saida",
                    tipo=saida.tipo.value,
                    texto=saida.texto,
                    midia_url=saida.midia_url,
                    em=agora,
                ),
            )
        except Exception:
            log.exception(
                "falha ao enviar a retomada ao cliente (conversa %s)", conversa.conversa_id
            )

    async def _redigir_retomada(self, conversa: ConversaLead, agora: datetime) -> str | None:
        """Texto da retomada, ou None (vai so a frase) se nao ha redator, falhou ou citou valor."""
        if self._redator is None:
            return None
        candidato = CandidatoFollowup(
            loja_id=conversa.loja_id,
            lead_id=conversa.lead_id,
            conversa_id=conversa.conversa_id,
            canal=conversa.canal,
            contato=conversa.contato,
            etapa=conversa.etapa,
            dono=DONO_IA,
            ultima_mensagem_em=agora,
            ultima_mensagem_do_cliente=False,
            tentativas=0,
            ultimo_followup_em=None,
        )
        try:
            texto = await self._redator.redigir_retomada(candidato)
        except Exception:
            log.exception("falha ao redigir a retomada (conversa %s)", conversa.conversa_id)
            return None
        texto = (texto or "").strip()
        if not texto:
            return None
        if texto_tem_valor(texto):
            log.warning(
                "retomada da conversa %s descartada: o texto citou valores", conversa.conversa_id
            )
            return None
        return texto

    async def _rebobinar_cursor(
        self, conversa_id: UUID, primeira_espera_em: datetime
    ) -> CursorEntrada | None:
        """Volta o cursor para antes da 1a mensagem sem resposta, para a IA responder a ela.

        Devolve o cursor que valia antes (para restaurar), ou None se nada foi mexido.
        """
        atual = await self._transcricao.consumido_ate(conversa_id)
        antes = CursorEntrada(primeira_espera_em - timedelta(microseconds=1), UUID(int=0))
        if atual is None or (atual.criado_em, atual.id) <= (antes.criado_em, antes.id):
            return None
        await self._transcricao.marcar_consumidas(conversa_id, antes)
        return atual

    async def _restaurar_cursor(self, conversa_id: UUID, anterior: CursorEntrada | None) -> None:
        if anterior is not None:
            await self._transcricao.marcar_consumidas(conversa_id, anterior)
