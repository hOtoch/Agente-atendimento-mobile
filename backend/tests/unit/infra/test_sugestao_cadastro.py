"""`criar_sugestao_cadastro_erp`: monta o caso de uso com sessao curta por rodada (EQ-305)."""

from __future__ import annotations

from contextlib import asynccontextmanager
from typing import Any

import pytest

from app.infra import sugestao_cadastro
from app.infra.settings import Settings


async def test_monta_o_caso_de_uso_com_o_teto_das_settings_e_comita_a_sessao(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    visto: dict[str, Any] = {"commits": 0}

    class Sessao:
        async def commit(self) -> None:
            visto["commits"] += 1

        async def rollback(self) -> None:
            visto["rollback"] = True

    @asynccontextmanager
    async def factory() -> Any:
        yield Sessao()

    class Caso:
        def __init__(
            self, repo: Any, sugeridor: Any, *, teto_diario: int, relogio: Any, commit: Any
        ):
            visto.update(repo=repo, sugeridor=sugeridor, teto=teto_diario)
            self.commit = commit

        async def executar(self, limite: int = 50) -> int:
            await self.commit()
            visto["limite"] = limite
            return 4

    monkeypatch.setattr(sugestao_cadastro, "SugerirPendentes", Caso)
    monkeypatch.setattr(sugestao_cadastro, "criar_llm_cadastro", lambda s: object())
    settings = Settings(cadastro_erp_teto_diario=7)  # type: ignore[call-arg]

    rodar = sugestao_cadastro.criar_sugestao_cadastro_erp(factory, settings=settings)  # type: ignore[arg-type]
    assert await rodar() == 4
    assert visto["teto"] == 7
    assert visto["commits"] == 1
    assert type(visto["repo"]).__name__ == "RepositorioCadastroErpSql"
    assert type(visto["sugeridor"]).__name__ == "SugeridorCadastroLLM"
