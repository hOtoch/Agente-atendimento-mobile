"""Casos de uso do cadastro do ERP (spec 042, T7): classificar, confirmar, corrigir e consultar.

Repositorios em memoria (cadastro, estoque e conexao); nenhuma rede nem banco.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4

import pytest

from app.application.cadastro_erp import (
    ClassificarCadastro,
    ConfirmacaoIncompleta,
    ConsultarCadastro,
    CorrigirItemImportado,
    ItemNaoImportado,
    LojaSemConexaoErp,
    PendenteJaResolvido,
    ResolverPendente,
)
from app.application.cadastro_erp_memoria import RepositorioCadastroErpMemoria
from app.application.config.memoria import MemoriaConexaoErp, MemoriaEstoqueLocal
from app.application.config.modelos import LinhaEstoqueLocal
from app.application.relogio import RelogioParedeFalso
from app.domain.cadastro_erp import (
    AlertaErp,
    ClassificarDisponibilidade,
    ClassificarTipo,
    Confirmar,
    CorrecaoItem,
    ItemCadastro,
    MotivoPendencia,
    NaoECelular,
    Pendente,
    RegrasCadastroErp,
    VistosErp,
)
from app.domain.cadastro_erp_traducao import traduzir
from app.domain.conexao_erp import ConexaoErp
from app.domain.estoque import Condicao
from app.domain.valores import Capacidade, Dinheiro, ModeloAparelho

AGORA = datetime(2026, 12, 15, 12, 0, tzinfo=UTC)
VAZIO = VistosErp(tipos=(), disponibilidades=())


def _item(**campos: Any) -> ItemCadastro:
    """Item de uma loja que cadastra do jeito 'certo'; cada teste muda o que precisa."""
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


def _redmi(erp_id: int, texto: str) -> ItemCadastro:
    return _item(erp_produto_id=erp_id, sku=f"MP-{erp_id}", modelo_texto=texto)


class Cenario:
    def __init__(self) -> None:
        self.loja: UUID = uuid4()
        self.cadastro = RepositorioCadastroErpMemoria()
        self.estoque = MemoriaEstoqueLocal()
        self.conexoes = MemoriaConexaoErp()
        self.relogio = RelogioParedeFalso(AGORA)
        self.commits = 0
        self.classificar = ClassificarCadastro(
            self.cadastro, self.estoque, self.relogio, commit=self._commit
        )
        self.resolver = ResolverPendente(
            self.cadastro, self.estoque, self.relogio, commit=self._commit
        )
        self.corrigir = CorrigirItemImportado(
            self.cadastro, self.estoque, self.relogio, commit=self._commit
        )
        self.consultar = ConsultarCadastro(self.cadastro, self.conexoes, self.relogio)

    async def _commit(self) -> None:
        self.commits += 1

    async def ler(self, *itens: ItemCadastro, regras: RegrasCadastroErp | None = None) -> None:
        """Simula uma sincronizacao: traduz com as regras da loja e guarda a fila."""
        regras = regras or await self.cadastro.obter_regras(self.loja)
        pendentes = [t for i in itens if isinstance(t := traduzir(i, regras), Pendente)]
        assert len(pendentes) == len(itens), "o cenario so guarda itens pendentes"
        await self.cadastro.registrar_leitura(self.loja, pendentes, VAZIO, em=AGORA)

    async def skus_no_estoque(self) -> set[str]:
        return {linha.sku for linha in await self.estoque.listar(self.loja)}

    async def ids_na_fila(self) -> set[int]:
        return {
            g.pendente.item.erp_produto_id for g in await self.cadastro.listar_pendentes(self.loja)
        }


@pytest.fixture
def c() -> Cenario:
    return Cenario()


def _confirmar(erp_id: int, **campos: Any) -> Confirmar:
    base: dict[str, Any] = {
        "erp_produto_id": erp_id,
        "modelo": "Redmi Note 12",
        "marca": "Xiaomi",
        "capacidade": Capacidade("128GB"),
        "condicao": Condicao.SEMINOVO,
        "cor": "Preto",
    }
    base.update(campos)
    return Confirmar(**base)


# --- Confirmar / nao e celular ---


async def test_confirmar_entra_no_estoque(c: Cenario) -> None:
    await c.ler(_redmi(1, "REDMI NOTE 12 4G 128GB PRETO"))
    guardado = await c.cadastro.obter_pendente(c.loja, 1)
    assert guardado is not None
    assert guardado.pendente.motivos == (MotivoPendencia.MODELO_INCERTO,)

    resultado = await c.resolver.executar(c.loja, 1, _confirmar(1))

    linhas = await c.estoque.listar(c.loja)
    assert [(ln.sku, ln.erp_produto_id) for ln in linhas] == [("MP-1", 1)]
    assert linhas[0].modelo == ModeloAparelho.de("Redmi Note 12", "Xiaomi")
    assert linhas[0].capacidade == Capacidade("128GB")
    assert linhas[0].condicao is Condicao.SEMINOVO
    assert linhas[0].preco_pix == Dinheiro.de(Decimal("1500"))
    assert linhas[0].quantidade == 1
    assert await c.ids_na_fila() == set()
    assert resultado.entraram == 1
    assert c.commits == 1


async def test_regra_vale_para_proximo_do_mesmo_modelo(c: Cenario) -> None:
    """Outro IMEI/cor/capacidade do mesmo modelo entra sozinho na re-traducao da fila."""
    await c.ler(
        _redmi(1, "REDMI NOTE 12 4G 128GB PRETO"),
        _redmi(2, "REDMI NOTE 12 4G 256GB AZUL"),
        _redmi(3, "REDMI NOTE 12 4G 64GB VERDE"),
    )

    resultado = await c.resolver.executar(c.loja, 1, _confirmar(1))

    linhas = {ln.sku: ln for ln in await c.estoque.listar(c.loja)}
    assert set(linhas) == {"MP-1", "MP-2", "MP-3"}
    assert linhas["MP-2"].capacidade == Capacidade("256GB")
    assert linhas["MP-3"].capacidade == Capacidade("64GB")
    assert linhas["MP-2"].modelo == ModeloAparelho.de("Redmi Note 12", "Xiaomi")
    assert await c.ids_na_fila() == set()
    assert resultado.entraram == 3
    assert c.commits == 1


async def test_confirmar_guarda_a_regra_nas_regras_da_loja(c: Cenario) -> None:
    await c.ler(_redmi(1, "REDMI NOTE 12 4G 128GB PRETO"))
    await c.resolver.executar(c.loja, 1, _confirmar(1))

    regras = await c.cadastro.obter_regras(c.loja)
    assert 1 in regras.correcoes
    assert any(m.modelo == "Redmi Note 12" for m in regras.modelos.values())


async def test_confirmar_pendente_ja_resolvido(c: Cenario) -> None:
    with pytest.raises(PendenteJaResolvido):
        await c.resolver.executar(c.loja, 99, _confirmar(99))
    assert c.commits == 0


async def test_confirmar_pendente_resolvido_por_outro_nao_grava_de_novo(c: Cenario) -> None:
    await c.ler(_redmi(1, "REDMI NOTE 12 4G 128GB PRETO"))
    await c.resolver.executar(c.loja, 1, _confirmar(1))
    with pytest.raises(PendenteJaResolvido):
        await c.resolver.executar(c.loja, 1, _confirmar(1))


async def test_confirmacao_incompleta_nao_grava_nada(c: Cenario) -> None:
    """O tipo ainda nao foi classificado: confirmar o modelo nao basta e nada e gravado."""
    await c.ler(_item(tipo="ANDROID", modelo_texto="REDMI NOTE 12 4G 128GB PRETO"))
    guardado = await c.cadastro.obter_pendente(c.loja, 1)
    assert guardado is not None
    assert MotivoPendencia.TIPO_NAO_CLASSIFICADO in guardado.pendente.motivos

    with pytest.raises(ConfirmacaoIncompleta) as erro:
        await c.resolver.executar(c.loja, 1, _confirmar(1))

    assert erro.value.motivos == (MotivoPendencia.TIPO_NAO_CLASSIFICADO,)
    assert await c.ids_na_fila() == {1}
    assert await c.skus_no_estoque() == set()
    assert await c.cadastro.obter_regras(c.loja) == RegrasCadastroErp.padrao()
    assert c.commits == 0


async def test_confirmar_sem_sugestao(c: Cenario) -> None:
    """Teto diario ou erro da IA: confirmar a mao segue funcionando."""
    await c.ler(_redmi(1, "REDMI NOTE 12 4G 128GB PRETO"))
    guardado = await c.cadastro.obter_pendente(c.loja, 1)
    assert guardado is not None and guardado.sugestao is None

    await c.resolver.executar(c.loja, 1, _confirmar(1))

    assert await c.skus_no_estoque() == {"MP-1"}


async def test_nao_e_celular_tira_da_fila_e_ignora(c: Cenario) -> None:
    await c.ler(_redmi(1, "REDMI NOTE 12 4G 128GB PRETO"), _redmi(2, "OUTRA COISA 77"))
    await c.resolver.executar(c.loja, 1, NaoECelular(1))

    assert await c.ids_na_fila() == {2}
    assert await c.skus_no_estoque() == set()
    assert 1 in (await c.cadastro.obter_regras(c.loja)).ignorados
    assert c.commits == 1


# --- Classificar tipo e disponibilidade ---


def _android(erp_id: int, **campos: Any) -> ItemCadastro:
    """Modelo e demais campos certos; so o tipo "ANDROID" ainda nao foi classificado."""
    return _item(
        erp_produto_id=erp_id,
        sku=f"MP-{erp_id}",
        tipo="ANDROID",
        modelo_texto="GALAXY A07 4G",
        marca="Samsung",
        capacidade_texto="128gb",
        **campos,
    )


async def test_classificar_tipo_resolve_fila(c: Cenario) -> None:
    await c.ler(_android(1), _android(2), _android(3))

    resultado = await c.classificar.executar(c.loja, ClassificarTipo("ANDROID", celular=True))

    assert await c.skus_no_estoque() == {"MP-1", "MP-2", "MP-3"}
    assert await c.ids_na_fila() == set()
    assert "android" in (await c.cadastro.obter_regras(c.loja)).tipos_celular
    assert resultado.entraram == 3
    assert c.commits == 1


async def test_classificar_tipo_como_fora_descarta_a_fila(c: Cenario) -> None:
    await c.ler(_android(1), _android(2))

    resultado = await c.classificar.executar(c.loja, ClassificarTipo("Android", celular=False))

    assert await c.skus_no_estoque() == set()
    assert await c.ids_na_fila() == set()
    assert "android" in (await c.cadastro.obter_regras(c.loja)).tipos_fora
    assert resultado.descartados == 2


async def test_classificar_tipo_deixa_pendente_o_que_ainda_falta(c: Cenario) -> None:
    await c.ler(_android(1), _item(erp_produto_id=2, sku="MP-2", tipo="ANDROID"))

    resultado = await c.classificar.executar(c.loja, ClassificarTipo("ANDROID", celular=True))

    assert await c.skus_no_estoque() == {"MP-1"}
    assert await c.ids_na_fila() == {2}
    restante = await c.cadastro.obter_pendente(c.loja, 2)
    assert restante is not None
    assert MotivoPendencia.TIPO_NAO_CLASSIFICADO not in restante.pendente.motivos
    assert MotivoPendencia.MODELO_INCERTO in restante.pendente.motivos
    assert resultado.pendentes == 1


async def test_classificar_disponibilidade(c: Cenario) -> None:
    await c.ler(
        _item(
            disponibilidade="DISPONIVEL.",
            modelo_texto="GALAXY A07 4G",
            marca="Samsung",
            capacidade_texto="128gb",
        ),
        _item(
            erp_produto_id=2,
            sku="MP-2",
            disponibilidade="DISPONIVEL.",
            modelo_texto="GALAXY A15",
            marca="Samsung",
            capacidade_texto="256gb",
        ),
    )
    guardado = await c.cadastro.obter_pendente(c.loja, 1)
    assert guardado is not None
    assert guardado.pendente.motivos == (MotivoPendencia.DISPONIBILIDADE_NAO_CLASSIFICADA,)

    await c.classificar.executar(c.loja, ClassificarDisponibilidade("DISPONIVEL.", a_venda=True))

    assert await c.skus_no_estoque() == {"MP-1", "MP-2"}
    assert await c.ids_na_fila() == set()


async def test_classificar_disponibilidade_indisponivel_descarta(c: Cenario) -> None:
    await c.ler(
        _item(
            disponibilidade="RESERVADO",
            modelo_texto="GALAXY A07 4G",
            marca="Samsung",
            capacidade_texto="128gb",
        ),
    )
    await c.classificar.executar(c.loja, ClassificarDisponibilidade("RESERVADO", a_venda=False))

    assert await c.skus_no_estoque() == set()
    assert await c.ids_na_fila() == set()


# --- Corrigir importado ---


def _linha_importada(**campos: Any) -> LinhaEstoqueLocal:
    base: dict[str, Any] = {
        "sku": "MP-7",
        "modelo": ModeloAparelho.de("Galaxy A07", "Samsung"),
        "capacidade": Capacidade("64GB"),
        "cor": "Preto",
        "condicao": Condicao.SEMINOVO,
        "preco_pix": Dinheiro.de(Decimal("900")),
        "quantidade": 2,
        "bateria_pct": 90,
        "erp_produto_id": 7,
    }
    base.update(campos)
    return LinhaEstoqueLocal(**base)


async def test_corrigir_importado_muda_estoque_e_regras(c: Cenario) -> None:
    await c.estoque.substituir(
        c.loja, [_linha_importada(), _linha_importada(sku="X", erp_produto_id=8)]
    )

    await c.corrigir.executar(
        c.loja,
        "MP-7",
        CorrecaoItem(
            modelo="Galaxy A15",
            marca="Samsung",
            capacidade=Capacidade("128GB"),
            condicao=Condicao.NOVO,
            cor="Azul Claro",
        ),
    )

    linhas = {ln.sku: ln for ln in await c.estoque.listar(c.loja)}
    corrigida = linhas["MP-7"]
    assert corrigida.modelo == ModeloAparelho.de("Galaxy A15", "Samsung")
    assert corrigida.capacidade == Capacidade("128GB")
    assert corrigida.condicao is Condicao.NOVO
    assert corrigida.bateria_pct is None
    assert "azul" in corrigida.cor.lower()
    # preco e quantidade nao se corrigem aqui
    assert corrigida.preco_pix == Dinheiro.de(Decimal("900"))
    assert corrigida.quantidade == 2
    assert linhas["X"] == _linha_importada(sku="X", erp_produto_id=8)

    regras = await c.cadastro.obter_regras(c.loja)
    assert regras.correcoes[7].modelo == "Galaxy A15"
    assert regras.correcoes[7].capacidade == Capacidade("128GB")
    assert regras.correcoes[7].condicao is Condicao.NOVO
    assert c.commits == 1


async def test_corrigir_so_a_marca_mantem_o_resto(c: Cenario) -> None:
    await c.estoque.substituir(c.loja, [_linha_importada()])

    await c.corrigir.executar(c.loja, "MP-7", CorrecaoItem(marca="Motorola"))

    (linha,) = await c.estoque.listar(c.loja)
    assert linha.modelo == ModeloAparelho.de("Galaxy A07", "Motorola")
    assert linha.capacidade == Capacidade("64GB")
    assert linha.condicao is Condicao.SEMINOVO


async def test_corrigir_segunda_vez_mantem_campos_da_primeira(c: Cenario) -> None:
    await c.estoque.substituir(c.loja, [_linha_importada()])
    await c.corrigir.executar(c.loja, "MP-7", CorrecaoItem(capacidade=Capacidade("128GB")))
    await c.corrigir.executar(c.loja, "MP-7", CorrecaoItem(cor="Verde"))

    correcao = (await c.cadastro.obter_regras(c.loja)).correcoes[7]
    assert correcao.capacidade == Capacidade("128GB")
    assert correcao.cor == "Verde"


@pytest.mark.parametrize("sku", ["NAO-EXISTE", "MANUAL"])
async def test_corrigir_so_item_importado_do_erp(c: Cenario, sku: str) -> None:
    await c.estoque.substituir(c.loja, [_linha_importada(sku="MANUAL", erp_produto_id=None)])

    with pytest.raises(ItemNaoImportado):
        await c.corrigir.executar(c.loja, sku, CorrecaoItem(cor="Verde"))

    assert c.commits == 0
    assert (await c.cadastro.obter_regras(c.loja)).correcoes == {}


# --- Consultar ---


async def test_consultar_resumo(c: Cenario) -> None:
    await c.conexoes.salvar(ConexaoErp(loja_id=c.loja, system_unit_id=1, ativo=True))
    await c.ler(_redmi(1, "REDMI NOTE 12 4G 128GB PRETO"))

    resumo = await c.consultar.executar(c.loja)

    assert resumo.regras == RegrasCadastroErp.padrao()
    assert [g.pendente.item.erp_produto_id for g in resumo.pendentes] == [1]
    assert resumo.vistos == VAZIO
    assert resumo.alertas == frozenset()


async def test_consultar_alertas(c: Cenario) -> None:
    await c.conexoes.salvar(ConexaoErp(loja_id=c.loja, system_unit_id=1, ativo=True))
    await c.conexoes.registrar_sincronizacao(
        c.loja,
        em=AGORA,
        status="erro",
        relatorio={"importados": 0, "queda_forte": True},
    )
    await c.ler(_redmi(1, "REDMI NOTE 12 4G 128GB PRETO"))
    c.relogio.definir(AGORA + timedelta(hours=25))

    resumo = await c.consultar.executar(c.loja)

    assert resumo.alertas == {
        AlertaErp.NADA_IMPORTADO,
        AlertaErp.QUEDA_FORTE,
        AlertaErp.PENDENTES_ANTIGOS,
    }


async def test_consultar_sem_relatorio_nao_alerta(c: Cenario) -> None:
    await c.conexoes.salvar(ConexaoErp(loja_id=c.loja, system_unit_id=1, ativo=True))
    resumo = await c.consultar.executar(c.loja)
    assert resumo.alertas == frozenset()
    assert resumo.vistos is None
    assert resumo.pendentes == []


async def test_consultar_loja_sem_conexao(c: Cenario) -> None:
    with pytest.raises(LojaSemConexaoErp):
        await c.consultar.executar(c.loja)
