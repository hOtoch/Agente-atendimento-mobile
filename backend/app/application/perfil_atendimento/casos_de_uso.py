"""Casos de uso do perfil de atendimento: dono, leitura das conversas (worker) e equipe.

O dono envia uma versao (questionario + conversas opcionais); o worker le as conversas e
a equipe aprova ou recusa. Versao nova substitui a que estava em leitura ou em revisao; a
aprovada segue valendo ate a nova ser aprovada. O codigo decide: filtros, divergencias,
transicoes e a trava do teste ficam no dominio e aqui; a LLM so preenche campos.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Sequence
from dataclasses import dataclass, replace
from typing import Any, Final
from uuid import UUID

from app.application.config.modelos import ErroCampo, ErrosDeValidacao
from app.application.llm import ErroLLM
from app.application.perfil_atendimento.portas import (
    ErroExtracao,
    ExtratorVoz,
    FilaLeituraPerfil,
    RepositorioPerfis,
)
from app.application.relogio import RelogioParedePort
from app.domain import perfil_atendimento as dominio
from app.domain.exportacao_whatsapp import (
    ExportacaoInvalida,
    MensagemExportada,
    anonimizar,
    contar_mensagens_loja,
)
from app.domain.perfil_atendimento import (
    NovaVersao,
    RespostasAtendimento,
    SituacaoPerfil,
    VersaoPerfil,
    VozExtraida,
)

logger = logging.getLogger(__name__)

ARQUIVOS_MAX: Final = 5
MENSAGENS_LOJA_MINIMO: Final = 20

# O que a anonimizacao deixa no lugar do que tirou. Frase com isso continha dado do cliente.
_NOMES_PROIBIDOS: Final = ("Cliente",)
_MARCADOR_DE_DADO: Final = re.compile(r"\[(?:valor|telefone|email)\]")

_AINDA_NAO_DECIDIDAS: Final = (SituacaoPerfil.EM_LEITURA, SituacaoPerfil.EM_REVISAO)


class VersaoNaoEncontrada(Exception):
    """Nao ha a versao (ou nenhuma versao em revisao da loja) que a operacao pede."""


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
class ArquivoConversa:
    """Uma conversa exportada do WhatsApp e quem, nela, e a loja."""

    texto: str
    participante: str


@dataclass(frozen=True, slots=True)
class EstadoPerfil:
    ativo: bool
    vigente: VersaoPerfil | None  # a aprovada em uso (vale quando `ativo`)
    # A versao mais recente ainda sem desfecho de aprovacao (em leitura, com falha, em revisao
    # ou recusada), se for mais nova que a vigente.
    em_andamento: VersaoPerfil | None


@dataclass(frozen=True, slots=True)
class ResultadoEnvio:
    versao: VersaoPerfil
    aviso: str | None = None  # nao bloqueia: o dono pode mandar mesmo assim


async def _estado(repositorio: RepositorioPerfis, loja_id: UUID) -> EstadoPerfil:
    versoes = await repositorio.versoes(loja_id)  # mais recente primeiro
    vigente = next((v for v in versoes if v.situacao is SituacaoPerfil.APROVADO), None)
    sem_desfecho = {
        SituacaoPerfil.EM_LEITURA,
        SituacaoPerfil.FALHA_LEITURA,
        SituacaoPerfil.EM_REVISAO,
        SituacaoPerfil.RECUSADO,
    }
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


def _pares(mensagens: Sequence[MensagemExportada]) -> tuple[tuple[str, str], ...]:
    return tuple((m.autor, m.texto) for m in mensagens)


class CasosPerfilDono:
    def __init__(self, repositorio: RepositorioPerfis, fila: FilaLeituraPerfil) -> None:
        self.repositorio = repositorio
        self.fila = fila

    async def estado(self, loja_id: UUID) -> EstadoPerfil:
        return await _estado(self.repositorio, loja_id)

    async def enviar_versao(
        self,
        loja_id: UUID,
        respostas: RespostasAtendimento,
        arquivos: Sequence[ArquivoConversa],
        consentimento: bool,
    ) -> ResultadoEnvio:
        erros = _erros_de_dominio(dominio.validar_respostas(respostas))
        if len(arquivos) > ARQUIVOS_MAX:
            erros.append(ErroCampo("arquivos", f"Envie no máximo {ARQUIVOS_MAX} conversas"))
        if arquivos and not consentimento:
            erros.append(
                ErroCampo("consentimento", "Confirme que a loja autoriza o uso das conversas")
            )
        conversas: list[tuple[MensagemExportada, ...]] = []
        if len(arquivos) <= ARQUIVOS_MAX:
            for i, arquivo in enumerate(arquivos):
                try:
                    conversas.append(anonimizar(arquivo.texto, arquivo.participante))
                except ExportacaoInvalida as e:
                    erros.append(ErroCampo(f"arquivos[{i}]", _frase(e.motivo)))
        if erros:
            raise ErrosDeValidacao(erros)

        # Trava a loja antes de ler as versoes anteriores: num duplo clique, o segundo envio
        # espera o primeiro comitar e o encontra para substituir.
        await self.repositorio.travar_loja(loja_id)
        aviso = None
        if conversas:
            total = sum(contar_mensagens_loja(c) for c in conversas)
            if total < MENSAGENS_LOJA_MINIMO:
                aviso = (
                    f"As conversas têm só {total} mensagens da loja, menos de "
                    f"{MENSAGENS_LOJA_MINIMO}: a leitura pode ficar pobre."
                )
            nova = NovaVersao(
                situacao=SituacaoPerfil.EM_LEITURA,
                respostas=respostas,
                conversas=tuple(_pares(c) for c in conversas),
            )
        else:
            nova = await self._sem_conversas(loja_id, respostas)

        anteriores = await self.repositorio.versoes(loja_id)
        versao = await self.repositorio.criar_versao(loja_id, nova)
        for antiga in anteriores:
            if antiga.situacao in _AINDA_NAO_DECIDIDAS:
                await self.repositorio.salvar(dominio.substituir(antiga))
        if versao.situacao is SituacaoPerfil.EM_LEITURA:
            await self.fila.enfileirar(versao.id)
        return ResultadoEnvio(versao=versao, aviso=aviso)

    async def _sem_conversas(self, loja_id: UUID, respostas: RespostasAtendimento) -> NovaVersao:
        """So o questionario: a voz da versao vigente (se houver) segue valendo."""
        estado = await _estado(self.repositorio, loja_id)
        voz = estado.vigente.voz if estado.vigente is not None else None
        achados = dominio.divergencias(respostas, voz) if voz is not None else ()
        return NovaVersao(
            situacao=SituacaoPerfil.EM_REVISAO, respostas=respostas, voz=voz, divergencias=achados
        )

    async def ativar(self, loja_id: UUID) -> EstadoPerfil:
        await self.repositorio.definir_ativo(loja_id, True)
        return await _estado(self.repositorio, loja_id)

    async def desativar(self, loja_id: UUID) -> EstadoPerfil:
        await self.repositorio.definir_ativo(loja_id, False)
        return await _estado(self.repositorio, loja_id)


def _frase(motivo: str) -> str:
    return motivo[:1].upper() + motivo[1:]


def _sem_marcadores(voz: VozExtraida) -> VozExtraida:
    """Tira da extracao o que ainda carrega marcador de dado removido na anonimizacao."""

    def limpo(texto: str | None) -> str | None:
        return None if texto is None or _MARCADOR_DE_DADO.search(texto) else texto

    return replace(
        voz,
        cumprimento=limpo(voz.cumprimento),
        despedida=limpo(voz.despedida),
        expressoes=tuple(e for e in voz.expressoes if limpo(e) is not None),
        frases_exemplo=tuple(f for f in voz.frases_exemplo if limpo(f) is not None),
    )


class CasosLeituraPerfil:
    """O que o job do worker executa."""

    def __init__(self, repositorio: RepositorioPerfis, extrator: ExtratorVoz) -> None:
        self.repositorio = repositorio
        self.extrator = extrator

    async def ler(self, versao_id: UUID) -> VersaoPerfil | None:
        """Le as conversas da versao e a leva para revisao (ou `falha_leitura`).

        As conversas anonimizadas sao apagadas sempre, com sucesso ou erro. Versao que nao
        esta mais em leitura (substituida enquanto esperava na fila) nao gasta chamada. O
        resultado so e gravado se a versao continuar em leitura; se o dono reenviou enquanto o
        LLM respondia, o resultado e descartado (devolve None) e a versao segue substituida.
        `ErroExtracao` e `ErroLLM` viram `falha_leitura` e nao sobem (sem reenfileirar um gasto
        pago); erro inesperado sobe, mas as conversas ja foram apagadas.
        """
        versao = await self.repositorio.obter(versao_id)
        if versao is None or versao.situacao is not SituacaoPerfil.EM_LEITURA:
            return None
        resultado = dominio.falhar_leitura(versao)
        try:
            extracao = await self.extrator.extrair(versao.conversas or ())
            voz = dominio.combinar(
                versao.respostas, _sem_marcadores(extracao.voz), _NOMES_PROIBIDOS
            ).voz
            achados = dominio.divergencias(versao.respostas, extracao.voz)
            resultado = dominio.concluir_leitura(versao, voz, achados)
        except (ErroExtracao, ErroLLM):
            logger.exception("Falha ao ler as conversas da versao %s do perfil", versao_id)
        finally:
            gravou = await self.repositorio.salvar_se_situacao(resultado, SituacaoPerfil.EM_LEITURA)
        if not gravou:
            logger.warning(
                "Versao %s do perfil deixou de estar em leitura (substituida enquanto lia): "
                "resultado descartado",
                versao_id,
            )
            return None
        return resultado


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
        versao = await self._em_revisao(loja_id)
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
        versao = await self._em_revisao(loja_id)
        if not motivo.strip():
            raise ErrosDeValidacao([ErroCampo("motivo", "Diga o motivo da recusa")])
        recusada = dominio.recusar(versao, motivo, self.relogio.agora())
        await self.repositorio.salvar(recusada)
        return recusada

    async def _em_revisao(self, loja_id: UUID) -> VersaoPerfil:
        for versao in await self.repositorio.versoes(loja_id):  # mais recente primeiro
            if versao.situacao is SituacaoPerfil.EM_REVISAO:
                return versao
        raise VersaoNaoEncontrada("A loja não tem versão em revisão")
