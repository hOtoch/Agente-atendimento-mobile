"""Equipe: a marca vem do usuario (lida a cada requisicao) e o comando liga e desliga."""

from uuid import uuid4

import pytest

from app.application.auth.casos_de_uso import identidade_de
from app.application.auth.contas import UsuarioNaoEncontrado
from app.application.auth.equipe import ConferirEquipe, GerirEquipe
from app.application.auth.memoria import MemoriaUsuarios
from app.application.auth.modelos import EquipeNaoAutorizada


def _memoria() -> MemoriaUsuarios:
    memoria = MemoriaUsuarios()
    loja = uuid4()
    memoria.adicionar_loja(loja, "Loja X")
    return memoria


async def test_identidade_traz_equipe_falso_por_padrao_e_verdadeiro_quando_marcado() -> None:
    memoria = _memoria()
    loja = next(iter(memoria.lojas))
    comum = memoria.adicionar(loja, "comum@x.com", "h")
    da_equipe = memoria.adicionar(loja, "eq@x.com", "h", equipe=True)
    assert identidade_de(comum).equipe is False
    assert identidade_de(da_equipe).equipe is True


async def test_conferir_equipe_aceita_so_usuario_ativo_e_da_equipe() -> None:
    memoria = _memoria()
    loja = next(iter(memoria.lojas))
    comum = memoria.adicionar(loja, "comum@x.com", "h")
    da_equipe = memoria.adicionar(loja, "eq@x.com", "h", equipe=True)
    inativo = memoria.adicionar(loja, "off@x.com", "h", equipe=True)
    memoria.desativar(inativo.id)
    conferir = ConferirEquipe(memoria)

    await conferir(da_equipe.id)
    for negado in (comum.id, inativo.id, uuid4()):
        with pytest.raises(EquipeNaoAutorizada):
            await conferir(negado)


async def test_desmarcar_tira_o_acesso_na_proxima_conferencia() -> None:
    memoria = _memoria()
    loja = next(iter(memoria.lojas))
    usuario = memoria.adicionar(loja, "eq@x.com", "h", equipe=True)
    await ConferirEquipe(memoria)(usuario.id)

    await GerirEquipe(memoria).desmarcar("EQ@x.com")
    with pytest.raises(EquipeNaoAutorizada):
        await ConferirEquipe(memoria)(usuario.id)


async def test_marcar_e_listar() -> None:
    memoria = _memoria()
    loja = next(iter(memoria.lojas))
    memoria.adicionar(loja, "a@x.com", "h")
    memoria.adicionar(loja, "b@x.com", "h")
    gerir = GerirEquipe(memoria)
    assert await gerir.listar() == []

    await gerir.marcar(" B@x.com ")
    assert [u.email for u in await gerir.listar()] == ["b@x.com"]


async def test_email_inexistente_falha() -> None:
    gerir = GerirEquipe(_memoria())
    with pytest.raises(UsuarioNaoEncontrado):
        await gerir.marcar("ninguem@x.com")
    with pytest.raises(UsuarioNaoEncontrado):
        await gerir.desmarcar("ninguem@x.com")
