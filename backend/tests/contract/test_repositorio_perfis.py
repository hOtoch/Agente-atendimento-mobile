"""Aplica a suite de contrato da `RepositorioPerfis` a implementacao em memoria."""

from uuid import UUID, uuid4

import pytest

from app.application.perfil_atendimento.memoria import RepositorioPerfisEmMemoria
from tests.contract.contrato_repositorio_perfis import ContratoRepositorioPerfis, Mensagens


class TestRepositorioPerfisEmMemoria(ContratoRepositorioPerfis):
    @pytest.fixture
    def emails(self, usuario: UUID) -> dict[UUID, str]:
        return {usuario: "dono@loja.com"}

    @pytest.fixture
    def repo(self, emails: dict[UUID, str]) -> RepositorioPerfisEmMemoria:
        return RepositorioPerfisEmMemoria(emails=emails)

    @pytest.fixture
    def mensagem(self, repo: RepositorioPerfisEmMemoria) -> Mensagens:
        async def criar(versao_id: UUID | None) -> UUID:
            mensagem_id = uuid4()
            repo.registrar_mensagem(mensagem_id, versao_id)
            return mensagem_id

        return criar
