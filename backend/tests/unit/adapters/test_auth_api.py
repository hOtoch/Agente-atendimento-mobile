"""Rotas /auth com fakes em memoria (sem banco nem Redis)."""

from collections.abc import AsyncIterator
from typing import Any
from uuid import uuid4

import httpx
import pytest

from app.application.auth.memoria import (
    LimiteTentativasMemoria,
    MemoriaSessoes,
    MemoriaUsuarios,
    SenhaSemHash,
)
from app.domain.acesso import Papel
from app.domain.onboarding import SituacaoAgente
from app.infra.dependencias import (
    get_hasher_senha,
    get_limite_tentativas,
    get_repositorio_usuarios,
    get_session,
    get_sessoes,
)
from app.infra.settings import Settings, get_settings
from app.main import app

SENHA = "senha-segura-123"

Ambiente = tuple[httpx.AsyncClient, MemoriaUsuarios, MemoriaSessoes]


class SessaoFalsa:
    async def commit(self) -> None:
        return None


@pytest.fixture
async def ambiente() -> AsyncIterator[Ambiente]:
    usuarios, sessoes, hasher = MemoriaUsuarios(), MemoriaSessoes(), SenhaSemHash()
    loja = uuid4()
    usuarios.adicionar_loja(loja, "Loja Demo")
    usuarios.adicionar(loja, "dono@loja.com", await hasher.gerar(SENHA), senha_provisoria=True)

    async def _sessao() -> AsyncIterator[SessaoFalsa]:
        yield SessaoFalsa()

    app.dependency_overrides[get_session] = _sessao
    app.dependency_overrides[get_repositorio_usuarios] = lambda: usuarios
    app.dependency_overrides[get_sessoes] = lambda: sessoes
    app.dependency_overrides[get_hasher_senha] = lambda: hasher
    limite = LimiteTentativasMemoria(janela_s=900)
    app.dependency_overrides[get_limite_tentativas] = lambda: limite
    app.dependency_overrides[get_settings] = lambda: Settings(
        sessao_ttl_horas=2, cookie_secure=True
    )
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="https://t") as c:
        yield c, usuarios, sessoes
    app.dependency_overrides.clear()


async def _login(c: httpx.AsyncClient, senha: str = SENHA) -> httpx.Response:
    return await c.post("/auth/login", json={"email": "Dono@loja.com", "senha": senha})


async def test_login_certo_devolve_cookie_e_corpo(ambiente: Ambiente) -> None:
    c, _, _ = ambiente
    r = await _login(c)
    assert r.status_code == 200
    corpo = r.json()
    assert corpo["loja_nome"] == "Loja Demo" and corpo["email"] == "dono@loja.com"
    assert corpo["senha_provisoria"] is True and corpo["loja_id"]
    cookie = r.headers["set-cookie"].lower()
    assert cookie.startswith("sessao=")
    for parte in ("httponly", "samesite=lax", "path=/", "max-age=7200", "secure"):
        assert parte in cookie, cookie
    assert (await c.get("/auth/eu")).json() == corpo


async def test_cookie_sem_secure_quando_configurado(ambiente: Ambiente) -> None:
    c, _, _ = ambiente
    app.dependency_overrides[get_settings] = lambda: Settings(cookie_secure=False)
    r = await _login(c)
    assert "secure" not in r.headers["set-cookie"].lower()


async def test_credencial_invalida_e_o_mesmo_401(ambiente: Ambiente) -> None:
    c, usuarios, _ = ambiente
    r1 = await c.post("/auth/login", json={"email": "x@y.com", "senha": SENHA})
    r2 = await _login(c, "errada-errada")
    usuarios.desativar(next(iter(usuarios.por_id)))
    r3 = await _login(c)
    assert {r.status_code for r in (r1, r2, r3)} == {401}
    assert r1.json() == r2.json() == r3.json()
    assert "set-cookie" not in r1.headers


async def test_eu_sem_cookie_ou_com_cookie_falso_da_401(ambiente: Ambiente) -> None:
    c, _, _ = ambiente
    assert (await c.get("/auth/eu")).status_code == 401
    assert (await c.get("/auth/eu", cookies={"sessao": "falso"})).status_code == 401


async def test_logout_invalida_o_cookie_antigo(ambiente: Ambiente) -> None:
    c, _, _ = ambiente
    token = (await _login(c)).cookies["sessao"]
    r = await c.post("/auth/logout")
    assert r.status_code == 204
    assert "max-age=0" in r.headers["set-cookie"].lower()
    assert (await c.get("/auth/eu", cookies={"sessao": token})).status_code == 401


async def test_logout_sem_sessao_da_204(ambiente: Ambiente) -> None:
    c, _, _ = ambiente
    assert (await c.post("/auth/logout")).status_code == 204


async def test_trocar_senha(ambiente: Ambiente) -> None:
    c, _, sessoes = ambiente
    await _login(c)
    primeira = c.cookies["sessao"]
    await _login(c)  # segunda sessao: o cookie do cliente passa a ser a dela
    token = c.cookies["sessao"]
    r = await c.put("/auth/senha", json={"senha_atual": SENHA, "senha_nova": "nova-senha-forte"})
    assert r.status_code == 204
    assert sessoes.ativos() == 1
    assert (await sessoes.obter(primeira)) is None
    assert (await sessoes.obter(token)) is not None
    assert (await c.get("/auth/eu")).json()["senha_provisoria"] is False


@pytest.mark.parametrize(
    ("atual", "nova", "motivo"),
    [
        ("errada-errada", "nova-senha-forte", "senha_atual_incorreta"),
        (SENHA, "curta", "senha_nova_curta"),
        (SENHA, SENHA, "senha_nova_igual"),
    ],
)
async def test_trocar_senha_recusada_da_400_com_motivo(
    ambiente: Ambiente, atual: str, nova: str, motivo: str
) -> None:
    c, _, _ = ambiente
    await _login(c)
    r = await c.put("/auth/senha", json={"senha_atual": atual, "senha_nova": nova})
    assert r.status_code == 400
    body: dict[str, Any] = r.json()
    assert body["motivo"] == motivo


async def test_trocar_senha_sem_sessao_da_401(ambiente: Ambiente) -> None:
    c, _, _ = ambiente
    r = await c.put("/auth/senha", json={"senha_atual": SENHA, "senha_nova": "nova-senha-forte"})
    assert r.status_code == 401


# --- limite de tentativas ---------------------------------------------------------------------


async def _errar(c: httpx.AsyncClient, vezes: int, **kw: Any) -> None:
    for _ in range(vezes):
        r = await c.post(
            "/auth/login", json={"email": "dono@loja.com", "senha": "errada-errada"}, **kw
        )
        assert r.status_code == 401


async def test_sexta_tentativa_com_senha_certa_da_429_com_retry_after(ambiente: Ambiente) -> None:
    c, _, sessoes = ambiente
    await _errar(c, 5)
    r = await _login(c)
    assert r.status_code == 429
    assert int(r.headers["retry-after"]) == 900
    assert r.json() == {
        "erros": [
            {
                "caminho": "login",
                "mensagem": "Muitas tentativas de login. Tente novamente mais tarde.",
            }
        ]
    }
    assert "set-cookie" not in r.headers and sessoes.ativos() == 0


async def test_429_igual_para_email_inexistente(ambiente: Ambiente) -> None:
    c, _, _ = ambiente
    corpos = []
    for email in ("dono@loja.com", "fantasma@loja.com"):
        for _ in range(5):
            await c.post("/auth/login", json={"email": email, "senha": "errada-errada"})
        r = await c.post("/auth/login", json={"email": email, "senha": "errada-errada"})
        assert r.status_code == 429
        corpos.append((r.json(), r.headers["retry-after"]))
    assert corpos[0] == corpos[1]


async def test_limite_por_ip_em_varios_emails(ambiente: Ambiente) -> None:
    c, _, _ = ambiente
    for i in range(20):
        r = await c.post("/auth/login", json={"email": f"x{i}@l.com", "senha": "errada-errada"})
        assert r.status_code == 401
    assert (await _login(c)).status_code == 429


async def test_x_forwarded_for_ignorado_sem_proxy_confiavel(ambiente: Ambiente) -> None:
    c, _, _ = ambiente
    for i in range(20):
        await c.post(
            "/auth/login",
            json={"email": f"x{i}@l.com", "senha": "errada-errada"},
            headers={"X-Forwarded-For": f"10.0.0.{i}"},
        )
    r = await c.post(
        "/auth/login",
        json={"email": "dono@loja.com", "senha": SENHA},
        headers={"X-Forwarded-For": "10.9.9.9"},
    )
    assert r.status_code == 429  # todos contaram como o mesmo IP (o da conexao)


async def test_x_forwarded_for_usado_com_proxy_confiavel(ambiente: Ambiente) -> None:
    c, _, _ = ambiente
    app.dependency_overrides[get_settings] = lambda: Settings(confiar_proxy=True)
    for i in range(20):
        await c.post(
            "/auth/login",
            json={"email": f"x{i}@l.com", "senha": "errada-errada"},
            headers={"X-Forwarded-For": f"203.0.113.50, 10.0.0.{i}"},
        )
    # o IP que o proxy confiavel acrescentou (ultimo) varia: nao bloqueia um cliente de outro IP
    r = await c.post(
        "/auth/login",
        json={"email": "dono@loja.com", "senha": SENHA},
        headers={"X-Forwarded-For": "10.7.7.7"},
    )
    assert r.status_code == 200
    # ja o mesmo IP repetido bloqueia
    for i in range(20):
        await c.post(
            "/auth/login",
            json={"email": f"y{i}@l.com", "senha": "errada-errada"},
            headers={"X-Forwarded-For": "198.51.100.1"},
        )
    r = await c.post(
        "/auth/login",
        json={"email": "dono@loja.com", "senha": SENHA},
        headers={"X-Forwarded-For": "198.51.100.1"},
    )
    assert r.status_code == 429


async def test_login_e_eu_trazem_a_situacao_do_agente(ambiente: Ambiente) -> None:
    c, usuarios, _ = ambiente
    loja = next(iter(usuarios.lojas))
    corpo = (await _login(c)).json()
    assert corpo["situacao_agente"] == "liberado"  # padrao do fake: lojas existentes
    usuarios.definir_situacao(loja, SituacaoAgente.AGUARDANDO_ONBOARDING)
    assert (await c.get("/auth/eu")).json()["situacao_agente"] == "aguardando_onboarding"
    usuarios.definir_situacao(loja, SituacaoAgente.SUSPENSO)
    assert (await c.get("/auth/eu")).json()["situacao_agente"] == "suspenso"


async def test_login_de_loja_traz_admin_falso(ambiente: Ambiente) -> None:
    c, _, _ = ambiente
    r = await c.post("/auth/login", json={"email": "dono@loja.com", "senha": SENHA})
    assert r.status_code == 200 and r.json()["admin"] is False
    assert "equipe" not in r.json()
    assert (await c.get("/auth/eu")).json()["admin"] is False


async def test_login_admin_sem_loja(ambiente: Ambiente) -> None:
    c, usuarios, sessoes = ambiente
    hasher = SenhaSemHash()
    await usuarios.criar_admin("adm@x.com", await hasher.gerar(SENHA))
    r = await c.post("/auth/login", json={"email": "ADM@x.com", "senha": SENHA})
    assert r.status_code == 200
    esperado = {
        "loja_id": None,
        "loja_nome": None,
        "email": "adm@x.com",
        "senha_provisoria": True,
        "situacao_agente": None,
        "admin": True,
        "papel": None,
        "vendedor_id": None,
        "nome": None,
    }
    assert r.json() == esperado
    token = r.cookies["sessao"]
    dados = await sessoes.obter(token)
    assert dados is not None and dados.loja_id is None
    assert (await c.get("/auth/eu")).json() == esperado


async def test_admin_troca_a_senha(ambiente: Ambiente) -> None:
    c, usuarios, _ = ambiente
    await usuarios.criar_admin("adm@x.com", await SenhaSemHash().gerar(SENHA))
    await c.post("/auth/login", json={"email": "adm@x.com", "senha": SENHA})
    r = await c.put("/auth/senha", json={"senha_atual": SENHA, "senha_nova": "outra-senha-longa"})
    assert r.status_code == 204
    assert (await c.get("/auth/eu")).json()["senha_provisoria"] is False
    sair = await c.post("/auth/logout")
    assert sair.status_code == 204
    r = await c.post("/auth/login", json={"email": "adm@x.com", "senha": "outra-senha-longa"})
    assert r.status_code == 200 and r.json()["loja_id"] is None


async def test_admin_desativado_nao_entra(ambiente: Ambiente) -> None:
    c, usuarios, _ = ambiente
    admin = await usuarios.criar_admin("adm@x.com", await SenhaSemHash().gerar(SENHA))
    usuarios.desativar(admin.id)
    r = await c.post("/auth/login", json={"email": "adm@x.com", "senha": SENHA})
    assert r.status_code == 401


async def test_login_recusado_pelo_verificador_da_400_e_nao_confere_a_senha(
    ambiente: Ambiente,
) -> None:
    from app.application.auth.memoria import VerificadorHumanoMemoria
    from app.application.auth.modelos import ResultadoVerificacao
    from app.infra.dependencias import get_verificador_humano

    c, _, sessoes = ambiente
    app.dependency_overrides[get_verificador_humano] = lambda: VerificadorHumanoMemoria(
        ResultadoVerificacao.RECUSADO
    )
    r = await c.post(
        "/auth/login", json={"email": "dono@loja.com", "senha": SENHA, "turnstile_token": "x"}
    )
    assert r.status_code == 400 and r.json() == {"detail": "verificacao_humana"}
    assert "set-cookie" not in r.headers and sessoes.ativos() == 0


async def test_login_aprovado_pelo_verificador_entra_e_recebe_o_token_e_o_ip(
    ambiente: Ambiente,
) -> None:
    from app.application.auth.memoria import VerificadorHumanoMemoria
    from app.application.auth.modelos import ResultadoVerificacao
    from app.infra.dependencias import get_verificador_humano

    c, _, _ = ambiente
    verificador = VerificadorHumanoMemoria(ResultadoVerificacao.APROVADO)
    app.dependency_overrides[get_verificador_humano] = lambda: verificador
    app.dependency_overrides[get_settings] = lambda: Settings(confiar_proxy=True)
    r = await c.post(
        "/auth/login",
        json={"email": "dono@loja.com", "senha": SENHA, "turnstile_token": "tok"},
        headers={"X-Real-IP": "8.8.8.8"},
    )
    assert r.status_code == 200
    assert verificador.chamadas == [("tok", "8.8.8.8")]


async def test_login_sem_verificador_ignora_o_token(ambiente: Ambiente) -> None:
    c, _, _ = ambiente
    r = await c.post("/auth/login", json={"email": "dono@loja.com", "senha": SENHA})
    assert r.status_code == 200


async def test_login_de_loja_antigo_e_gerente_sem_vendedor(ambiente: Ambiente) -> None:
    c, _, sessoes = ambiente
    r = await _login(c)
    corpo = r.json()
    assert corpo["papel"] == "gerente" and corpo["vendedor_id"] is None and corpo["nome"] is None
    dados = await sessoes.obter(r.cookies["sessao"])
    assert dados is not None and dados.papel is Papel.GERENTE and dados.vendedor_id is None
    assert (await c.get("/auth/eu")).json()["papel"] == "gerente"


async def test_login_de_vendedor_grava_papel_e_vendedor_na_sessao_e_no_eu(
    ambiente: Ambiente,
) -> None:
    c, usuarios, sessoes = ambiente
    loja = next(iter(usuarios.lojas))
    vendedor = uuid4()
    usuarios.adicionar(
        loja,
        "ana@loja.com",
        await SenhaSemHash().gerar(SENHA),
        papel=Papel.VENDEDOR,
        vendedor_id=vendedor,
        nome="Ana",
    )
    r = await c.post("/auth/login", json={"email": "ana@loja.com", "senha": SENHA})
    assert r.status_code == 200
    esperado = {"papel": "vendedor", "vendedor_id": str(vendedor), "nome": "Ana"}
    assert {k: r.json()[k] for k in esperado} == esperado
    dados = await sessoes.obter(r.cookies["sessao"])
    assert dados is not None
    assert (dados.papel, dados.vendedor_id) == (Papel.VENDEDOR, vendedor)
    eu = (await c.get("/auth/eu")).json()
    assert {k: eu[k] for k in esperado} == esperado
