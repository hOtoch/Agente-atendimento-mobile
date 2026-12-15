"""Implementacoes em memoria das portas do onboarding (testes unitarios; sem IO)."""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime
from uuid import UUID

from app.application.config.modelos import ItemChecklist, PerfilLoja
from app.application.onboarding.portas import ResumoLoja, SituacaoAtual
from app.domain.onboarding import Aba, RespostasNegocio, SituacaoAgente


class RepositorioOnboardingEmMemoria:
    def __init__(self) -> None:
        self.negocios: dict[UUID, RespostasNegocio] = {}
        self.adiadas: dict[UUID, frozenset[Aba]] = {}

    async def obter(self, loja_id: UUID) -> tuple[RespostasNegocio, frozenset[Aba]]:
        return self.negocios.get(loja_id, RespostasNegocio()), self.adiadas.get(
            loja_id, frozenset()
        )

    async def salvar_negocio(self, loja_id: UUID, r: RespostasNegocio) -> None:
        self.negocios[loja_id] = r

    async def salvar_adiadas(self, loja_id: UUID, abas: frozenset[Aba]) -> None:
        self.adiadas[loja_id] = abas


class SituacaoLojasEmMemoria:
    def __init__(self) -> None:
        self.lojas: dict[UUID, ResumoLoja] = {}

    def adicionar(
        self,
        loja_id: UUID,
        nome: str,
        email_dono: str | None,
        situacao: SituacaoAgente = SituacaoAgente.AGUARDANDO_ONBOARDING,
        enviado_em: datetime | None = None,
        *,
        ia_pausada: bool = False,
    ) -> None:
        self.lojas[loja_id] = ResumoLoja(
            loja_id, nome, email_dono, situacao, enviado_em, ia_pausada
        )

    async def obter(self, loja_id: UUID) -> SituacaoAtual | None:
        loja = self.lojas.get(loja_id)
        return (
            None if loja is None else SituacaoAtual(loja.situacao, loja.enviado_em, loja.ia_pausada)
        )

    async def definir_pausa(self, loja_id: UUID, pausada: bool) -> None:
        self.lojas[loja_id] = replace(self.lojas[loja_id], ia_pausada=pausada)

    async def definir(
        self, loja_id: UUID, situacao: SituacaoAgente, *, enviado_em: datetime | None = None
    ) -> None:
        loja = self.lojas[loja_id]
        self.lojas[loja_id] = replace(
            loja, situacao=situacao, enviado_em=enviado_em or loja.enviado_em
        )

    async def listar(self) -> list[ResumoLoja]:
        return sorted(self.lojas.values(), key=lambda r: r.nome)

    async def por_email(self, email: str) -> UUID | None:
        alvo = email.strip().lower()
        for loja in self.lojas.values():
            if loja.email_dono and loja.email_dono.lower() == alvo:
                return loja.loja_id
        return None


class SessoesSimuladorEmMemoria:
    def __init__(self) -> None:
        self.sessoes: set[tuple[UUID, str]] = set()
        self.consultas: list[tuple[UUID, str]] = []

    async def registrar(self, loja_id: UUID, sessao: str) -> None:
        self.sessoes.add((loja_id, sessao))

    async def e_simulador(self, loja_id: UUID, sessao: str) -> bool:
        self.consultas.append((loja_id, sessao))
        return (loja_id, sessao) in self.sessoes


class ConexaoWhatsappFalsa:
    def __init__(self, estado: bool | None = True) -> None:
        self.estado = estado

    async def conectado(self, loja_id: UUID) -> bool | None:
        return self.estado


class ChecklistFalso:
    """Checklist fixo: `itens` mapeia chave -> completo. A loja ja nasce com a garantia geral."""

    def __init__(self, itens: dict[str, bool], *, garantia: str | None = "90 dias") -> None:
        self.itens = itens
        self.garantia = garantia
        self.garantia_novo: str | None = None
        self.garantia_seminovo: str | None = None

    async def obter_perfil(self, loja_id: UUID) -> PerfilLoja | None:
        return PerfilLoja(
            nome_exibicao="Loja",
            tom_de_voz="",
            endereco="Rua A, 1",
            horarios={},
            whatsapp_contato="5511999990000",
            garantia=self.garantia,
            garantia_novo=self.garantia_novo,
            garantia_seminovo=self.garantia_seminovo,
        )

    async def checklist(self, loja_id: UUID) -> list[ItemChecklist]:
        return [
            ItemChecklist(chave, chave, completo, "" if completo else f"{chave} pendente")
            for chave, completo in self.itens.items()
        ]
