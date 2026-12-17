"""Rotas do cadastro do ERP da loja (spec 049, T2) com casos de uso em memoria.

Nenhuma rede nem banco: repositorios em memoria, relogio falso e a dependencia de casos
sobrescrita. A autorizacao (admin altera, outra loja 403) esta em `test_rotas_protegidas.py`.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4

import httpx
import pytest

from app.application.cadastro_erp import (
    AlertasCadastro,
    CasosCadastroErp,
    ClassificarCadastro,
    ConfirmarSugestoes,
    ConsultarCadastro,
    CorrigirItemImportado,
    ListarImportados,
    ResolverPendente,
    VoltarParaFila,
    linha_do_aparelho,
)
from app.application.cadastro_erp_memoria import RepositorioCadastroErpMemoria
from app.application.config.memoria import MemoriaConexaoErp, MemoriaEstoqueLocal
from app.application.onboarding.memoria import SituacaoLojasEmMemoria
from app.application.relogio import RelogioParedeFalso
from app.domain.cadastro_erp import (
    AparelhoTraduzido,
    ImportadoVisto,
    ItemCadastro,
    Pendente,
    StatusSugestao,
    SugestaoCadastro,
    TextoVisto,
    VistosErp,
)
from app.domain.cadastro_erp_traducao import assinatura, chave_modelo_do_item, traduzir
from app.domain.conexao_erp import ConexaoErp
from app.domain.estoque import Condicao
from app.domain.valores import Capacidade, Dinheiro
from app.infra.dependencias import get_casos_cadastro_erp
from app.main import app

AGORA = datetime(2026, 12, 15, 12, 0, tzinfo=UTC)


def _item(**campos: Any) -> ItemCadastro:
    base: dict[str, Any] = {
        "erp_produto_id": 1,
        "sku": "MP-1",
        "tipo": "Celular",
        "acessorio": False,
        "peca": False,
        "servico": False,
        "disponibilidade": "Disponível para venda",
        "quantidade": 1,
        "preco": Dinheiro.de(Decimal("1500")),
        "modelo_texto": "REDMI NOTE 12 4G 128GB PRETO",
        "descricao": None,
        "marca": None,
        "estado_texto": "SEMINOVO",
        "estado_id": None,
        "capacidade_texto": None,
        "capacidade_id": None,
        "cor_texto": None,
        "bateria_pct": 88,
        "tem_imei": True,
    }
    base.update(campos)
    return ItemCadastro(**base)


def _importado(erp_id: int, **campos: Any) -> ItemCadastro:
    base: dict[str, Any] = {
        "erp_produto_id": erp_id,
        "sku": f"MP-{erp_id}",
        "modelo_texto": "GALAXY A07 4G",
        "marca": "Samsung",
        "capacidade_texto": "128gb",
        "cor_texto": "Preto",
    }
    return _item(**(base | campos))


@dataclass
class Ambiente:
    client: httpx.AsyncClient
    loja: UUID
    cadastro: RepositorioCadastroErpMemoria
    estoque: MemoriaEstoqueLocal
    conexoes: MemoriaConexaoErp
    relogio: RelogioParedeFalso
    commits: list[int]

    @property
    def base(self) -> str:
        return f"/lojas/{self.loja}/cadastro-erp"

    async def conectar(self) -> None:
        await self.conexoes.salvar(ConexaoErp(loja_id=self.loja, system_unit_id=1, ativo=True))

    async def ler(self, *itens: ItemCadastro, vistos: VistosErp | None = None) -> None:
        """Simula a sincronizacao: itens pendentes (com as regras da loja) viram a fila."""
        regras = await self.cadastro.obter_regras(self.loja)
        pendentes = [t for i in itens if isinstance(t := traduzir(i, regras), Pendente)]
        assert len(pendentes) == len(itens)
        vistos = vistos or VistosErp(tipos=(), disponibilidades=())
        await self.cadastro.registrar_leitura(self.loja, pendentes, vistos, em=AGORA)

    async def importar(self, *itens: ItemCadastro) -> None:
        regras = await self.cadastro.obter_regras(self.loja)
        linhas = []
        importados: dict[int, ImportadoVisto] = {}
        for i in itens:
            t = traduzir(i, regras)
            assert isinstance(t, AparelhoTraduzido)
            linhas.append(linha_do_aparelho(t))
            importados[i.erp_produto_id] = ImportadoVisto(assinatura(i), chave_modelo_do_item(i))
        await self.estoque.substituir(self.loja, linhas)
        vistos = VistosErp(tipos=(), disponibilidades=(), importados=importados)
        await self.cadastro.registrar_leitura(self.loja, [], vistos, em=AGORA)

    async def sugerir(self, erp_id: int, sugestao: SugestaoCadastro) -> None:
        guardado = await self.cadastro.obter_pendente(self.loja, erp_id)
        assert guardado is not None
        await self.cadastro.gravar_sugestao(
            self.loja,
            erp_id,
            guardado.pendente.assinatura,
            sugestao,
            StatusSugestao.SUGERIDA,
            em=AGORA,
        )


@pytest.fixture
async def amb() -> AsyncIterator[Ambiente]:
    loja = uuid4()
    cadastro = RepositorioCadastroErpMemoria()
    estoque = MemoriaEstoqueLocal()
    conexoes = MemoriaConexaoErp()
    relogio = RelogioParedeFalso(AGORA)
    commits: list[int] = []

    async def commit() -> None:
        commits.append(1)

    resolver = ResolverPendente(cadastro, estoque, relogio, commit=commit)
    casos = CasosCadastroErp(
        classificar=ClassificarCadastro(cadastro, estoque, relogio, commit=commit),
        resolver=resolver,
        corrigir=CorrigirItemImportado(cadastro, estoque, relogio, commit=commit),
        consultar=ConsultarCadastro(cadastro, conexoes, relogio),
        voltar=VoltarParaFila(cadastro, relogio, commit=commit),
        confirmar_sugestoes=ConfirmarSugestoes(cadastro, resolver),
        importados=ListarImportados(cadastro, estoque),
        alertas=AlertasCadastro(cadastro, conexoes, relogio),
        conexoes=conexoes,
        lojas=SituacaoLojasEmMemoria(),
    )
    app.dependency_overrides[get_casos_cadastro_erp] = lambda: casos
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as c:
        yield Ambiente(c, loja, cadastro, estoque, conexoes, relogio, commits)
    app.dependency_overrides.clear()


CONFIRMACAO: dict[str, Any] = {
    "modelo": "Redmi Note 12",
    "marca": "Xiaomi",
    "capacidade_gb": 128,
    "condicao": "seminovo",
    "cor": "Preto",
}


# --- Resumo ---


async def test_sem_conexao_409(amb: Ambiente) -> None:
    r = await amb.client.get(amb.base)
    assert r.status_code == 409
    assert r.json()["codigo"] == "sem_conexao_erp"
    c = await amb.client.post(
        f"{amb.base}/classificar", json={"campo": "tipo", "texto": "ANDROID", "valor": True}
    )
    assert c.status_code == 409 and c.json()["codigo"] == "sem_conexao_erp"


async def test_resumo_traz_pendentes_com_sugestao(amb: Ambiente) -> None:
    await amb.conectar()
    await amb.conexoes.registrar_sincronizacao(
        amb.loja, em=AGORA, status="ok", relatorio={"importados": 5}
    )
    await amb.ler(
        _item(descricao="REDMI NOTE 12 IMEI 123456789012345", modelo_texto=None),
        _item(erp_produto_id=2, sku="MP-2", modelo_texto="POCO X5 256GB AZUL"),
    )
    await amb.sugerir(
        1,
        SugestaoCadastro("Redmi Note 12", "Xiaomi", Capacidade("128GB"), Condicao.SEMINOVO, None),
    )
    await amb.sugerir(2, SugestaoCadastro("Poco X5", "Xiaomi", Capacidade("256GB"), None, None))

    r = await amb.client.get(amb.base)

    assert r.status_code == 200, r.text
    corpo = r.json()
    assert corpo["ultimo_status"] == "ok"
    assert corpo["ultima_sincronizacao_em"] is not None
    p1, p2 = corpo["pendentes"]
    assert p1["erp_produto_id"] == 1 and p1["sku"] == "MP-1"
    assert "123456789012345" not in p1["descricao"]  # sem IMEI
    assert p1["tipo"] == "Celular" and p1["quantidade"] == 1
    assert Decimal(p1["preco"]) == Decimal("1500")
    assert p1["motivos"] == ["modelo_incerto", "capacidade_incerta", "modelo_com_imei"]
    assert p1["status_sugestao"] == "sugerida"
    assert p1["sugestao"] == {
        "modelo": "Redmi Note 12",
        "marca": "Xiaomi",
        "capacidade_gb": 128,
        "condicao": "seminovo",
        "cor": None,
    }
    assert p1["sugestao_completa"] is True
    assert p2["sugestao_completa"] is False  # falta a condicao
    assert p1["criado_em"] is not None
    assert set(p1["parcial"]) == {"modelo", "marca", "capacidade_gb", "condicao", "cor"}
    assert corpo["alertas"] == []
    assert corpo["capacidades_gb"] == [8, 16, 32, 64, 128, 256, 512, 1024, 2048]
    assert "Samsung" in corpo["marcas"] and corpo["marcas"] == sorted(
        corpo["marcas"], key=str.casefold
    )
    assert corpo["vistos"] == {"tipos": [], "disponibilidades": []}


async def test_resumo_regras_vistos_marcas_e_modelos(amb: Ambiente) -> None:
    await amb.conectar()
    await amb.importar(_importado(7), _importado(8, modelo_texto="MOTO G54", marca="Motorola"))
    for decisao in (
        {"campo": "tipo", "texto": "Celular", "valor": True},
        {"campo": "tipo", "texto": "ACESSORIO", "valor": False},
        {"campo": "disponibilidade", "texto": "Em estoque", "valor": True},
        {"campo": "disponibilidade", "texto": "Reservado", "valor": False},
    ):
        assert (await amb.client.post(f"{amb.base}/classificar", json=decisao)).status_code == 200
    visto = TextoVisto
    vistos = VistosErp(
        tipos=(
            visto("Celular", 10, 10, ("A",)),
            visto("ANDROID", 3, 3, ("B",)),
            visto("ACESSORIO", 2, 0, ()),
        ),
        disponibilidades=(
            visto("Em estoque", 4, 4, ()),
            visto("Reservado", 1, 1, ()),
            visto("Quebrado", 1, 1, ()),
        ),
    )
    await amb.cadastro.registrar_leitura(amb.loja, [], vistos, em=AGORA)
    await amb.ler(_item(erp_produto_id=9, sku="MP-9"), vistos=vistos)
    await amb.client.post(f"{amb.base}/pendentes/9/nao-celular")

    corpo = (await amb.client.get(amb.base)).json()

    assert corpo["regras"]["tipos_celular"] == ["celular"]
    assert corpo["regras"]["tipos_fora"] == ["acessorio"]
    assert corpo["regras"]["disponiveis"] == ["disponivel para venda", "em estoque"]
    assert corpo["regras"]["indisponiveis"] == ["reservado"]
    assert corpo["regras"]["ignorados"] == [
        {"erp_produto_id": 9, "descricao": "REDMI NOTE 12 4G 128GB PRETO"}
    ]
    situacao_tipos = {t["texto"]: t["situacao"] for t in corpo["vistos"]["tipos"]}
    assert situacao_tipos == {
        "Celular": "celular",
        "ANDROID": "nao_classificado",
        "ACESSORIO": "fora",
    }
    situacao_disp = {t["texto"]: t["situacao"] for t in corpo["vistos"]["disponibilidades"]}
    assert situacao_disp == {
        "Em estoque": "a_venda",
        "Reservado": "fora_de_venda",
        "Quebrado": "nao_classificado",
    }
    primeiro = corpo["vistos"]["tipos"][0]
    assert primeiro["quantidade"] == 10 and primeiro["parecem_celular"] == 10
    assert primeiro["exemplos"] == ["A"]
    assert "Motorola" in corpo["marcas"] and "Samsung" in corpo["marcas"]
    assert corpo["marcas"].count("Samsung") == 1
    assert corpo["modelos_conhecidos"] == sorted(corpo["modelos_conhecidos"], key=str.casefold)
    assert len(corpo["modelos_conhecidos"]) == 2 and "Moto G54" in corpo["modelos_conhecidos"]


async def test_alertas(amb: Ambiente) -> None:
    sem = await amb.client.get(f"{amb.base}/alertas")
    assert sem.status_code == 200
    assert sem.json() == {"alertas": [], "pendentes": 0}  # sem conexao

    await amb.conectar()
    await amb.conexoes.registrar_sincronizacao(
        amb.loja, em=AGORA, status="erro", relatorio={"importados": 0, "queda_forte": True}
    )
    await amb.ler(_item())
    amb.relogio.definir(AGORA + timedelta(hours=25))

    r = await amb.client.get(f"{amb.base}/alertas")

    assert r.json() == {
        "alertas": ["nada_importado", "pendentes_antigos", "queda_forte"],
        "pendentes": 1,
    }
    resumo = (await amb.client.get(amb.base)).json()
    assert resumo["alertas"] == ["nada_importado", "pendentes_antigos", "queda_forte"]


# --- Classificar ---


async def test_classificar(amb: Ambiente) -> None:
    await amb.conectar()
    await amb.ler(
        _item(tipo="ANDROID"),
        _item(erp_produto_id=2, sku="MP-2", tipo="ANDROID", modelo_texto="POCO X5 256GB AZUL"),
    )
    await amb.sugerir(2, SugestaoCadastro("Poco X5", "Xiaomi", Capacidade("256GB"), None, None))

    r = await amb.client.post(
        f"{amb.base}/classificar", json={"campo": "tipo", "texto": "ANDROID", "valor": True}
    )

    assert r.status_code == 200, r.text
    assert set(r.json()) == {"entraram", "descartados", "pendentes"}
    assert r.json()["pendentes"] == 2  # tipo resolvido, mas modelo/marca ainda incertos
    assert amb.commits
    regras = await amb.cadastro.obter_regras(amb.loja)
    assert "android" in regras.tipos_celular

    r = await amb.client.post(
        f"{amb.base}/classificar",
        json={"campo": "disponibilidade", "texto": "Reservado", "valor": False},
    )
    assert r.status_code == 200
    assert "reservado" in (await amb.cadastro.obter_regras(amb.loja)).indisponiveis


@pytest.mark.parametrize(
    "corpo",
    [
        {"campo": "outro", "texto": "x", "valor": True},
        {"campo": "tipo", "texto": "", "valor": True},
        {"campo": "tipo", "texto": "x"},
    ],
)
async def test_classificar_corpo_invalido_422(amb: Ambiente, corpo: dict[str, Any]) -> None:
    await amb.conectar()
    r = await amb.client.post(f"{amb.base}/classificar", json=corpo)
    assert r.status_code == 422


# --- Confirmar / nao e celular ---


async def test_confirmar_entra_no_estoque(amb: Ambiente) -> None:
    await amb.conectar()
    await amb.ler(_item())

    r = await amb.client.post(f"{amb.base}/pendentes/1/confirmar", json=CONFIRMACAO)

    assert r.status_code == 200, r.text
    assert r.json() == {"entraram": 1, "descartados": 0, "pendentes": 0}
    assert {linha.sku for linha in await amb.estoque.listar(amb.loja)} == {"MP-1"}
    assert (await amb.client.get(amb.base)).json()["pendentes"] == []


async def test_confirmar_pendente_que_nao_esta_mais_na_fila_409(amb: Ambiente) -> None:
    await amb.conectar()
    r = await amb.client.post(f"{amb.base}/pendentes/99/confirmar", json=CONFIRMACAO)
    assert r.status_code == 409
    assert r.json()["codigo"] == "ja_resolvido"
    n = await amb.client.post(f"{amb.base}/pendentes/99/nao-celular")
    assert n.status_code == 409 and n.json()["codigo"] == "ja_resolvido"


async def test_confirmacao_incompleta_422(amb: Ambiente) -> None:
    """Confirmar nao resolve o tipo: o item continua pendente e a tela recebe os motivos."""
    await amb.conectar()
    await amb.ler(_item(tipo="ANDROID"))

    r = await amb.client.post(f"{amb.base}/pendentes/1/confirmar", json=CONFIRMACAO)

    assert r.status_code == 422, r.text
    corpo = r.json()
    assert corpo["codigo"] == "confirmacao_incompleta"
    assert corpo["motivos"] == ["tipo_nao_classificado"]
    assert corpo["erros"]
    assert await amb.estoque.listar(amb.loja) == []


@pytest.mark.parametrize(
    "mudanca",
    [
        {"modelo": ""},
        {"marca": ""},
        {"capacidade_gb": 0},
        {"condicao": "usado"},
        {"extra": 1},
    ],
)
async def test_confirmar_corpo_invalido_422(amb: Ambiente, mudanca: dict[str, Any]) -> None:
    await amb.conectar()
    await amb.ler(_item())
    r = await amb.client.post(f"{amb.base}/pendentes/1/confirmar", json={**CONFIRMACAO, **mudanca})
    assert r.status_code == 422
    assert len(await amb.cadastro.listar_pendentes(amb.loja)) == 1


async def test_nao_celular_tira_da_fila_e_aparece_nos_ignorados(amb: Ambiente) -> None:
    await amb.conectar()
    await amb.ler(_item())

    r = await amb.client.post(f"{amb.base}/pendentes/1/nao-celular")

    assert r.status_code == 200
    assert r.json()["descartados"] == 1
    corpo = (await amb.client.get(amb.base)).json()
    assert corpo["pendentes"] == []
    assert [i["erp_produto_id"] for i in corpo["regras"]["ignorados"]] == [1]


async def test_confirmar_sugestoes_so_as_completas(amb: Ambiente) -> None:
    await amb.conectar()
    await amb.ler(
        _item(),
        _item(erp_produto_id=2, sku="MP-2", modelo_texto="POCO X5 256GB AZUL"),
        _item(erp_produto_id=3, sku="MP-3", modelo_texto="MOTO G54 128GB"),
    )
    await amb.sugerir(
        1,
        SugestaoCadastro("Redmi Note 12", "Xiaomi", Capacidade("128GB"), Condicao.SEMINOVO, None),
    )
    await amb.sugerir(2, SugestaoCadastro("Poco X5", "Xiaomi", Capacidade("256GB"), None, None))

    r = await amb.client.post(
        f"{amb.base}/pendentes/confirmar-sugestoes", json={"erp_ids": [1, 2, 3, 99]}
    )

    assert r.status_code == 200, r.text
    assert r.json() == {"entraram": 1, "ignorados": [2, 3, 99]}
    assert {linha.sku for linha in await amb.estoque.listar(amb.loja)} == {"MP-1"}


# --- Voltar para a fila ---


async def test_voltar_para_a_fila(amb: Ambiente) -> None:
    await amb.conectar()
    await amb.ler(_item())
    await amb.client.post(f"{amb.base}/pendentes/1/nao-celular")

    r = await amb.client.post(f"{amb.base}/ignorados/1/voltar")

    assert r.status_code == 204 and r.content == b""
    regras = await amb.cadastro.obter_regras(amb.loja)
    assert 1 not in regras.ignorados


async def test_voltar_de_quem_nao_estava_ignorado_404(amb: Ambiente) -> None:
    r = await amb.client.post(f"{amb.base}/ignorados/5/voltar")
    assert r.status_code == 404
    assert r.json()["codigo"] == "nao_ignorado"


# --- Importados ---


async def test_lista_importados_com_busca(amb: Ambiente) -> None:
    await amb.importar(_importado(7), _importado(8, modelo_texto="MOTO G54", marca="Motorola"))

    todos = await amb.client.get(f"{amb.base}/importados")
    assert todos.status_code == 200
    assert [i["sku"] for i in todos.json()] == ["MP-8", "MP-7"]  # Motorola antes de Samsung
    item = todos.json()[1]
    assert set(item) == {
        "sku",
        "erp_produto_id",
        "modelo",
        "marca",
        "capacidade_gb",
        "cor",
        "condicao",
        "preco_pix",
        "quantidade",
        "bateria_pct",
        "corrigido",
    }
    assert item["capacidade_gb"] == 128 and item["corrigido"] is False
    assert Decimal(item["preco_pix"]) == Decimal("1500")

    busca = await amb.client.get(f"{amb.base}/importados", params={"busca": "moto"})
    assert [i["sku"] for i in busca.json()] == ["MP-8"]


async def test_put_importado_corrige(amb: Ambiente) -> None:
    await amb.importar(_importado(7))

    r = await amb.client.put(
        f"{amb.base}/importados/MP-7",
        json={"modelo": "Galaxy A07", "marca": "Samsung", "condicao": "novo"},
    )

    assert r.status_code == 200, r.text
    corpo = r.json()
    assert corpo["sku"] == "MP-7" and corpo["modelo"] == "Galaxy A07"
    assert corpo["condicao"] == "novo" and corpo["corrigido"] is True
    assert amb.commits


async def test_put_importado_recusa_preco(amb: Ambiente) -> None:
    await amb.importar(_importado(7))
    for extra in ({"preco_pix": 1}, {"quantidade": 5}, {"modelo": "X", "preco": 3}):
        r = await amb.client.put(f"{amb.base}/importados/MP-7", json=extra)
        assert r.status_code == 422, extra
    r = await amb.client.get(f"{amb.base}/importados")
    assert Decimal(r.json()[0]["preco_pix"]) == Decimal("1500")
    assert r.json()[0]["corrigido"] is False


async def test_put_importado_vazio_422(amb: Ambiente) -> None:
    await amb.importar(_importado(7))
    r = await amb.client.put(f"{amb.base}/importados/MP-7", json={})
    assert r.status_code == 422


async def test_put_importado_que_nao_e_do_erp_404(amb: Ambiente) -> None:
    r = await amb.client.put(f"{amb.base}/importados/NAO-EXISTE", json={"cor": "Azul"})
    assert r.status_code == 404
    assert r.json()["codigo"] == "item_nao_importado"
