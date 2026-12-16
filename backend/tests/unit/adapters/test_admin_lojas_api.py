"""`GET /admin/lojas` traz `erp_atencao` (spec 049): a loja tem algum alerta do cadastro do ERP."""

from __future__ import annotations

from collections.abc import AsyncIterator
from datetime import UTC, datetime
from uuid import uuid4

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
from app.domain.conexao_erp import ConexaoErp
from app.domain.onboarding import SituacaoAgente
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

AGORA = datetime(2026, 12, 15, 12, 0, tzinfo=UTC)


@pytest.fixture
async def client() -> AsyncIterator[httpx.AsyncClient]:
    usuarios, sessoes = MemoriaUsuarios(), MemoriaSessoes()
    situacoes = SituacaoLojasEmMemoria()
    com_alerta, sem_alerta, sem_erp = uuid4(), uuid4(), uuid4()
    situacoes.adicionar(com_alerta, "Alfa", None, SituacaoAgente.LIBERADO)
    situacoes.adicionar(sem_alerta, "Beta", None, SituacaoAgente.LIBERADO)
    situacoes.adicionar(sem_erp, "Gama", None, SituacaoAgente.LIBERADO)
    conexoes = MemoriaConexaoErp()
    for loja in (com_alerta, sem_alerta):
        await conexoes.salvar(ConexaoErp(loja_id=loja, system_unit_id=1, ativo=True))
    await conexoes.registrar_sincronizacao(
        com_alerta, em=AGORA, status="ok", relatorio={"importados": 0}
    )
    await conexoes.registrar_sincronizacao(
        sem_alerta, em=AGORA, status="ok", relatorio={"importados": 50}
    )
    alertas = AlertasCadastro(RepositorioCadastroErpMemoria(), conexoes, RelogioParedeFalso(AGORA))
    app.dependency_overrides[get_sessoes] = lambda: sessoes
    app.dependency_overrides[get_repositorio_usuarios] = lambda: usuarios
    app.dependency_overrides[get_situacao_lojas] = lambda: situacoes
    app.dependency_overrides[get_alertas_cadastro] = lambda: alertas
    app.dependency_overrides[get_casos_perfil_equipe] = lambda: CasosPerfilEquipe(
        RepositorioPerfisEmMemoria(), RelogioParedeSistema()
    )
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as c:
        conta = await GerirAdmins(usuarios, SenhaSemHash(), sessoes).criar("adm@x.com")
        c.cookies.set("sessao", await sessoes.criar(conta.usuario.id, None))
        yield c
    app.dependency_overrides.clear()


async def test_erp_atencao(client: httpx.AsyncClient) -> None:
    r = await client.get("/admin/lojas")

    assert r.status_code == 200, r.text
    por_nome = {loja["nome"]: loja["erp_atencao"] for loja in r.json()}
    assert por_nome == {"Alfa": True, "Beta": False, "Gama": False}
