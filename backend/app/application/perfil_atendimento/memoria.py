"""Implementacoes em memoria das portas do perfil de atendimento (testes; sem IO)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID, uuid4

from app.application.perfil_atendimento.portas import ErroTeste, RepositorioPerfis
from app.domain.perfil_atendimento import (
    NovaVersao,
    PerfilAtendimento,
    ResultadoTeste,
    SituacaoPerfil,
    VersaoPerfil,
    perfil_vigente,
)


def _sem_leitura(v: VersaoPerfil) -> VersaoPerfil:
    """O banco nao guarda mais voz, divergencias nem conversas (so o formulario)."""
    return replace(v, voz=None, divergencias=(), conversas=None)


class RepositorioPerfisEmMemoria:
    """`relogio` carimba `criado_em` (padrao: o relogio de parede), para os testes do limite."""

    def __init__(self, relogio: Callable[[], datetime] | None = None) -> None:
        self._versoes: dict[UUID, VersaoPerfil] = {}
        self._desativadas: set[UUID] = set()
        self._relogio = relogio or (lambda: datetime.now(UTC))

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
            voz=None,
            divergencias=(),
            conversas=None,
            motivo_recusa=None,
            teste=None,
            criado_em=self._relogio(),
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
        self._versoes[versao.id] = _sem_leitura(versao)

    async def salvar_se_situacao(self, versao: VersaoPerfil, esperada: SituacaoPerfil) -> bool:
        atual = self._versoes.get(versao.id)
        if atual is None or atual.situacao is not esperada:
            return False
        self._versoes[versao.id] = _sem_leitura(versao)
        return True

    async def travar_loja(self, loja_id: UUID) -> None:
        """Sem concorrencia real: nenhuma operacao desta classe cede o controle."""

    async def em_revisao(self) -> list[tuple[UUID, VersaoPerfil]]:
        return [
            (v.loja_id, v)
            for v in self._versoes.values()
            if v.situacao is SituacaoPerfil.EM_REVISAO
        ]

    async def em_teste_desde(self, antes: datetime) -> list[tuple[UUID, VersaoPerfil]]:
        paradas = [
            v
            for v in self._versoes.values()
            if v.situacao is SituacaoPerfil.EM_TESTE and (v.decidido_em or v.criado_em) < antes
        ]
        return [(v.loja_id, v) for v in sorted(paradas, key=lambda v: v.criado_em)]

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


@dataclass(frozen=True, slots=True)
class TesteEnfileirado:
    versao_id: UUID
    atraso_s: int
    tentativa: int


class FilaTesteFalsa:
    def __init__(self) -> None:
        self.enfileirados: list[TesteEnfileirado] = []

    @property
    def ids(self) -> list[UUID]:
        return [e.versao_id for e in self.enfileirados]

    async def enfileirar(self, versao_id: UUID, *, atraso_s: int = 0, tentativa: int = 0) -> None:
        self.enfileirados.append(TesteEnfileirado(versao_id, atraso_s, tentativa))


class TestadorPerfilFalso:
    """Devolve os resultados na ordem (um por chamada; o ultimo se repete). Um item que e
    excecao e levantado (ex.: `ErroTeste`). Guarda o perfil e o teto que recebeu."""

    __test__ = False  # nao e classe de teste do pytest

    def __init__(self, *resultados: ResultadoTeste | Exception) -> None:
        self._resultados = list(resultados) or [ErroTeste("sem resultado programado")]
        self.chamadas: list[tuple[PerfilAtendimento, Decimal]] = []

    async def testar(self, perfil: PerfilAtendimento, teto_us: Decimal) -> ResultadoTeste:
        self.chamadas.append((perfil, teto_us))
        item = self._resultados.pop(0) if len(self._resultados) > 1 else self._resultados[0]
        if isinstance(item, Exception):
            raise item
        return item
