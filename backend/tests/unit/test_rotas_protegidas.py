"""Varredura: nenhuma rota de loja nasce aberta; as publicas sao uma lista explicita.

Percorre o OpenAPI do app e chama cada rota com `{loja_id}` sem cookie (401) e com a sessao de
outra loja (403). O admin geral (sessao sem loja) le qualquer loja e altera so a lista fechada
`ESCRITAS_DO_ADMIN`: toda outra escrita com `{loja_id}` nasce recusada a ele (403).
"""

from collections.abc import AsyncIterator, Iterable, Iterator
from uuid import uuid4

import httpx
import pytest
from fastapi import Request
from fastapi.routing import APIRoute

from app.application.auth.admin import GerirAdmins
from app.application.auth.memoria import MemoriaSessoes, MemoriaUsuarios, SenhaSemHash
from app.application.auth.modelos import SessaoAtual
from app.infra.dependencias import (
    get_sessoes,
    get_usuarios_da_autorizacao,
    loja_autorizada,
    loja_autorizada_admin_altera,
)
from app.main import app

pytestmark = pytest.mark.autenticacao_real

METODOS = ("get", "post", "put", "patch", "delete")
# Nenhuma rota com `{loja_id}` no caminho e publica: o chat web e o Simulador, com login.
ID = "00000000-0000-0000-0000-000000000001"

# Lista fechada: as unicas escritas em rota de loja que o admin geral pode fazer. Rota nova de
# escrita nao entra aqui sozinha: nasce recusada ao admin ate alguem decidir o contrario.
ESCRITAS_DO_ADMIN = frozenset(
    {
        ("PUT", "/lojas/{loja_id}/config/erp"),
        ("DELETE", "/lojas/{loja_id}/config/erp/chave"),
        ("PUT", "/lojas/{loja_id}/config/erp/chave"),
        ("POST", "/lojas/{loja_id}/config/erp/sincronizar"),
        ("POST", "/lojas/{loja_id}/config/erp/testar"),
        ("PUT", "/lojas/{loja_id}/config/estoque"),
        ("PUT", "/lojas/{loja_id}/config/followup"),
        ("PUT", "/lojas/{loja_id}/config/horario-ia"),
        ("PUT", "/lojas/{loja_id}/config/mapeamento-sku"),
        ("PUT", "/lojas/{loja_id}/config/pagamento"),
        ("PUT", "/lojas/{loja_id}/config/perfil"),
        ("PUT", "/lojas/{loja_id}/config/preco"),
        ("POST", "/lojas/{loja_id}/config/preco/exemplo"),
        ("PUT", "/lojas/{loja_id}/config/taxas"),
        ("PUT", "/lojas/{loja_id}/config/troca"),
        ("PUT", "/lojas/{loja_id}/config/vendedores"),
        ("POST", "/lojas/{loja_id}/estoque/fotos"),
        ("DELETE", "/lojas/{loja_id}/estoque/fotos/{foto_id}"),
        ("POST", "/lojas/{loja_id}/importar/{tipo}"),
        ("PUT", "/lojas/{loja_id}/ia"),
        ("PUT", "/lojas/{loja_id}/onboarding/adiadas"),
        ("POST", "/lojas/{loja_id}/onboarding/enviar"),
        ("PUT", "/lojas/{loja_id}/onboarding/negocio"),
        ("POST", "/lojas/{loja_id}/perfil-atendimento/ativar"),
        ("POST", "/lojas/{loja_id}/perfil-atendimento/desativar"),
        ("POST", "/lojas/{loja_id}/perfil-atendimento/versoes"),
        ("POST", "/lojas/{loja_id}/simulador/midias"),
        ("POST", "/lojas/{loja_id}/simulador/sessoes"),
        ("POST", "/lojas/{loja_id}/simulador/sessoes/{sessao}/mensagens"),
        ("POST", "/lojas/{loja_id}/vendedores/importar-erp"),
    }
)
# Conversas e kanban (cliente na outra ponta), o WhatsApp da loja e os erros que a loja aponta
# (spec 033: quem decide e a equipe, pelo `/admin`): o admin so le.
ESCRITAS_SO_DA_LOJA = frozenset(
    {
        ("DELETE", "/lojas/{loja_id}/apontamentos/{apontamento_id}"),
        ("PATCH", "/lojas/{loja_id}/apontamentos/{apontamento_id}"),
        ("POST", "/lojas/{loja_id}/apontamentos"),
        ("DELETE", "/lojas/{loja_id}/leads/{lead_id}"),
        ("POST", "/lojas/{loja_id}/leads/{lead_id}/assumir"),
        ("POST", "/lojas/{loja_id}/leads/{lead_id}/devolver"),
        ("POST", "/lojas/{loja_id}/leads/{lead_id}/etapa"),
        ("POST", "/lojas/{loja_id}/leads/{lead_id}/mensagens"),
        ("POST", "/lojas/{loja_id}/whatsapp/conectar"),
    }
)


def _rotas_de_loja() -> list[tuple[str, str]]:
    caminhos: dict[str, dict[str, object]] = app.openapi()["paths"]
    return sorted(
        (metodo.upper(), caminho)
        for caminho, operacoes in caminhos.items()
        if "{loja_id}" in caminho
        for metodo in operacoes
        if metodo in METODOS
    )


def _url(caminho: str) -> str:
    partes = caminho.replace("{loja_id}", ID).split("{")
    return "".join(p if i == 0 else ID + p.split("}", 1)[1] for i, p in enumerate(partes))


def _escrita(metodo: str) -> bool:
    return metodo != "GET"


@pytest.fixture
async def cliente() -> AsyncIterator[tuple[httpx.AsyncClient, MemoriaSessoes]]:
    sessoes = MemoriaSessoes()
    app.dependency_overrides[get_sessoes] = lambda: sessoes
    app.dependency_overrides[get_usuarios_da_autorizacao] = lambda: MemoriaUsuarios()
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as c:
        yield c, sessoes
    app.dependency_overrides.clear()


def test_a_lista_de_rotas_de_loja_nao_esta_vazia() -> None:
    rotas = _rotas_de_loja()
    assert len(rotas) > 30
    assert ("GET", "/lojas/{loja_id}/eventos") in rotas
    assert ("POST", "/lojas/{loja_id}/whatsapp/conectar") in rotas
    assert ("POST", "/lojas/{loja_id}/simulador/midias") in rotas
    assert ("GET", "/lojas/{loja_id}/simulador/sessoes/{sessao}/stream") in rotas


def test_post_lojas_nao_existe_mais() -> None:
    assert "/lojas" not in app.openapi()["paths"]


@pytest.mark.parametrize(("metodo", "caminho"), _rotas_de_loja())
async def test_rota_de_loja_sem_cookie_e_401(
    cliente: tuple[httpx.AsyncClient, MemoriaSessoes], metodo: str, caminho: str
) -> None:
    c, _ = cliente
    r = await c.request(metodo, _url(caminho))
    assert r.status_code == 401, (metodo, caminho, r.text)


@pytest.mark.parametrize(("metodo", "caminho"), _rotas_de_loja())
async def test_rota_de_loja_com_sessao_de_outra_loja_e_403(
    cliente: tuple[httpx.AsyncClient, MemoriaSessoes], metodo: str, caminho: str
) -> None:
    c, sessoes = cliente
    token = await sessoes.criar(uuid4(), uuid4())
    c.cookies.set("sessao", token)
    r = await c.request(metodo, _url(caminho))
    assert r.status_code == 403, (metodo, caminho, r.text)


async def test_rotas_publicas_continuam_abertas(
    cliente: tuple[httpx.AsyncClient, MemoriaSessoes],
) -> None:
    c, _ = cliente
    assert (await c.get("/health")).status_code == 200
    # login sem corpo valido: 422 (chegou na rota, nao foi barrado por sessao)
    assert (await c.post("/auth/login", json={})).status_code == 422
    # webhook da Evolution: barrado pelo token proprio ("token do webhook invalido")
    r = await c.post("/webhooks/evolution", json={})
    assert r.status_code == 401 and "token" in r.json()["detail"]
    # modelo de planilha em branco e publico
    assert (await c.get("/modelos/vendedores")).status_code in (200, 422)
    # o chat web nao e mais publico: as rotas antigas nao existem e as novas exigem login
    assert (await c.post(f"/webchat/{ID}/sessoes")).status_code == 404
    assert (await c.get(f"/webchat/{ID}")).status_code == 404
    assert (
        await c.post(f"/lojas/{ID}/simulador/sessoes/abc/mensagens", json={})
    ).status_code == 401


# --- admin geral nas rotas de loja ----------------------------------------------------------


@pytest.fixture
async def ambiente_admin() -> AsyncIterator[
    tuple[httpx.AsyncClient, MemoriaSessoes, MemoriaUsuarios]
]:
    sessoes, usuarios = MemoriaSessoes(), MemoriaUsuarios()
    app.dependency_overrides[get_sessoes] = lambda: sessoes
    app.dependency_overrides[get_usuarios_da_autorizacao] = lambda: usuarios
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as c:
        yield c, sessoes, usuarios
    app.dependency_overrides.clear()


async def _admin(
    sessoes: MemoriaSessoes, usuarios: MemoriaUsuarios, *, ativo: bool = True
) -> SessaoAtual:
    gerir = GerirAdmins(usuarios, SenhaSemHash(), sessoes)
    conta = await gerir.criar("adm@x.com")
    if not ativo:
        await gerir.desativar("adm@x.com")
    token = await sessoes.criar(conta.usuario.id, None)
    return SessaoAtual(usuario_id=conta.usuario.id, loja_id=None, token=token)


def _rotas_do_fastapi(rotas: Iterable[object]) -> Iterator[APIRoute]:
    """Desce pelos routers incluidos (o FastAPI recente nao os achata em `app.routes`)."""
    for rota in rotas:
        if isinstance(rota, APIRoute):
            yield rota
        elif hasattr(rota, "original_router"):
            yield from _rotas_do_fastapi(rota.original_router.routes)


def _guardas() -> dict[tuple[str, str], object]:
    """A dependencia de acesso de cada rota de loja, lida das rotas reais do app."""
    guardas: dict[tuple[str, str], object] = {}
    for rota in _rotas_do_fastapi(app.routes):
        if "{loja_id}" not in rota.path:
            continue
        for dep in rota.dependencies:
            if dep.dependency in (loja_autorizada, loja_autorizada_admin_altera):
                for metodo in rota.methods:
                    guardas[(metodo, rota.path)] = dep.dependency
    return guardas


def test_toda_rota_de_loja_tem_uma_dependencia_de_acesso() -> None:
    assert set(_guardas()) == set(_rotas_de_loja())


def test_as_listas_de_escrita_cobrem_toda_escrita_de_loja() -> None:
    """Escrita nova com `{loja_id}` precisa ser classificada aqui (liberada ou so da loja)."""
    escritas = {(m, c) for m, c in _rotas_de_loja() if _escrita(m)}
    assert escritas == ESCRITAS_DO_ADMIN | ESCRITAS_SO_DA_LOJA
    assert not ESCRITAS_DO_ADMIN & ESCRITAS_SO_DA_LOJA


def test_a_guarda_de_cada_rota_segue_a_lista_fechada() -> None:
    for (metodo, caminho), guarda in _guardas().items():
        if (metodo, caminho) in ESCRITAS_DO_ADMIN:
            assert guarda is loja_autorizada_admin_altera, (metodo, caminho)
        elif (metodo, caminho) in ESCRITAS_SO_DA_LOJA:
            assert guarda is loja_autorizada, (metodo, caminho)


@pytest.mark.parametrize(
    ("metodo", "caminho"), [(m, c) for m, c in _rotas_de_loja() if not _escrita(m)]
)
async def test_admin_ativo_passa_da_autorizacao_em_todo_get_de_loja(
    ambiente_admin: tuple[httpx.AsyncClient, MemoriaSessoes, MemoriaUsuarios],
    metodo: str,
    caminho: str,
) -> None:
    _, sessoes, usuarios = ambiente_admin
    atual = await _admin(sessoes, usuarios)
    guarda = _guardas()[(metodo, caminho)]
    pedido = Request({"type": "http", "method": metodo, "headers": [], "query_string": b""})
    resultado = await guarda(  # type: ignore[operator]
        loja_id=uuid4(), atual=atual, usuarios=usuarios, request=pedido
    )
    assert resultado is atual


@pytest.mark.parametrize(("metodo", "caminho"), sorted(ESCRITAS_DO_ADMIN))
async def test_admin_ativo_passa_da_autorizacao_nas_escritas_liberadas(
    ambiente_admin: tuple[httpx.AsyncClient, MemoriaSessoes, MemoriaUsuarios],
    metodo: str,
    caminho: str,
) -> None:
    _, sessoes, usuarios = ambiente_admin
    atual = await _admin(sessoes, usuarios)
    guarda = _guardas()[(metodo, caminho)]
    pedido = Request({"type": "http", "method": metodo, "headers": [], "query_string": b""})
    resultado = await guarda(  # type: ignore[operator]
        loja_id=uuid4(), atual=atual, usuarios=usuarios, request=pedido
    )
    assert resultado is atual


@pytest.mark.parametrize(
    ("metodo", "caminho"),
    [(m, c) for m, c in _rotas_de_loja() if _escrita(m) and (m, c) not in ESCRITAS_DO_ADMIN],
)
async def test_admin_ativo_recebe_403_em_toda_escrita_fora_da_lista(
    ambiente_admin: tuple[httpx.AsyncClient, MemoriaSessoes, MemoriaUsuarios],
    metodo: str,
    caminho: str,
) -> None:
    c, sessoes, usuarios = ambiente_admin
    atual = await _admin(sessoes, usuarios)
    c.cookies.set("sessao", atual.token)
    r = await c.request(metodo, _url(caminho))
    assert r.status_code == 403, (metodo, caminho, r.text)


@pytest.mark.parametrize(("metodo", "caminho"), _rotas_de_loja())
async def test_admin_desativado_recebe_403_em_toda_rota_de_loja(
    ambiente_admin: tuple[httpx.AsyncClient, MemoriaSessoes, MemoriaUsuarios],
    metodo: str,
    caminho: str,
) -> None:
    c, sessoes, usuarios = ambiente_admin
    atual = await _admin(sessoes, usuarios, ativo=False)
    c.cookies.set("sessao", atual.token)
    r = await c.request(metodo, _url(caminho))
    assert r.status_code == 403, (metodo, caminho, r.text)
