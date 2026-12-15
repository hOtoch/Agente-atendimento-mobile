"""Rotas da chave e do testar da conexao com o ERP (spec 025), com casos de uso em memoria.

Nenhuma rede nem banco: sessao falsa, repositorios em memoria e fontes do ERP falsas.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

import httpx
import pytest

from app.application.cadastro_erp_memoria import RepositorioCadastroErpMemoria
from app.application.config.conexao_erp import ConfigurarConexaoErp, EntradaConexaoErp
from app.application.config.credencial_erp import (
    CofreIndisponivel,
    EstadoCredencial,
    GerenciarCredencialErp,
)
from app.application.config.memoria import (
    MemoriaConexaoErp,
    MemoriaConfigLoja,
    MemoriaEstoqueLocal,
    MemoriaLojas,
    MemoriaVendedores,
)
from app.application.config.vendedores_erp import (
    ImportarVendedoresErp,
    LeitorVendedoresErpNaoConfigurado,
)
from app.application.estoque import EstoqueIndisponivel
from app.application.estoque_erp import (
    ErpChaveRecusada,
    FonteEstoqueErp,
    SincronizarEstoqueErp,
)
from app.application.relogio import RelogioFalso
from app.application.taxas_erp import SincronizarTaxasErp
from app.domain.conexao_erp import UnidadeErp
from app.domain.credencial_erp import CredencialMercadoPhone
from app.domain.taxas_erp import FormaPagamentoErp
from app.infra.dependencias import (
    get_configurar_conexao_erp,
    get_gerenciar_credencial_erp,
    get_importar_vendedores_erp,
    get_leitor_vendedores_erp,
    get_session,
    get_sincronizar_estoque_erp,
)
from app.main import app

LINK = "https://platform.mercadophone.tech/mcp/platform/?key=mpl_abc12345segredo"
SEGREDO = "mpl_abc12345segredo"
CORPO_CONEXAO: dict[str, Any] = {
    "system_unit_id": 1252,
    "filtro_loja": None,
    "ativo": False,
    "intervalo_min": 15,
    "exportar_handoff": False,
}


class SessaoFalsa:
    def __init__(self) -> None:
        self.commits = 0

    async def commit(self) -> None:
        self.commits += 1

    async def rollback(self) -> None:
        return None


class RepoCredencial:
    def __init__(self) -> None:
        self.dados: dict[UUID, CredencialMercadoPhone] = {}
        self.cofre_ok = True

    async def obter(self, loja_id: UUID) -> CredencialMercadoPhone | None:
        return self.dados.get(loja_id)

    async def estado(self, loja_id: UUID) -> EstadoCredencial:
        cred = self.dados.get(loja_id)
        if cred is None:
            return EstadoCredencial(False, None, None)
        return EstadoCredencial(True, cred.tipo, datetime(2026, 12, 11, 15, 0, tzinfo=UTC))

    async def salvar(self, loja_id: UUID, credencial: CredencialMercadoPhone) -> None:
        if not self.cofre_ok:
            raise CofreIndisponivel("sem chave mestra")
        self.dados[loja_id] = credencial

    async def remover(self, loja_id: UUID) -> None:
        self.dados.pop(loja_id, None)


class FonteUnidades:
    def __init__(self, unidades: list[UnidadeErp]) -> None:
        self.unidades = unidades
        self.falha: Exception | None = None

    async def listar_unidades(self) -> list[UnidadeErp]:
        if self.falha is not None:
            raise self.falha
        return self.unidades

    async def ler_unidade(self, system_unit_id: int) -> Any:
        raise NotImplementedError

    async def ler(self, conexao: Any) -> Any:
        raise NotImplementedError

    async def unidade_existe(self, system_unit_id: int) -> bool:
        raise NotImplementedError


class FontesFalsas:
    def __init__(self, fonte: FonteEstoqueErp | None) -> None:
        self.fonte = fonte

    async def para_loja(self, loja_id: UUID) -> FonteEstoqueErp | None:
        return self.fonte


class FonteTaxas:
    def __init__(self) -> None:
        self.formas: list[FormaPagamentoErp] = []
        self.falha: Exception | None = None

    async def ler_formas_pagamento(self, system_unit_id: int) -> list[FormaPagamentoErp]:
        if self.falha is not None:
            raise self.falha
        return self.formas


class FontesTaxasFalsas:
    def __init__(self, fonte: FonteTaxas) -> None:
        self.fonte = fonte

    async def para_loja(self, loja_id: UUID) -> FonteTaxas:
        return self.fonte


@dataclass
class Ambiente:
    client: httpx.AsyncClient
    loja: str
    sessao: SessaoFalsa
    credenciais: RepoCredencial
    fontes: FontesFalsas
    fonte: FonteUnidades
    conexoes: MemoriaConexaoErp
    config: MemoriaConfigLoja
    taxas: FonteTaxas


@pytest.fixture
async def amb() -> AsyncIterator[Ambiente]:
    lojas = MemoriaLojas()
    loja = await lojas.criar("Loja")
    conexoes = MemoriaConexaoErp()
    credenciais = RepoCredencial()
    sessao = SessaoFalsa()
    fonte = FonteUnidades([UnidadeErp(1252, "Loja Centro"), UnidadeErp(1300, "Loja Shopping")])
    fontes = FontesFalsas(fonte)  # type: ignore[arg-type]
    config = MemoriaConfigLoja()
    taxas = FonteTaxas()
    agora = lambda: datetime(2026, 12, 11, tzinfo=UTC)  # noqa: E731
    sincronizador = SincronizarEstoqueErp(
        conexoes,
        MemoriaEstoqueLocal(),
        fontes,
        RepositorioCadastroErpMemoria(),
        relogio=RelogioFalso(),
        agora=agora,
        taxas=SincronizarTaxasErp(conexoes, config, FontesTaxasFalsas(taxas), agora=agora),
    )

    async def _sessao() -> AsyncIterator[SessaoFalsa]:
        yield sessao

    app.dependency_overrides[get_session] = _sessao
    app.dependency_overrides[get_configurar_conexao_erp] = lambda: ConfigurarConexaoErp(
        lojas, conexoes
    )
    app.dependency_overrides[get_gerenciar_credencial_erp] = lambda: GerenciarCredencialErp(
        lojas, credenciais
    )
    app.dependency_overrides[get_sincronizar_estoque_erp] = lambda: sincronizador
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as c:
        yield Ambiente(c, str(loja), sessao, credenciais, fontes, fonte, conexoes, config, taxas)
    app.dependency_overrides.clear()


def _chave(amb: Ambiente) -> str:
    return f"/lojas/{amb.loja}/config/erp/chave"


async def test_put_chave_e_get_nao_devolvem_a_chave(amb: Ambiente) -> None:
    r = await amb.client.put(_chave(amb), json={"chave": f"  {LINK} "})
    assert r.status_code == 200, r.text
    assert r.json() == {"configurada": True, "atualizada_em": "2026-12-11T15:00:00Z"}
    assert amb.sessao.commits == 1

    g = await amb.client.get(f"/lojas/{amb.loja}/config/erp")
    assert g.status_code == 200
    assert g.json()["chave_configurada"] is True
    assert g.json()["chave_atualizada_em"] == "2026-12-11T15:00:00Z"
    for resposta in (r, g):
        assert SEGREDO not in resposta.text
        assert "mpl_" not in resposta.text


async def test_get_sem_chave_mostra_nao_configurada(amb: Ambiente) -> None:
    g = await amb.client.get(f"/lojas/{amb.loja}/config/erp")
    assert g.json()["chave_configurada"] is False
    assert g.json()["chave_atualizada_em"] is None


async def test_put_chave_invalida_422_sem_gravar(amb: Ambiente) -> None:
    r = await amb.client.put(_chave(amb), json={"chave": "minha senha"})
    assert r.status_code == 422
    corpo = r.json()
    assert corpo["codigo"] == "credencial_invalida"
    assert corpo["erros"] == [
        {
            "caminho": "chave",
            "mensagem": "Cole o link MCP ou a chave que o Mercado Phone mostrou",
        }
    ]
    assert amb.credenciais.dados == {}
    assert amb.sessao.commits == 0
    assert "minha senha" not in r.text


async def test_put_chave_sem_cofre_409(amb: Ambiente) -> None:
    amb.credenciais.cofre_ok = False
    r = await amb.client.put(_chave(amb), json={"chave": LINK})
    assert r.status_code == 409
    corpo = r.json()
    assert corpo["codigo"] == "cofre_indisponivel"
    assert corpo["erros"][0]["mensagem"] == (
        "O servidor não está pronto para guardar chaves; fale com a equipe."
    )
    assert amb.credenciais.dados == {}
    assert SEGREDO not in r.text


@pytest.mark.parametrize(
    "corpo", [{"chave": ""}, {"chave": "x" * 2001}, {}, {"chave": LINK, "x": 1}]
)
async def test_put_chave_corpo_fora_do_contrato_422_sem_devolver_o_valor(
    amb: Ambiente, corpo: dict[str, Any]
) -> None:
    r = await amb.client.put(_chave(amb), json=corpo)
    assert r.status_code == 422
    assert SEGREDO not in r.text
    assert "xxxxxxxx" not in r.text
    assert amb.credenciais.dados == {}


async def test_delete_chave_e_idempotente_e_mantem_a_conexao(amb: Ambiente) -> None:
    await amb.client.put(f"/lojas/{amb.loja}/config/erp", json=CORPO_CONEXAO)
    await amb.client.put(_chave(amb), json={"chave": LINK})

    assert (await amb.client.delete(_chave(amb))).status_code == 204
    assert (await amb.client.delete(_chave(amb))).status_code == 204

    g = (await amb.client.get(f"/lojas/{amb.loja}/config/erp")).json()
    assert g["chave_configurada"] is False
    assert g["configurada"] is True and g["system_unit_id"] == 1252


async def test_loja_inexistente_404_nas_rotas_da_chave(amb: Ambiente) -> None:
    outra = "00000000-0000-0000-0000-0000000000aa"
    assert (
        await amb.client.put(f"/lojas/{outra}/config/erp/chave", json={"chave": LINK})
    ).status_code == 404
    assert (await amb.client.delete(f"/lojas/{outra}/config/erp/chave")).status_code == 404


async def test_testar_lista_as_unidades_sem_exigir_a_conexao_salva(amb: Ambiente) -> None:
    r = await amb.client.post(f"/lojas/{amb.loja}/config/erp/testar")
    assert r.status_code == 200, r.text
    corpo = r.json()
    assert corpo["ok"] is True
    assert corpo["codigo"] is None
    assert corpo["unidades"] == [
        {"system_unit_id": 1252, "nome": "Loja Centro"},
        {"system_unit_id": 1300, "nome": "Loja Shopping"},
    ]
    assert corpo["unidade_salva_presente"] is None


async def test_testar_com_unidade_salva_presente_e_ausente(amb: Ambiente) -> None:
    await amb.client.put(f"/lojas/{amb.loja}/config/erp", json=CORPO_CONEXAO)
    ok = (await amb.client.post(f"/lojas/{amb.loja}/config/erp/testar")).json()
    assert (ok["ok"], ok["unidade_salva_presente"]) == (True, True)

    await amb.client.put(
        f"/lojas/{amb.loja}/config/erp", json={**CORPO_CONEXAO, "system_unit_id": 7}
    )
    r = await amb.client.post(f"/lojas/{amb.loja}/config/erp/testar")
    assert r.status_code == 200
    corpo = r.json()
    assert (corpo["ok"], corpo["codigo"], corpo["unidade_salva_presente"]) == (
        False,
        "unidade_ausente",
        False,
    )
    assert len(corpo["unidades"]) == 2


async def test_testar_chave_sem_lojas_erp_fora_e_chave_recusada(amb: Ambiente) -> None:
    url = f"/lojas/{amb.loja}/config/erp/testar"
    amb.fonte.unidades = []
    assert (await amb.client.post(url)).json()["codigo"] == "sem_unidades"

    amb.fonte.falha = EstoqueIndisponivel("timeout")
    r = await amb.client.post(url)
    assert r.status_code == 200
    assert (r.json()["ok"], r.json()["codigo"]) == (False, "erp_indisponivel")

    amb.fonte.falha = ErpChaveRecusada("invalid_key")
    r = await amb.client.post(url)
    assert r.status_code == 200
    assert (r.json()["ok"], r.json()["codigo"]) == (False, "chave_recusada")
    assert "invalid_key" not in r.text


async def test_testar_e_sincronizar_sem_chave_409_sem_chave(amb: Ambiente) -> None:
    amb.fontes.fonte = None
    await amb.client.put(f"/lojas/{amb.loja}/config/erp", json=CORPO_CONEXAO)
    for rota in ("testar", "sincronizar"):
        r = await amb.client.post(f"/lojas/{amb.loja}/config/erp/{rota}")
        assert r.status_code == 409, (rota, r.text)
        corpo = r.json()
        assert corpo["codigo"] == "sem_chave"
        assert corpo["erros"][0]["mensagem"] == "Cole a chave do Mercado Phone em Ajustes."


async def test_sincronizar_sem_conexao_salva_continua_409_de_conexao(amb: Ambiente) -> None:
    r = await amb.client.post(f"/lojas/{amb.loja}/config/erp/sincronizar")
    assert r.status_code == 409
    assert r.json()["erros"][0]["caminho"] == "conexao"


async def test_leitor_de_vendedores_sem_chave_e_o_nulo() -> None:
    async def sem_cliente(loja_id: UUID) -> None:
        return None

    leitor = await get_leitor_vendedores_erp(UUID(int=1), sem_cliente)
    assert isinstance(leitor, LeitorVendedoresErpNaoConfigurado)


async def test_importar_vendedores_sem_chave_409(amb: Ambiente) -> None:
    lojas = MemoriaLojas()
    loja = await lojas.criar("Loja")
    conexoes = MemoriaConexaoErp()
    await ConfigurarConexaoErp(lojas, conexoes).atualizar(loja, EntradaConexaoErp(system_unit_id=4))
    app.dependency_overrides[get_importar_vendedores_erp] = lambda: ImportarVendedoresErp(
        lojas, conexoes, MemoriaVendedores(), LeitorVendedoresErpNaoConfigurado()
    )

    r = await amb.client.post(f"/lojas/{loja}/vendedores/importar-erp")

    assert r.status_code == 409, r.text
    assert r.json()["codigo"] == "sem_chave"
    assert r.json()["erros"][0]["mensagem"] == "Cole a chave do Mercado Phone em Ajustes."


# --- taxas do ERP (spec 038) ------------------------------------------------------------------


def _conexao(amb: Ambiente) -> str:
    return f"/lojas/{amb.loja}/config/erp"


async def test_conexao_nao_configurada_traz_os_padroes_das_taxas(amb: Ambiente) -> None:
    corpo = (await amb.client.get(_conexao(amb))).json()
    assert (corpo["usar_taxas_erp"], corpo["taxas_do_erp"]) == (True, False)


async def test_put_sem_o_campo_nasce_ligado_e_o_get_devolve(amb: Ambiente) -> None:
    r = await amb.client.put(_conexao(amb), json=CORPO_CONEXAO)
    assert r.status_code == 200, r.text
    assert (r.json()["usar_taxas_erp"], r.json()["taxas_do_erp"]) == (True, False)
    g = (await amb.client.get(_conexao(amb))).json()
    assert (g["usar_taxas_erp"], g["taxas_do_erp"]) == (True, False)


async def test_taxas_do_erp_e_so_resposta_e_o_corpo_a_recusa(amb: Ambiente) -> None:
    r = await amb.client.put(_conexao(amb), json={**CORPO_CONEXAO, "taxas_do_erp": True})
    assert r.status_code == 422


async def test_desligar_libera_grade(amb: Ambiente) -> None:
    await amb.client.put(_conexao(amb), json=CORPO_CONEXAO)
    uuid_loja = UUID(amb.loja)
    await amb.conexoes.registrar_taxas(
        uuid_loja, do_erp=True, em=datetime(2026, 12, 15, tzinfo=UTC), avisos=[]
    )
    assert (await amb.client.get(_conexao(amb))).json()["taxas_do_erp"] is True

    r = await amb.client.put(_conexao(amb), json={**CORPO_CONEXAO, "usar_taxas_erp": False})

    assert r.status_code == 200, r.text
    assert (r.json()["usar_taxas_erp"], r.json()["taxas_do_erp"]) == (False, False)
    # a grade volta a aceitar edicao: a conexao ja nao diz que a tabela e do ERP
    atual = await amb.conexoes.obter(uuid_loja)
    assert atual is not None and atual.taxas_do_erp is False


async def test_put_sem_o_campo_mantem_a_opcao_desligada(amb: Ambiente) -> None:
    await amb.client.put(_conexao(amb), json={**CORPO_CONEXAO, "usar_taxas_erp": False})
    r = await amb.client.put(_conexao(amb), json={**CORPO_CONEXAO, "intervalo_min": 30})
    assert r.json()["usar_taxas_erp"] is False  # nao religa sem querer


async def test_religar_a_opcao(amb: Ambiente) -> None:
    await amb.client.put(_conexao(amb), json={**CORPO_CONEXAO, "usar_taxas_erp": False})
    r = await amb.client.put(_conexao(amb), json={**CORPO_CONEXAO, "usar_taxas_erp": True})
    assert r.json()["usar_taxas_erp"] is True


async def test_sincronizar_devolve_o_resultado_das_taxas_no_relatorio(amb: Ambiente) -> None:
    await amb.client.put(_conexao(amb), json=CORPO_CONEXAO)
    amb.taxas.falha = RuntimeError("Mercado Phone respondeu HTTP 503")

    r = await amb.client.post(f"{_conexao(amb)}/sincronizar")

    assert r.status_code == 200, r.text
    assert r.json()["ultimo_relatorio"]["taxas"] == {
        "status": "erro",
        "avisos": ["Não foi possível ler as taxas do ERP: Mercado Phone respondeu HTTP 503"],
    }
