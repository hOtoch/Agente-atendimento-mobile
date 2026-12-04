"""Portas do perfil de atendimento da loja."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal
from typing import Protocol
from uuid import UUID

from app.application.llm import UsoTokens
from app.domain.perfil_atendimento import (
    NovaVersao,
    PerfilAtendimento,
    ResultadoTeste,
    SituacaoPerfil,
    VersaoPerfil,
    VozExtraida,
)

# Uma conversa anonimizada: mensagens (autor, texto), com autor "loja" ou "cliente".
ConversaExtracao = Sequence[tuple[str, str]]


@dataclass(frozen=True, slots=True)
class ResultadoExtracao:
    voz: VozExtraida
    uso: UsoTokens


class RepositorioPerfis(Protocol):
    async def travar_loja(self, loja_id: UUID) -> None:
        """Serializa quem mexe nas versoes da loja ate o fim da transacao.

        Quem vai ler as versoes anteriores para substitui-las chama antes, para que dois
        envios simultaneos nao deixem as duas versoes novas vivas. Quem esperou a trava ve,
        nas leituras seguintes, o que o outro gravou.
        """
        ...

    async def criar_versao(self, loja_id: UUID, nova: NovaVersao) -> VersaoPerfil:
        """Grava a versao com o proximo numero da loja (1, 2, ...) e a data de criacao."""
        ...

    async def obter(self, versao_id: UUID) -> VersaoPerfil | None: ...

    async def versoes(self, loja_id: UUID) -> list[VersaoPerfil]:
        """Todas as versoes da loja, a mais recente primeiro."""
        ...

    async def salvar(self, versao: VersaoPerfil) -> None:
        """Persiste situacao, voz, divergencias, conversas, motivo, teste e datas."""
        ...

    async def salvar_se_situacao(self, versao: VersaoPerfil, esperada: SituacaoPerfil) -> bool:
        """Como `salvar`, mas so se a versao ainda estiver na situacao `esperada` no banco.

        Devolve False (sem gravar nada) se a situacao mudou ou a versao nao existe. A
        leitura das conversas usa para nao ressuscitar uma versao substituida enquanto o LLM
        respondia.
        """
        ...

    async def em_revisao(self) -> list[tuple[UUID, VersaoPerfil]]:
        """(loja_id, versao) de todas as lojas com versao em revisao."""
        ...

    async def definir_ativo(self, loja_id: UUID, ativo: bool) -> None: ...

    async def ativo(self, loja_id: UUID) -> bool:
        """O perfil da loja esta ligado? Padrao True."""
        ...


class LeitorPerfilAtivo(Protocol):
    async def perfil_ativo(self, loja_id: UUID) -> PerfilAtendimento | None:
        """O perfil em vigor (aprovado mais recente e ativo) ou None = vale o padrao."""
        ...


class ErroExtracao(Exception):
    """A resposta do extrator nao serve (fora do formato, vazia, campo invalido)."""


class ExtratorVoz(Protocol):
    async def extrair(self, conversas: Sequence[ConversaExtracao]) -> ResultadoExtracao:
        """Preenche so os campos da `VozExtraida` a partir das conversas anonimizadas.

        Falha com `ErroExtracao` (resposta inutilizavel) ou `ErroLLM` (de
        `app.application.llm`, falha ao falar com o modelo); a leitura trata os dois como
        `falha_leitura`.
        """
        ...


class FilaLeituraPerfil(Protocol):
    async def enfileirar(self, versao_id: UUID) -> None: ...


class ErroTeste(Exception):
    """O teste automatico falhou por culpa nossa (sem chave, modelo sem preco, erro do LLM),
    nao do perfil. A decisao repete e, na segunda vez, passa para a equipe."""


class TestadorPerfil(Protocol):
    async def testar(self, perfil: PerfilAtendimento, teto_us: Decimal) -> ResultadoTeste:
        """Roda o roteiro da Power com o perfil e devolve o resultado traduzido.

        Falha com `ErroTeste` quando o teste nao puder ser feito.
        """
        ...


class FilaTestePerfil(Protocol):
    async def enfileirar(self, versao_id: UUID, *, atraso_s: int = 0) -> None: ...
