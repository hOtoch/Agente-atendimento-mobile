"""Varredura: toda rota `/admin/*` exige login (401) e admin ativo (403).

Percorre o OpenAPI do app; rotas novas do admin entram na varredura sozinhas. Login de loja
(mesmo com a coluna antiga `equipe` ligada no banco) nunca passa.
"""

from collections.abc import AsyncIterator
from datetime import UTC, datetime
from uuid import UUID, uuid4

import httpx
import pytest

from app.application.auth.admin import GerirAdmins
from app.application.auth.memoria import MemoriaSessoes, MemoriaUsuarios, SenhaSemHash
from app.application.cadastro_erp import AlertasCadastro
from app.application.cadastro_erp_memoria import RepositorioCadastroErpMemoria
from app.application.config.memoria import MemoriaConexaoErp
from app.application.onboarding.memoria import SituacaoLojasEmMemoria
from app.application.perfil_atendimento.casos_de_uso import CasosPerfilEquipe
from app.application.perfil_atendimento.memoria import RepositorioPerfisEmMemoria
from app.application.relogio import RelogioParedeFalso
from app.domain.onboarding import SituacaoAgente
from app.domain.perfil_atendimento import (
    Diferencial,
    NovaVersao,
    RespostasAtendimento,
    Ritmo,
    SituacaoPerfil,
    TomPartida,
    UsoEmoji,
)
from app.infra.dependencias import (
    get_alertas_cadastro,
    get_casos_perfil_equipe,
    get_repositorio_usuarios,
    get_sessoes,
    get_situacao_lojas,
)
from app.infra.relogio import RelogioParedeSistema
from app.main import app

pytestmark = pytest.mark.autenticacao_real

METODOS = ("get", "post", "put", "patch", "delete")
ID = "00000000-0000-0000-0000-000000000001"
ENVIADO = datetime(2026, 12, 5, 10, 0, tzinfo=UTC)
RESPOSTAS = RespostasAtendimento(
    tom=TomPartida.DESCONTRAIDO,
    emoji=UsoEmoji.POUCOS,
    ritmo=Ritmo.CONSULTIVO,
    diferenciais=frozenset({Diferencial.GARANTIA_PROPRIA}),
)

Ambiente = tuple[httpx.AsyncClient, MemoriaUsuarios, MemoriaSessoes]


def _rotas_do_admin() -> list[tuple[str, str]]:
    caminhos: dict[str, dict[str, object]] = app.openapi()["paths"]
    return sorted(
        (metodo.upper(), caminho)
        for caminho, operacoes in caminhos.items()
        if caminho.startswith("/admin")
        for metodo in operacoes
        if metodo in METODOS
    )


def _url(caminho: str) -> str:
    texto = caminho
    while "{" in texto:
        inicio, resto = texto.split("{", 1)
        texto = inicio + ID + resto.split("}", 1)[1]
    return texto


@pytest.fixture
async def ambiente() -> AsyncIterator[Ambiente]:
    usuarios, sessoes = MemoriaUsuarios(), MemoriaSessoes()
    situacoes = SituacaoLojasEmMemoria()
    situacoes.adicionar(
        UUID(ID), "Zeta", "dono-z@x.com", SituacaoAgente.LIBERADO, enviado_em=ENVIADO
    )
    loja_a = uuid4()
    situacoes.adicionar(loja_a, "Alfa", None, SituacaoAgente.AGUARDANDO_ONBOARDING, ia_pausada=True)
    perfis = RepositorioPerfisEmMemoria()
    await perfis.criar_versao(
        loja_a, NovaVersao(RESPOSTAS, situacao=SituacaoPerfil.SUBSTITUIDO, aprovado_em=ENVIADO)
    )
    await perfis.criar_versao(
        loja_a, NovaVersao(RESPOSTAS, situacao=SituacaoPerfil.APROVADO, aprovado_em=ENVIADO)
    )  # a v2 e a que esta em uso
    app.dependency_overrides[get_sessoes] = lambda: sessoes
    app.dependency_overrides[get_repositorio_usuarios] = lambda: usuarios
    app.dependency_overrides[get_situacao_lojas] = lambda: situacoes
    app.dependency_overrides[get_alertas_cadastro] = lambda: AlertasCadastro(
        RepositorioCadastroErpMemoria(), MemoriaConexaoErp(), RelogioParedeFalso()
    )
    app.dependency_overrides[get_casos_perfil_equipe] = lambda: CasosPerfilEquipe(
        perfis, RelogioParedeSistema()
    )
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as c:
        yield c, usuarios, sessoes
    app.dependency_overrides.clear()


async def _logar_loja(ambiente: Ambiente) -> None:
    c, usuarios, sessoes = ambiente
    loja = uuid4()
    usuarios.adicionar_loja(loja, "Loja X")
    usuario = usuarios.adicionar(loja, "u@x.com", "h")
    c.cookies.set("sessao", await sessoes.criar(usuario.id, loja))


async def _logar_admin(ambiente: Ambiente) -> UUID:
    c, usuarios, sessoes = ambiente
    conta = await GerirAdmins(usuarios, SenhaSemHash(), sessoes).criar("adm@x.com")
    c.cookies.set("sessao", await sessoes.criar(conta.usuario.id, None))
    return conta.usuario.id


def test_a_lista_de_rotas_do_admin_nao_esta_vazia() -> None:
    rotas = _rotas_do_admin()
    assert ("GET", "/admin/lojas") in rotas
    assert ("GET", "/admin/qualidade/resumo") in rotas
    assert not any(caminho.startswith("/equipe") for caminho in app.openapi()["paths"])


@pytest.mark.parametrize(("metodo", "caminho"), _rotas_do_admin())
async def test_rota_do_admin_sem_cookie_e_401(
    ambiente: Ambiente, metodo: str, caminho: str
) -> None:
    r = await ambiente[0].request(metodo, _url(caminho))
    assert r.status_code == 401, (metodo, caminho, r.text)


@pytest.mark.parametrize(("metodo", "caminho"), _rotas_do_admin())
async def test_rota_do_admin_com_login_de_loja_e_403(
    ambiente: Ambiente, metodo: str, caminho: str
) -> None:
    await _logar_loja(ambiente)
    r = await ambiente[0].request(metodo, _url(caminho))
    assert r.status_code == 403, (metodo, caminho, r.text)


async def test_login_de_loja_com_a_marca_antiga_equipe_continua_barrado(
    ambiente: Ambiente,
) -> None:
    """A coluna `usuarios.equipe` (M25) fica no banco, mas nao da mais acesso a nada."""
    await _logar_loja(ambiente)
    assert (await ambiente[0].get("/admin/lojas")).status_code == 403


async def test_admin_desativado_e_403(ambiente: Ambiente) -> None:
    admin = await _logar_admin(ambiente)
    c, usuarios, _ = ambiente
    assert (await c.get("/admin/lojas")).status_code == 200
    usuarios.desativar(admin)
    assert (await c.get("/admin/lojas")).status_code == 403


async def test_admin_lista_as_lojas_por_nome_com_o_contrato(ambiente: Ambiente) -> None:
    await _logar_admin(ambiente)
    r = await ambiente[0].get("/admin/lojas")
    assert r.status_code == 200
    alfa, zeta = r.json()
    assert alfa["nome"] == "Alfa" and zeta["nome"] == "Zeta"
    assert alfa["email_dono"] is None and alfa["enviado_em"] is None
    assert alfa["situacao"] == "aguardando_onboarding" and alfa["perfil_em_uso"] == 2
    assert alfa["ia_pausada"] is True
    assert zeta == {
        "id": ID,
        "nome": "Zeta",
        "email_dono": "dono-z@x.com",
        "situacao": "liberado",
        "enviado_em": "2026-12-05T10:00:00Z",
        "perfil_em_uso": None,
        "ia_pausada": False,
        "erp_atencao": False,
    }
