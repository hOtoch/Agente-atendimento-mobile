"""Casos de uso da chave do Mercado Phone por loja: salvar, remover e estado (spec 025)."""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest

from app.application.config.credencial_erp import (
    CofreIndisponivel,
    EstadoCredencial,
    GerenciarCredencialErp,
)
from app.application.config.memoria import MemoriaLojas
from app.application.config.modelos import LojaNaoEncontrada
from app.domain.credencial_erp import (
    CredencialInvalida,
    CredencialMercadoPhone,
    TipoCredencial,
)

LINK = "https://platform.mercadophone.tech/mcp/platform/?key=mpl_abc12345segredo"


class RepoMemoria:
    def __init__(self, *, cofre_ok: bool = True) -> None:
        self.dados: dict[UUID, CredencialMercadoPhone] = {}
        self.cofre_ok = cofre_ok

    async def obter(self, loja_id: UUID) -> CredencialMercadoPhone | None:
        return self.dados.get(loja_id)

    async def estado(self, loja_id: UUID) -> EstadoCredencial:
        cred = self.dados.get(loja_id)
        if cred is None:
            return EstadoCredencial(False, None, None)
        return EstadoCredencial(True, cred.tipo, datetime(2026, 12, 11, tzinfo=UTC))

    async def salvar(self, loja_id: UUID, credencial: CredencialMercadoPhone) -> None:
        if not self.cofre_ok:
            raise CofreIndisponivel("sem chave mestra")
        self.dados[loja_id] = credencial

    async def remover(self, loja_id: UUID) -> None:
        self.dados.pop(loja_id, None)


async def _caso(*, cofre_ok: bool = True) -> tuple[GerenciarCredencialErp, RepoMemoria, UUID]:
    lojas = MemoriaLojas()
    loja_id = await lojas.criar("Loja")
    repo = RepoMemoria(cofre_ok=cofre_ok)
    return GerenciarCredencialErp(lojas, repo), repo, loja_id


async def test_salvar_o_link_guarda_o_token_e_devolve_o_estado() -> None:
    caso, repo, loja_id = await _caso()

    estado = await caso.salvar(loja_id, f"  {LINK}\n")

    assert estado.configurada is True
    assert estado.tipo is TipoCredencial.TOKEN_LINK
    assert repo.dados[loja_id] == CredencialMercadoPhone(
        TipoCredencial.TOKEN_LINK, "mpl_abc12345segredo"
    )
    assert "segredo" not in repr(estado)


async def test_salvar_a_chave_mpk() -> None:
    caso, repo, loja_id = await _caso()
    estado = await caso.salvar(loja_id, "mpk_zzz98765outra")
    assert estado.tipo is TipoCredencial.CHAVE
    assert repo.dados[loja_id].valor == "mpk_zzz98765outra"


async def test_texto_invalido_levanta_e_nao_grava() -> None:
    caso, repo, loja_id = await _caso()
    with pytest.raises(CredencialInvalida):
        await caso.salvar(loja_id, "minha senha")
    assert repo.dados == {}


async def test_sem_chave_mestra_propaga_cofre_indisponivel_e_nao_grava() -> None:
    caso, repo, loja_id = await _caso(cofre_ok=False)
    with pytest.raises(CofreIndisponivel):
        await caso.salvar(loja_id, LINK)
    assert repo.dados == {}


async def test_trocar_a_chave_regrava() -> None:
    caso, repo, loja_id = await _caso()
    await caso.salvar(loja_id, "mpl_primeira1234")
    await caso.salvar(loja_id, "mpk_segunda12345")
    assert repo.dados[loja_id] == CredencialMercadoPhone(TipoCredencial.CHAVE, "mpk_segunda12345")


async def test_estado_sem_chave() -> None:
    caso, _, loja_id = await _caso()
    assert await caso.estado(loja_id) == EstadoCredencial(False, None, None)


async def test_remover_e_idempotente() -> None:
    caso, repo, loja_id = await _caso()
    await caso.salvar(loja_id, LINK)
    await caso.remover(loja_id)
    await caso.remover(loja_id)
    assert repo.dados == {}
    assert (await caso.estado(loja_id)).configurada is False


async def test_loja_inexistente_da_404_em_tudo() -> None:
    caso, repo, _ = await _caso()
    outra = uuid4()
    with pytest.raises(LojaNaoEncontrada):
        await caso.salvar(outra, LINK)
    with pytest.raises(LojaNaoEncontrada):
        await caso.remover(outra)
    with pytest.raises(LojaNaoEncontrada):
        await caso.estado(outra)
    assert repo.dados == {}
