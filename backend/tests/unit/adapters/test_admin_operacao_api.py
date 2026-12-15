"""Rotas `/admin/lojas/...` de operacao (criar, liberar, suspender, senha, perfil) com fakes.

O admin e liberado por override; a varredura de 401/403 de todas as rotas `/admin` esta em
`tests/unit/test_rotas_admin.py` (login de loja nas rotas novas = 403).
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

import httpx
import pytest

from app.adapters.inbound.http.admin_operacao import (
    get_casos_liberacao,
    get_criar_loja_com_login,
    get_redefinir_senha,
)
from app.application.auth.contas import CriarLojaComLogin, RedefinirSenha
from app.application.auth.memoria import MemoriaSessoes, MemoriaUsuarios, SenhaSemHash
from app.application.auth.modelos import SessaoAtual
from app.application.onboarding.casos_de_uso import CasosLiberacao
from app.application.onboarding.memoria import (
    RepositorioOnboardingEmMemoria,
    SituacaoLojasEmMemoria,
)
from app.application.onboarding.portas import SituacaoAtual
from app.application.perfil_atendimento.casos_de_uso import CasosPerfilEquipe
from app.application.perfil_atendimento.memoria import RepositorioPerfisEmMemoria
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
    admin_autorizada,
    get_casos_perfil_equipe,
    get_session,
    get_situacao_lojas,
)
from app.infra.relogio import RelogioParedeSistema
from app.main import app

ENVIADO = datetime(2026, 12, 5, 10, 0, tzinfo=UTC)
RESPOSTAS = RespostasAtendimento(
    tom=TomPartida.DESCONTRAIDO,
    emoji=UsoEmoji.POUCOS,
    ritmo=Ritmo.CONSULTIVO,
    diferenciais=frozenset({Diferencial.GARANTIA_PROPRIA}),
)


class SessaoDeBancoFalsa:
    commits = 0

    async def commit(self) -> None:
        SessaoDeBancoFalsa.commits += 1


@dataclass
class Ambiente:
    c: httpx.AsyncClient
    situacoes: SituacaoLojasEmMemoria
    usuarios: MemoriaUsuarios
    sessoes: MemoriaSessoes
    perfis: RepositorioPerfisEmMemoria
    lojas_criadas: list[str]


@pytest.fixture
async def amb() -> AsyncIterator[Ambiente]:
    situacoes = SituacaoLojasEmMemoria()
    usuarios, sessoes = MemoriaUsuarios(), MemoriaSessoes()
    perfis = RepositorioPerfisEmMemoria()
    criadas: list[str] = []
    SessaoDeBancoFalsa.commits = 0

    async def criar_loja(nome: str) -> UUID:
        criadas.append(nome)
        loja_id = uuid4()
        usuarios.adicionar_loja(loja_id, nome)
        situacoes.adicionar(loja_id, nome, None, SituacaoAgente.AGUARDANDO_ONBOARDING)
        return loja_id

    app.dependency_overrides[admin_autorizada] = lambda: SessaoAtual(uuid4(), None, "t")
    app.dependency_overrides[get_session] = lambda: SessaoDeBancoFalsa()
    app.dependency_overrides[get_situacao_lojas] = lambda: situacoes
    app.dependency_overrides[get_casos_liberacao] = lambda: CasosLiberacao(
        situacoes, RepositorioOnboardingEmMemoria()
    )
    app.dependency_overrides[get_criar_loja_com_login] = lambda: CriarLojaComLogin(
        criar_loja, usuarios, SenhaSemHash()
    )
    app.dependency_overrides[get_redefinir_senha] = lambda: RedefinirSenha(
        usuarios, SenhaSemHash(), sessoes
    )
    app.dependency_overrides[get_casos_perfil_equipe] = lambda: CasosPerfilEquipe(
        perfis, RelogioParedeSistema()
    )
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as c:
        yield Ambiente(c, situacoes, usuarios, sessoes, perfis, criadas)
    app.dependency_overrides.clear()


def _loja(
    amb: Ambiente,
    situacao: SituacaoAgente,
    email: str | None = "dono@x.com",
    enviado: bool = True,
) -> UUID:
    loja_id = uuid4()
    amb.situacoes.adicionar(
        loja_id, "Loja X", email, situacao, enviado_em=ENVIADO if enviado else None
    )
    return loja_id


# --- criar loja ------------------------------------------------------------------------------


async def test_criar_loja_devolve_201_com_a_senha_provisoria(amb: Ambiente) -> None:
    r = await amb.c.post("/admin/lojas", json={"nome": " Loja Nova ", "email": "Novo@X.com"})
    assert r.status_code == 201
    corpo = r.json()
    assert set(corpo) == {"loja_id", "email", "senha_provisoria"}
    assert corpo["email"] == "novo@x.com" and len(corpo["senha_provisoria"]) >= 16
    usuario = await amb.usuarios.obter_por_email("novo@x.com")
    assert (
        usuario is not None
        and usuario.senha_provisoria
        and str(usuario.loja_id) == (corpo["loja_id"])
    )
    assert amb.lojas_criadas == [" Loja Nova "]  # quem normaliza o nome e o caso de uso real
    assert SessaoDeBancoFalsa.commits == 1


async def test_criar_loja_com_email_existente_409_e_nada_criado(amb: Ambiente) -> None:
    amb.usuarios.adicionar(uuid4(), "dono@x.com", "h")
    r = await amb.c.post("/admin/lojas", json={"nome": "Outra", "email": "dono@x.com"})
    assert r.status_code == 409
    assert r.json()["codigo"] == "email_ja_cadastrado"
    assert amb.lojas_criadas == []
    assert SessaoDeBancoFalsa.commits == 0


@pytest.mark.parametrize(
    "corpo",
    [
        {"nome": "", "email": "a@x.com"},
        {"nome": "   ", "email": "a@x.com"},
        {"nome": "Loja", "email": ""},
        {"nome": "Loja", "email": "sem-arroba"},
        {"email": "a@x.com"},
    ],
)
async def test_criar_loja_dados_invalidos_422(amb: Ambiente, corpo: dict[str, Any]) -> None:
    r = await amb.c.post("/admin/lojas", json=corpo)
    assert r.status_code == 422
    assert amb.lojas_criadas == []


# --- liberar / suspender ---------------------------------------------------------------------


async def test_liberar_loja_com_onboarding_enviado(amb: Ambiente) -> None:
    loja = _loja(amb, SituacaoAgente.AGUARDANDO_LIBERACAO)
    r = await amb.c.post(f"/admin/lojas/{loja}/liberar", json={})
    assert r.status_code == 200 and r.json() == {"situacao": "liberado"}
    assert (await amb.situacoes.obter(loja)) == SituacaoAtual(SituacaoAgente.LIBERADO, ENVIADO)
    assert SessaoDeBancoFalsa.commits == 1


async def test_liberar_sem_corpo_tambem_vale(amb: Ambiente) -> None:
    loja = _loja(amb, SituacaoAgente.AGUARDANDO_LIBERACAO)
    r = await amb.c.post(f"/admin/lojas/{loja}/liberar")
    assert r.status_code == 200 and r.json() == {"situacao": "liberado"}


async def test_liberar_sem_envio_e_sem_forcar_409_sem_envio(amb: Ambiente) -> None:
    loja = _loja(amb, SituacaoAgente.AGUARDANDO_ONBOARDING, enviado=False)
    r = await amb.c.post(f"/admin/lojas/{loja}/liberar", json={"forcar": False})
    assert r.status_code == 409 and r.json()["codigo"] == "sem_envio"
    assert (await amb.situacoes.obter(loja)) == SituacaoAtual(
        SituacaoAgente.AGUARDANDO_ONBOARDING, None
    )
    assert SessaoDeBancoFalsa.commits == 0


async def test_liberar_sem_envio_com_forcar_libera(amb: Ambiente) -> None:
    loja = _loja(amb, SituacaoAgente.AGUARDANDO_ONBOARDING, enviado=False)
    r = await amb.c.post(f"/admin/lojas/{loja}/liberar", json={"forcar": True})
    assert r.status_code == 200 and r.json() == {"situacao": "liberado"}


async def test_liberar_loja_inexistente_404(amb: Ambiente) -> None:
    r = await amb.c.post(f"/admin/lojas/{uuid4()}/liberar", json={})
    assert r.status_code == 404


async def test_suspender_loja_liberada(amb: Ambiente) -> None:
    loja = _loja(amb, SituacaoAgente.LIBERADO)
    r = await amb.c.post(f"/admin/lojas/{loja}/suspender")
    assert r.status_code == 200 and r.json() == {"situacao": "suspenso"}
    assert (await amb.situacoes.obter(loja)) == SituacaoAtual(SituacaoAgente.SUSPENSO, ENVIADO)
    assert SessaoDeBancoFalsa.commits == 1


async def test_suspender_loja_nao_liberada_409_transicao_invalida(amb: Ambiente) -> None:
    loja = _loja(amb, SituacaoAgente.AGUARDANDO_LIBERACAO)
    r = await amb.c.post(f"/admin/lojas/{loja}/suspender")
    assert r.status_code == 409 and r.json()["codigo"] == "transicao_invalida"
    assert SessaoDeBancoFalsa.commits == 0


async def test_suspender_loja_inexistente_404(amb: Ambiente) -> None:
    assert (await amb.c.post(f"/admin/lojas/{uuid4()}/suspender")).status_code == 404


# --- redefinir senha -------------------------------------------------------------------------


async def test_redefinir_senha_devolve_nova_senha_e_encerra_as_sessoes(amb: Ambiente) -> None:
    loja = _loja(amb, SituacaoAgente.LIBERADO)
    dono = amb.usuarios.adicionar(loja, "dono@x.com", "hash:antiga")
    token = await amb.sessoes.criar(dono.id, loja)
    r = await amb.c.post(f"/admin/lojas/{loja}/redefinir-senha")
    assert r.status_code == 200
    corpo = r.json()
    assert set(corpo) == {"email", "senha_provisoria"} and corpo["email"] == "dono@x.com"
    atualizado = await amb.usuarios.obter_por_id(dono.id)
    assert atualizado is not None and atualizado.senha_provisoria
    assert atualizado.senha_hash == f"hash:{corpo['senha_provisoria']}"
    assert await amb.sessoes.obter(token) is None
    assert SessaoDeBancoFalsa.commits == 1


async def test_redefinir_senha_loja_sem_dono_404(amb: Ambiente) -> None:
    loja = _loja(amb, SituacaoAgente.AGUARDANDO_ONBOARDING, email=None)
    assert (await amb.c.post(f"/admin/lojas/{loja}/redefinir-senha")).status_code == 404


async def test_redefinir_senha_loja_inexistente_404(amb: Ambiente) -> None:
    assert (await amb.c.post(f"/admin/lojas/{uuid4()}/redefinir-senha")).status_code == 404


async def test_senha_provisoria_nunca_vai_para_o_log(
    amb: Ambiente, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level("DEBUG")
    loja = _loja(amb, SituacaoAgente.LIBERADO)
    amb.usuarios.adicionar(loja, "dono@x.com", "hash:antiga")
    r = await amb.c.post(f"/admin/lojas/{loja}/redefinir-senha")
    senha = r.json()["senha_provisoria"]
    assert senha not in caplog.text


# --- perfil de atendimento -------------------------------------------------------------------


async def _versao(amb: Ambiente, loja: UUID, situacao: SituacaoPerfil, **campos: Any) -> UUID:
    versao = await amb.perfis.criar_versao(loja, NovaVersao(situacao, RESPOSTAS))
    if campos:
        await amb.perfis.salvar(replace(versao, **campos))
    return versao.id


async def test_ver_perfil_sem_versao(amb: Ambiente) -> None:
    loja = _loja(amb, SituacaoAgente.LIBERADO)
    r = await amb.c.get(f"/admin/lojas/{loja}/perfil")
    assert r.status_code == 200 and r.json() == {"em_analise": None, "vigente_versao": None}


async def test_ver_perfil_em_analise_com_a_falha(amb: Ambiente) -> None:
    loja = _loja(amb, SituacaoAgente.LIBERADO)
    await _versao(amb, loja, SituacaoPerfil.EM_REVISAO, tentativas_teste=2)
    r = await amb.c.get(f"/admin/lojas/{loja}/perfil")
    assert r.status_code == 200
    assert r.json() == {
        "em_analise": {
            "versao": 1,
            "tentativas": 2,
            "falha": "sem resultado (erro do testador)",
            "testado": False,
        },
        "vigente_versao": None,
    }


async def test_ver_perfil_testado_e_com_vigente(amb: Ambiente) -> None:
    loja = _loja(amb, SituacaoAgente.LIBERADO)
    await _versao(amb, loja, SituacaoPerfil.APROVADO)
    await _versao(amb, loja, SituacaoPerfil.EM_REVISAO, teste={"quebrados": [], "completo": True})
    corpo = (await amb.c.get(f"/admin/lojas/{loja}/perfil")).json()
    assert corpo["vigente_versao"] == 1
    assert corpo["em_analise"]["versao"] == 2 and corpo["em_analise"]["testado"] is True


async def test_ver_perfil_loja_inexistente_404(amb: Ambiente) -> None:
    assert (await amb.c.get(f"/admin/lojas/{uuid4()}/perfil")).status_code == 404


async def test_aprovar_perfil_testado(amb: Ambiente) -> None:
    loja = _loja(amb, SituacaoAgente.LIBERADO)
    await _versao(amb, loja, SituacaoPerfil.EM_REVISAO, teste={"quebrados": [], "completo": True})
    r = await amb.c.post(f"/admin/lojas/{loja}/perfil/aprovar", json={})
    assert r.status_code == 200 and r.json() == {"versao": 1, "situacao": "aprovado"}
    assert SessaoDeBancoFalsa.commits == 1


async def test_aprovar_sem_teste_bloqueia_e_com_forcar_passa(amb: Ambiente) -> None:
    loja = _loja(amb, SituacaoAgente.LIBERADO)
    await _versao(amb, loja, SituacaoPerfil.EM_REVISAO)
    r = await amb.c.post(f"/admin/lojas/{loja}/perfil/aprovar", json={"forcar": False})
    assert r.status_code == 409 and r.json()["codigo"] == "aprovacao_bloqueada"
    assert SessaoDeBancoFalsa.commits == 0
    r = await amb.c.post(f"/admin/lojas/{loja}/perfil/aprovar", json={"forcar": True})
    assert r.status_code == 200 and r.json() == {"versao": 1, "situacao": "aprovado"}


async def test_aprovar_com_caso_quebrado_lista_os_casos(amb: Ambiente) -> None:
    loja = _loja(amb, SituacaoAgente.LIBERADO)
    await _versao(amb, loja, SituacaoPerfil.EM_REVISAO, teste={"quebrados": ["caso_7"]})
    r = await amb.c.post(f"/admin/lojas/{loja}/perfil/aprovar", json={})
    assert r.status_code == 409 and r.json()["codigo"] == "aprovacao_bloqueada"
    assert r.json()["casos"] == ["caso_7"]


async def test_aprovar_sem_versao_em_analise_404(amb: Ambiente) -> None:
    loja = _loja(amb, SituacaoAgente.LIBERADO)
    r = await amb.c.post(f"/admin/lojas/{loja}/perfil/aprovar", json={})
    assert r.status_code == 404 and r.json()["codigo"] == "sem_versao_em_analise"


async def test_aprovar_perfil_de_loja_inexistente_404(amb: Ambiente) -> None:
    r = await amb.c.post(f"/admin/lojas/{uuid4()}/perfil/aprovar", json={})
    assert r.status_code == 404


async def test_recusar_perfil_com_motivo(amb: Ambiente) -> None:
    loja = _loja(amb, SituacaoAgente.LIBERADO)
    await _versao(amb, loja, SituacaoPerfil.EM_REVISAO)
    r = await amb.c.post(f"/admin/lojas/{loja}/perfil/recusar", json={"motivo": "Tom agressivo"})
    assert r.status_code == 200 and r.json() == {"versao": 1, "situacao": "recusado"}
    versoes = await amb.perfis.versoes(loja)
    assert versoes[0].motivo_recusa == "Tom agressivo"
    assert SessaoDeBancoFalsa.commits == 1


@pytest.mark.parametrize("motivo", ["", "   ", "x" * 501])
async def test_recusar_com_motivo_invalido_422(amb: Ambiente, motivo: str) -> None:
    loja = _loja(amb, SituacaoAgente.LIBERADO)
    await _versao(amb, loja, SituacaoPerfil.EM_REVISAO)
    r = await amb.c.post(f"/admin/lojas/{loja}/perfil/recusar", json={"motivo": motivo})
    assert r.status_code == 422
    assert (await amb.perfis.versoes(loja))[0].situacao is SituacaoPerfil.EM_REVISAO


async def test_recusar_sem_versao_404(amb: Ambiente) -> None:
    loja = _loja(amb, SituacaoAgente.LIBERADO)
    r = await amb.c.post(f"/admin/lojas/{loja}/perfil/recusar", json={"motivo": "x"})
    assert r.status_code == 404
