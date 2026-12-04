"""Implementacoes em memoria das portas do perfil de atendimento (testes; sem IO)."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime
from uuid import UUID, uuid4

from app.application.llm import UsoTokens
from app.application.perfil_atendimento.portas import (
    ConversaExtracao,
    RepositorioPerfis,
    ResultadoExtracao,
)
from app.domain.perfil_atendimento import (
    NovaVersao,
    PerfilAtendimento,
    SituacaoPerfil,
    VersaoPerfil,
    VozExtraida,
    perfil_vigente,
)


class RepositorioPerfisEmMemoria:
    def __init__(self) -> None:
        self._versoes: dict[UUID, VersaoPerfil] = {}
        self._desativadas: set[UUID] = set()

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
            voz=nova.voz,
            divergencias=nova.divergencias,
            conversas=nova.conversas,
            motivo_recusa=None,
            teste=None,
            criado_em=datetime.now(UTC),
            decidido_em=None,
        )
        self._versoes[versao.id] = versao
        return versao

    async def obter(self, versao_id: UUID) -> VersaoPerfil | None:
        return self._versoes.get(versao_id)

    async def versoes(self, loja_id: UUID) -> list[VersaoPerfil]:
        da_loja = [v for v in self._versoes.values() if v.loja_id == loja_id]
        return sorted(da_loja, key=lambda v: v.numero, reverse=True)

    async def salvar(self, versao: VersaoPerfil) -> None:
        self._versoes[versao.id] = versao

    async def salvar_se_situacao(self, versao: VersaoPerfil, esperada: SituacaoPerfil) -> bool:
        atual = self._versoes.get(versao.id)
        if atual is None or atual.situacao is not esperada:
            return False
        self._versoes[versao.id] = versao
        return True

    async def travar_loja(self, loja_id: UUID) -> None:
        """Sem concorrencia real: nenhuma operacao desta classe cede o controle."""

    async def em_revisao(self) -> list[tuple[UUID, VersaoPerfil]]:
        return [
            (v.loja_id, v)
            for v in self._versoes.values()
            if v.situacao is SituacaoPerfil.EM_REVISAO
        ]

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


class FilaLeituraFalsa:
    def __init__(self) -> None:
        self.enfileiradas: list[UUID] = []

    async def enfileirar(self, versao_id: UUID) -> None:
        self.enfileiradas.append(versao_id)


class ExtratorVozFalso:
    """Devolve a voz combinada de antemao (ou levanta `erro`) e guarda o que recebeu."""

    def __init__(self, voz: VozExtraida | None = None, erro: Exception | None = None) -> None:
        self.voz = voz or VozExtraida()
        self.erro = erro
        self.recebidas: list[ConversaExtracao] = []

    async def extrair(self, conversas: Sequence[ConversaExtracao]) -> ResultadoExtracao:
        self.recebidas.extend(conversas)
        if self.erro is not None:
            raise self.erro
        return ResultadoExtracao(voz=self.voz, uso=UsoTokens.vazio("fake"))
