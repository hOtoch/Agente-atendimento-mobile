"""Implementacoes em memoria das portas do perfil de atendimento (testes; sem IO)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, datetime
from uuid import UUID, uuid4

from app.application.perfil_atendimento.portas import MensagemNaoEncontrada, RepositorioPerfis
from app.domain.perfil_atendimento import (
    NovaVersao,
    PerfilAtendimento,
    SituacaoPerfil,
    VersaoPerfil,
    perfil_vigente,
)


class RepositorioPerfisEmMemoria:
    """`relogio` carimba `criado_em` (padrao: o relogio de parede)."""

    def __init__(
        self,
        relogio: Callable[[], datetime] | None = None,
        emails: dict[UUID, str] | None = None,
    ) -> None:
        self._versoes: dict[UUID, VersaoPerfil] = {}
        self._desativadas: set[UUID] = set()
        self._mensagens: dict[UUID, UUID | None] = {}
        self._emails = emails or {}
        self._relogio = relogio or (lambda: datetime.now(UTC))

    def registrar_mensagem(self, mensagem_id: UUID, versao_id: UUID | None) -> None:
        """Teste: marca que a mensagem existe e saiu com essa versao (None = sem perfil)."""
        self._mensagens[mensagem_id] = versao_id

    def _com_email(self, versao: VersaoPerfil) -> VersaoPerfil:
        email = self._emails.get(versao.enviado_por) if versao.enviado_por else None
        return replace(versao, enviado_por_email=email)

    async def criar_versao(self, loja_id: UUID, nova: NovaVersao) -> VersaoPerfil:
        numero = 1 + max(
            (v.numero for v in self._versoes.values() if v.loja_id == loja_id), default=0
        )
        versao = VersaoPerfil(
            id=uuid4(),
            loja_id=loja_id,
            numero=numero,
            situacao=nova.situacao,
            respostas=nova.respostas,
            motivo_recusa=None,
            criado_em=self._relogio(),
            decidido_em=nova.aprovado_em,
            aprovado_em=nova.aprovado_em,
            enviado_por=nova.enviado_por,
            aceite_em=nova.aceite_em,
            aceite_texto=nova.aceite_texto,
        )
        self._versoes[versao.id] = versao
        return self._com_email(versao)

    async def obter(self, versao_id: UUID) -> VersaoPerfil | None:
        versao = self._versoes.get(versao_id)
        return None if versao is None else self._com_email(versao)

    async def versoes(self, loja_id: UUID) -> list[VersaoPerfil]:
        da_loja = [v for v in self._versoes.values() if v.loja_id == loja_id]
        return [self._com_email(v) for v in sorted(da_loja, key=lambda v: v.numero, reverse=True)]

    async def salvar(self, versao: VersaoPerfil) -> None:
        # como o SQL: so situacao, motivo e datas mudam; respostas e aceite ficam como foram
        atual = self._versoes.get(versao.id)
        if atual is None:
            raise LookupError(f"Versao de perfil inexistente: {versao.id}")
        self._versoes[versao.id] = replace(
            atual,
            situacao=versao.situacao,
            motivo_recusa=versao.motivo_recusa,
            decidido_em=versao.decidido_em,
            aprovado_em=versao.aprovado_em,
        )

    async def travar_loja(self, loja_id: UUID) -> None:
        """Sem concorrencia real: nenhuma operacao desta classe cede o controle."""

    async def em_uso(self) -> list[tuple[UUID, VersaoPerfil]]:
        por_loja: dict[UUID, VersaoPerfil] = {}
        for v in self._versoes.values():
            if v.situacao is SituacaoPerfil.APROVADO and (
                v.loja_id not in por_loja or v.numero > por_loja[v.loja_id].numero
            ):
                por_loja[v.loja_id] = v
        return [(loja, self._com_email(v)) for loja, v in por_loja.items()]

    async def da_mensagem(self, mensagem_id: UUID) -> VersaoPerfil | None:
        if mensagem_id not in self._mensagens:
            raise MensagemNaoEncontrada(f"Mensagem {mensagem_id} não encontrada")
        versao_id = self._mensagens[mensagem_id]
        return None if versao_id is None else await self.obter(versao_id)

    async def definir_ativo(self, loja_id: UUID, ativo: bool) -> None:
        if ativo:
            self._desativadas.discard(loja_id)
        else:
            self._desativadas.add(loja_id)

    async def ativo(self, loja_id: UUID) -> bool:
        return loja_id not in self._desativadas


class LeitorPerfilAtivoEmMemoria:
    """Le o perfil em vigor direto do repositorio em memoria."""

    def __init__(self, repositorio: RepositorioPerfis) -> None:
        self._repositorio = repositorio

    async def perfil_ativo(self, loja_id: UUID) -> PerfilAtendimento | None:
        return perfil_vigente(
            await self._repositorio.versoes(loja_id), await self._repositorio.ativo(loja_id)
        )
