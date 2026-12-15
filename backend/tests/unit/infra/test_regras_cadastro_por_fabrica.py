"""`RegrasCadastroPorFabrica`: as regras de cadastro da loja numa sessão curta (spec 042)."""

from __future__ import annotations

from dataclasses import replace
from typing import Any
from uuid import UUID, uuid4

import pytest

from app.domain.cadastro_erp import RegrasCadastroErp
from app.infra import mercadophone
from app.infra.mercadophone import RegrasCadastroPorFabrica


class _Sessao:
    def __init__(self, abertas: list[_Sessao]) -> None:
        self.fechada = False
        abertas.append(self)

    async def __aenter__(self) -> _Sessao:
        return self

    async def __aexit__(self, *erro: Any) -> None:
        self.fechada = True


async def test_le_as_regras_da_loja_numa_sessao_propria_e_fecha_a_sessao(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    abertas: list[_Sessao] = []
    regras = replace(RegrasCadastroErp.padrao(), tipos_celular=frozenset({"android"}))
    pedidas: list[tuple[_Sessao, UUID]] = []

    class RepoFalso:
        def __init__(self, sessao: _Sessao) -> None:
            self._sessao = sessao

        async def obter_regras(self, loja_id: UUID) -> RegrasCadastroErp:
            pedidas.append((self._sessao, loja_id))
            return regras

    monkeypatch.setattr(mercadophone, "RepositorioCadastroErpSql", RepoFalso)
    loja = uuid4()

    lidas = await RegrasCadastroPorFabrica(lambda: _Sessao(abertas))(loja)  # type: ignore[arg-type]

    assert lidas == regras
    assert len(abertas) == 1 and abertas[0].fechada
    assert pedidas == [(abertas[0], loja)]


async def test_cada_chamada_abre_uma_sessao_nova(monkeypatch: pytest.MonkeyPatch) -> None:
    abertas: list[_Sessao] = []

    class RepoFalso:
        def __init__(self, sessao: _Sessao) -> None: ...

        async def obter_regras(self, loja_id: UUID) -> RegrasCadastroErp:
            return RegrasCadastroErp.padrao()

    monkeypatch.setattr(mercadophone, "RepositorioCadastroErpSql", RepoFalso)
    provedor = RegrasCadastroPorFabrica(lambda: _Sessao(abertas))  # type: ignore[arg-type]

    await provedor(uuid4())
    await provedor(uuid4())

    assert len(abertas) == 2 and all(s.fechada for s in abertas)
