"""Onboarding guiado e liberacao do agente (casos de uso, portas e trava)."""

from app.application.onboarding.casos_de_uso import (
    CasosLiberacao,
    CasosOnboarding,
    EstadoOnboarding,
)
from app.application.onboarding.guarda import GuardaLiberacao
from app.application.onboarding.memoria import (
    ChecklistFalso,
    ConexaoWhatsappFalsa,
    RepositorioOnboardingEmMemoria,
    SessoesSimuladorEmMemoria,
    SituacaoLojasEmMemoria,
)
from app.application.onboarding.portas import (
    ChecklistLoja,
    ConexaoWhatsapp,
    ConsultaPerfilAtendimento,
    RepositorioOnboarding,
    ResumoLoja,
    SessoesSimulador,
    SituacaoAtual,
    SituacaoLojas,
)

__all__ = [
    "CasosLiberacao",
    "CasosOnboarding",
    "ChecklistFalso",
    "ChecklistLoja",
    "ConexaoWhatsapp",
    "ConexaoWhatsappFalsa",
    "ConsultaPerfilAtendimento",
    "EstadoOnboarding",
    "GuardaLiberacao",
    "RepositorioOnboarding",
    "RepositorioOnboardingEmMemoria",
    "ResumoLoja",
    "SessoesSimulador",
    "SessoesSimuladorEmMemoria",
    "SituacaoAtual",
    "SituacaoLojas",
    "SituacaoLojasEmMemoria",
]
