"""Aplica a suite de contrato da `RepositorioPerfis` a implementacao em memoria."""

import pytest

from app.application.perfil_atendimento.memoria import RepositorioPerfisEmMemoria
from app.application.perfil_atendimento.portas import RepositorioPerfis
from tests.contract.contrato_repositorio_perfis import ContratoRepositorioPerfis


class TestRepositorioPerfisEmMemoria(ContratoRepositorioPerfis):
    @pytest.fixture
    def repo(self) -> RepositorioPerfis:
        return RepositorioPerfisEmMemoria()
