"""Modelos e erros tipados da autenticacao."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from uuid import UUID

from app.domain.acesso import Papel
from app.domain.onboarding import SituacaoAgente

SENHA_MIN_CARACTERES = 10


@dataclass(frozen=True)
class Usuario:
    id: UUID
    loja_id: UUID | None  # None = admin geral (sem loja)
    loja_nome: str | None
    email: str
    senha_hash: str
    senha_provisoria: bool
    ativo: bool
    ultimo_login_em: datetime | None = None
    situacao_agente: SituacaoAgente | None = SituacaoAgente.LIBERADO  # None para o admin
    admin: bool = False
    papel: Papel | None = None  # None = admin geral
    vendedor_id: UUID | None = None  # vendedor cadastrado ligado ao login
    nome: str | None = None


@dataclass(frozen=True)
class Identidade:
    """O que o painel pode saber de quem esta logado (sem segredos)."""

    loja_id: UUID | None
    loja_nome: str | None
    email: str
    senha_provisoria: bool
    situacao_agente: SituacaoAgente | None = SituacaoAgente.LIBERADO
    admin: bool = False
    papel: Papel | None = None
    vendedor_id: UUID | None = None
    nome: str | None = None


@dataclass(frozen=True)
class DadosSessao:
    usuario_id: UUID
    loja_id: UUID | None
    # None em sessao aberta antes da migration 0030: vale como gerente (era o dono)
    papel: Papel | None = None
    vendedor_id: UUID | None = None


@dataclass(frozen=True)
class Acesso:
    """Um login da loja visto pela gestao de acessos (sem segredos)."""

    usuario_id: UUID
    email: str
    papel: Papel
    nome: str | None
    vendedor_id: UUID | None
    vendedor_nome: str | None
    ativo: bool
    ultimo_login_em: datetime | None


@dataclass(frozen=True)
class VendedorParaAcesso:
    """O vendedor cadastrado que vai ganhar (ou perder) login."""

    id: UUID
    nome: str
    ativo: bool
    com_login_ativo: bool


@dataclass(frozen=True)
class SessaoAtual:
    """Sessao autenticada da requisicao (`token` serve para logout e troca de senha)."""

    usuario_id: UUID
    loja_id: UUID | None
    token: str
    papel: Papel | None = None
    vendedor_id: UUID | None = None


@dataclass(frozen=True)
class Solicitante:
    """Quem pede, nas rotas de conversa (o painel recorta, assume e escreve em nome dele)."""

    papel: Papel
    usuario_id: UUID
    vendedor_id: UUID | None
    nome: str | None
    admin: bool


@dataclass(frozen=True)
class ResultadoEntrar:
    token: str
    identidade: Identidade


@dataclass(frozen=True)
class ChaveLimite:
    """Uma chave de contagem de falhas (ex.: `email:x@y.com`) e quantas falhas ela tolera."""

    chave: str
    max_falhas: int


class ResultadoVerificacao(StrEnum):
    """Resposta do verificador de humano (Turnstile)."""

    APROVADO = "aprovado"
    RECUSADO = "recusado"  # token ausente, invalido, expirado, reutilizado ou de outro dominio
    INDISPONIVEL = "indisponivel"  # timeout, erro de rede, HTTP 5xx, "internal-error"


class VerificacaoHumanaFalhou(Exception):
    """O verificador de humano recusou o token (ou ele nao veio): o login nem confere a senha."""

    def __init__(self) -> None:
        super().__init__("Não foi possível confirmar que você é uma pessoa.")


class MuitasTentativas(Exception):
    """Limite de falhas de login atingido; `segundos` e o que falta para a janela expirar."""

    def __init__(self, segundos: int) -> None:
        super().__init__("Muitas tentativas de login. Tente novamente mais tarde.")
        self.segundos = segundos


class CredenciaisInvalidas(Exception):
    """E-mail inexistente, senha errada ou usuario inativo: sempre a mesma resposta."""

    def __init__(self) -> None:
        super().__init__("E-mail ou senha inválidos.")


class LojaNaoAutorizada(Exception):
    """A sessao e valida, mas a loja pedida na URL nao e a loja da sessao."""

    def __init__(self) -> None:
        super().__init__("Esta sessão não tem acesso a essa loja.")


class AdminNaoAutorizado(Exception):
    """A sessao e valida, mas o usuario nao e admin ativo: rota do admin geral."""

    def __init__(self) -> None:
        super().__init__("Esta área é só do admin.")


class SessaoInvalida(Exception):
    """Sem sessao, sessao expirada ou usuario que deixou de existir/ficou inativo."""

    def __init__(self) -> None:
        super().__init__("Sessão inválida ou expirada.")


class MotivoTrocaSenha(StrEnum):
    SENHA_ATUAL_INCORRETA = "senha_atual_incorreta"
    SENHA_NOVA_CURTA = "senha_nova_curta"
    SENHA_NOVA_IGUAL = "senha_nova_igual"


MENSAGENS_TROCA_SENHA: dict[MotivoTrocaSenha, str] = {
    MotivoTrocaSenha.SENHA_ATUAL_INCORRETA: "A senha atual está incorreta.",
    MotivoTrocaSenha.SENHA_NOVA_CURTA: (
        f"A nova senha precisa ter pelo menos {SENHA_MIN_CARACTERES} caracteres."
    ),
    MotivoTrocaSenha.SENHA_NOVA_IGUAL: "A nova senha precisa ser diferente da atual.",
}


class TrocaSenhaInvalida(Exception):
    def __init__(self, motivo: MotivoTrocaSenha) -> None:
        super().__init__(MENSAGENS_TROCA_SENHA[motivo])
        self.motivo = motivo


def normalizar_email(email: str) -> str:
    return email.strip().lower()
