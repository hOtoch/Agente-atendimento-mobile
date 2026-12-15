"""Casos de uso do perfil de atendimento: o dono (envio, ativar, desativar) e a equipe (derrubar).

O envio do formulario vale na hora, sem teste: a versao nasce `aprovado` e a anterior vira
`substituido`. O dono precisa marcar o aceite (a responsabilidade pelo texto e da loja) e a
versao guarda quem enviou, quando e o texto aceito; e essa a prova. A equipe so derruba a versao
em uso, com motivo (volta a anterior, ou o padrao da Power). O codigo decide; a LLM so conversa.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace
from typing import Any
from uuid import UUID

from app.application.config.modelos import ErroCampo, ErrosDeValidacao
from app.application.perfil_atendimento.portas import RepositorioPerfis
from app.application.relogio import RelogioParedePort
from app.domain import perfil_atendimento as dominio
from app.domain.perfil_atendimento import (
    TEXTO_ACEITE,
    AceiteAusente,
    NovaVersao,
    RespostasAtendimento,
    SituacaoPerfil,
    VersaoPerfil,
)


class SemPerfilEmUso(Exception):
    """A loja nao tem versao aprovada em uso (nada para derrubar)."""

    def __init__(self) -> None:
        super().__init__("A loja não tem perfil em uso")


@dataclass(frozen=True, slots=True)
class EstadoPerfil:
    ativo: bool
    vigente: VersaoPerfil | None  # a aprovada em uso (vale quando `ativo`)
    # A versao derrubada pela equipe mais nova que a vigente (com o motivo), se houver.
    recusada: VersaoPerfil | None


async def _estado(repositorio: RepositorioPerfis, loja_id: UUID) -> EstadoPerfil:
    versoes = await repositorio.versoes(loja_id)  # mais recente primeiro
    vigente = next((v for v in versoes if v.situacao is SituacaoPerfil.APROVADO), None)
    recusada = next(
        (
            v
            for v in versoes
            if v.situacao is SituacaoPerfil.RECUSADO
            and (vigente is None or v.numero > vigente.numero)
        ),
        None,
    )
    return EstadoPerfil(ativo=await repositorio.ativo(loja_id), vigente=vigente, recusada=recusada)


def _erros_de_dominio(erros: Sequence[Any]) -> list[ErroCampo]:
    return [ErroCampo(e.campo, e.mensagem) for e in erros]


class CasosPerfilDono:
    def __init__(self, repositorio: RepositorioPerfis, relogio: RelogioParedePort) -> None:
        self.repositorio = repositorio
        self.relogio = relogio

    async def estado(self, loja_id: UUID) -> EstadoPerfil:
        return await _estado(self.repositorio, loja_id)

    async def enviar_versao(
        self, loja_id: UUID, respostas: RespostasAtendimento, aceite: bool, enviado_por: UUID
    ) -> EstadoPerfil:
        """Valida o formulario e o aceite e publica a versao na hora (a anterior vira
        `substituido`). `ErrosDeValidacao` (422) para texto invalido ou aceite ausente; nada e
        gravado nesse caso. Sem teste, sem fila e sem limite diario."""
        erros = _erros_de_dominio(dominio.validar_respostas(respostas))
        try:
            dominio.exigir_aceite(aceite)
        except AceiteAusente as exc:
            erros.append(ErroCampo("aceite", str(exc)))
        if erros:
            raise ErrosDeValidacao(erros)
        respostas = dominio.sem_repetidos(respostas)

        # Trava a loja antes de ler as versoes anteriores: num duplo clique, o segundo envio
        # espera o primeiro comitar e o encontra para substitui-lo.
        await self.repositorio.travar_loja(loja_id)
        anteriores = await self.repositorio.versoes(loja_id)
        agora = self.relogio.agora()
        await self.repositorio.criar_versao(
            loja_id,
            NovaVersao(
                respostas=respostas,
                enviado_por=enviado_por,
                aceite_em=agora,
                aceite_texto=TEXTO_ACEITE,
                aprovado_em=agora,
            ),
        )
        for antiga in anteriores:
            if antiga.situacao is SituacaoPerfil.APROVADO:
                await self.repositorio.salvar(dominio.substituir(antiga))
        return await _estado(self.repositorio, loja_id)

    async def ativar(self, loja_id: UUID) -> EstadoPerfil:
        await self.repositorio.definir_ativo(loja_id, True)
        return await _estado(self.repositorio, loja_id)

    async def desativar(self, loja_id: UUID) -> EstadoPerfil:
        await self.repositorio.definir_ativo(loja_id, False)
        return await _estado(self.repositorio, loja_id)


class CasosPerfilEquipe:
    def __init__(self, repositorio: RepositorioPerfis, relogio: RelogioParedePort) -> None:
        self.repositorio = repositorio
        self.relogio = relogio

    async def estado(self, loja_id: UUID) -> EstadoPerfil:
        return await _estado(self.repositorio, loja_id)

    async def listar_em_uso(self) -> list[tuple[UUID, VersaoPerfil]]:
        """A versao em uso de cada loja que tem uma."""
        return await self.repositorio.em_uso()

    async def ver(self, loja_id: UUID, numero: int | None = None) -> VersaoPerfil | None:
        """A versao `numero` da loja ou, sem numero, a que esta em uso. None se nao existe."""
        versoes = await self.repositorio.versoes(loja_id)  # mais recente primeiro
        if numero is not None:
            return next((v for v in versoes if v.numero == numero), None)
        return next((v for v in versoes if v.situacao is SituacaoPerfil.APROVADO), None)

    async def versao_da_mensagem(self, mensagem_id: UUID) -> VersaoPerfil | None:
        """Que versao valia na resposta da IA (None = saiu sem perfil ou antes da spec 045).
        `MensagemNaoEncontrada` se a mensagem nao existe."""
        return await self.repositorio.da_mensagem(mensagem_id)

    async def derrubar(self, loja_id: UUID, motivo: str) -> EstadoPerfil:
        """Derruba a versao em uso: fica `recusado` com o motivo e volta a aprovada anterior (ou
        o padrao da Power, se nao houver). `SemPerfilEmUso` se nao ha versao em uso."""
        await self.repositorio.travar_loja(loja_id)
        versoes = await self.repositorio.versoes(loja_id)  # mais recente primeiro
        em_uso = next((v for v in versoes if v.situacao is SituacaoPerfil.APROVADO), None)
        if em_uso is None:
            raise SemPerfilEmUso
        if not motivo.strip():
            raise ErrosDeValidacao([ErroCampo("motivo", "Diga o motivo de derrubar o perfil")])
        await self.repositorio.salvar(dominio.recusar(em_uso, motivo, self.relogio.agora()))
        anterior = dominio.anterior_a_restaurar(versoes)
        if anterior is not None:
            await self.repositorio.salvar(replace(anterior, situacao=SituacaoPerfil.APROVADO))
        return await _estado(self.repositorio, loja_id)
