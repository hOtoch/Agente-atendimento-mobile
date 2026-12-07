"""Admin geral (login sem loja): conferencia a cada requisicao e comandos do operador."""

from uuid import uuid4

import pytest

from app.application.auth.admin import ConferirAdmin, GerirAdmins
from app.application.auth.casos_de_uso import identidade_de
from app.application.auth.contas import EmailJaCadastrado, UsuarioNaoEncontrado
from app.application.auth.memoria import MemoriaSessoes, MemoriaUsuarios, SenhaSemHash
from app.application.auth.modelos import AdminNaoAutorizado


def _ambiente() -> tuple[MemoriaUsuarios, MemoriaSessoes, GerirAdmins]:
    usuarios, sessoes = MemoriaUsuarios(), MemoriaSessoes()
    return usuarios, sessoes, GerirAdmins(usuarios, SenhaSemHash(), sessoes)


async def test_identidade_do_admin_nao_tem_loja() -> None:
    usuarios, _, gerir = _ambiente()
    conta = await gerir.criar("Adm@x.com")
    identidade = identidade_de(conta.usuario)
    assert identidade.admin is True
    assert identidade.loja_id is None and identidade.loja_nome is None
    assert identidade.situacao_agente is None
    assert identidade.senha_provisoria is True
    assert usuarios.por_id[conta.usuario.id].email == "adm@x.com"


async def test_identidade_de_loja_nao_e_admin() -> None:
    usuarios = MemoriaUsuarios()
    loja = uuid4()
    usuarios.adicionar_loja(loja, "Loja X")
    comum = usuarios.adicionar(loja, "comum@x.com", "h")
    assert identidade_de(comum).admin is False
    assert identidade_de(comum).loja_id == loja


async def test_criar_devolve_senha_provisoria_e_grava_o_hash() -> None:
    usuarios, _, gerir = _ambiente()
    conta = await gerir.criar("adm@x.com")
    assert len(conta.senha) >= 16
    assert conta.usuario.admin is True and conta.usuario.senha_provisoria is True
    assert conta.usuario.senha_hash == f"hash:{conta.senha}"
    assert (await usuarios.obter_por_email("adm@x.com")) == conta.usuario


async def test_criar_com_email_existente_falha() -> None:
    usuarios, _, gerir = _ambiente()
    loja = uuid4()
    usuarios.adicionar_loja(loja, "Loja X")
    usuarios.adicionar(loja, "dono@x.com", "h")
    await gerir.criar("adm@x.com")
    for email in ("dono@x.com", "ADM@x.com"):
        with pytest.raises(EmailJaCadastrado):
            await gerir.criar(email)


async def test_conferir_aceita_so_admin_ativo() -> None:
    usuarios, _, gerir = _ambiente()
    loja = uuid4()
    usuarios.adicionar_loja(loja, "Loja X")
    comum = usuarios.adicionar(loja, "comum@x.com", "h")
    admin = (await gerir.criar("adm@x.com")).usuario
    inativo = (await gerir.criar("off@x.com")).usuario
    usuarios.desativar(inativo.id)
    conferir = ConferirAdmin(usuarios)

    await conferir(admin.id)
    for negado in (comum.id, inativo.id, uuid4()):
        with pytest.raises(AdminNaoAutorizado):
            await conferir(negado)


async def test_desativado_perde_o_acesso_e_as_sessoes() -> None:
    usuarios, sessoes, gerir = _ambiente()
    admin = (await gerir.criar("adm@x.com")).usuario
    outro = (await gerir.criar("outro@x.com")).usuario
    token = await sessoes.criar(admin.id, None)
    token_outro = await sessoes.criar(outro.id, None)
    await ConferirAdmin(usuarios)(admin.id)

    await gerir.desativar(" ADM@x.com ")
    with pytest.raises(AdminNaoAutorizado):
        await ConferirAdmin(usuarios)(admin.id)
    assert await sessoes.obter(token) is None
    assert await sessoes.obter(token_outro) is not None


async def test_reativar_devolve_o_acesso() -> None:
    usuarios, _, gerir = _ambiente()
    admin = (await gerir.criar("adm@x.com")).usuario
    await gerir.desativar("adm@x.com")
    await gerir.reativar("adm@x.com")
    await ConferirAdmin(usuarios)(admin.id)


async def test_listar_traz_so_admins_por_email() -> None:
    usuarios, _, gerir = _ambiente()
    loja = uuid4()
    usuarios.adicionar_loja(loja, "Loja X")
    usuarios.adicionar(loja, "a-dono@x.com", "h")
    await gerir.criar("z@x.com")
    await gerir.criar("b@x.com")
    assert [u.email for u in await gerir.listar()] == ["b@x.com", "z@x.com"]


async def test_desativar_e_reativar_recusam_login_de_loja_e_inexistente() -> None:
    usuarios, _, gerir = _ambiente()
    loja = uuid4()
    usuarios.adicionar_loja(loja, "Loja X")
    dono = usuarios.adicionar(loja, "dono@x.com", "h")
    for email in ("dono@x.com", "ninguem@x.com"):
        with pytest.raises(UsuarioNaoEncontrado):
            await gerir.desativar(email)
        with pytest.raises(UsuarioNaoEncontrado):
            await gerir.reativar(email)
    assert usuarios.por_id[dono.id].ativo is True
