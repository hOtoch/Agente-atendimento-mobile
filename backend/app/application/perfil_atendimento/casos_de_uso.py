"""Casos de uso do perfil de atendimento: dono, teste automatico (worker) e equipe.

O dono envia o formulario e a versao nasce `em_teste`; o worker roda o roteiro da Power com o
perfil e o dominio decide: aprova, recusa com o motivo, repete (falha nossa) ou manda para a
equipe. Versao nova substitui a que estava em teste ou em revisao; a aprovada segue valendo ate a
nova ser aprovada. O codigo decide (limite diario, transicoes, trava); a LLM so conversa.
"""

from __future__ import annotations

import logging
from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from typing import Any, Final
from uuid import UUID

from app.application.config.modelos import ErroCampo, ErrosDeValidacao
from app.application.perfil_atendimento.portas import (
    ErroTeste,
    FilaTestePerfil,
    RepositorioPerfis,
    TestadorPerfil,
)
from app.application.relogio import RelogioParedePort
from app.domain import perfil_atendimento as dominio
from app.domain.perfil_atendimento import (
    LIMITE_TESTES_DIA,
    TETO_TESTE_US,
    DecisaoTeste,
    NovaVersao,
    PerfilAtendimento,
    RespostasAtendimento,
    ResultadoTeste,
    SituacaoPerfil,
    VersaoPerfil,
)

logger = logging.getLogger(__name__)

ATRASO_REPETICAO_S: Final = 300  # espera antes de repetir um teste que falhou por culpa nossa
PARADO_APOS: Final = timedelta(minutes=40)  # `em_teste` sem sinal de vida por mais que isso

_AINDA_NAO_DECIDIDAS: Final = (SituacaoPerfil.EM_TESTE, SituacaoPerfil.EM_REVISAO)


class VersaoNaoEncontrada(Exception):
    """Nao ha a versao (ou nenhuma versao em revisao da loja) que a operacao pede."""


class LimiteDeTestesAtingido(Exception):
    """A loja ja usou os testes automaticos do dia (3, no horario de Brasilia)."""

    def __init__(self) -> None:
        super().__init__(f"Você já enviou {LIMITE_TESTES_DIA} perfis hoje. Pode reenviar amanhã.")


class AprovacaoBloqueada(Exception):
    """Sem teste, teste incompleto, controle do juiz falho ou caso quebrado pelo perfil;
    `forcar` passa por cima."""

    def __init__(self, casos: tuple[str, ...], motivo: str | None = None) -> None:
        if motivo is None:
            if casos:
                motivo = "O perfil quebrou o método nestes casos: " + ", ".join(casos)
            else:
                motivo = "A versão ainda não foi testada"
        super().__init__(motivo)
        self.casos = casos


@dataclass(frozen=True, slots=True)
class EstadoPerfil:
    ativo: bool
    vigente: VersaoPerfil | None  # a aprovada em uso (vale quando `ativo`)
    # A versao mais recente ainda sem desfecho de aprovacao (em teste, em revisao pela equipe
    # ou recusada), se for mais nova que a vigente.
    em_andamento: VersaoPerfil | None


async def _estado(repositorio: RepositorioPerfis, loja_id: UUID) -> EstadoPerfil:
    versoes = await repositorio.versoes(loja_id)  # mais recente primeiro
    vigente = next((v for v in versoes if v.situacao is SituacaoPerfil.APROVADO), None)
    sem_desfecho = {SituacaoPerfil.EM_TESTE, SituacaoPerfil.EM_REVISAO, SituacaoPerfil.RECUSADO}
    em_andamento = next(
        (
            v
            for v in versoes
            if v.situacao in sem_desfecho and (vigente is None or v.numero > vigente.numero)
        ),
        None,
    )
    return EstadoPerfil(
        ativo=await repositorio.ativo(loja_id), vigente=vigente, em_andamento=em_andamento
    )


def _erros_de_dominio(erros: Sequence[Any]) -> list[ErroCampo]:
    return [ErroCampo(e.campo, e.mensagem) for e in erros]


class CasosPerfilDono:
    def __init__(
        self, repositorio: RepositorioPerfis, fila: FilaTestePerfil, relogio: RelogioParedePort
    ) -> None:
        self.repositorio = repositorio
        self.fila = fila
        self.relogio = relogio

    async def estado(self, loja_id: UUID) -> EstadoPerfil:
        return await _estado(self.repositorio, loja_id)

    async def enviar_versao(self, loja_id: UUID, respostas: RespostasAtendimento) -> VersaoPerfil:
        """Valida o formulario, confere o limite do dia e cria a versao `em_teste`.

        `ErrosDeValidacao` (422) para texto invalido; `LimiteDeTestesAtingido` (429) no quarto
        envio do dia. A fila so e avisada aqui; quem comita decide quando liberar o job.
        """
        erros = _erros_de_dominio(dominio.validar_respostas(respostas))
        if erros:
            raise ErrosDeValidacao(erros)
        respostas = dominio.sem_repetidos(respostas)

        # Trava a loja antes de ler as versoes anteriores: num duplo clique, o segundo envio
        # espera o primeiro comitar, o conta no limite e o encontra para substituir.
        await self.repositorio.travar_loja(loja_id)
        anteriores = await self.repositorio.versoes(loja_id)
        desde = dominio.inicio_do_dia(self.relogio.agora())
        if dominio.testes_no_dia(anteriores, desde) >= LIMITE_TESTES_DIA:
            raise LimiteDeTestesAtingido

        versao = await self.repositorio.criar_versao(
            loja_id, NovaVersao(situacao=SituacaoPerfil.EM_TESTE, respostas=respostas)
        )
        for antiga in anteriores:
            if antiga.situacao in _AINDA_NAO_DECIDIDAS:
                await self.repositorio.salvar(dominio.substituir(antiga))
        await self.fila.enfileirar(versao.id)
        return versao

    async def ativar(self, loja_id: UUID) -> EstadoPerfil:
        await self.repositorio.definir_ativo(loja_id, True)
        return await _estado(self.repositorio, loja_id)

    async def desativar(self, loja_id: UUID) -> EstadoPerfil:
        await self.repositorio.definir_ativo(loja_id, False)
        return await _estado(self.repositorio, loja_id)


class CasosTestePerfil:
    """O que o job e a varredura do worker executam."""

    def __init__(
        self,
        repositorio: RepositorioPerfis,
        testador: TestadorPerfil,
        fila: FilaTestePerfil,
        relogio: RelogioParedePort,
    ) -> None:
        self.repositorio = repositorio
        self.testador = testador
        self.fila = fila
        self.relogio = relogio

    async def testar(self, versao_id: UUID) -> VersaoPerfil | None:
        """Testa a versao com o perfil dela e aplica a decisao do dominio.

        Versao que nao esta mais `em_teste` (substituida na fila) sai sem gastar. O teste roda
        fora de transacao (o chamador fecha a de leitura antes: pode levar minutos); depois a
        loja e travada, a versao relida e o resultado so vale se ela continua `em_teste`: um
        reenvio no meio descarta o resultado (devolve None). `ErroTeste` e falha nossa.
        """
        versao = await self.repositorio.obter(versao_id)
        if versao is None or versao.situacao is not SituacaoPerfil.EM_TESTE:
            return None
        resultado: ResultadoTeste | None
        try:
            resultado = await self.testador.testar(
                PerfilAtendimento(respostas=versao.respostas), TETO_TESTE_US
            )
        except ErroTeste:
            logger.warning("Teste da versao %s do perfil falhou por culpa nossa", versao_id)
            resultado = None
        return await self._aplicar(versao, resultado, atraso_s=ATRASO_REPETICAO_S)

    async def varrer(self, agora: datetime) -> list[VersaoPerfil]:
        """`em_teste` parado ha mais de 40 min (worker morreu no meio) conta como falha nossa:
        repete ou vai para a equipe. Devolve as versoes que tratou."""
        tratadas: list[VersaoPerfil] = []
        for _, parada in await self.repositorio.em_teste_desde(agora - PARADO_APOS):
            aplicada = await self._aplicar(parada, None, atraso_s=0)
            if aplicada is not None:
                tratadas.append(aplicada)
        return tratadas

    async def _aplicar(
        self, versao: VersaoPerfil, resultado: ResultadoTeste | None, *, atraso_s: int
    ) -> VersaoPerfil | None:
        await self.repositorio.travar_loja(versao.loja_id)
        atual = await self.repositorio.obter(versao.id)
        if atual is None or atual.situacao is not SituacaoPerfil.EM_TESTE:
            logger.warning(
                "Versao %s do perfil deixou de estar em teste (substituida enquanto testava): "
                "resultado descartado",
                versao.id,
            )
            return None
        agora = self.relogio.agora()
        # tentativas_feitas = a que acabou de rodar (a primeira falha repete, a segunda vai)
        decisao = dominio.decidir_teste(resultado, atual.tentativas_teste + 1)
        aplicada = dominio.aplicar_decisao(atual, decisao, resultado, agora)
        if decisao is DecisaoTeste.REPETIR:
            # `decidido_em` marca a ultima tentativa: a varredura conta o atraso a partir dela
            aplicada = replace(aplicada, decidido_em=agora)
        if not await self.repositorio.salvar_se_situacao(aplicada, SituacaoPerfil.EM_TESTE):
            return None
        if decisao is DecisaoTeste.APROVAR:
            for antiga in await self.repositorio.versoes(atual.loja_id):
                if antiga.situacao is SituacaoPerfil.APROVADO and antiga.id != atual.id:
                    await self.repositorio.salvar(dominio.substituir(antiga))
        elif decisao is DecisaoTeste.REPETIR:
            await self.fila.enfileirar(
                atual.id, atraso_s=atraso_s, tentativa=aplicada.tentativas_teste
            )
        elif decisao is DecisaoTeste.EQUIPE:
            logger.warning(
                "Perfil da loja %s (versao %s) em analise pela equipe: o teste automatico "
                "falhou duas vezes",
                atual.loja_id,
                atual.id,
            )
        return aplicada


class CasosPerfilEquipe:
    def __init__(self, repositorio: RepositorioPerfis, relogio: RelogioParedePort) -> None:
        self.repositorio = repositorio
        self.relogio = relogio

    async def listar_em_revisao(self) -> list[tuple[UUID, VersaoPerfil]]:
        return await self.repositorio.em_revisao()

    async def ver(self, loja_id: UUID) -> EstadoPerfil:
        return await _estado(self.repositorio, loja_id)

    async def registrar_teste(self, versao_id: UUID, resultado: dict[str, Any]) -> VersaoPerfil:
        versao = await self.repositorio.obter(versao_id)
        if versao is None:
            raise VersaoNaoEncontrada(f"Versão {versao_id} não encontrada")
        if versao.situacao is not SituacaoPerfil.EM_REVISAO:
            raise dominio.TransicaoPerfilInvalida(versao.situacao, "registrar o teste de")
        atualizada = replace(versao, teste=resultado)
        await self.repositorio.salvar(atualizada)
        return atualizada

    async def aprovar(self, loja_id: UUID, forcar: bool = False) -> VersaoPerfil:
        """Aprova a versao em revisao ou a recusada (so as mais novas que a aprovada em uso)."""
        versao = await self._a_aprovar(loja_id)
        if not forcar:
            if versao.teste is None:
                raise AprovacaoBloqueada(())
            quebrados = tuple(str(c) for c in versao.teste.get("quebrados", ()))
            if quebrados:
                raise AprovacaoBloqueada(quebrados)
            if versao.teste.get("completo") is False:
                raise AprovacaoBloqueada(
                    (),
                    "O teste ficou incompleto (parou antes de avaliar todos os casos): "
                    "rode --testar de novo",
                )
            if versao.teste.get("controle_ok") is False:
                raise AprovacaoBloqueada(
                    (),
                    "O controle do juiz falhou (ele aprovou a resposta ruim de propósito), "
                    "então os vereditos não valem: rode --testar de novo",
                )
        aprovada = dominio.aprovar(versao, self.relogio.agora())
        await self.repositorio.salvar(aprovada)
        for antiga in await self.repositorio.versoes(loja_id):
            if antiga.situacao is SituacaoPerfil.APROVADO and antiga.id != aprovada.id:
                await self.repositorio.salvar(dominio.substituir(antiga))
        return aprovada

    async def recusar(self, loja_id: UUID, motivo: str) -> VersaoPerfil:
        """Recusa a versao em revisao ou a aprovada em uso (a mais recente das duas). Recusar a
        aprovada devolve o valor a aprovada anterior (ou ao padrao, se nao houver)."""
        versoes = await self.repositorio.versoes(loja_id)  # mais recente primeiro
        versao = next(
            (
                v
                for v in versoes
                if v.situacao in (SituacaoPerfil.EM_REVISAO, SituacaoPerfil.APROVADO)
            ),
            None,
        )
        if versao is None:
            raise VersaoNaoEncontrada("A loja não tem versão em revisão nem aprovada")
        if not motivo.strip():
            raise ErrosDeValidacao([ErroCampo("motivo", "Diga o motivo da recusa")])
        recusada = dominio.recusar(versao, motivo, self.relogio.agora())
        await self.repositorio.salvar(recusada)
        if versao.situacao is SituacaoPerfil.APROVADO:
            anterior = dominio.anterior_a_restaurar(versoes)
            if anterior is not None:
                await self.repositorio.salvar(replace(anterior, situacao=SituacaoPerfil.APROVADO))
        return recusada

    async def _a_aprovar(self, loja_id: UUID) -> VersaoPerfil:
        for versao in await self.repositorio.versoes(loja_id):  # mais recente primeiro
            if versao.situacao in (SituacaoPerfil.EM_REVISAO, SituacaoPerfil.RECUSADO):
                return versao
            if versao.situacao is SituacaoPerfil.APROVADO:
                break  # o que vem depois e mais velho que a aprovada em uso
        raise VersaoNaoEncontrada("A loja não tem versão em revisão")
