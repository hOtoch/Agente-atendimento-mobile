"""`scripts/cadastro_erp.py`: comando da equipe sobre os casos de uso do cadastro (sem banco)."""

from __future__ import annotations

import importlib.util
import sys
from datetime import UTC, datetime
from decimal import Decimal
from types import ModuleType
from typing import Any
from uuid import UUID, uuid4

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
)
from app.application.cadastro_erp_memoria import RepositorioCadastroErpMemoria
from app.application.config.memoria import MemoriaConexaoErp, MemoriaEstoqueLocal
from app.application.onboarding.memoria import SituacaoLojasEmMemoria
from app.application.relogio import RelogioParedeFalso
from app.domain.cadastro_erp import (
    ItemCadastro,
    Pendente,
    StatusSugestao,
    SugestaoCadastro,
    TextoVisto,
    VistosErp,
)
from app.domain.cadastro_erp_traducao import traduzir
from app.domain.conexao_erp import ConexaoErp
from app.domain.estoque import Condicao
from app.domain.onboarding import SituacaoAgente
from app.domain.valores import Capacidade, Dinheiro
from tests.unit.scripts.carregar import BACKEND

AGORA = datetime(2026, 12, 15, 12, 0, tzinfo=UTC)


def carregar_script() -> ModuleType:
    if "cadastro_erp_cli" in sys.modules:
        return sys.modules["cadastro_erp_cli"]
    spec = importlib.util.spec_from_file_location(
        "cadastro_erp_cli", BACKEND / "scripts" / "cadastro_erp.py"
    )
    assert spec is not None and spec.loader is not None
    modulo = importlib.util.module_from_spec(spec)
    sys.modules["cadastro_erp_cli"] = modulo
    spec.loader.exec_module(modulo)
    return modulo


script = carregar_script()

VISTOS = VistosErp(
    tipos=(
        TextoVisto("ANDROID", 40, 38, ("GALAXY A07 4G", "MOTO G6", "REDMI 9")),
        TextoVisto("Celular", 5, 5, ("IPHONE 13",)),
    ),
    disponibilidades=(
        TextoVisto("DISPONIVEL.", 30, 30, ("GALAXY A07 4G",)),
        TextoVisto("Disponível para venda", 2, 2, ("IPHONE 13",)),
    ),
)

SUGESTAO_COMPLETA = SugestaoCadastro(
    modelo="Redmi Note 12",
    marca="Xiaomi",
    capacidade=Capacidade("128GB"),
    condicao=Condicao.SEMINOVO,
    cor="Preto",
)


def _item(erp_id: int, **campos: Any) -> ItemCadastro:
    base: dict[str, Any] = {
        "erp_produto_id": erp_id,
        "sku": f"MP-{erp_id}",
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


class Cenario:
    def __init__(self) -> None:
        self.loja: UUID = uuid4()
        self.cadastro = RepositorioCadastroErpMemoria()
        self.estoque = MemoriaEstoqueLocal()
        self.conexoes = MemoriaConexaoErp()
        self.lojas = SituacaoLojasEmMemoria()
        self.lojas.adicionar(self.loja, "Loja X", "dono@x.com", SituacaoAgente.LIBERADO)
        relogio = RelogioParedeFalso(AGORA)
        resolver = ResolverPendente(self.cadastro, self.estoque, relogio)
        self.casos = CasosCadastroErp(
            classificar=ClassificarCadastro(self.cadastro, self.estoque, relogio),
            resolver=resolver,
            corrigir=CorrigirItemImportado(self.cadastro, self.estoque, relogio),
            consultar=ConsultarCadastro(self.cadastro, self.conexoes, relogio),
            voltar=VoltarParaFila(self.cadastro, relogio),
            confirmar_sugestoes=ConfirmarSugestoes(self.cadastro, resolver),
            importados=ListarImportados(self.cadastro, self.estoque),
            alertas=AlertasCadastro(self.cadastro, self.conexoes, relogio),
            conexoes=self.conexoes,
            lojas=self.lojas,
        )

    async def com_conexao(self) -> None:
        await self.conexoes.salvar(ConexaoErp(loja_id=self.loja, system_unit_id=1, ativo=True))

    async def ler(self, *itens: ItemCadastro) -> None:
        regras = await self.cadastro.obter_regras(self.loja)
        pendentes = [t for i in itens if isinstance(t := traduzir(i, regras), Pendente)]
        assert len(pendentes) == len(itens)
        await self.cadastro.registrar_leitura(self.loja, pendentes, VISTOS, em=AGORA)

    async def sugerir(
        self, erp_id: int, sugestao: SugestaoCadastro | None, status: StatusSugestao
    ) -> None:
        guardado = await self.cadastro.obter_pendente(self.loja, erp_id)
        assert guardado is not None
        await self.cadastro.gravar_sugestao(
            self.loja, erp_id, guardado.pendente.assinatura, sugestao, status, em=AGORA
        )

    async def rodar(self, *argv: str, email: str = "dono@x.com") -> int:
        args = script.analisar([*argv, "--email", email])
        codigo: int = await script.rodar(args, self.casos)
        return codigo

    async def skus(self) -> set[str]:
        return {ln.sku for ln in await self.estoque.listar(self.loja)}

    async def fila(self) -> set[int]:
        return {
            g.pendente.item.erp_produto_id for g in await self.cadastro.listar_pendentes(self.loja)
        }


@pytest.fixture
async def c() -> Cenario:
    cenario = Cenario()
    await cenario.com_conexao()
    return cenario


def _android(erp_id: int) -> ItemCadastro:
    return _item(
        erp_id,
        tipo="ANDROID",
        modelo_texto="GALAXY A07 4G",
        marca="Samsung",
        capacidade_texto="128gb",
    )


# --- --ver ---


async def test_ver_mostra_tipos_e_disponibilidades_com_contagem_e_exemplos(
    c: Cenario, capsys: pytest.CaptureFixture[str]
) -> None:
    await c.ler(_android(1))
    codigo = await c.rodar("--ver")
    saida = capsys.readouterr().out
    assert codigo == 0
    assert "ANDROID" in saida and "40" in saida and "38" in saida
    assert "GALAXY A07 4G" in saida and "MOTO G6" in saida
    assert "DISPONIVEL." in saida and "30" in saida
    assert "NÃO CLASSIFICADO" in saida.upper()
    # o tipo que a regra padrao ja conhece aparece como celular
    celular = next(ln for ln in saida.splitlines() if ln.strip().startswith("Celular"))
    assert "celular" in celular.lower()
    assert "tipo_nao_classificado" not in saida  # motivos saem em portugues
    assert "pendentes: 1" in saida.lower()


async def test_ver_sem_leitura_do_erp(c: Cenario, capsys: pytest.CaptureFixture[str]) -> None:
    assert await c.rodar("--ver") == 0
    assert "nenhuma leitura" in capsys.readouterr().out.lower()


async def test_ver_mostra_alertas(c: Cenario, capsys: pytest.CaptureFixture[str]) -> None:
    await c.conexoes.registrar_sincronizacao(
        c.loja, em=AGORA, status="erro", relatorio={"importados": 0}
    )
    assert await c.rodar("--ver") == 0
    assert "não importou nenhum aparelho" in capsys.readouterr().out.lower()


# --- classificar ---


async def test_tipo_celular_repetivel_resolve_a_fila(
    c: Cenario, capsys: pytest.CaptureFixture[str]
) -> None:
    await c.ler(
        _android(1),
        _item(2, tipo="IOS", modelo_texto="IPHONE 13", marca="Apple", capacidade_texto="128gb"),
    )
    codigo = await c.rodar("--tipo-celular", "ANDROID", "--tipo-celular", "IOS")
    assert codigo == 0
    assert await c.skus() == {"MP-1", "MP-2"}
    assert await c.fila() == set()
    regras = await c.cadastro.obter_regras(c.loja)
    assert {"android", "ios"} <= regras.tipos_celular
    assert capsys.readouterr().out.count("entraram no estoque: 1") == 2


async def test_tipo_fora(c: Cenario) -> None:
    await c.ler(_android(1))
    assert await c.rodar("--tipo-fora", "ANDROID") == 0
    assert await c.skus() == set()
    assert await c.fila() == set()
    assert "android" in (await c.cadastro.obter_regras(c.loja)).tipos_fora


async def test_disponivel_e_indisponivel(c: Cenario) -> None:
    await c.ler(
        _item(
            1,
            disponibilidade="DISPONIVEL.",
            modelo_texto="GALAXY A07 4G",
            marca="Samsung",
            capacidade_texto="128gb",
        ),
        _item(
            2,
            disponibilidade="RESERVADO",
            modelo_texto="GALAXY A15",
            marca="Samsung",
            capacidade_texto="128gb",
        ),
    )
    codigo = await c.rodar("--disponivel", "DISPONIVEL.", "--indisponivel", "RESERVADO")
    assert codigo == 0
    assert await c.skus() == {"MP-1"}
    assert await c.fila() == set()
    regras = await c.cadastro.obter_regras(c.loja)
    assert "disponivel." in regras.disponiveis
    assert "reservado" in regras.indisponiveis


# --- pendentes e confirmar ---


async def test_pendentes_lista_com_sugestao_e_status(
    c: Cenario, capsys: pytest.CaptureFixture[str]
) -> None:
    await c.ler(_item(1), _item(2, modelo_texto="OUTRO APARELHO 64GB"))
    await c.sugerir(1, SUGESTAO_COMPLETA, StatusSugestao.SUGERIDA)
    assert await c.rodar("--pendentes") == 0
    saida = capsys.readouterr().out
    assert "MP-1" in saida and "MP-2" in saida
    assert "Redmi Note 12" in saida and "Xiaomi" in saida
    assert "sugerida" in saida.lower()
    assert "sem sugestão" in saida.lower()


async def test_confirmar_aceita_a_sugestao(c: Cenario, capsys: pytest.CaptureFixture[str]) -> None:
    await c.ler(_item(1))
    await c.sugerir(1, SUGESTAO_COMPLETA, StatusSugestao.SUGERIDA)
    assert await c.rodar("--confirmar", "1") == 0
    (linha,) = await c.estoque.listar(c.loja)
    assert linha.sku == "MP-1"
    assert linha.modelo.nome == "Redmi Note 12" and linha.modelo.marca == "Xiaomi"
    assert linha.capacidade == Capacidade("128GB")
    assert await c.fila() == set()
    assert "MP-1" in capsys.readouterr().out


async def test_confirmar_sem_sugestao_recusa(
    c: Cenario, capsys: pytest.CaptureFixture[str]
) -> None:
    await c.ler(_item(1))
    assert await c.rodar("--confirmar", "1") == 2
    assert "sugestão" in capsys.readouterr().err.lower()
    assert await c.skus() == set()
    assert await c.fila() == {1}


async def test_confirmar_sugestao_incompleta_recusa_e_diz_o_que_falta(
    c: Cenario, capsys: pytest.CaptureFixture[str]
) -> None:
    # sem capacidade no cadastro nem na descricao: so a sugestao poderia trazer
    await c.ler(_item(1, modelo_texto="REDMI NOTE 12 4G PRETO"))
    incompleta = SugestaoCadastro("Redmi Note 12", "Xiaomi", None, Condicao.SEMINOVO, "Preto")
    await c.sugerir(1, incompleta, StatusSugestao.SUGERIDA)
    assert await c.rodar("--confirmar", "1") == 2
    assert "capacidade" in capsys.readouterr().err.lower()
    assert await c.skus() == set()


async def test_confirmar_que_ainda_ficaria_pendente_aponta_o_tipo(
    c: Cenario, capsys: pytest.CaptureFixture[str]
) -> None:
    await c.ler(_item(1, tipo="ANDROID"))
    await c.sugerir(1, SUGESTAO_COMPLETA, StatusSugestao.SUGERIDA)
    assert await c.rodar("--confirmar", "1") == 2
    assert "--tipo-celular" in capsys.readouterr().err
    assert await c.skus() == set()


async def test_confirmar_item_que_nao_esta_na_fila(
    c: Cenario, capsys: pytest.CaptureFixture[str]
) -> None:
    assert await c.rodar("--confirmar", "99") == 2
    assert "99" in capsys.readouterr().err


async def test_confirmar_sugestoes_sem_sim_so_lista(
    c: Cenario, capsys: pytest.CaptureFixture[str]
) -> None:
    await c.ler(_item(1), _item(2, modelo_texto="REDMI NOTE 12 4G 256GB AZUL"))
    await c.sugerir(1, SUGESTAO_COMPLETA, StatusSugestao.SUGERIDA)
    assert await c.rodar("--confirmar-sugestoes") == 0
    saida = capsys.readouterr().out
    assert "MP-1" in saida and "Redmi Note 12" in saida
    assert "--sim" in saida
    assert await c.skus() == set()
    assert await c.fila() == {1, 2}


async def test_confirmar_sugestoes_com_sim_confirma_so_as_completas(
    c: Cenario, capsys: pytest.CaptureFixture[str]
) -> None:
    await c.ler(
        _item(1),
        _item(2, modelo_texto="MODELO ESTRANHO 64GB"),
        _item(3, modelo_texto="OUTRO ESTRANHO 32GB"),
    )
    await c.sugerir(1, SUGESTAO_COMPLETA, StatusSugestao.SUGERIDA)
    await c.sugerir(2, SugestaoCadastro("Modelo", None, None, None, None), StatusSugestao.SUGERIDA)
    await c.sugerir(3, None, StatusSugestao.INVALIDA)
    assert await c.rodar("--confirmar-sugestoes", "--sim") == 0
    assert await c.skus() == {"MP-1"}
    assert await c.fila() == {2, 3}
    assert "1" in capsys.readouterr().out


async def test_confirmar_sugestoes_com_sim_nao_repete_o_que_a_regra_ja_resolveu(
    c: Cenario, capsys: pytest.CaptureFixture[str]
) -> None:
    """A 1a confirmacao ensina o modelo e resolve a 2a; a 2a nao vira erro."""
    await c.ler(_item(1), _item(2, modelo_texto="REDMI NOTE 12 4G 256GB AZUL"))
    await c.sugerir(1, SUGESTAO_COMPLETA, StatusSugestao.SUGERIDA)
    await c.sugerir(2, SUGESTAO_COMPLETA, StatusSugestao.SUGERIDA)
    assert await c.rodar("--confirmar-sugestoes", "--sim") == 0
    assert await c.skus() == {"MP-1", "MP-2"}
    assert await c.fila() == set()


async def test_confirmar_sugestoes_pula_quem_precisa_classificar_tipo(
    c: Cenario, capsys: pytest.CaptureFixture[str]
) -> None:
    await c.ler(_item(1, tipo="ANDROID"))
    await c.sugerir(1, SUGESTAO_COMPLETA, StatusSugestao.SUGERIDA)
    assert await c.rodar("--confirmar-sugestoes", "--sim") == 0
    assert await c.skus() == set()
    assert "--tipo-celular" in capsys.readouterr().out


async def test_nao_celular(c: Cenario) -> None:
    await c.ler(_item(1))
    assert await c.rodar("--nao-celular", "1") == 0
    assert await c.fila() == set()
    assert await c.skus() == set()
    assert 1 in (await c.cadastro.obter_regras(c.loja)).ignorados


async def test_nao_celular_item_que_nao_esta_na_fila(c: Cenario) -> None:
    assert await c.rodar("--nao-celular", "99") == 2


# --- loja e uso ---


async def test_email_sem_loja_sai_2(c: Cenario, capsys: pytest.CaptureFixture[str]) -> None:
    assert await c.rodar("--ver", email="ninguem@x.com") == 2
    assert "ninguem@x.com" in capsys.readouterr().err


async def test_loja_sem_conexao_sai_2(capsys: pytest.CaptureFixture[str]) -> None:
    c = Cenario()  # sem conexao
    assert await c.rodar("--tipo-celular", "ANDROID") == 2
    assert "conexão" in capsys.readouterr().err.lower()
    assert (await c.cadastro.obter_regras(c.loja)).tipos_celular == {"celular"}


@pytest.mark.parametrize(
    "argv",
    [
        [],  # nenhuma acao
        ["--email", "a@b.com"],
        ["--ver"],  # sem e-mail
        ["--sim", "--email", "a@b.com", "--ver"],  # --sim so vale com --confirmar-sugestoes
        ["--confirmar", "abc", "--email", "a@b.com"],
    ],
)
def test_uso_invalido_sai_2(argv: list[str]) -> None:
    with pytest.raises(SystemExit) as saida:
        script.analisar(argv)
    assert saida.value.code == 2
