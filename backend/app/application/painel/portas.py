"""Porta de leitura/gravacao do painel (a publicacao de eventos fica em `publicador.py`)."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Protocol
from uuid import UUID

from app.application.agente.estado import EstadoAtendimento
from app.application.canal import Canal, TipoMensagem
from app.domain.kanban import Etapa

DONO_IA = "ia"
DONO_VENDEDOR = "vendedor"
AUTOR_CLIENTE = "cliente"
AUTOR_IA = "ia"
AUTOR_VENDEDOR = "vendedor"


@dataclass(frozen=True, slots=True)
class LeadRegistro:
    id: UUID
    loja_id: UUID
    conversa_id: UUID | None
    nome: str | None
    telefone: str
    canal: Canal
    etapa: Etapa
    etapa_desde: datetime
    dono: str
    """`ia` ou `vendedor` (quem responde)."""
    vendedor_id: UUID | None
    """Vendedor atribuido ao lead (persiste mesmo quando o dono volta a ser a IA)."""
    vendedor_nome: str | None
    criado_em: datetime
    estado: EstadoAtendimento
    vendedor_atribuido_em: datetime | None = None
    """Quando o vendedor do lead mudou (gatilho do banco); None = atribuicao anterior a spec 047."""
    ultima_mensagem_em: datetime | None = None
    """Mensagem mais recente de qualquer autor (cliente, IA ou vendedor); None = sem mensagem."""


@dataclass(frozen=True, slots=True)
class MensagemRegistro:
    id: UUID
    conversa_id: UUID
    direcao: str
    autor: str
    tipo: TipoMensagem
    texto: str | None
    midia_url: str | None
    criada_em: datetime
    transcricao: str | None = None


@dataclass(frozen=True, slots=True)
class EventoRegistro:
    id: UUID
    tipo: str
    payload: dict[str, Any]
    criado_em: datetime


class RepositorioPainel(Protocol):
    """Cada gravacao e atomica (lead + evento) e ja vem commitada."""

    async def listar_leads(self, loja_id: UUID) -> list[LeadRegistro]: ...

    async def obter_lead(self, loja_id: UUID, lead_id: UUID) -> LeadRegistro | None: ...

    async def listar_mensagens(self, loja_id: UUID, lead_id: UUID) -> list[MensagemRegistro]:
        """Todas as mensagens das conversas do lead, da mais antiga para a mais nova."""
        ...

    async def listar_eventos(self, loja_id: UUID, lead_id: UUID) -> list[EventoRegistro]:
        """Eventos de auditoria do lead, do mais antigo para o mais novo."""
        ...

    async def vendedor_existe(self, loja_id: UUID, vendedor_id: UUID) -> bool: ...

    async def vendedor_do_gerente(self, loja_id: UUID, usuario_id: UUID) -> UUID | None:
        """Vendedor ligado ao login do gerente (lido do banco, nao da sessao).

        Sem vinculo, cria na mesma transacao um vendedor com o nome do login (ou "Gerente"),
        `percentual = 0` e ativo, e liga ao login. None se o login nao e dessa loja.
        """
        ...

    async def mover_etapa(
        self, loja_id: UUID, lead_id: UUID, etapa: Etapa, payload_evento: dict[str, Any]
    ) -> None:
        """Grava a etapa e o evento `etapa_mudou`."""
        ...

    async def definir_dono(
        self,
        loja_id: UUID,
        lead_id: UUID,
        dono: str,
        vendedor_id: UUID | None,
        payload_evento: dict[str, Any],
        *,
        limpar_vendedor: bool = False,
    ) -> None:
        """Grava o dono e o evento `dono_mudou`.

        `vendedor_id` None preserva a atribuicao, a menos que `limpar_vendedor` (conversa
        aguardando vendedor: nenhum vendedor atribuido ainda).
        """
        ...

    async def registrar_evento(
        self, loja_id: UUID, lead_id: UUID, tipo: str, payload: dict[str, Any]
    ) -> None:
        """Grava um evento de auditoria do lead (ex.: `handoff_resumo`)."""
        ...

    async def ultimo_evento(self, loja_id: UUID, lead_id: UUID, tipo: str) -> EventoRegistro | None:
        """Evento mais recente do tipo, ou None."""
        ...

    async def registrar_mensagem_vendedor(
        self, loja_id: UUID, conversa_id: UUID, canal: Canal, texto: str
    ) -> MensagemRegistro: ...

    async def apagar_lead(self, loja_id: UUID, lead_id: UUID) -> bool:
        """Apaga o lead da loja com conversas, mensagens e memoria da IA; False se nao existia.

        Eventos de metricas ficam, desvinculados do lead.
        """
        ...


@dataclass(frozen=True, slots=True)
class DadosPendencia:
    """O que a pendencia de um login precisa alem do lead (spec 047), lido em consultas por loja."""

    vendedor_do_login: UUID | None
    """Vendedor ligado ao login, lido do banco (a sessao do gerente pode estar velha)."""
    vistos_do_login: Mapping[UUID, datetime]
    """lead -> ultima vez que ESTE login abriu a conversa."""
    vistos_dos_donos: Mapping[UUID, datetime]
    """lead -> ultima vez que o login do vendedor atribuido abriu (so preenchido para o gerente)."""
    vendedores_com_login: frozenset[UUID]
    """Vendedores ativos que tem login (so o gerente usa, para o "Nova (Ana)")."""
    mensagens_cliente: Mapping[UUID, Sequence[datetime]]
    """lead -> instantes das mensagens do cliente depois do ultimo visto (ou da atribuicao), so
    nas conversas atribuidas ao vendedor do login."""


class VistosLead(Protocol):
    """Quem abriu cada conversa e quando: o visto e por login (spec 047)."""

    async def marcar_visto(
        self, loja_id: UUID, lead_id: UUID, usuario_id: UUID, em: datetime
    ) -> None:
        """Grava (upsert) o visto do login; nunca volta no tempo."""
        ...

    async def dados_de_pendencia(
        self, loja_id: UUID, *, usuario_id: UUID, gerente: bool
    ) -> DadosPendencia: ...
