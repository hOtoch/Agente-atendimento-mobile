"""`SugerirPendentes` (spec 042, EQ-305): sugestao da IA para os pendentes, com teto diario."""

from __future__ import annotations

import logging
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest

from app.application.cadastro_erp_memoria import RepositorioCadastroErpMemoria
from app.application.llm import LLMIndisponivel
from app.application.sugerir_cadastro import SugerirPendentes
from app.domain.cadastro_erp import (
    ItemCadastro,
    StatusSugestao,
    SugestaoCadastro,
    VistosErp,
)
from app.domain.estoque import Condicao
from app.domain.valores import Capacidade
from tests.contract.contrato_repositorio_cadastro_erp import pendente

T0 = datetime(2026, 12, 15, 15, 0, tzinfo=UTC)  # 12h em Brasilia
VAZIO = VistosErp(tipos=(), disponibilidades=())


class Relogio:
    def __init__(self, agora: datetime = T0) -> None:
        self.t = agora

    def agora(self) -> datetime:
        return self.t


def _ok(modelo: str = "Moto G6", marca: str | None = "Motorola") -> SugestaoCadastro:
    return SugestaoCadastro(
        modelo=modelo,
        marca=marca,
        capacidade=Capacidade("64GB"),
        condicao=Condicao.SEMINOVO,
        cor="Preto",
    )


class SugeridorFalso:
    def __init__(self, *respostas: SugestaoCadastro | None | Exception) -> None:
        self._respostas = list(respostas)
        self.chamadas: list[tuple[ItemCadastro, tuple[str, ...]]] = []

    async def sugerir(self, item: ItemCadastro, marcas: Sequence[str]) -> SugestaoCadastro | None:
        self.chamadas.append((item, tuple(marcas)))
        r = self._respostas.pop(0) if self._respostas else _ok()
        if isinstance(r, Exception):
            raise r
        return r


class Contexto:
    def __init__(
        self, sugeridor: SugeridorFalso, *, teto: int = 200, relogio: Relogio | None = None
    ) -> None:
        self.repo = RepositorioCadastroErpMemoria()
        self.relogio = relogio or Relogio()
        self.commits = 0
        self.sugeridor = sugeridor

        async def commit() -> None:
            self.commits += 1

        self.caso = SugerirPendentes(
            self.repo, sugeridor, teto_diario=teto, relogio=self.relogio, commit=commit
        )

    async def fila(self, loja: UUID, *ids: int, **campos: object) -> None:
        await self.repo.registrar_leitura(
            loja, [pendente(i, **campos) for i in ids], VAZIO, em=T0 - timedelta(hours=1)
        )

    async def status(self, loja: UUID, erp_id: int) -> StatusSugestao | None:
        g = await self.repo.obter_pendente(loja, erp_id)
        assert g is not None
        return g.status_sugestao


async def test_sugestao_valida_fica_sugerida_e_um_commit_por_item() -> None:
    ctx = Contexto(SugeridorFalso())
    loja = uuid4()
    await ctx.fila(loja, 1, 2)
    assert await ctx.caso.executar() == 2
    g = await ctx.repo.obter_pendente(loja, 1)
    assert g is not None and g.status_sugestao is StatusSugestao.SUGERIDA
    assert g.sugestao is not None and g.sugestao.modelo == "Moto G6"
    assert ctx.commits == 2


async def test_sugestao_nunca_altera_preco_quantidade_ou_disponibilidade_do_pendente() -> None:
    ctx = Contexto(SugeridorFalso())
    loja = uuid4()
    await ctx.fila(loja, 1)
    antes = (await ctx.repo.obter_pendente(loja, 1)).pendente  # type: ignore[union-attr]
    await ctx.caso.executar()
    depois = (await ctx.repo.obter_pendente(loja, 1)).pendente  # type: ignore[union-attr]
    assert depois == antes
    assert depois.item.preco == antes.item.preco
    assert depois.item.quantidade == antes.item.quantidade
    assert depois.item.disponibilidade == antes.item.disponibilidade


async def test_sugestao_invalida_fica_invalida_e_nao_e_pedida_de_novo() -> None:
    ctx = Contexto(SugeridorFalso(_ok(modelo="x" * 200)))
    loja = uuid4()
    await ctx.fila(loja, 1)
    assert await ctx.caso.executar() == 0
    assert await ctx.status(loja, 1) is StatusSugestao.INVALIDA
    assert await ctx.caso.executar() == 0
    assert len(ctx.sugeridor.chamadas) == 1


async def test_ia_sem_resposta_vira_invalida() -> None:
    ctx = Contexto(SugeridorFalso(None))
    loja = uuid4()
    await ctx.fila(loja, 1)
    await ctx.caso.executar()
    assert await ctx.status(loja, 1) is StatusSugestao.INVALIDA


async def test_erro_da_ia_fica_erro_so_volta_no_dia_seguinte() -> None:
    """EQ-426: o erro era repetido a cada 5 minutos; agora so no dia seguinte (Brasilia)."""
    ctx = Contexto(SugeridorFalso(LLMIndisponivel("fora"), _ok()))
    loja = uuid4()
    await ctx.fila(loja, 1)
    assert await ctx.caso.executar() == 0
    assert await ctx.status(loja, 1) is StatusSugestao.ERRO
    # mesma data: nao tenta de novo
    assert await ctx.caso.executar() == 0
    assert len(ctx.sugeridor.chamadas) == 1
    ctx.relogio.t = T0 + timedelta(days=1)
    assert await ctx.caso.executar() == 1
    assert await ctx.status(loja, 1) is StatusSugestao.SUGERIDA


async def test_erro_da_ia_vai_para_o_log_com_loja_item_e_motivo(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """EQ-426: em producao as chamadas falhavam (modelo errado para o provedor) sem nada no log."""
    ctx = Contexto(
        SugeridorFalso(LLMIndisponivel("modelo nao existe", status=404, modelo="claude-haiku-5-5"))
    )
    loja = uuid4()
    await ctx.fila(loja, 7)
    with caplog.at_level(logging.WARNING, logger="app.application.sugerir_cadastro"):
        await ctx.caso.executar()
    (registro,) = [r for r in caplog.records if r.name == "app.application.sugerir_cadastro"]
    assert registro.levelno == logging.WARNING
    assert registro.getMessage() == "sugestao do cadastro falhou"
    assert registro.__dict__["loja_id"] == str(loja)
    assert registro.__dict__["erp_produto_id"] == 7
    assert registro.__dict__["status"] == 404
    assert registro.__dict__["modelo"] == "claude-haiku-5-5"
    assert registro.__dict__["motivo"] == "modelo nao existe"


async def test_erro_num_item_nao_perde_os_outros() -> None:
    ctx = Contexto(SugeridorFalso(LLMIndisponivel("fora"), _ok()))
    loja = uuid4()
    await ctx.fila(loja, 1, 2)
    assert await ctx.caso.executar() == 1
    assert await ctx.status(loja, 1) is StatusSugestao.ERRO
    assert await ctx.status(loja, 2) is StatusSugestao.SUGERIDA
    assert ctx.commits == 2


async def test_teto_atingido_marca_teto_sem_chamar_a_ia_e_volta_no_dia_seguinte() -> None:
    ctx = Contexto(SugeridorFalso(), teto=2)
    loja = uuid4()
    await ctx.fila(loja, 1, 2, 3)
    assert await ctx.caso.executar() == 2
    assert len(ctx.sugeridor.chamadas) == 2
    assert await ctx.status(loja, 3) is StatusSugestao.TETO

    # mesma data: continua no teto, a IA nao e chamada
    assert await ctx.caso.executar() == 0
    assert len(ctx.sugeridor.chamadas) == 2

    ctx.relogio.t = T0 + timedelta(days=1)
    assert await ctx.caso.executar() == 1
    assert await ctx.status(loja, 3) is StatusSugestao.SUGERIDA


async def test_teto_e_por_loja_e_conta_o_dia_de_brasilia() -> None:
    # 02h UTC = 23h do dia anterior em Brasilia
    ctx = Contexto(
        SugeridorFalso(), teto=1, relogio=Relogio(datetime(2026, 12, 16, 2, 0, tzinfo=UTC))
    )
    a, b = uuid4(), uuid4()
    await ctx.fila(a, 1, 2)
    await ctx.fila(b, 1)
    assert await ctx.caso.executar() == 2  # uma de cada loja
    assert await ctx.status(a, 2) is StatusSugestao.TETO
    # 04h UTC = 01h de 16/12 em Brasilia: dia novo, o contador de 15/12 nao vale mais
    ctx.relogio.t = datetime(2026, 12, 16, 4, 0, tzinfo=UTC)
    assert await ctx.caso.executar() == 1
    assert await ctx.status(a, 2) is StatusSugestao.SUGERIDA


async def test_marcas_sao_as_conhecidas_mais_a_do_item() -> None:
    ctx = Contexto(SugeridorFalso())
    loja = uuid4()
    await ctx.repo.registrar_leitura(
        loja,
        [pendente(1, marca="Marca Rara"), pendente(2, marca=None)],
        VAZIO,
        em=T0 - timedelta(hours=1),
    )
    await ctx.caso.executar()
    com_marca, sem_marca = ctx.sugeridor.chamadas
    assert "Marca Rara" in com_marca[1] and "Apple" in com_marca[1]
    assert "Marca Rara" not in sem_marca[1] and "Apple" in sem_marca[1]


async def test_marca_da_ia_fora_da_lista_e_descartada_mas_a_sugestao_vale() -> None:
    ctx = Contexto(SugeridorFalso(_ok(marca="Inventada")))
    loja = uuid4()
    await ctx.fila(loja, 1)
    await ctx.caso.executar()
    g = await ctx.repo.obter_pendente(loja, 1)
    assert g is not None and g.sugestao is not None and g.sugestao.marca is None


async def test_respeita_o_limite_da_rodada() -> None:
    ctx = Contexto(SugeridorFalso())
    loja = uuid4()
    await ctx.fila(loja, 1, 2, 3)
    assert await ctx.caso.executar(limite=2) == 2
    assert await ctx.status(loja, 3) is None


async def test_loja_no_teto_nao_ocupa_a_rodada_das_outras() -> None:
    """EQ-318: a loja no teto, com mais pendentes que o limite, deixava as outras sem sugestao."""
    ctx = Contexto(SugeridorFalso(), teto=1)
    a, b = uuid4(), uuid4()
    await ctx.fila(a, 1, 2, 3)  # pendentes mais antigos
    assert await ctx.caso.executar(limite=1) == 1  # a loja A gasta o teto de hoje
    await ctx.repo.registrar_leitura(
        b, [pendente(9)], VAZIO, em=T0 - timedelta(minutes=5)
    )  # criada depois dos da A
    assert await ctx.caso.executar(limite=2) == 1
    assert await ctx.status(b, 9) is StatusSugestao.SUGERIDA
    assert await ctx.status(a, 2) is None  # nem foi marcada como teto: nem entrou na rodada
