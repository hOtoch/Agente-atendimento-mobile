"""Implementacoes em memoria das portas do painel (testes unitarios; sem IO)."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

from app.application.agente.estado import EstadoAtendimento
from app.application.canal import Canal, TipoMensagem
from app.application.painel.eventos import EventoPainel
from app.application.painel.portas import (
    AUTOR_CLIENTE,
    AUTOR_VENDEDOR,
    DONO_IA,
    DadosPendencia,
    EventoRegistro,
    LeadRegistro,
    MensagemRegistro,
)
from app.domain.kanban import Etapa

_INICIO = datetime(2026, 11, 20, 12, 0, tzinfo=UTC)


class PublicadorEmMemoria:
    """Guarda `(loja_id, evento)`; `falhar = True` simula o barramento fora do ar."""

    def __init__(self) -> None:
        self.publicados: list[tuple[UUID, EventoPainel]] = []
        self.falhar = False

    async def publicar(self, loja_id: UUID, evento: EventoPainel) -> None:
        if self.falhar:
            raise ConnectionError("barramento fora do ar")
        self.publicados.append((loja_id, evento))


class RepositorioPainelEmMemoria:
    def __init__(self) -> None:
        self.leads: dict[UUID, LeadRegistro] = {}
        self._vendedores: dict[UUID, tuple[UUID, str]] = {}
        self._mensagens: dict[UUID, list[MensagemRegistro]] = {}
        self._eventos: dict[UUID, list[EventoRegistro]] = {}
        self._relogio = _INICIO
        self._logins: dict[UUID, tuple[UUID, str | None, UUID | None]] = {}
        self._pesos: dict[UUID, int] = {}
        self.vendedores_criados: list[UUID] = []

    def _tick(self) -> datetime:
        self._relogio += timedelta(seconds=1)
        return self._relogio

    # --- montagem do cenario ----------------------------------------------------------------

    def adicionar_vendedor(self, loja_id: UUID, vendedor_id: UUID, nome: str) -> None:
        self._vendedores[vendedor_id] = (loja_id, nome)

    def adicionar_login(
        self,
        loja_id: UUID,
        usuario_id: UUID,
        *,
        nome: str | None = None,
        vendedor_id: UUID | None = None,
    ) -> None:
        self._logins[usuario_id] = (loja_id, nome, vendedor_id)

    def vendedor_ligado_ao_login(self, usuario_id: UUID) -> UUID | None:
        return self._logins[usuario_id][2]

    def peso_do_vendedor(self, vendedor_id: UUID) -> int:
        return self._pesos.get(vendedor_id, 0)

    def nome_do_vendedor(self, vendedor_id: UUID) -> str | None:
        return self._nome_vendedor(vendedor_id)

    def adicionar_lead(
        self,
        loja_id: UUID,
        *,
        telefone: str,
        nome: str | None = None,
        canal: Canal = Canal.WEBCHAT,
        etapa: Etapa = Etapa.NOVO_CONTATO,
        etapa_desde: datetime | None = None,
        dono: str = DONO_IA,
        vendedor_id: UUID | None = None,
        estado: EstadoAtendimento | None = None,
        lead_id: UUID | None = None,
        conversa_id: UUID | None = None,
        atribuido_em: datetime | None = None,
        atribuicao_antiga: bool = False,
    ) -> UUID:
        """`atribuido_em` e a hora que o gatilho do banco gravaria ao atribuir o vendedor (o
        padrao e "agora"); `atribuicao_antiga` simula o lead atribuido antes da spec 047 (sem hora).
        """
        lead_id = lead_id or uuid4()
        agora = self._tick()
        if vendedor_id is None or atribuicao_antiga:
            atribuido_em = None
        elif atribuido_em is None:
            atribuido_em = agora
        self.leads[lead_id] = LeadRegistro(
            id=lead_id,
            loja_id=loja_id,
            conversa_id=conversa_id or uuid4(),
            nome=nome,
            telefone=telefone,
            canal=canal,
            etapa=etapa,
            etapa_desde=etapa_desde or agora,
            dono=dono,
            vendedor_id=vendedor_id,
            vendedor_nome=self._nome_vendedor(vendedor_id),
            criado_em=agora,
            estado=estado or EstadoAtendimento(),
            vendedor_atribuido_em=atribuido_em,
        )
        return lead_id

    def adicionar_mensagem(
        self, lead_id: UUID, *, autor: str, texto: str, em: datetime | None = None
    ) -> None:
        lead = self.leads[lead_id]
        assert lead.conversa_id is not None
        direcao = "entrada" if autor == "cliente" else "saida"
        self._mensagens.setdefault(lead_id, []).append(
            MensagemRegistro(
                uuid4(),
                lead.conversa_id,
                direcao,
                autor,
                TipoMensagem.TEXTO,
                texto,
                None,
                em or self._tick(),
            )  # fmt: skip
        )

    def adicionar_evento(self, lead_id: UUID, tipo: str, payload: dict[str, Any]) -> None:
        self._eventos.setdefault(lead_id, []).append(
            EventoRegistro(uuid4(), tipo, payload, self._tick())
        )

    def eventos_de(self, lead_id: UUID) -> list[EventoRegistro]:
        return list(self._eventos.get(lead_id, []))

    def _nome_vendedor(self, vendedor_id: UUID | None) -> str | None:
        if vendedor_id is None or vendedor_id not in self._vendedores:
            return None
        return self._vendedores[vendedor_id][1]

    # --- porta ------------------------------------------------------------------------------

    def _com_ultima_mensagem(self, lead: LeadRegistro) -> LeadRegistro:
        instantes = [m.criada_em for m in self._mensagens.get(lead.id, [])]
        return replace(lead, ultima_mensagem_em=max(instantes, default=None))

    async def listar_leads(self, loja_id: UUID) -> list[LeadRegistro]:
        return [self._com_ultima_mensagem(x) for x in self.leads.values() if x.loja_id == loja_id]

    async def obter_lead(self, loja_id: UUID, lead_id: UUID) -> LeadRegistro | None:
        lead = self.leads.get(lead_id)
        if lead is None or lead.loja_id != loja_id:
            return None
        return self._com_ultima_mensagem(lead)

    async def listar_mensagens(self, loja_id: UUID, lead_id: UUID) -> list[MensagemRegistro]:
        return list(self._mensagens.get(lead_id, []))

    async def listar_eventos(self, loja_id: UUID, lead_id: UUID) -> list[EventoRegistro]:
        return self.eventos_de(lead_id)

    async def vendedor_existe(self, loja_id: UUID, vendedor_id: UUID) -> bool:
        achado = self._vendedores.get(vendedor_id)
        return achado is not None and achado[0] == loja_id

    async def vendedor_do_gerente(self, loja_id: UUID, usuario_id: UUID) -> UUID | None:
        login = self._logins.get(usuario_id)
        if login is None or login[0] != loja_id:
            return None
        _, nome, vendedor_id = login
        if vendedor_id is None:
            vendedor_id = uuid4()
            self._vendedores[vendedor_id] = (loja_id, nome or "Gerente")
            self._pesos[vendedor_id] = 0
            self.vendedores_criados.append(vendedor_id)
            self._logins[usuario_id] = (loja_id, nome, vendedor_id)
        return vendedor_id

    async def mover_etapa(
        self, loja_id: UUID, lead_id: UUID, etapa: Etapa, payload_evento: dict[str, Any]
    ) -> None:
        agora = self._tick()
        self.leads[lead_id] = replace(self.leads[lead_id], etapa=etapa, etapa_desde=agora)
        self.adicionar_evento(lead_id, "etapa_mudou", payload_evento)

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
        lead = self.leads[lead_id]
        novo = vendedor_id
        if novo is None and not limpar_vendedor:
            novo = lead.vendedor_id
        # o gatilho do banco: so a mudanca para um vendedor grava a hora da atribuicao
        atribuido_em = self._tick() if novo is not None and novo != lead.vendedor_id else None
        self.leads[lead_id] = replace(
            lead,
            dono=dono,
            vendedor_id=novo,
            vendedor_nome=self._nome_vendedor(novo),
            vendedor_atribuido_em=atribuido_em or lead.vendedor_atribuido_em,
        )
        self.adicionar_evento(lead_id, "dono_mudou", payload_evento)

    async def registrar_evento(
        self, loja_id: UUID, lead_id: UUID, tipo: str, payload: dict[str, Any]
    ) -> None:
        self.adicionar_evento(lead_id, tipo, payload)

    async def ultimo_evento(self, loja_id: UUID, lead_id: UUID, tipo: str) -> EventoRegistro | None:
        achados = [e for e in self._eventos.get(lead_id, []) if e.tipo == tipo]
        return achados[-1] if achados else None

    async def registrar_mensagem_vendedor(
        self, loja_id: UUID, conversa_id: UUID, canal: Canal, texto: str
    ) -> MensagemRegistro:
        lead_id = next(i for i, x in self.leads.items() if x.conversa_id == conversa_id)
        msg = MensagemRegistro(
            uuid4(), conversa_id, "saida", AUTOR_VENDEDOR, TipoMensagem.TEXTO, texto, None,
            self._tick(),
        )  # fmt: skip
        self._mensagens.setdefault(lead_id, []).append(msg)
        return msg

    async def apagar_lead(self, loja_id: UUID, lead_id: UUID) -> bool:
        if await self.obter_lead(loja_id, lead_id) is None:
            return False
        del self.leads[lead_id]
        self._mensagens.pop(lead_id, None)
        return True


class VistosEmMemoria:
    """Vistos por login e a leitura da pendencia sobre o repositorio em memoria do painel."""

    def __init__(self, repo: RepositorioPainelEmMemoria) -> None:
        self._repo = repo
        self.registros: dict[tuple[UUID, UUID], datetime] = {}
        """(lead, usuario) -> visto_em."""

    async def marcar_visto(
        self, loja_id: UUID, lead_id: UUID, usuario_id: UUID, em: datetime
    ) -> None:
        chave = (lead_id, usuario_id)
        self.registros[chave] = max(em, self.registros.get(chave, em))

    async def dados_de_pendencia(
        self, loja_id: UUID, *, usuario_id: UUID, gerente: bool
    ) -> DadosPendencia:
        repo = self._repo
        logins = {
            uid: vendedor
            for uid, (loja, _nome, vendedor) in repo._logins.items()  # noqa: SLF001
            if loja == loja_id and vendedor is not None
        }
        meu = repo._logins.get(usuario_id, (loja_id, None, None))[2]  # noqa: SLF001
        leads = [x for x in repo.leads.values() if x.loja_id == loja_id]
        vistos_do_login = {
            lead: em for (lead, uid), em in self.registros.items() if uid == usuario_id
        }
        vistos_dos_donos: Mapping[UUID, datetime] = {}
        if gerente:
            vendedor_do_lead = {x.id: x.vendedor_id for x in leads}
            vistos_dos_donos = {
                lead: em
                for (lead, uid), em in self.registros.items()
                if uid in logins and logins[uid] == vendedor_do_lead.get(lead)
            }
        mensagens: dict[UUID, list[datetime]] = {}
        if meu is not None:
            for lead in leads:
                if lead.vendedor_id != meu:
                    continue
                mensagens[lead.id] = [
                    m.criada_em
                    for m in repo._mensagens.get(lead.id, [])  # noqa: SLF001
                    if m.autor == AUTOR_CLIENTE
                ]
        return DadosPendencia(
            vendedor_do_login=meu,
            vistos_do_login=vistos_do_login,
            vistos_dos_donos=vistos_dos_donos,
            vendedores_com_login=frozenset(logins.values()),
            mensagens_cliente=mensagens,
        )
