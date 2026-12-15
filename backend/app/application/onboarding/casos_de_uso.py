"""Casos de uso do onboarding (dono da loja) e da liberacao (equipe)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from app.application.auth.contas import UsuarioNaoEncontrado
from app.application.config.modelos import ErroCampo, ErrosDeValidacao, LojaNaoEncontrada
from app.application.onboarding.portas import (
    ChecklistLoja,
    ConexaoWhatsapp,
    ConsultaPerfilAtendimento,
    RepositorioOnboarding,
    ResumoLoja,
    SituacaoLojas,
)
from app.application.relogio import RelogioParedePort
from app.domain import onboarding as dominio
from app.domain.garantia import CadastroGarantia, garantia_cadastrada
from app.domain.onboarding import (
    ABAS_ADIAVEIS,
    ABAS_OPCIONAIS,
    Aba,
    EstadoAba,
    FatosOnboarding,
    RespostasNegocio,
    SituacaoAgente,
)


@dataclass(frozen=True, slots=True)
class EstadoOnboarding:
    situacao: SituacaoAgente
    enviado_em: datetime | None
    abas: list[EstadoAba]
    concluidas: int
    total: int
    pode_enviar: bool
    pendencias_envio: list[str]
    negocio: RespostasNegocio
    negocio_editavel: bool


class CasosOnboarding:
    def __init__(
        self,
        repositorio: RepositorioOnboarding,
        situacoes: SituacaoLojas,
        checklist: ChecklistLoja,
        whatsapp: ConexaoWhatsapp,
        relogio: RelogioParedePort,
        perfis: ConsultaPerfilAtendimento | None = None,
    ) -> None:
        self.repositorio = repositorio
        self.situacoes = situacoes
        self.checklist_loja = checklist
        self.whatsapp = whatsapp
        self.relogio = relogio
        self.perfis = perfis

    async def estado(self, loja_id: UUID) -> EstadoOnboarding:
        situacao, enviado_em = await self._situacao(loja_id)
        negocio, adiadas = await self.repositorio.obter(loja_id)
        itens = await self.checklist_loja.checklist(loja_id)
        perfil = await self.checklist_loja.obter_perfil(loja_id)
        fatos = FatosOnboarding(
            checklist={i.chave: i.completo for i in itens},
            detalhes={i.chave: i.detalhe for i in itens},
            negocio=negocio,
            adiadas=adiadas,
            whatsapp_conectado=await self.whatsapp.conectado(loja_id),
            situacao=situacao,
            perfil_atendimento_enviado=(
                await self.perfis.tem_versao(loja_id) if self.perfis is not None else False
            ),
            garantia_cadastrada=garantia_cadastrada(
                CadastroGarantia(
                    geral=perfil.garantia if perfil else None,
                    novo=perfil.garantia_novo if perfil else None,
                    seminovo=perfil.garantia_seminovo if perfil else None,
                )
            ),
        )
        abas = dominio.avaliar_abas(fatos)
        pendencias = dominio.pendencias_envio(abas)
        # o progresso so conta as abas que o dono precisa fazer (a do perfil e opcional)
        contadas = [a for a in abas if a.aba not in ABAS_OPCIONAIS]
        return EstadoOnboarding(
            situacao=situacao,
            enviado_em=enviado_em,
            abas=abas,
            concluidas=sum(1 for a in contadas if a.completa),
            total=len(contadas),
            pode_enviar=situacao is SituacaoAgente.AGUARDANDO_ONBOARDING and not pendencias,
            pendencias_envio=pendencias,
            negocio=negocio,
            negocio_editavel=dominio.negocio_editavel(situacao),
        )

    async def salvar_negocio(self, loja_id: UUID, r: RespostasNegocio) -> EstadoOnboarding:
        situacao, _ = await self._situacao(loja_id)
        if not dominio.negocio_editavel(situacao):
            raise dominio.TransicaoInvalida(situacao, "salvar o negócio")
        erros = dominio.validar_respostas(r)
        if erros:
            raise ErrosDeValidacao([ErroCampo(e.campo, e.mensagem) for e in erros])
        await self.repositorio.salvar_negocio(loja_id, r)
        return await self.estado(loja_id)

    async def salvar_adiadas(self, loja_id: UUID, abas: frozenset[Aba]) -> EstadoOnboarding:
        await self._situacao(loja_id)
        invalidas = sorted(a.value for a in abas - ABAS_ADIAVEIS)
        if invalidas:
            raise ErrosDeValidacao(
                [ErroCampo("abas", "Só dá para deixar para a reunião: " + ", ".join(invalidas))]
            )
        await self.repositorio.salvar_adiadas(loja_id, abas)
        return await self.estado(loja_id)

    async def enviar(self, loja_id: UUID) -> EstadoOnboarding:
        atual = await self.estado(loja_id)
        nova = dominio.enviar(atual.situacao, atual.pendencias_envio)
        await self.situacoes.definir(loja_id, nova, enviado_em=self.relogio.agora())
        return await self.estado(loja_id)

    async def _situacao(self, loja_id: UUID) -> tuple[SituacaoAgente, datetime | None]:
        atual = await self.situacoes.obter(loja_id)
        if atual is None:
            raise LojaNaoEncontrada(loja_id)
        return atual.situacao, atual.enviado_em


class CasosLiberacao:
    """Operacao da equipe: listar, ver, liberar e suspender.

    Por e-mail do dono (comandos da VPS) ou por id da loja (tela Lojas do admin): mesmas regras.
    """

    def __init__(self, situacoes: SituacaoLojas, repositorio: RepositorioOnboarding) -> None:
        self.situacoes = situacoes
        self.repositorio = repositorio

    async def listar(self) -> list[ResumoLoja]:
        return await self.situacoes.listar()

    async def ver(self, email: str) -> tuple[ResumoLoja, RespostasNegocio]:
        loja_id = await self._loja(email)
        resumo = next((r for r in await self.situacoes.listar() if r.loja_id == loja_id), None)
        if resumo is None:
            raise UsuarioNaoEncontrado(email)
        negocio, _ = await self.repositorio.obter(loja_id)
        return resumo, negocio

    async def liberar(self, email: str, *, forcar: bool = False) -> SituacaoAgente:
        return await self.liberar_loja(await self._loja(email), forcar=forcar)

    async def suspender(self, email: str) -> SituacaoAgente:
        return await self.suspender_loja(await self._loja(email))

    async def liberar_loja(self, loja_id: UUID, *, forcar: bool = False) -> SituacaoAgente:
        nova = dominio.liberar(await self._atual(loja_id), forcar=forcar)
        await self.situacoes.definir(loja_id, nova)
        return nova

    async def suspender_loja(self, loja_id: UUID) -> SituacaoAgente:
        nova = dominio.suspender(await self._atual(loja_id))
        await self.situacoes.definir(loja_id, nova)
        return nova

    async def email_do_dono(self, loja_id: UUID) -> str:
        """E-mail do dono da loja; `LojaNaoEncontrada` se ela nao existe, `UsuarioNaoEncontrado`
        se ainda nao tem dono."""
        resumo = next((r for r in await self.situacoes.listar() if r.loja_id == loja_id), None)
        if resumo is None:
            raise LojaNaoEncontrada(loja_id)
        if resumo.email_dono is None:
            raise UsuarioNaoEncontrado(f"dono da loja {loja_id}")
        return resumo.email_dono

    async def _loja(self, email: str) -> UUID:
        loja_id = await self.situacoes.por_email(email)
        if loja_id is None:
            raise UsuarioNaoEncontrado(email)
        return loja_id

    async def _atual(self, loja_id: UUID) -> SituacaoAgente:
        atual = await self.situacoes.obter(loja_id)
        if atual is None:
            raise LojaNaoEncontrada(loja_id)
        return atual.situacao
