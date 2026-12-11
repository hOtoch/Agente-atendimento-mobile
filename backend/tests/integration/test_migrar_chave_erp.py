"""`scripts/migrar_chave_erp.py` contra Postgres real: copia a chave do `.env` para as lojas com
conexao ao ERP, uma vez, sem sobrescrever e sem vazar a chave (spec 025, item 8 do PRD).
"""

from __future__ import annotations

import importlib.util
import sys
from types import ModuleType
from uuid import UUID

import pytest
from cryptography.fernet import Fernet
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.outbound.cripto.fernet import CofreFernet
from app.adapters.outbound.db.config import RepositorioLojasSql
from app.adapters.outbound.db.credencial_erp import RepositorioCredencialErpSql
from app.adapters.outbound.db.models import ConexaoErpRow, CredencialErpRow, UsuarioRow
from app.domain.credencial_erp import CredencialMercadoPhone, TipoCredencial
from tests.unit.scripts.carregar import BACKEND

pytestmark = pytest.mark.integration

MESTRA = Fernet.generate_key().decode()
SEGREDO = "mpk_segredoDaPower123456"
LINK = "https://platform.mercadophone.tech/mcp/platform/?key=mpl_tokenDoLink123456"
PROPRIA = CredencialMercadoPhone(TipoCredencial.CHAVE, "mpk_chaveProprianaoMexer99")


def _carregar() -> ModuleType:
    if "migrar_chave_erp" in sys.modules:
        return sys.modules["migrar_chave_erp"]
    spec = importlib.util.spec_from_file_location(
        "migrar_chave_erp", BACKEND / "scripts" / "migrar_chave_erp.py"
    )
    assert spec is not None and spec.loader is not None
    modulo = importlib.util.module_from_spec(spec)
    sys.modules["migrar_chave_erp"] = modulo
    spec.loader.exec_module(modulo)
    return modulo


migrar = _carregar()


def _ambiente(chave: str | None = SEGREDO, mestra: str | None = MESTRA) -> dict[str, str]:
    saida: dict[str, str] = {}
    if chave is not None:
        saida["MERCADOPHONE_API_KEY"] = chave
    if mestra is not None:
        saida["CHAVE_MESTRA_SEGREDOS"] = mestra
    return saida


async def _loja(session: AsyncSession, nome: str, *, com_conexao: bool) -> UUID:
    loja_id = await RepositorioLojasSql(session).criar(nome)
    if com_conexao:
        session.add(ConexaoErpRow(loja_id=loja_id, system_unit_id=4, ativo=True))
    await session.commit()
    return loja_id


async def _credenciais(session: AsyncSession) -> dict[UUID, str]:
    session.expire_all()
    lojas = (await session.execute(select(CredencialErpRow.loja_id))).scalars().all()
    repo = RepositorioCredencialErpSql(session, CofreFernet(MESTRA))
    achadas: dict[UUID, str] = {}
    for loja_id in lojas:
        credencial = await repo.obter(loja_id)
        assert credencial is not None
        achadas[loja_id] = credencial.valor
    return achadas


def _sem_vazar(capsys: pytest.CaptureFixture[str], *segredos: str) -> str:
    saida = capsys.readouterr()
    texto = saida.out + saida.err
    for segredo in segredos:
        assert segredo not in texto
    return texto


async def test_copia_a_chave_para_as_lojas_com_conexao_e_so_elas(
    db_url: str, session: AsyncSession, capsys: pytest.CaptureFixture[str]
) -> None:
    a = await _loja(session, "Loja A", com_conexao=True)
    b = await _loja(session, "Loja B", com_conexao=True)
    sem_conexao = await _loja(session, "Loja C", com_conexao=False)

    codigo = await migrar.executar([], db_url, ambiente=_ambiente())

    assert codigo == 0
    assert await _credenciais(session) == {a: SEGREDO, b: SEGREDO}
    assert sem_conexao not in await _credenciais(session)
    texto = _sem_vazar(capsys, SEGREDO)
    assert "2 novas, 0 já tinham" in texto


async def test_rodar_de_novo_e_idempotente(
    db_url: str, session: AsyncSession, capsys: pytest.CaptureFixture[str]
) -> None:
    await _loja(session, "Loja A", com_conexao=True)
    await _loja(session, "Loja B", com_conexao=True)
    assert await migrar.executar([], db_url, ambiente=_ambiente()) == 0
    capsys.readouterr()

    assert await migrar.executar([], db_url, ambiente=_ambiente()) == 0

    assert "0 novas, 2 já tinham" in _sem_vazar(capsys, SEGREDO)
    assert len(await _credenciais(session)) == 2


async def test_nao_sobrescreve_a_chave_propria_da_loja(
    db_url: str, session: AsyncSession, capsys: pytest.CaptureFixture[str]
) -> None:
    com_chave = await _loja(session, "Loja A", com_conexao=True)
    nova = await _loja(session, "Loja B", com_conexao=True)
    await RepositorioCredencialErpSql(session, CofreFernet(MESTRA)).salvar(com_chave, PROPRIA)
    await session.commit()

    assert await migrar.executar([], db_url, ambiente=_ambiente()) == 0

    assert await _credenciais(session) == {com_chave: PROPRIA.valor, nova: SEGREDO}
    assert "1 novas, 1 já tinham" in _sem_vazar(capsys, SEGREDO, PROPRIA.valor)


async def test_aceita_o_link_mcp_e_grava_o_token(db_url: str, session: AsyncSession) -> None:
    loja = await _loja(session, "Loja A", com_conexao=True)

    assert await migrar.executar([], db_url, ambiente=_ambiente(LINK)) == 0

    session.expire_all()
    credencial = await RepositorioCredencialErpSql(session, CofreFernet(MESTRA)).obter(loja)
    assert credencial == CredencialMercadoPhone(TipoCredencial.TOKEN_LINK, "mpl_tokenDoLink123456")


async def test_simular_nao_grava_nada(
    db_url: str, session: AsyncSession, capsys: pytest.CaptureFixture[str]
) -> None:
    await _loja(session, "Loja A", com_conexao=True)
    await _loja(session, "Loja B", com_conexao=True)

    assert await migrar.executar(["--simular"], db_url, ambiente=_ambiente()) == 0

    assert await _credenciais(session) == {}
    texto = _sem_vazar(capsys, SEGREDO)
    assert "2 novas, 0 já tinham" in texto
    assert "simul" in texto.lower()


async def test_chave_nao_reconhecida_sai_2_sem_gravar_nem_imprimir(
    db_url: str, session: AsyncSession, capsys: pytest.CaptureFixture[str]
) -> None:
    await _loja(session, "Loja A", com_conexao=True)
    estranha = "chave-que-nao-e-do-mercado-phone"

    codigo = await migrar.executar([], db_url, ambiente=_ambiente(estranha))

    assert codigo == 2
    assert await _credenciais(session) == {}
    _sem_vazar(capsys, estranha)


async def test_sem_a_chave_no_ambiente_sai_2(
    db_url: str, session: AsyncSession, capsys: pytest.CaptureFixture[str]
) -> None:
    await _loja(session, "Loja A", com_conexao=True)

    assert await migrar.executar([], db_url, ambiente=_ambiente(chave=None)) == 2

    assert "MERCADOPHONE_API_KEY" in capsys.readouterr().err
    assert await _credenciais(session) == {}


@pytest.mark.parametrize("mestra", [None, "isto-nao-e-uma-chave-fernet"])
async def test_sem_chave_mestra_sai_2_com_a_orientacao(
    db_url: str, session: AsyncSession, capsys: pytest.CaptureFixture[str], mestra: str | None
) -> None:
    await _loja(session, "Loja A", com_conexao=True)

    codigo = await migrar.executar([], db_url, ambiente=_ambiente(mestra=mestra))

    assert codigo == 2
    texto = _sem_vazar(capsys, SEGREDO)
    assert "gere a chave mestra e ponha no .env antes" in texto
    assert await _credenciais(session) == {}


async def test_sem_lojas_com_conexao_nao_faz_nada(
    db_url: str, session: AsyncSession, capsys: pytest.CaptureFixture[str]
) -> None:
    await _loja(session, "Loja A", com_conexao=False)

    assert await migrar.executar([], db_url, ambiente=_ambiente()) == 0

    assert "0 novas, 0 já tinham" in _sem_vazar(capsys, SEGREDO)


async def test_obter_conta_do_smoke_acha_a_chave_e_a_unidade_da_loja(
    db_url: str, session: AsyncSession
) -> None:
    """A busca por e-mail do smoke (`obter_conta_sql`) contra o banco real."""
    smoke = _carregar_smoke()
    loja = await _loja(session, "Loja A", com_conexao=True)
    session.add(UsuarioRow(loja_id=loja, email="dono@a.com", senha_hash="x"))
    await session.commit()

    sem_chave = await smoke.obter_conta_sql(db_url, MESTRA)("Dono@A.com")
    assert sem_chave is not None
    assert sem_chave.credencial is None and sem_chave.unidade_padrao == 4

    await RepositorioCredencialErpSql(session, CofreFernet(MESTRA)).salvar(loja, PROPRIA)
    await session.commit()
    com_chave = await smoke.obter_conta_sql(db_url, MESTRA)("dono@a.com")
    assert com_chave is not None and com_chave.credencial == PROPRIA

    assert await smoke.obter_conta_sql(db_url, MESTRA)("ninguem@a.com") is None


def _carregar_smoke() -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        "mercadophone_smoke", BACKEND / "scripts" / "mercadophone_smoke.py"
    )
    assert spec is not None and spec.loader is not None
    if "mercadophone_smoke" in sys.modules:
        return sys.modules["mercadophone_smoke"]
    modulo = importlib.util.module_from_spec(spec)
    sys.modules["mercadophone_smoke"] = modulo
    spec.loader.exec_module(modulo)
    return modulo
