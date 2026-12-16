"""Gestao de acessos da loja (spec 046): dar, reativar, redefinir senha e tirar acesso."""

from uuid import UUID, uuid4

import pytest

from app.application.auth.acessos import (
    AcessoNaoEncontrado,
    CasosAcessos,
    DesativarAcessosDeVendedores,
    EmailJaTemAcesso,
    UltimoGerente,
    VendedorJaTemAcesso,
)
from app.application.auth.memoria import (
    MemoriaAcessos,
    MemoriaSessoes,
    MemoriaUsuarios,
    SenhaSemHash,
)
from app.application.config.modelos import ErrosDeValidacao
from app.domain.acesso import Papel


class Ambiente:
    def __init__(self) -> None:
        self.usuarios = MemoriaUsuarios()
        self.sessoes = MemoriaSessoes()
        self.acessos = MemoriaAcessos(self.usuarios)
        self.loja = uuid4()
        self.usuarios.adicionar_loja(self.loja, "Loja A")
        self.casos = CasosAcessos(self.acessos, self.usuarios, SenhaSemHash(), self.sessoes)

    def gerente(self, email: str = "dono@x.com") -> UUID:
        return self.usuarios.adicionar(self.loja, email, "h").id


@pytest.fixture
def amb() -> Ambiente:
    return Ambiente()


async def test_dar_acesso_de_vendedor_devolve_senha_provisoria_e_grava_o_hash(
    amb: Ambiente,
) -> None:
    amb.gerente()
    ana = amb.acessos.adicionar_vendedor(amb.loja, "Ana")
    criado = await amb.casos.dar_acesso(
        amb.loja, email="  Ana@Loja.com ", papel=Papel.VENDEDOR, vendedor_id=ana
    )
    assert len(criado.senha_provisoria) >= 16
    usuario = await amb.usuarios.obter_por_email("ana@loja.com")
    assert usuario is not None
    assert usuario.senha_hash == f"hash:{criado.senha_provisoria}"
    assert usuario.senha_provisoria is True
    assert usuario.papel is Papel.VENDEDOR and usuario.vendedor_id == ana
    assert criado.acesso.email == "ana@loja.com"
    assert criado.acesso.vendedor_nome == "Ana"
    assert criado.acesso.nome == "Ana"  # sem nome informado, usa o do vendedor


async def test_vendedor_exige_vendedor_id(amb: Ambiente) -> None:
    with pytest.raises(ErrosDeValidacao) as exc:
        await amb.casos.dar_acesso(amb.loja, email="a@x.com", papel=Papel.VENDEDOR)
    assert exc.value.erros[0].caminho == "vendedor_id"


async def test_vendedor_de_outra_loja_ou_inativo_e_recusado(amb: Ambiente) -> None:
    outra = uuid4()
    estranho = amb.acessos.adicionar_vendedor(outra, "Estranho")
    inativo = amb.acessos.adicionar_vendedor(amb.loja, "Saiu", ativo=False)
    for vid in (estranho, inativo, uuid4()):
        with pytest.raises(ErrosDeValidacao) as exc:
            await amb.casos.dar_acesso(
                amb.loja, email="a@x.com", papel=Papel.VENDEDOR, vendedor_id=vid
            )
        assert exc.value.erros[0].caminho == "vendedor_id"


async def test_vendedor_que_ja_tem_login_ativo_e_recusado(amb: Ambiente) -> None:
    ana = amb.acessos.adicionar_vendedor(amb.loja, "Ana")
    await amb.casos.dar_acesso(amb.loja, email="a@x.com", papel=Papel.VENDEDOR, vendedor_id=ana)
    with pytest.raises(VendedorJaTemAcesso):
        await amb.casos.dar_acesso(amb.loja, email="b@x.com", papel=Papel.VENDEDOR, vendedor_id=ana)


async def test_gerente_aceita_vendedor_e_nome_opcionais(amb: Ambiente) -> None:
    criado = await amb.casos.dar_acesso(
        amb.loja, email="g@x.com", papel=Papel.GERENTE, nome="Carlos"
    )
    assert criado.acesso.papel is Papel.GERENTE
    assert criado.acesso.nome == "Carlos" and criado.acesso.vendedor_id is None


async def test_email_ativo_recusa(amb: Ambiente) -> None:
    amb.gerente("dono@x.com")
    with pytest.raises(EmailJaTemAcesso):
        await amb.casos.dar_acesso(amb.loja, email="DONO@x.com", papel=Papel.GERENTE)


async def test_email_de_outra_loja_recusa(amb: Ambiente) -> None:
    outra = uuid4()
    amb.usuarios.adicionar_loja(outra, "Loja B")
    amb.usuarios.adicionar(outra, "b@x.com", "h")
    with pytest.raises(EmailJaTemAcesso):
        await amb.casos.dar_acesso(amb.loja, email="b@x.com", papel=Papel.GERENTE)


async def test_email_de_login_inativo_da_mesma_loja_reativa_com_senha_nova(
    amb: Ambiente,
) -> None:
    ana = amb.acessos.adicionar_vendedor(amb.loja, "Ana")
    primeiro = await amb.casos.dar_acesso(
        amb.loja, email="a@x.com", papel=Papel.VENDEDOR, vendedor_id=ana
    )
    await amb.casos.tirar_acesso(amb.loja, primeiro.acesso.usuario_id)

    de_novo = await amb.casos.dar_acesso(
        amb.loja, email="a@x.com", papel=Papel.VENDEDOR, vendedor_id=ana
    )
    assert de_novo.acesso.usuario_id == primeiro.acesso.usuario_id  # mesmo login, reativado
    assert de_novo.acesso.ativo is True
    assert de_novo.senha_provisoria != primeiro.senha_provisoria
    usuario = amb.usuarios.por_id[de_novo.acesso.usuario_id]
    assert usuario.senha_hash == f"hash:{de_novo.senha_provisoria}"
    assert usuario.senha_provisoria is True and usuario.ativo is True


async def test_vendedor_com_login_inativo_pode_ganhar_acesso_com_outro_email(
    amb: Ambiente,
) -> None:
    ana = amb.acessos.adicionar_vendedor(amb.loja, "Ana")
    antigo = await amb.casos.dar_acesso(
        amb.loja, email="a@x.com", papel=Papel.VENDEDOR, vendedor_id=ana
    )
    await amb.casos.tirar_acesso(amb.loja, antigo.acesso.usuario_id)
    novo = await amb.casos.dar_acesso(
        amb.loja, email="ana2@x.com", papel=Papel.VENDEDOR, vendedor_id=ana
    )
    assert novo.acesso.vendedor_id == ana
    assert amb.usuarios.por_id[antigo.acesso.usuario_id].vendedor_id is None


async def test_email_sem_arroba_e_422(amb: Ambiente) -> None:
    with pytest.raises(ErrosDeValidacao) as exc:
        await amb.casos.dar_acesso(amb.loja, email="semarroba", papel=Papel.GERENTE)
    assert exc.value.erros[0].caminho == "email"


async def test_listar_traz_so_os_logins_da_loja_com_o_nome_do_vendedor(amb: Ambiente) -> None:
    amb.gerente("dono@x.com")
    ana = amb.acessos.adicionar_vendedor(amb.loja, "Ana")
    await amb.casos.dar_acesso(amb.loja, email="a@x.com", papel=Papel.VENDEDOR, vendedor_id=ana)
    outra = uuid4()
    amb.usuarios.adicionar_loja(outra, "Loja B")
    amb.usuarios.adicionar(outra, "b@x.com", "h")
    amb.usuarios.adicionar_loja(uuid4(), "admin nao entra")
    await amb.usuarios.criar_admin("adm@x.com", "h")

    lista = await amb.casos.listar(amb.loja)
    assert [(a.email, a.papel, a.vendedor_nome) for a in lista] == [
        ("a@x.com", Papel.VENDEDOR, "Ana"),
        ("dono@x.com", Papel.GERENTE, None),
    ]


async def test_redefinir_senha_troca_o_hash_e_derruba_as_sessoes(amb: Ambiente) -> None:
    ana = amb.acessos.adicionar_vendedor(amb.loja, "Ana")
    criado = await amb.casos.dar_acesso(
        amb.loja, email="a@x.com", papel=Papel.VENDEDOR, vendedor_id=ana
    )
    uid = criado.acesso.usuario_id
    await amb.sessoes.criar(uid, amb.loja, Papel.VENDEDOR, ana)

    nova = await amb.casos.redefinir_senha(amb.loja, uid)

    assert nova != criado.senha_provisoria and len(nova) >= 16
    usuario = amb.usuarios.por_id[uid]
    assert usuario.senha_hash == f"hash:{nova}" and usuario.senha_provisoria is True
    assert amb.sessoes.ativos() == 0


async def test_redefinir_senha_de_usuario_de_outra_loja_ou_inexistente_404(
    amb: Ambiente,
) -> None:
    outra = uuid4()
    amb.usuarios.adicionar_loja(outra, "Loja B")
    estranho = amb.usuarios.adicionar(outra, "b@x.com", "h")
    for uid in (estranho.id, uuid4()):
        with pytest.raises(AcessoNaoEncontrado):
            await amb.casos.redefinir_senha(amb.loja, uid)


async def test_tirar_acesso_desativa_e_derruba_as_sessoes(amb: Ambiente) -> None:
    amb.gerente("dono@x.com")
    ana = amb.acessos.adicionar_vendedor(amb.loja, "Ana")
    criado = await amb.casos.dar_acesso(
        amb.loja, email="a@x.com", papel=Papel.VENDEDOR, vendedor_id=ana
    )
    uid = criado.acesso.usuario_id
    await amb.sessoes.criar(uid, amb.loja, Papel.VENDEDOR, ana)

    await amb.casos.tirar_acesso(amb.loja, uid)

    assert amb.usuarios.por_id[uid].ativo is False
    assert amb.sessoes.ativos() == 0


async def test_tirar_acesso_de_outra_loja_404(amb: Ambiente) -> None:
    outra = uuid4()
    amb.usuarios.adicionar_loja(outra, "Loja B")
    estranho = amb.usuarios.adicionar(outra, "b@x.com", "h")
    with pytest.raises(AcessoNaoEncontrado):
        await amb.casos.tirar_acesso(amb.loja, estranho.id)
    assert amb.usuarios.por_id[estranho.id].ativo is True


async def test_ultimo_gerente_ativo_nao_sai(amb: Ambiente) -> None:
    unico = amb.gerente("dono@x.com")
    with pytest.raises(UltimoGerente):
        await amb.casos.tirar_acesso(amb.loja, unico)
    assert amb.usuarios.por_id[unico].ativo is True


async def test_gerente_sai_quando_ha_outro_gerente_ativo(amb: Ambiente) -> None:
    primeiro = amb.gerente("dono@x.com")
    amb.gerente("outro@x.com")
    await amb.casos.tirar_acesso(amb.loja, primeiro)
    assert amb.usuarios.por_id[primeiro].ativo is False


async def test_gerente_inativo_nao_conta_como_gerente_ativo(amb: Ambiente) -> None:
    unico = amb.gerente("dono@x.com")
    velho = amb.gerente("velho@x.com")
    amb.usuarios.desativar(velho)
    with pytest.raises(UltimoGerente):
        await amb.casos.tirar_acesso(amb.loja, unico)


async def test_remover_vendedor_desativa_o_login_de_vendedor_e_derruba_sessoes(
    amb: Ambiente,
) -> None:
    ana = amb.acessos.adicionar_vendedor(amb.loja, "Ana")
    criado = await amb.casos.dar_acesso(
        amb.loja, email="a@x.com", papel=Papel.VENDEDOR, vendedor_id=ana
    )
    uid = criado.acesso.usuario_id
    await amb.sessoes.criar(uid, amb.loja, Papel.VENDEDOR, ana)

    await DesativarAcessosDeVendedores(amb.acessos, amb.sessoes)(amb.loja, [ana])

    assert amb.usuarios.por_id[uid].ativo is False
    assert amb.sessoes.ativos() == 0


async def test_remover_vendedor_nao_toca_no_login_de_gerente_ligado(amb: Ambiente) -> None:
    carlos = amb.acessos.adicionar_vendedor(amb.loja, "Carlos")
    criado = await amb.casos.dar_acesso(
        amb.loja, email="c@x.com", papel=Papel.GERENTE, vendedor_id=carlos
    )
    uid = criado.acesso.usuario_id
    await amb.sessoes.criar(uid, amb.loja, Papel.GERENTE, carlos)

    await DesativarAcessosDeVendedores(amb.acessos, amb.sessoes)(amb.loja, [carlos])

    assert amb.usuarios.por_id[uid].ativo is True
    assert amb.sessoes.ativos() == 1
