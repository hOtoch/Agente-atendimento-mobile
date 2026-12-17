"""Suite de contrato REUTILIZAVEL da `RepositorioCadastroErp` (spec 042, EQ-301).

Memoria e SQL passam nesta mesma suite. Subclasse com nome `Test*` e fixtures `repo`, `loja_a` e
`loja_b` (o SQL precisa criar as lojas por causa da chave estrangeira).
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from types import MappingProxyType
from uuid import UUID, uuid4

import pytest

from app.application.cadastro_erp_portas import RepositorioCadastroErp
from app.domain.cadastro_erp import (
    CorrecaoItem,
    ImportadoVisto,
    ItemCadastro,
    ModeloDaLoja,
    MotivoPendencia,
    Pendente,
    RegrasCadastroErp,
    StatusSugestao,
    SugestaoCadastro,
    TextoVisto,
    VistosErp,
)
from app.domain.estoque import Condicao
from app.domain.valores import Capacidade, Dinheiro

T0 = datetime(2026, 12, 15, 12, 0, tzinfo=UTC)
HOJE = date(2026, 12, 15)  # o dia de T0 em Brasilia
TETO = 200


def item(erp_id: int, **campos: object) -> ItemCadastro:
    base: dict[str, object] = {
        "erp_produto_id": erp_id,
        "sku": f"MP-{erp_id}",
        "tipo": "ANDROID",
        "acessorio": False,
        "peca": False,
        "servico": False,
        "disponibilidade": "DISPONÍVEL.",
        "quantidade": 1,
        "preco": Dinheiro.de(Decimal("1999.90")),
        "modelo_texto": "MOTO G6",
        "descricao": None,
        "marca": "Motorola",
        "estado_texto": "Seminovo",
        "estado_id": 2,
        "capacidade_texto": "64 GB",
        "capacidade_id": 7,
        "cor_texto": "Preto",
        "bateria_pct": 91,
        "tem_imei": True,
    }
    base.update(campos)
    return ItemCadastro(**base)  # type: ignore[arg-type]


def pendente(erp_id: int, assinatura: str = "a" * 64, **campos: object) -> Pendente:
    return Pendente(
        item=item(erp_id, **campos),
        motivos=(MotivoPendencia.MODELO_INCERTO, MotivoPendencia.ESTADO_INCERTO),
        parcial=CorrecaoItem(marca="Motorola", capacidade=Capacidade("64GB")),
        assinatura=assinatura,
    )


def sugestao() -> SugestaoCadastro:
    return SugestaoCadastro(
        modelo="Moto G6",
        marca="Motorola",
        capacidade=Capacidade("64GB"),
        condicao=Condicao.SEMINOVO,
        cor="Preto",
    )


def vistos(rotulo: str = "ANDROID") -> VistosErp:
    return VistosErp(
        tipos=(TextoVisto(rotulo, 40, 38, ("MOTO G6 64GB", "GALAXY A10")),),
        disponibilidades=(TextoVisto("DISPONÍVEL.", 40, 40, ()),),
        importados=MappingProxyType(
            {
                1: ImportadoVisto("c" * 64, "moto g6"),
                2: ImportadoVisto("d" * 64, None),
            }
        ),
    )


def regras_ricas() -> RegrasCadastroErp:
    return RegrasCadastroErp(
        tipos_celular=frozenset({"celular", "android", "ios"}),
        tipos_fora=frozenset({"acessorio"}),
        disponiveis=frozenset({"disponivel."}),
        indisponiveis=frozenset({"vendido"}),
        estados=MappingProxyType({1: Condicao.NOVO, 2: Condicao.SEMINOVO}),
        capacidades=MappingProxyType({7: Capacidade("64GB"), 9: Capacidade("1TB")}),
        modelos=MappingProxyType({"moto g6": ModeloDaLoja("Moto G6", "Motorola")}),
        correcoes=MappingProxyType(
            {
                10: CorrecaoItem(
                    modelo="Moto G6",
                    marca="Motorola",
                    capacidade=Capacidade("128GB"),
                    condicao=Condicao.NOVO,
                    cor="Azul",
                    assinatura="b" * 64,
                ),
                11: CorrecaoItem(cor="Rosa"),
            }
        ),
        ignorados=frozenset({5, 6}),
        nomes_ignorados=MappingProxyType({5: "CAPINHA MOTO G6", 6: "CARREGADOR 20W"}),
    )


def ids(guardados: Sequence[object]) -> list[int]:
    return [g.pendente.item.erp_produto_id for g in guardados]  # type: ignore[attr-defined]


class ContratoRepositorioCadastroErp:
    @pytest.fixture
    def repo(self) -> RepositorioCadastroErp:
        raise NotImplementedError

    @pytest.fixture
    def loja_a(self) -> UUID:
        return uuid4()

    @pytest.fixture
    def loja_b(self) -> UUID:
        return uuid4()

    # --- regras ---------------------------------------------------------------------------

    async def test_sem_linha_devolve_regras_padrao(
        self, repo: RepositorioCadastroErp, loja_a: UUID
    ) -> None:
        assert await repo.obter_regras(loja_a) == RegrasCadastroErp.padrao()

    async def test_salvar_e_ler_devolve_regras_iguais(
        self, repo: RepositorioCadastroErp, loja_a: UUID, loja_b: UUID
    ) -> None:
        await repo.salvar_regras(loja_a, regras_ricas(), em=T0)
        assert await repo.obter_regras(loja_a) == regras_ricas()
        assert await repo.obter_regras(loja_b) == RegrasCadastroErp.padrao()

    async def test_salvar_regras_de_novo_substitui(
        self, repo: RepositorioCadastroErp, loja_a: UUID
    ) -> None:
        await repo.salvar_regras(loja_a, regras_ricas(), em=T0)
        await repo.salvar_regras(loja_a, RegrasCadastroErp.padrao(), em=T0)
        assert await repo.obter_regras(loja_a) == RegrasCadastroErp.padrao()

    # --- fila e vistos --------------------------------------------------------------------

    async def test_vistos_comecam_vazios(self, repo: RepositorioCadastroErp, loja_a: UUID) -> None:
        assert await repo.obter_vistos(loja_a) is None

    async def test_registrar_leitura_grava_fila_e_vistos(
        self, repo: RepositorioCadastroErp, loja_a: UUID, loja_b: UUID
    ) -> None:
        await repo.registrar_leitura(loja_a, [pendente(1), pendente(2)], vistos(), em=T0)
        guardados = await repo.listar_pendentes(loja_a)
        assert ids(guardados) == [1, 2]
        g = guardados[0]
        assert g.pendente == pendente(1)
        assert (g.sugestao, g.status_sugestao, g.sugerido_em) == (None, None, None)
        assert g.criado_em == T0
        assert await repo.obter_vistos(loja_a) == vistos()
        assert await repo.listar_pendentes(loja_b) == []
        assert await repo.obter_vistos(loja_b) is None
        # registrar a leitura nao inventa regras: segue o padrao
        assert await repo.obter_regras(loja_a) == RegrasCadastroErp.padrao()

    async def test_registrar_leitura_nao_apaga_as_regras(
        self, repo: RepositorioCadastroErp, loja_a: UUID
    ) -> None:
        await repo.salvar_regras(loja_a, regras_ricas(), em=T0)
        await repo.registrar_leitura(loja_a, [pendente(1)], vistos(), em=T0)
        assert await repo.obter_regras(loja_a) == regras_ricas()
        await repo.salvar_regras(loja_a, regras_ricas(), em=T0)
        assert await repo.obter_vistos(loja_a) == vistos()

    async def test_mesma_assinatura_mantem_criado_em_e_sugestao(
        self, repo: RepositorioCadastroErp, loja_a: UUID
    ) -> None:
        await repo.registrar_leitura(loja_a, [pendente(1)], vistos(), em=T0)
        await repo.gravar_sugestao(
            loja_a, 1, "a" * 64, sugestao(), StatusSugestao.SUGERIDA, em=T0 + timedelta(minutes=5)
        )
        depois = T0 + timedelta(hours=1)
        await repo.registrar_leitura(loja_a, [pendente(1)], vistos("IOS"), em=depois)
        g = await repo.obter_pendente(loja_a, 1)
        assert g is not None
        assert g.criado_em == T0
        assert g.sugestao == sugestao()
        assert g.status_sugestao is StatusSugestao.SUGERIDA
        assert g.sugerido_em == T0 + timedelta(minutes=5)
        assert await repo.obter_vistos(loja_a) == vistos("IOS")

    async def test_assinatura_nova_zera_a_sugestao_e_mantem_criado_em(
        self, repo: RepositorioCadastroErp, loja_a: UUID
    ) -> None:
        await repo.registrar_leitura(loja_a, [pendente(1)], vistos(), em=T0)
        await repo.gravar_sugestao(loja_a, 1, "a" * 64, sugestao(), StatusSugestao.SUGERIDA, em=T0)
        nova = pendente(1, "c" * 64, modelo_texto="MOTO G7")
        await repo.registrar_leitura(loja_a, [nova], vistos(), em=T0 + timedelta(hours=1))
        g = await repo.obter_pendente(loja_a, 1)
        assert g is not None
        assert g.pendente == nova
        assert (g.sugestao, g.status_sugestao, g.sugerido_em) == (None, None, None)
        assert g.criado_em == T0

    async def test_pendente_que_sumiu_sai_da_fila(
        self, repo: RepositorioCadastroErp, loja_a: UUID, loja_b: UUID
    ) -> None:
        await repo.registrar_leitura(loja_a, [pendente(1), pendente(2)], vistos(), em=T0)
        await repo.registrar_leitura(loja_b, [pendente(1)], vistos(), em=T0)
        await repo.registrar_leitura(loja_a, [pendente(2), pendente(3)], vistos(), em=T0)
        assert sorted(ids(await repo.listar_pendentes(loja_a))) == [2, 3]
        assert await repo.obter_pendente(loja_a, 1) is None
        assert ids(await repo.listar_pendentes(loja_b)) == [1]
        await repo.registrar_leitura(loja_a, [], vistos(), em=T0)
        assert await repo.listar_pendentes(loja_a) == []

    async def test_remover_pendente(self, repo: RepositorioCadastroErp, loja_a: UUID) -> None:
        await repo.registrar_leitura(loja_a, [pendente(1)], vistos(), em=T0)
        assert await repo.remover_pendente(loja_a, 1) is True
        assert await repo.remover_pendente(loja_a, 1) is False
        assert await repo.obter_pendente(loja_a, 1) is None

    async def test_pendente_mais_antigo(
        self, repo: RepositorioCadastroErp, loja_a: UUID, loja_b: UUID
    ) -> None:
        assert await repo.pendente_mais_antigo(loja_a) is None
        await repo.registrar_leitura(loja_a, [pendente(1)], vistos(), em=T0)
        await repo.registrar_leitura(
            loja_a, [pendente(1), pendente(2)], vistos(), em=T0 + timedelta(days=1)
        )
        await repo.registrar_leitura(loja_b, [pendente(9)], vistos(), em=T0 - timedelta(days=9))
        assert await repo.pendente_mais_antigo(loja_a) == T0
        await repo.remover_pendente(loja_a, 1)
        assert await repo.pendente_mais_antigo(loja_a) == T0 + timedelta(days=1)

    # --- sugestoes ------------------------------------------------------------------------

    async def test_pendentes_para_sugerir_filtra_por_status_e_ordena(
        self, repo: RepositorioCadastroErp, loja_a: UUID, loja_b: UUID
    ) -> None:
        await repo.registrar_leitura(loja_a, [pendente(1)], vistos(), em=T0 + timedelta(hours=3))
        await repo.registrar_leitura(
            loja_b, [pendente(2), pendente(3), pendente(4), pendente(5)], vistos(), em=T0
        )
        await repo.registrar_leitura(
            loja_a, [pendente(1), pendente(6)], vistos(), em=T0 + timedelta(hours=1)
        )
        # 2: sugerida (fora), 3: erro de ontem (volta), 4: teto (volta), 5: invalida (fora),
        # 6: sem status
        ontem = T0 - timedelta(days=1)
        await repo.gravar_sugestao(loja_b, 2, "a" * 64, sugestao(), StatusSugestao.SUGERIDA, em=T0)
        await repo.gravar_sugestao(loja_b, 3, "a" * 64, None, StatusSugestao.ERRO, em=ontem)
        await repo.gravar_sugestao(loja_b, 4, "a" * 64, None, StatusSugestao.TETO, em=T0)
        await repo.gravar_sugestao(loja_b, 5, "a" * 64, None, StatusSugestao.INVALIDA, em=T0)
        resultado = await repo.pendentes_para_sugerir(10, hoje=HOJE, teto=TETO)
        assert [(loja, g.pendente.item.erp_produto_id) for loja, g in resultado] == [
            (loja_b, 3),
            (loja_b, 4),
            (loja_a, 6),  # criado T0+1h
            (loja_a, 1),  # criado T0+3h (a segunda leitura manteve o criado_em do 1)
        ]
        assert len(await repo.pendentes_para_sugerir(2, hoje=HOJE, teto=TETO)) == 2
        assert await repo.pendentes_para_sugerir(0, hoje=HOJE, teto=TETO) == []

    async def test_erro_de_hoje_nao_volta_e_o_de_ontem_volta(
        self, repo: RepositorioCadastroErp, loja_a: UUID
    ) -> None:
        """EQ-426: em producao, cada item com `erro` era tentado de novo a cada 5 minutos."""
        await repo.registrar_leitura(loja_a, [pendente(1), pendente(2)], vistos(), em=T0)
        # 02h UTC de 16/12 = 23h de 15/12 em Brasilia: ainda e "hoje" (15/12)
        tarde = datetime(2026, 12, 16, 2, 0, tzinfo=UTC)
        await repo.gravar_sugestao(loja_a, 1, "a" * 64, None, StatusSugestao.ERRO, em=tarde)
        await repo.gravar_sugestao(loja_a, 2, "a" * 64, None, StatusSugestao.ERRO, em=tarde)
        assert await repo.pendentes_para_sugerir(10, hoje=HOJE, teto=TETO) == []
        # no dia seguinte (Brasilia) os dois voltam
        amanha = HOJE + timedelta(days=1)
        volta = await repo.pendentes_para_sugerir(10, hoje=amanha, teto=TETO)
        assert [g.pendente.item.erp_produto_id for _, g in volta] == [1, 2]

    async def test_loja_no_teto_nao_ocupa_a_rodada_das_outras(
        self, repo: RepositorioCadastroErp, loja_a: UUID, loja_b: UUID
    ) -> None:
        """EQ-318: a loja A no teto, com mais pendentes que o limite, ocupava a rodada de 50."""
        await repo.registrar_leitura(
            loja_a, [pendente(i) for i in range(1, 6)], vistos(), em=T0 - timedelta(days=2)
        )
        await repo.registrar_leitura(loja_b, [pendente(9)], vistos(), em=T0)
        # a loja A gastou 2 sugestoes hoje (no dia de Brasilia)
        await repo.gravar_sugestao(loja_a, 1, "a" * 64, sugestao(), StatusSugestao.SUGERIDA, em=T0)
        await repo.gravar_sugestao(loja_a, 2, "a" * 64, sugestao(), StatusSugestao.INVALIDA, em=T0)
        # A tem 3 pendentes (mais antigos), limite 3: no teto = 2, so a B entra
        no_teto = await repo.pendentes_para_sugerir(3, hoje=HOJE, teto=2)
        assert [(loja, g.pendente.item.erp_produto_id) for loja, g in no_teto] == [(loja_b, 9)]
        # abaixo do teto, a A volta a entrar (e vem antes: criado antes)
        abaixo = await repo.pendentes_para_sugerir(3, hoje=HOJE, teto=3)
        assert [(loja, g.pendente.item.erp_produto_id) for loja, g in abaixo] == [
            (loja_a, 3),
            (loja_a, 4),
            (loja_a, 5),
        ]
        # no dia seguinte o contador de hoje nao vale mais
        amanha = HOJE + timedelta(days=1)
        assert len(await repo.pendentes_para_sugerir(10, hoje=amanha, teto=2)) == 4

    async def test_gravar_sugestao_guarda_status_e_data(
        self, repo: RepositorioCadastroErp, loja_a: UUID
    ) -> None:
        await repo.registrar_leitura(loja_a, [pendente(1)], vistos(), em=T0)
        em = T0 + timedelta(minutes=7)
        await repo.gravar_sugestao(loja_a, 1, "a" * 64, sugestao(), StatusSugestao.SUGERIDA, em=em)
        g = await repo.obter_pendente(loja_a, 1)
        assert g is not None
        assert (g.sugestao, g.status_sugestao, g.sugerido_em) == (
            sugestao(),
            StatusSugestao.SUGERIDA,
            em,
        )
        await repo.gravar_sugestao(loja_a, 1, "a" * 64, None, StatusSugestao.INVALIDA, em=em)
        g = await repo.obter_pendente(loja_a, 1)
        assert g is not None
        assert (g.sugestao, g.status_sugestao) == (None, StatusSugestao.INVALIDA)

    async def test_gravar_sugestao_com_assinatura_antiga_e_ignorada(
        self, repo: RepositorioCadastroErp, loja_a: UUID
    ) -> None:
        await repo.registrar_leitura(loja_a, [pendente(1, "c" * 64)], vistos(), em=T0)
        await repo.gravar_sugestao(loja_a, 1, "a" * 64, sugestao(), StatusSugestao.SUGERIDA, em=T0)
        await repo.gravar_sugestao(loja_a, 99, "a" * 64, sugestao(), StatusSugestao.SUGERIDA, em=T0)
        g = await repo.obter_pendente(loja_a, 1)
        assert g is not None
        assert (g.sugestao, g.status_sugestao) == (None, None)
        assert await repo.sugestoes_no_dia(loja_a, T0.date()) == 0

    async def test_contador_do_dia_so_conta_sugerida_e_invalida(
        self, repo: RepositorioCadastroErp, loja_a: UUID, loja_b: UUID
    ) -> None:
        pends = [pendente(i) for i in range(1, 6)]
        await repo.registrar_leitura(loja_a, pends, vistos(), em=T0)
        dia = T0.date()
        assert await repo.sugestoes_no_dia(loja_a, dia) == 0
        await repo.gravar_sugestao(loja_a, 1, "a" * 64, sugestao(), StatusSugestao.SUGERIDA, em=T0)
        await repo.gravar_sugestao(loja_a, 2, "a" * 64, None, StatusSugestao.INVALIDA, em=T0)
        await repo.gravar_sugestao(loja_a, 3, "a" * 64, None, StatusSugestao.ERRO, em=T0)
        await repo.gravar_sugestao(loja_a, 4, "a" * 64, None, StatusSugestao.TETO, em=T0)
        assert await repo.sugestoes_no_dia(loja_a, dia) == 2
        assert await repo.sugestoes_no_dia(loja_b, dia) == 0

    async def test_contador_sem_linha_de_regras_cria_com_padrao(
        self, repo: RepositorioCadastroErp, loja_a: UUID
    ) -> None:
        await repo.registrar_leitura(loja_a, [pendente(1)], vistos(), em=T0)
        await repo.gravar_sugestao(loja_a, 1, "a" * 64, sugestao(), StatusSugestao.SUGERIDA, em=T0)
        assert await repo.obter_regras(loja_a) == RegrasCadastroErp.padrao()
        await repo.salvar_regras(loja_a, regras_ricas(), em=T0)
        assert await repo.sugestoes_no_dia(loja_a, T0.date()) == 1  # salvar regras nao zera

    async def test_contador_vira_no_dia_seguinte_em_brasilia(
        self, repo: RepositorioCadastroErp, loja_a: UUID
    ) -> None:
        await repo.registrar_leitura(loja_a, [pendente(1), pendente(2)], vistos(), em=T0)
        # 02:00 UTC de 16/12 ainda e 23:00 de 15/12 em Brasilia.
        noite = datetime(2026, 12, 16, 2, 0, tzinfo=UTC)
        await repo.gravar_sugestao(
            loja_a, 1, "a" * 64, sugestao(), StatusSugestao.SUGERIDA, em=noite
        )
        assert await repo.sugestoes_no_dia(loja_a, datetime(2026, 12, 15).date()) == 1
        assert await repo.sugestoes_no_dia(loja_a, datetime(2026, 12, 16).date()) == 0
        # 03:00 UTC ja e 16/12 em Brasilia: o contador zera e comeca de novo.
        virou = datetime(2026, 12, 16, 3, 0, tzinfo=UTC)
        await repo.gravar_sugestao(
            loja_a, 2, "a" * 64, sugestao(), StatusSugestao.SUGERIDA, em=virou
        )
        assert await repo.sugestoes_no_dia(loja_a, datetime(2026, 12, 16).date()) == 1
        assert await repo.sugestoes_no_dia(loja_a, datetime(2026, 12, 15).date()) == 0
