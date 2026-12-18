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
from app.application.auth.modelos import LojaNaoAutorizada, SessaoAtual
from app.domain.acesso import Papel
from app.infra.dependencias import (
    get_sessoes,
    get_usuarios_da_autorizacao,
    loja_autorizada,
    loja_autorizada_admin_altera,
    loja_autorizada_equipe,
    loja_autorizada_equipe_admin_altera,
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
        # gestao de acessos (spec 046): o gerente e o admin geral, para ajudar a loja
        ("POST", "/lojas/{loja_id}/acessos"),
        ("POST", "/lojas/{loja_id}/acessos/{usuario_id}/senha"),
        ("DELETE", "/lojas/{loja_id}/acessos/{usuario_id}"),
        ("PUT", "/lojas/{loja_id}/config/erp"),
        ("DELETE", "/lojas/{loja_id}/config/erp/chave"),
        ("PUT", "/lojas/{loja_id}/config/erp/chave"),
        ("POST", "/lojas/{loja_id}/config/erp/sincronizar"),
        ("POST", "/lojas/{loja_id}/config/erp/testar"),
        ("PUT", "/lojas/{loja_id}/config/estoque"),
        ("PUT", "/lojas/{loja_id}/config/followup"),
        ("PUT", "/lojas/{loja_id}/config/horario-ia"),
        ("PUT", "/lojas/{loja_id}/config/horario-loja"),
        ("PUT", "/lojas/{loja_id}/config/mapeamento-sku"),
        ("PUT", "/lojas/{loja_id}/config/pagamento"),
        ("PUT", "/lojas/{loja_id}/config/perfil"),
        ("PUT", "/lojas/{loja_id}/config/preco"),
        ("POST", "/lojas/{loja_id}/config/preco/exemplo"),
        ("PUT", "/lojas/{loja_id}/config/taxas"),
        ("POST", "/lojas/{loja_id}/config/taxas/puxar-erp"),
        ("PUT", "/lojas/{loja_id}/config/troca"),
        ("PUT", "/lojas/{loja_id}/config/vendedores"),
        ("POST", "/lojas/{loja_id}/cadastro-erp/classificar"),
        ("POST", "/lojas/{loja_id}/cadastro-erp/ignorados/{erp_id}/voltar"),
        ("PUT", "/lojas/{loja_id}/cadastro-erp/importados/{sku}"),
        ("POST", "/lojas/{loja_id}/cadastro-erp/pendentes/confirmar-sugestoes"),
        ("POST", "/lojas/{loja_id}/cadastro-erp/pendentes/{erp_id}/confirmar"),
        ("POST", "/lojas/{loja_id}/cadastro-erp/pendentes/{erp_id}/nao-celular"),
        ("POST", "/lojas/{loja_id}/estoque/fotos"),
        ("DELETE", "/lojas/{loja_id}/estoque/fotos/{foto_id}"),
        ("POST", "/lojas/{loja_id}/importar/{tipo}"),
        ("PUT", "/lojas/{loja_id}/ia"),
        ("POST", "/lojas/{loja_id}/onboarding/enviar"),
        ("PUT", "/lojas/{loja_id}/onboarding/negocio"),
        ("POST", "/lojas/{loja_id}/perfil-atendimento/ativar"),
        ("POST", "/lojas/{loja_id}/perfil-atendimento/desativar"),
        ("POST", "/lojas/{loja_id}/perfil-atendimento/versoes"),
        ("POST", "/lojas/{loja_id}/simulador/midias"),
        ("POST", "/lojas/{loja_id}/simulador/sessoes"),
        ("POST", "/lojas/{loja_id}/simulador/sessoes/{sessao}/mensagens"),
        ("POST", "/lojas/{loja_id}/vendedores/importar-erp"),
        # WhatsApp da loja (spec 051): o admin geral conecta e desvincula na reuniao de onboarding
        ("POST", "/lojas/{loja_id}/whatsapp/conectar"),
        ("POST", "/lojas/{loja_id}/whatsapp/desvincular"),
    }
)
# Marcar a conversa como vista (spec 047): equipe da loja e o admin geral passa, mas a rota nao
# grava para ele (abrir a conversa "vendo como loja" nao tira o Nova do vendedor).
ESCRITAS_DO_ADMIN_DE_EQUIPE = frozenset({("POST", "/lojas/{loja_id}/leads/{lead_id}/visto")})
# Conversas e kanban (cliente na outra ponta) e os erros que a loja aponta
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
    }
)
# Rotas de loja que o vendedor tambem usa (spec 046): as conversas, o stream de eventos e o
# aviso de erro da IA. Toda outra rota de loja e so do gerente. Rota nova nao entra aqui sozinha:
# nasce fechada ao vendedor ate alguem decidir o contrario.
ROTAS_DE_EQUIPE = frozenset(
    {
        ("GET", "/lojas/{loja_id}/eventos"),
        ("GET", "/lojas/{loja_id}/leads"),
        ("GET", "/lojas/{loja_id}/leads/pendencias"),
        ("GET", "/lojas/{loja_id}/leads/{lead_id}"),
        ("GET", "/lojas/{loja_id}/leads/{lead_id}/rastro"),
        ("GET", "/lojas/{loja_id}/apontamentos"),
        ("POST", "/lojas/{loja_id}/apontamentos"),
        ("POST", "/lojas/{loja_id}/leads/{lead_id}/assumir"),
        ("POST", "/lojas/{loja_id}/leads/{lead_id}/devolver"),
        ("POST", "/lojas/{loja_id}/leads/{lead_id}/etapa"),
        ("POST", "/lojas/{loja_id}/leads/{lead_id}/mensagens"),
        ("POST", "/lojas/{loja_id}/leads/{lead_id}/visto"),
    }
)
# Resetar a conversa nao tem volta: a rota e de equipe (mesmo router do painel), mas o servidor
# recusa o vendedor com a guarda do gerente a mais.
ROTAS_DE_EQUIPE_SO_DO_GERENTE_NO_FIM = frozenset({("DELETE", "/lojas/{loja_id}/leads/{lead_id}")})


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


GUARDAS = (
    loja_autorizada,
    loja_autorizada_admin_altera,
    loja_autorizada_equipe,
    loja_autorizada_equipe_admin_altera,
)


def _todas_as_guardas() -> dict[tuple[str, str], list[object]]:
    """Todas as dependencias de acesso de cada rota de loja, lidas das rotas reais do app."""
    guardas: dict[tuple[str, str], list[object]] = {}
    for rota in _rotas_do_fastapi(app.routes):
        if "{loja_id}" not in rota.path:
            continue
        for dep in rota.dependencies:
            if dep.dependency in GUARDAS:
                for metodo in rota.methods:
                    guardas.setdefault((metodo, rota.path), []).append(dep.dependency)
    return guardas


def _guardas() -> dict[tuple[str, str], object]:
    """A guarda que decide cada rota: a mais restrita (gerente) quando ha mais de uma."""
    efetivas: dict[tuple[str, str], object] = {}
    for rota, guardas in _todas_as_guardas().items():
        efetivas[rota] = (
            loja_autorizada
            if loja_autorizada in guardas
            else loja_autorizada_admin_altera
            if loja_autorizada_admin_altera in guardas
            else loja_autorizada_equipe_admin_altera
            if loja_autorizada_equipe_admin_altera in guardas
            else loja_autorizada_equipe
        )
    return efetivas


def test_toda_rota_de_loja_tem_uma_dependencia_de_acesso() -> None:
    assert set(_guardas()) == set(_rotas_de_loja())


def test_as_listas_de_escrita_cobrem_toda_escrita_de_loja() -> None:
    """Escrita nova com `{loja_id}` precisa ser classificada aqui (liberada ou so da loja)."""
    escritas = {(m, c) for m, c in _rotas_de_loja() if _escrita(m)}
    assert escritas == ESCRITAS_DO_ADMIN | ESCRITAS_SO_DA_LOJA | ESCRITAS_DO_ADMIN_DE_EQUIPE
    assert not ESCRITAS_DO_ADMIN & ESCRITAS_SO_DA_LOJA
    assert not ESCRITAS_DO_ADMIN_DE_EQUIPE & (ESCRITAS_DO_ADMIN | ESCRITAS_SO_DA_LOJA)


def test_a_guarda_de_cada_rota_segue_a_lista_fechada() -> None:
    for (metodo, caminho), guarda in _guardas().items():
        rota = (metodo, caminho)
        if rota in ESCRITAS_DO_ADMIN:
            assert guarda is loja_autorizada_admin_altera, rota
        elif rota in ESCRITAS_DO_ADMIN_DE_EQUIPE:
            assert guarda is loja_autorizada_equipe_admin_altera, rota
        elif rota in ROTAS_DE_EQUIPE:
            assert guarda is loja_autorizada_equipe, rota
        else:
            # padrao fechado: so o gerente (a leitura de config tambem deixa o admin passar)
            assert guarda in (loja_autorizada, loja_autorizada_admin_altera), rota


def test_a_lista_de_equipe_so_tem_rotas_que_existem() -> None:
    existentes = set(_rotas_de_loja())
    assert existentes >= ROTAS_DE_EQUIPE
    assert existentes >= ROTAS_DE_EQUIPE_SO_DO_GERENTE_NO_FIM
    assert not ROTAS_DE_EQUIPE & ESCRITAS_DO_ADMIN
    assert existentes >= ESCRITAS_DO_ADMIN_DE_EQUIPE
    assert ESCRITAS_DO_ADMIN_DE_EQUIPE <= ROTAS_DE_EQUIPE


def test_resetar_a_conversa_exige_tambem_a_guarda_do_gerente() -> None:
    todas = _todas_as_guardas()
    for rota in ROTAS_DE_EQUIPE_SO_DO_GERENTE_NO_FIM:
        assert loja_autorizada in todas[rota], rota


def _vendedor(loja: object) -> SessaoAtual:
    return SessaoAtual(
        usuario_id=uuid4(),
        loja_id=loja,  # type: ignore[arg-type]
        token="t",
        papel=Papel.VENDEDOR,
        vendedor_id=uuid4(),
    )


@pytest.mark.parametrize(("metodo", "caminho"), _rotas_de_loja())
async def test_vendedor_so_entra_nas_rotas_de_equipe(metodo: str, caminho: str) -> None:
    loja = uuid4()
    atual = _vendedor(loja)
    pedido = Request({"type": "http", "method": metodo, "headers": [], "query_string": b""})
    todas = _todas_as_guardas()[(metodo, caminho)]
    entra = True
    for guarda in todas:
        try:
            await guarda(  # type: ignore[operator]
                loja_id=loja, atual=atual, usuarios=MemoriaUsuarios(), request=pedido
            )
        except LojaNaoAutorizada:
            entra = False
    esperado = (metodo, caminho) in ROTAS_DE_EQUIPE
    assert entra is esperado, (metodo, caminho)


@pytest.mark.parametrize(("metodo", "caminho"), _rotas_de_loja())
async def test_gerente_passa_em_toda_rota_de_loja(metodo: str, caminho: str) -> None:
    loja = uuid4()
    atual = SessaoAtual(usuario_id=uuid4(), loja_id=loja, token="t", papel=Papel.GERENTE)
    pedido = Request({"type": "http", "method": metodo, "headers": [], "query_string": b""})
    for guarda in _todas_as_guardas()[(metodo, caminho)]:
        resultado = await guarda(  # type: ignore[operator]
            loja_id=loja, atual=atual, usuarios=MemoriaUsuarios(), request=pedido
        )
        assert resultado is atual


@pytest.mark.parametrize(("metodo", "caminho"), _rotas_de_loja())
async def test_sessao_antiga_sem_papel_vale_como_gerente(metodo: str, caminho: str) -> None:
    loja = uuid4()
    atual = SessaoAtual(usuario_id=uuid4(), loja_id=loja, token="t")
    pedido = Request({"type": "http", "method": metodo, "headers": [], "query_string": b""})
    for guarda in _todas_as_guardas()[(metodo, caminho)]:
        resultado = await guarda(  # type: ignore[operator]
            loja_id=loja, atual=atual, usuarios=MemoriaUsuarios(), request=pedido
        )
        assert resultado is atual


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


@pytest.mark.parametrize(
    ("metodo", "caminho"), sorted(ESCRITAS_DO_ADMIN | ESCRITAS_DO_ADMIN_DE_EQUIPE)
)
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
    [
        (m, c)
        for m, c in _rotas_de_loja()
        if _escrita(m) and (m, c) not in ESCRITAS_DO_ADMIN | ESCRITAS_DO_ADMIN_DE_EQUIPE
    ],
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
