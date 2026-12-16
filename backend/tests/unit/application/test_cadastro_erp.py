"""Casos de uso do cadastro do ERP (spec 042, T7): classificar, confirmar, corrigir e consultar.

Repositorios em memoria (cadastro, estoque e conexao); nenhuma rede nem banco.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4

import pytest

from app.application.cadastro_erp import (
    AlertasCadastro,
    AlertasView,
    ClassificarCadastro,
    ConfirmacaoIncompleta,
    ConfirmarSugestoes,
    ConsultarCadastro,
    CorrigirItemImportado,
    ItemNaoImportado,
    ListarImportados,
    LojaSemConexaoErp,
    NaoEstavaIgnorado,
    PendenteJaResolvido,
    ResolverPendente,
    ResultadoLote,
    VoltarParaFila,
    linha_do_aparelho,
)
from app.application.cadastro_erp_memoria import RepositorioCadastroErpMemoria
from app.application.config.memoria import MemoriaConexaoErp, MemoriaEstoqueLocal
from app.application.config.modelos import LinhaEstoqueLocal
from app.application.relogio import RelogioParedeFalso
from app.domain.cadastro_erp import (
    AlertaErp,
    AparelhoTraduzido,
    ClassificarDisponibilidade,
    ClassificarTipo,
    Confirmar,
    CorrecaoItem,
    ImportadoVisto,
    ItemCadastro,
    ModeloDaLoja,
    MotivoPendencia,
    NaoECelular,
    Pendente,
    RegrasCadastroErp,
    StatusSugestao,
    SugestaoCadastro,
    VistosErp,
)
from app.domain.cadastro_erp_traducao import assinatura, chave_modelo_do_item, traduzir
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
        self.voltar = VoltarParaFila(self.cadastro, self.relogio, commit=self._commit)
        self.confirmar_sugestoes = ConfirmarSugestoes(self.cadastro, self.resolver)
        self.importados = ListarImportados(self.cadastro, self.estoque)
        self.alertas = AlertasCadastro(self.cadastro, self.conexoes, self.relogio)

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


# --- Nao e celular guarda o nome; voltar para a fila (spec 049) ---


async def test_nao_e_celular_guarda_o_nome_sem_numeros_longos(c: Cenario) -> None:
    await c.ler(_redmi(1, "REDMI NOTE 12 4G 128GB PRETO IMEI 350000000000001"))

    await c.resolver.executar(c.loja, 1, NaoECelular(1))

    regras = await c.cadastro.obter_regras(c.loja)
    assert regras.nomes_ignorados == {1: "REDMI NOTE 12 4G 128GB PRETO IMEI"}


async def test_voltar_para_fila_tira_o_id_dos_ignorados_e_dos_nomes(c: Cenario) -> None:
    await c.ler(_redmi(1, "REDMI NOTE 12 4G 128GB PRETO"), _redmi(2, "OUTRA COISA 77"))
    await c.resolver.executar(c.loja, 1, NaoECelular(1))
    await c.resolver.executar(c.loja, 2, NaoECelular(2))
    commits = c.commits

    await c.voltar.executar(c.loja, 1)

    regras = await c.cadastro.obter_regras(c.loja)
    assert regras.ignorados == {2}
    assert regras.nomes_ignorados == {2: "OUTRA COISA 77"}
    assert c.commits == commits + 1


async def test_voltar_para_fila_de_quem_nao_estava_ignorado(c: Cenario) -> None:
    with pytest.raises(NaoEstavaIgnorado):
        await c.voltar.executar(c.loja, 42)
    assert c.commits == 0


# --- Confirmar sugestoes em lote (spec 049) ---


def _sugestao(**campos: Any) -> SugestaoCadastro:
    base: dict[str, Any] = {
        "modelo": "Redmi Note 12",
        "marca": "Xiaomi",
        "capacidade": Capacidade("128GB"),
        "condicao": Condicao.SEMINOVO,
        "cor": "Preto",
    }
    base.update(campos)
    return SugestaoCadastro(**base)


async def _sugerir(
    c: Cenario,
    erp_id: int,
    sugestao: SugestaoCadastro | None,
    status: StatusSugestao = StatusSugestao.SUGERIDA,
) -> None:
    guardado = await c.cadastro.obter_pendente(c.loja, erp_id)
    assert guardado is not None
    await c.cadastro.gravar_sugestao(
        c.loja, erp_id, guardado.pendente.assinatura, sugestao, status, em=AGORA
    )


async def test_confirmar_sugestoes_so_completas(c: Cenario) -> None:
    await c.ler(
        _redmi(1, "REDMI NOTE 12 4G 128GB PRETO"),
        _redmi(2, "POCO X5 256GB AZUL"),
        _redmi(3, "GALAXY M14 128GB"),
        _redmi(4, "MOTO E13 64GB"),
        _redmi(5, "REALME C55 128GB"),
    )
    await _sugerir(c, 1, _sugestao())
    await _sugerir(c, 2, _sugestao(modelo="Poco X5", capacidade=Capacidade("256GB"), cor=None))
    await _sugerir(c, 3, _sugestao(modelo="Galaxy M14", marca="Samsung", condicao=None))
    await _sugerir(c, 4, None, StatusSugestao.INVALIDA)
    # o 5 fica sem sugestao nenhuma; o 99 nunca esteve na fila

    resultado = await c.confirmar_sugestoes.executar(c.loja, [1, 2, 3, 4, 5, 99])

    assert resultado == ResultadoLote(entraram=2, ignorados=[3, 4, 5, 99])
    assert await c.skus_no_estoque() == {"MP-1", "MP-2"}
    assert await c.ids_na_fila() == {3, 4, 5}
    linhas = {ln.sku: ln for ln in await c.estoque.listar(c.loja)}
    assert linhas["MP-2"].modelo == ModeloAparelho.de("Poco X5", "Xiaomi")
    assert c.commits == 2  # um commit por item


async def test_confirmar_sugestoes_so_as_de_status_sugerida(c: Cenario) -> None:
    await c.ler(_redmi(1, "REDMI NOTE 12 4G 128GB PRETO"))
    await _sugerir(c, 1, _sugestao(), StatusSugestao.ERRO)

    resultado = await c.confirmar_sugestoes.executar(c.loja, [1])

    assert resultado == ResultadoLote(entraram=0, ignorados=[1])
    assert await c.skus_no_estoque() == set()
    assert c.commits == 0


async def test_confirmar_sugestoes_do_mesmo_modelo_conta_quem_entrou_pela_regra(
    c: Cenario,
) -> None:
    """Confirmar o 1o ensina o modelo e o 2o entra junto; nao volta em `ignorados`."""
    await c.ler(_redmi(1, "REDMI NOTE 12 4G 128GB PRETO"), _redmi(2, "REDMI NOTE 12 4G 256GB AZUL"))
    await _sugerir(c, 1, _sugestao())
    await _sugerir(c, 2, _sugestao(capacidade=Capacidade("256GB")))

    resultado = await c.confirmar_sugestoes.executar(c.loja, [1, 2, 2])

    assert resultado == ResultadoLote(entraram=2, ignorados=[])
    assert await c.skus_no_estoque() == {"MP-1", "MP-2"}


async def test_confirmar_sugestoes_lista_vazia(c: Cenario) -> None:
    assert await c.confirmar_sugestoes.executar(c.loja, []) == ResultadoLote(0, [])


async def test_confirmar_sugestao_que_ainda_deixaria_pendente_volta_em_ignorados(
    c: Cenario,
) -> None:
    """O tipo ainda nao foi classificado: nem a sugestao completa resolve (nada e gravado)."""
    await c.ler(_item(tipo="ANDROID", modelo_texto="REDMI NOTE 12 4G 128GB PRETO"))
    await _sugerir(c, 1, _sugestao())

    resultado = await c.confirmar_sugestoes.executar(c.loja, [1])

    assert resultado == ResultadoLote(entraram=0, ignorados=[1])
    assert await c.ids_na_fila() == {1}
    assert c.commits == 0


# --- Importados (spec 049) ---


async def test_listar_importados_so_linhas_do_erp_com_flag_de_corrigido(c: Cenario) -> None:
    await c.estoque.substituir(
        c.loja,
        [
            _linha_importada(sku="MP-7", erp_produto_id=7),
            _linha_importada(
                sku="MP-8",
                erp_produto_id=8,
                modelo=ModeloAparelho.de("iPhone 13", "Apple"),
                capacidade=Capacidade("128GB"),
            ),
            _linha_importada(sku="MANUAL", erp_produto_id=None),
        ],
    )
    await c.corrigir.executar(c.loja, "MP-8", CorrecaoItem(cor="Verde"))

    lista = await c.importados.executar(c.loja, None)

    assert [v.sku for v in lista] == ["MP-8", "MP-7"]  # ordem por marca e modelo
    por_sku = {v.sku: v for v in lista}
    assert por_sku["MP-7"].erp_produto_id == 7
    assert por_sku["MP-7"].modelo == "Galaxy A07"
    assert por_sku["MP-7"].marca == "Samsung"
    assert por_sku["MP-7"].capacidade == Capacidade("64GB")
    assert por_sku["MP-7"].condicao is Condicao.SEMINOVO
    assert por_sku["MP-7"].preco_pix == Dinheiro.de(Decimal("900"))
    assert por_sku["MP-7"].quantidade == 2
    assert por_sku["MP-7"].bateria_pct == 90
    assert not por_sku["MP-7"].corrigido
    assert por_sku["MP-8"].corrigido


@pytest.mark.parametrize(
    ("busca", "esperado"),
    [
        (None, {"MP-7", "MP-8"}),
        ("", {"MP-7", "MP-8"}),
        ("   ", {"MP-7", "MP-8"}),
        ("galáxy", {"MP-7"}),
        ("SAMSUNG", {"MP-7"}),
        ("apple", {"MP-8"}),
        ("iphone 13", {"MP-8"}),
        ("samsung iphone", set()),
        ("nokia", set()),
    ],
)
async def test_listar_importados_busca_sem_acento_nem_caixa(
    c: Cenario, busca: str | None, esperado: set[str]
) -> None:
    await c.estoque.substituir(
        c.loja,
        [
            _linha_importada(sku="MP-7", erp_produto_id=7),
            _linha_importada(
                sku="MP-8", erp_produto_id=8, modelo=ModeloAparelho.de("iPhone 13", "Apple")
            ),
        ],
    )

    lista = await c.importados.executar(c.loja, busca)

    assert {v.sku for v in lista} == esperado


async def test_listar_importados_loja_sem_estoque(c: Cenario) -> None:
    assert await c.importados.executar(c.loja, "samsung") == []


# --- Alertas (spec 049) ---


async def _conexao_com_alertas(c: Cenario, loja: UUID) -> None:
    await c.conexoes.salvar(ConexaoErp(loja_id=loja, system_unit_id=1, ativo=True))
    await c.conexoes.registrar_sincronizacao(
        loja, em=AGORA, status="erro", relatorio={"importados": 0, "queda_forte": True}
    )


async def test_alertas_da_loja_batem_com_o_resumo(c: Cenario) -> None:
    await _conexao_com_alertas(c, c.loja)
    await c.ler(_redmi(1, "REDMI NOTE 12 4G 128GB PRETO"), _redmi(2, "POCO X5 256GB AZUL"))
    c.relogio.definir(AGORA + timedelta(hours=25))

    view = await c.alertas.da_loja(c.loja)

    resumo = await c.consultar.executar(c.loja)
    assert view == AlertasView(alertas=resumo.alertas, pendentes=2)
    assert view.alertas == {
        AlertaErp.NADA_IMPORTADO,
        AlertaErp.QUEDA_FORTE,
        AlertaErp.PENDENTES_ANTIGOS,
    }


async def test_alertas_da_loja_sem_conexao_e_vazio(c: Cenario) -> None:
    await c.ler(_redmi(1, "REDMI NOTE 12 4G 128GB PRETO"))
    assert await c.alertas.da_loja(c.loja) == AlertasView(alertas=frozenset(), pendentes=0)


async def test_alertas_da_loja_sem_alerta_conta_os_pendentes(c: Cenario) -> None:
    await c.conexoes.salvar(ConexaoErp(loja_id=c.loja, system_unit_id=1, ativo=True))
    await c.ler(_redmi(1, "REDMI NOTE 12 4G 128GB PRETO"))
    assert await c.alertas.da_loja(c.loja) == AlertasView(alertas=frozenset(), pendentes=1)


async def test_alertas_das_lojas_diz_quem_pede_atencao(c: Cenario) -> None:
    com_alerta, tranquila, sem_conexao = uuid4(), uuid4(), uuid4()
    await _conexao_com_alertas(c, com_alerta)
    await c.conexoes.salvar(ConexaoErp(loja_id=tranquila, system_unit_id=2, ativo=True))

    atencao = await c.alertas.das_lojas([com_alerta, tranquila, sem_conexao])

    assert atencao == {com_alerta: True, tranquila: False, sem_conexao: False}
    assert await c.alertas.das_lojas([]) == {}


# --- EQ-315: corrigir importado grava assinatura e regra do modelo ---


def _item_importado(erp_id: int, **campos: Any) -> ItemCadastro:
    """Item completo que a traducao padrao importa sem duvida."""
    return _item(
        erp_produto_id=erp_id,
        sku=f"MP-{erp_id}",
        modelo_texto="GALAXY A07 4G",
        marca="Samsung",
        capacidade_texto="128gb",
        cor_texto="Preto",
        **campos,
    )


async def _importar(c: Cenario, *itens: ItemCadastro) -> None:
    """Simula uma sincronizacao sem pendentes: estoque e `vistos.importados` como a fonte grava."""
    regras = await c.cadastro.obter_regras(c.loja)
    linhas: list[LinhaEstoqueLocal] = []
    importados: dict[int, ImportadoVisto] = {}
    for i in itens:
        traducao = traduzir(i, regras)
        assert isinstance(traducao, AparelhoTraduzido)
        linhas.append(linha_do_aparelho(traducao))
        importados[i.erp_produto_id] = ImportadoVisto(assinatura(i), chave_modelo_do_item(i))
    await c.estoque.substituir(c.loja, linhas)
    vistos = VistosErp(tipos=(), disponibilidades=(), importados=importados)
    await c.cadastro.registrar_leitura(c.loja, [], vistos, em=AGORA)


async def test_corrigir_importado_com_assinatura_e_regra(c: Cenario) -> None:
    sete, oito = _item_importado(7), _item_importado(8)
    await _importar(c, sete, oito)

    await c.corrigir.executar(
        c.loja, "MP-7", CorrecaoItem(modelo="Galaxy A07 Plus", marca="Samsung")
    )

    regras = await c.cadastro.obter_regras(c.loja)
    assert regras.correcoes[7].assinatura == assinatura(sete)
    assert regras.modelos["galaxy a07 4g"] == ModeloDaLoja("Galaxy A07 Plus", "Samsung")
    # a correcao ainda vale para o proprio item na traducao seguinte
    proprio = traduzir(sete, regras)
    assert isinstance(proprio, AparelhoTraduzido)
    assert proprio.modelo == ModeloAparelho.de("Galaxy A07 Plus", "Samsung")
    # e o outro item com o mesmo nome no ERP passa a usar o modelo corrigido
    outro = traduzir(oito, regras)
    assert isinstance(outro, AparelhoTraduzido)
    assert outro.modelo == ModeloAparelho.de("Galaxy A07 Plus", "Samsung")


async def test_corrigir_importado_com_assinatura_deixa_de_valer_se_o_item_mudar(
    c: Cenario,
) -> None:
    sete = _item_importado(7)
    await _importar(c, sete)
    await c.corrigir.executar(c.loja, "MP-7", CorrecaoItem(capacidade=Capacidade("256GB")))

    regras = await c.cadastro.obter_regras(c.loja)
    mudou = traduzir(replace(sete, cor_texto="Azul"), regras)  # o ERP mudou o item
    assert isinstance(mudou, AparelhoTraduzido)
    assert mudou.capacidade == Capacidade("128GB")  # a correcao antiga nao vale mais
    igual = traduzir(sete, regras)
    assert isinstance(igual, AparelhoTraduzido)
    assert igual.capacidade == Capacidade("256GB")


async def test_corrigir_importado_so_cor_nao_cria_regra_de_modelo(c: Cenario) -> None:
    sete = _item_importado(7)
    await _importar(c, sete)

    await c.corrigir.executar(c.loja, "MP-7", CorrecaoItem(cor="Verde"))

    regras = await c.cadastro.obter_regras(c.loja)
    assert regras.correcoes[7].assinatura == assinatura(sete)
    assert regras.modelos == {}


async def test_corrigir_so_o_modelo_ensina_a_regra_com_a_marca_da_linha(c: Cenario) -> None:
    """Revisão do PR #484: o painel manda só o que mudou. Corrigir só o modelo de um importado
    ("Samsung A10" -> "Galaxy A10", mesma marca) tem de valer para os próximos do mesmo nome."""
    sete = _item_importado(7)
    await _importar(c, sete)

    await c.corrigir.executar(c.loja, "MP-7", CorrecaoItem(modelo="Galaxy A07 Plus"))

    regras = await c.cadastro.obter_regras(c.loja)
    assert regras.modelos["galaxy a07 4g"] == ModeloDaLoja("Galaxy A07 Plus", "Samsung")
    outro = _item_importado(8)
    traducao = traduzir(outro, regras)
    assert isinstance(traducao, AparelhoTraduzido)
    assert traducao.modelo.nome == ModeloAparelho.de("Galaxy A07 Plus", "Samsung").nome


async def test_corrigir_so_a_marca_ensina_a_regra_com_o_modelo_da_linha(c: Cenario) -> None:
    sete = _item_importado(7)
    await _importar(c, sete)

    await c.corrigir.executar(c.loja, "MP-7", CorrecaoItem(marca="Motorola"))

    regras = await c.cadastro.obter_regras(c.loja)
    assert regras.modelos["galaxy a07 4g"].marca == "Motorola"


async def test_corrigir_importado_sem_vistos_grava_sem_assinatura(c: Cenario) -> None:
    """Antes da primeira sincronizacao nova: como era, sem assinatura e sem regra de modelo."""
    await c.estoque.substituir(c.loja, [_linha_importada()])

    await c.corrigir.executar(c.loja, "MP-7", CorrecaoItem(modelo="Galaxy A15", marca="Samsung"))

    regras = await c.cadastro.obter_regras(c.loja)
    assert regras.correcoes[7].assinatura is None
    assert regras.modelos == {}
