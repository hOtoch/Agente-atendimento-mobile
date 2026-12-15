"""Caso de uso `SincronizarEstoqueErp`: leitura inteira ou nada, relatorio e cron.

Fonte do ERP falsa em memoria (a porta `FonteEstoqueErp`); nenhuma rede.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import UUID, uuid4

import pytest

from app.application.cadastro_erp_memoria import RepositorioCadastroErpMemoria
from app.application.config.memoria import MemoriaConexaoErp, MemoriaEstoqueLocal
from app.application.config.modelos import LinhaEstoqueLocal
from app.application.estoque import EstoqueIndisponivel
from app.application.estoque_erp import (
    STATUS_CHAVE_RECUSADA,
    ErpChaveRecusada,
    FonteEstoqueErp,
    LeituraErp,
    LojaSemChaveErp,
    SincronizarEstoqueErp,
)
from app.application.relogio import RelogioFalso
from app.application.taxas_erp import ResultadoTaxasErp, SincronizarTaxasErp
from app.domain.cadastro_erp import Pendente, RegrasCadastroErp, VistosErp
from app.domain.conexao_erp import ConexaoErp, UnidadeErp
from app.domain.estoque import Condicao
from app.domain.oferta import MotivoDescarte
from app.domain.valores import Capacidade, Dinheiro, ModeloAparelho

AGORA = datetime(2026, 11, 22, 12, 0, tzinfo=UTC)


def linha(
    sku: str, *, preco: str = "4200", erp_id: int | None = None, gb: int = 256
) -> LinhaEstoqueLocal:
    return LinhaEstoqueLocal(
        sku=sku,
        modelo=ModeloAparelho.de("iPhone 15 Pro", "Apple"),
        capacidade=Capacidade(gb),
        cor="Preto",
        condicao=Condicao.SEMINOVO,
        preco_pix=Dinheiro.de(Decimal(preco)),
        quantidade=1,
        bateria_pct=None,
        erp_produto_id=erp_id,
    )


class ErroDeConexao(EstoqueIndisponivel):
    retentavel = True
    codigo = "falha_de_rede"


@dataclass
class UnidadeFalsa:
    """O que o ERP devolveu para uma unidade: itens por tag de loja (o 'filtro')."""

    por_loja: Mapping[str | None, Sequence[LinhaEstoqueLocal]]
    lidos: int | None = None
    descartes: Mapping[MotivoDescarte, int] = field(default_factory=dict)
    pendentes: Sequence[Pendente] = ()
    vistos: VistosErp | None = None
    regras_recebidas: list[RegrasCadastroErp] = field(default_factory=list)

    def para_loja(self, filtro_loja: str | None, regras: RegrasCadastroErp) -> LeituraErp:
        self.regras_recebidas.append(regras)
        linhas = tuple(self.por_loja.get(filtro_loja, ()))
        total = sum(len(v) for v in self.por_loja.values())
        lidos = self.lidos if self.lidos is not None else total + sum(self.descartes.values())
        return LeituraErp(
            linhas=linhas,
            lidos=lidos,
            outra_loja=total - len(linhas),
            descartes=dict(self.descartes),
            pendentes=tuple(self.pendentes),
            vistos=self.vistos,
        )


class FonteFalsa:
    def __init__(
        self,
        relogio: RelogioFalso,
        unidades: Mapping[int, UnidadeFalsa] | None = None,
        *,
        segundos_por_leitura: float = 0.0,
    ) -> None:
        self.relogio = relogio
        self.unidades: dict[int, UnidadeFalsa] = dict(unidades or {})
        self.falhas: dict[int, Exception] = {}
        self.existentes: set[int] = set(self.unidades)
        self.lidas: list[int] = []
        self.falha_lista: Exception | None = None
        self.segundos_por_leitura = segundos_por_leitura

    async def ler_unidade(self, system_unit_id: int) -> UnidadeFalsa:
        self.lidas.append(system_unit_id)
        self.relogio.avancar(self.segundos_por_leitura)
        if system_unit_id in self.falhas:
            raise self.falhas[system_unit_id]
        return self.unidades[system_unit_id]

    async def ler(self, conexao: ConexaoErp) -> LeituraErp:
        unidade = await self.ler_unidade(conexao.system_unit_id)
        return unidade.para_loja(conexao.filtro_loja, RegrasCadastroErp.padrao())

    async def unidade_existe(self, system_unit_id: int) -> bool:
        if system_unit_id in self.falhas:
            raise self.falhas[system_unit_id]
        return system_unit_id in self.existentes

    async def listar_unidades(self) -> list[UnidadeErp]:
        if self.falha_lista is not None:
            raise self.falha_lista
        return [UnidadeErp(u, f"Unidade {u}") for u in sorted(self.existentes)]


class FontesFalsas:
    """`FontesErpPorLoja`: uma fonte padrao para todas as lojas, com excecoes por loja.

    `None` para uma loja = ela ainda nao colou a chave.
    """

    def __init__(self, padrao: FonteEstoqueErp | None) -> None:
        self.padrao = padrao
        self.por_loja: dict[UUID, FonteEstoqueErp | None] = {}
        self.pedidas: list[UUID] = []
        self.quebradas: set[UUID] = set()

    async def para_loja(self, loja_id: UUID) -> FonteEstoqueErp | None:
        self.pedidas.append(loja_id)
        if loja_id in self.quebradas:
            raise RuntimeError("banco caiu")
        if loja_id in self.por_loja:
            return self.por_loja[loja_id]
        return self.padrao


class EstoqueQueFalhaAoGravar(MemoriaEstoqueLocal):
    async def substituir(self, loja_id: UUID, linhas: Sequence[LinhaEstoqueLocal]) -> None:
        raise RuntimeError("banco caiu")


@dataclass
class Cenario:
    caso: SincronizarEstoqueErp
    fonte: FonteFalsa
    fontes: FontesFalsas
    conexoes: MemoriaConexaoErp
    estoque: MemoriaEstoqueLocal
    cadastro: RepositorioCadastroErpMemoria
    relogio: RelogioFalso
    relogio_parede: list[datetime]
    transacoes: list[str]

    def passar(self, **kw: float) -> None:
        self.relogio_parede[0] += timedelta(**kw)

    async def ligar(self, **campos: object) -> ConexaoErp:
        base: dict[str, object] = {"loja_id": uuid4(), "system_unit_id": 4, "ativo": True}
        conexao = ConexaoErp(**{**base, **campos})  # type: ignore[arg-type]
        await self.conexoes.salvar(conexao)
        return conexao

    async def estado(self, conexao: ConexaoErp) -> ConexaoErp:
        atual = await self.conexoes.obter(conexao.loja_id)
        assert atual is not None
        return atual


def montar(
    unidades: Mapping[int, UnidadeFalsa] | None = None,
    *,
    estoque: MemoriaEstoqueLocal | None = None,
    segundos_por_leitura: float = 0.0,
    taxas: SincronizarTaxasErp | None = None,
) -> Cenario:
    relogio = RelogioFalso()
    fonte = FonteFalsa(relogio, unidades, segundos_por_leitura=segundos_por_leitura)
    conexoes = MemoriaConexaoErp()
    estoque = estoque or MemoriaEstoqueLocal()
    relogio_parede = [AGORA]
    transacoes: list[str] = []

    async def commit() -> None:
        transacoes.append("commit")

    async def rollback() -> None:
        transacoes.append("rollback")

    fontes = FontesFalsas(fonte)
    cadastro = RepositorioCadastroErpMemoria()
    caso = SincronizarEstoqueErp(
        conexoes,
        estoque,
        fontes,
        cadastro,
        relogio=relogio,
        agora=lambda: relogio_parede[0],
        commit=commit,
        rollback=rollback,
        taxas=taxas,
    )
    return Cenario(
        caso, fonte, fontes, conexoes, estoque, cadastro, relogio, relogio_parede, transacoes
    )


UNIDADE_4 = UnidadeFalsa({None: [linha("A-1", erp_id=11), linha("A-2", erp_id=12, gb=512)]})


# --- sincronizar uma loja ----------------------------------------------------------------------


async def test_sincroniza_substitui_o_estoque_e_grava_status_ok_com_relatorio() -> None:
    c = montar(
        {
            4: UnidadeFalsa(
                {None: [linha("A-1", erp_id=11)]}, lidos=5, descartes={MotivoDescarte.SEM_PRECO: 2}
            )
        },
        segundos_por_leitura=2.5,
    )
    conexao = await c.ligar()
    await c.estoque.substituir(conexao.loja_id, [linha("VELHO")])

    resultado = await c.caso.sincronizar(conexao)

    assert resultado.status == "ok"
    assert [x.sku for x in await c.estoque.listar(conexao.loja_id)] == ["A-1"]
    assert (await c.estoque.listar(conexao.loja_id))[0].erp_produto_id == 11
    gravada = await c.estado(conexao)
    assert gravada.ultimo_status == "ok"
    assert gravada.ultima_sincronizacao_em == AGORA
    assert gravada.ultimo_relatorio == {
        "lidos": 5,
        "importados": 1,
        "outra_loja": 0,
        "descartados": 2,
        "por_motivo": {"sem_preco": 2},
        "pendentes": 0,
        "pendentes_por_motivo": {},
        "queda_forte": False,
        "duracao_s": 2.5,
    }
    assert resultado.relatorio == gravada.ultimo_relatorio
    assert c.transacoes == ["commit"]


async def test_rodar_duas_vezes_da_o_mesmo_estoque() -> None:
    c = montar({4: UNIDADE_4})
    conexao = await c.ligar()
    await c.caso.sincronizar(conexao)
    primeiro = await c.estoque.listar(conexao.loja_id)
    await c.caso.sincronizar(conexao)
    assert await c.estoque.listar(conexao.loja_id) == primeiro
    assert len(primeiro) == 2


async def test_falha_na_leitura_mantem_o_ultimo_estoque_bom_e_grava_erro() -> None:
    c = montar({4: UNIDADE_4})
    conexao = await c.ligar()
    await c.caso.sincronizar(conexao)
    antes = await c.estoque.listar(conexao.loja_id)
    c.fonte.falhas[4] = ErroDeConexao("Mercado Phone respondeu HTTP 503")
    c.passar(minutes=15)

    resultado = await c.caso.sincronizar(await c.estado(conexao))

    assert resultado.status == "erro"
    assert await c.estoque.listar(conexao.loja_id) == antes
    gravada = await c.estado(conexao)
    assert gravada.ultimo_status == "erro"
    assert gravada.ultima_sincronizacao_em == AGORA + timedelta(minutes=15)
    assert gravada.ultimo_relatorio is not None
    assert "Mercado Phone respondeu HTTP 503" in gravada.ultimo_relatorio["erro"]
    assert gravada.ultimo_relatorio["retentavel"] is True
    assert gravada.ultimo_relatorio["codigo"] == "falha_de_rede"
    assert "duracao_s" in gravada.ultimo_relatorio


async def test_falha_ao_gravar_o_estoque_desfaz_a_transacao_e_grava_erro() -> None:
    c = montar({4: UNIDADE_4}, estoque=EstoqueQueFalhaAoGravar())
    conexao = await c.ligar()

    resultado = await c.caso.sincronizar(conexao)

    assert resultado.status == "erro"
    assert c.transacoes == ["rollback", "commit"]  # desfaz a tentativa e confirma so o status
    gravada = await c.estado(conexao)
    assert gravada.ultimo_status == "erro"
    assert gravada.ultimo_relatorio is not None
    assert "Erro inesperado" in gravada.ultimo_relatorio["erro"]


async def test_leitura_vazia_nao_apaga_o_estoque() -> None:
    c = montar({4: UnidadeFalsa({})})
    conexao = await c.ligar()
    await c.estoque.substituir(conexao.loja_id, [linha("VELHO")])

    resultado = await c.caso.sincronizar(conexao)

    assert resultado.status == "erro"
    assert [x.sku for x in await c.estoque.listar(conexao.loja_id)] == ["VELHO"]
    assert "nenhum item" in resultado.relatorio["erro"].lower()


async def test_nada_importado_de_um_inventario_com_itens_nao_apaga_o_estoque() -> None:
    # filtro de loja errado: o ERP tem itens, mas nenhum e desta loja
    c = montar({4: UnidadeFalsa({"Loja B": [linha("B-1", erp_id=1)]})})
    conexao = await c.ligar(filtro_loja="Loja A")
    await c.estoque.substituir(conexao.loja_id, [linha("VELHO")])

    resultado = await c.caso.sincronizar(conexao)

    assert resultado.status == "erro"
    assert [x.sku for x in await c.estoque.listar(conexao.loja_id)] == ["VELHO"]
    assert "filtro" in resultado.relatorio["erro"].lower()
    assert resultado.relatorio["lidos"] == 1
    assert resultado.relatorio["outra_loja"] == 1


async def test_sku_duplicado_mantem_o_primeiro_e_conta_como_descarte() -> None:
    c = montar(
        {
            4: UnidadeFalsa(
                {
                    None: [
                        linha("A-1", preco="100", erp_id=1),
                        linha("A-1", preco="999", erp_id=2),
                        linha("A-2", gb=512),
                    ]
                }
            )
        }
    )
    conexao = await c.ligar()

    resultado = await c.caso.sincronizar(conexao)

    assert resultado.status == "ok"
    guardadas = await c.estoque.listar(conexao.loja_id)
    assert [(x.sku, x.erp_produto_id) for x in guardadas] == [("A-1", 1), ("A-2", None)]
    assert resultado.relatorio["importados"] == 2
    assert resultado.relatorio["por_motivo"] == {"sku_duplicado": 1}
    assert resultado.relatorio["descartados"] == 1


async def test_sincronizar_manual_funciona_com_a_conexao_inativa() -> None:
    c = montar({4: UNIDADE_4})
    conexao = await c.ligar(ativo=False)
    resultado = await c.caso.sincronizar(conexao)
    assert resultado.status == "ok"


# --- testar conexao ----------------------------------------------------------------------------


async def test_testar_lista_unidades_e_confirma_a_salva() -> None:
    c = montar({4: UNIDADE_4, 5: UNIDADE_4})
    teste = await c.caso.testar(uuid4(), 4)
    assert teste.ok is True
    assert teste.codigo is None
    assert teste.unidades == (UnidadeErp(4, "Unidade 4"), UnidadeErp(5, "Unidade 5"))
    assert teste.unidade_salva_presente is True
    assert "4" in teste.mensagem


async def test_testar_sem_conexao_salva_nao_exige_unidade() -> None:
    c = montar({4: UNIDADE_4, 5: UNIDADE_4})
    teste = await c.caso.testar(uuid4(), None)
    assert teste.ok is True
    assert teste.codigo is None
    assert [u.system_unit_id for u in teste.unidades] == [4, 5]
    assert teste.unidade_salva_presente is None


async def test_testar_unidade_salva_ausente_da_a_lista_para_escolher_de_novo() -> None:
    c = montar({4: UNIDADE_4})
    teste = await c.caso.testar(uuid4(), 99)
    assert teste.ok is False
    assert teste.codigo == "unidade_ausente"
    assert teste.unidade_salva_presente is False
    assert [u.system_unit_id for u in teste.unidades] == [4]
    assert teste.mensagem == "A loja escolhida não está nesta chave."


async def test_testar_chave_sem_lojas() -> None:
    c = montar({})
    teste = await c.caso.testar(uuid4(), 4)
    assert teste.ok is False
    assert teste.codigo == "sem_unidades"
    assert teste.unidades == ()
    assert "nenhuma loja liberada" in teste.mensagem


async def test_testar_com_erp_fora_nao_levanta() -> None:
    c = montar({4: UNIDADE_4})
    c.fonte.falha_lista = ErroDeConexao("timeout")
    teste = await c.caso.testar(uuid4(), 4)
    assert teste.ok is False
    assert teste.codigo == "erp_indisponivel"
    assert teste.mensagem == "Não foi possível falar com o Mercado Phone agora."


async def test_testar_com_chave_recusada() -> None:
    c = montar({4: UNIDADE_4})
    c.fonte.falha_lista = ErpChaveRecusada("invalid_key")
    teste = await c.caso.testar(uuid4(), 4)
    assert (teste.ok, teste.codigo) == (False, STATUS_CHAVE_RECUSADA)
    assert teste.mensagem == "O Mercado Phone recusou a chave. Gere uma nova e cole aqui."
    assert "invalid_key" not in teste.mensagem


async def test_testar_sem_chave_levanta_loja_sem_chave() -> None:
    c = montar({4: UNIDADE_4})
    loja = uuid4()
    c.fontes.por_loja[loja] = None
    with pytest.raises(LojaSemChaveErp):
        await c.caso.testar(loja, 4)


async def test_testar_usa_a_fonte_da_loja_e_nao_grava_nada() -> None:
    c = montar({4: UNIDADE_4})
    conexao = await c.ligar()
    await c.caso.testar(conexao.loja_id, conexao.system_unit_id)
    assert c.fontes.pedidas == [conexao.loja_id]
    assert (await c.estado(conexao)).ultimo_status is None
    assert await c.estoque.listar(conexao.loja_id) == []


# --- chave por loja ----------------------------------------------------------------------------


async def test_sincronizar_sem_chave_levanta_e_nao_grava_status() -> None:
    c = montar({4: UNIDADE_4})
    conexao = await c.ligar()
    c.fontes.por_loja[conexao.loja_id] = None
    with pytest.raises(LojaSemChaveErp):
        await c.caso.sincronizar(conexao)
    assert (await c.estado(conexao)).ultimo_status is None


async def test_chave_recusada_mantem_estoque_e_status() -> None:
    c = montar({4: UNIDADE_4})
    conexao = await c.ligar()
    await c.caso.sincronizar(conexao)
    antes = await c.estoque.listar(conexao.loja_id)
    c.fonte.falhas[4] = ErpChaveRecusada("401 invalid_key")
    c.passar(minutes=15)

    resultado = await c.caso.sincronizar(await c.estado(conexao))

    assert resultado.status == STATUS_CHAVE_RECUSADA
    assert await c.estoque.listar(conexao.loja_id) == antes
    gravada = await c.estado(conexao)
    assert gravada.ultimo_status == "chave_recusada"
    assert gravada.ultimo_relatorio is not None
    assert gravada.ultimo_relatorio["erro"] == (
        "O Mercado Phone recusou a chave. Gere uma nova e cole aqui."
    )
    assert gravada.ultimo_relatorio["codigo"] == "chave_recusada"
    assert "invalid_key" not in str(gravada.ultimo_relatorio)


async def test_chave_recusada_na_rodada_tenta_de_novo_na_seguinte() -> None:
    c = montar({4: UNIDADE_4})
    conexao = await c.ligar(intervalo_min=15)
    c.fonte.falhas[4] = ErpChaveRecusada("revogada")
    (r1,) = await c.caso.sincronizar_vencidas()
    assert r1.status == STATUS_CHAVE_RECUSADA

    del c.fonte.falhas[4]  # o dono colou uma chave nova
    c.passar(minutes=15)
    (r2,) = await c.caso.sincronizar_vencidas()

    assert r2.status == "ok"
    assert (await c.estado(conexao)).ultimo_status == "ok"
    assert len(await c.estoque.listar(conexao.loja_id)) == 2


async def test_vencidas_usam_fonte_da_loja() -> None:
    relogio = RelogioFalso()
    fonte_a = FonteFalsa(relogio, {4: UnidadeFalsa({None: [linha("A-1", erp_id=1)]})})
    fonte_b = FonteFalsa(relogio, {4: UnidadeFalsa({None: [linha("B-1", erp_id=2)]})})
    c = montar({4: UNIDADE_4})
    loja_a = await c.ligar(system_unit_id=4)
    loja_b = await c.ligar(system_unit_id=4)
    c.fontes.por_loja[loja_a.loja_id] = fonte_a
    c.fontes.por_loja[loja_b.loja_id] = fonte_b

    resultados = await c.caso.sincronizar_vencidas()

    assert [r.status for r in resultados] == ["ok", "ok"]
    assert [x.sku for x in await c.estoque.listar(loja_a.loja_id)] == ["A-1"]
    assert [x.sku for x in await c.estoque.listar(loja_b.loja_id)] == ["B-1"]
    assert fonte_a.lidas == [4] and fonte_b.lidas == [4]
    assert c.fonte.lidas == []


async def test_vencidas_pula_a_loja_sem_chave_sem_erro_e_sem_status() -> None:
    c = montar({4: UNIDADE_4})
    sem_chave = await c.ligar(system_unit_id=4)
    com_chave = await c.ligar(system_unit_id=4)
    c.fontes.por_loja[sem_chave.loja_id] = None

    resultados = await c.caso.sincronizar_vencidas()

    assert [r.loja_id for r in resultados] == [com_chave.loja_id]
    assert (await c.estado(sem_chave)).ultimo_status is None
    assert await c.estoque.listar(sem_chave.loja_id) == []


async def test_vencidas_chave_recusada_de_uma_loja_nao_impede_as_outras() -> None:
    relogio = RelogioFalso()
    ruim = FonteFalsa(relogio, {4: UNIDADE_4})
    ruim.falhas[4] = ErpChaveRecusada("revogada")
    c = montar({4: UNIDADE_4})
    loja_ruim = await c.ligar(system_unit_id=4)
    loja_boa = await c.ligar(system_unit_id=4)
    c.fontes.por_loja[loja_ruim.loja_id] = ruim

    resultados = await c.caso.sincronizar_vencidas()

    assert {r.loja_id: r.status for r in resultados} == {
        loja_ruim.loja_id: STATUS_CHAVE_RECUSADA,
        loja_boa.loja_id: "ok",
    }


async def test_vencidas_erro_ao_obter_a_fonte_de_uma_loja_nao_derruba_a_rodada() -> None:
    c = montar({4: UNIDADE_4})
    ruim = await c.ligar()
    boa = await c.ligar()
    c.fontes.quebradas.add(ruim.loja_id)

    resultados = await c.caso.sincronizar_vencidas()

    assert [r.loja_id for r in resultados] == [boa.loja_id]


# --- cron --------------------------------------------------------------------------------------


async def test_cron_sincroniza_quem_nunca_sincronizou_e_pula_quem_ainda_nao_venceu() -> None:
    c = montar({4: UNIDADE_4})
    nova = await c.ligar()
    recente = await c.ligar(ultima_sincronizacao_em=AGORA - timedelta(minutes=3))
    vencida = await c.ligar(ultima_sincronizacao_em=AGORA - timedelta(minutes=20))

    resultados = await c.caso.sincronizar_vencidas()

    assert {r.loja_id for r in resultados} == {nova.loja_id, vencida.loja_id}
    assert await c.estoque.listar(recente.loja_id) == []
    assert len(await c.estoque.listar(nova.loja_id)) == 2


async def test_cron_com_relogio_fake_respeita_o_intervalo_de_cada_loja() -> None:
    c = montar({4: UNIDADE_4})
    conexao = await c.ligar(intervalo_min=15)

    assert len(await c.caso.sincronizar_vencidas()) == 1  # primeira vez
    for _ in range(2):  # ticks de 5 em 5 minutos
        c.passar(minutes=5)
        assert await c.caso.sincronizar_vencidas() == []
    c.passar(minutes=5)  # 15 min depois
    assert len(await c.caso.sincronizar_vencidas()) == 1
    assert (await c.estado(conexao)).ultima_sincronizacao_em == AGORA + timedelta(minutes=15)


async def test_cron_ignora_loja_inativa_e_loja_sem_conexao() -> None:
    c = montar({4: UNIDADE_4})
    inativa = await c.ligar(ativo=False)
    resultados = await c.caso.sincronizar_vencidas()  # a outra loja nunca teve conexao
    assert resultados == []
    assert c.fonte.lidas == []
    assert (await c.estado(inativa)).ultimo_status is None


async def test_cron_le_cada_unidade_uma_vez_e_aplica_o_filtro_de_cada_loja() -> None:
    unidade = UnidadeFalsa(
        {
            "Loja A": [linha("A-1", erp_id=1), linha("A-2", erp_id=2, gb=512)],
            "Loja B": [linha("B-1", erp_id=3)],
        }
    )
    c = montar({4: unidade})
    loja_a = await c.ligar(filtro_loja="Loja A")
    loja_b = await c.ligar(filtro_loja="Loja B")

    resultados = await c.caso.sincronizar_vencidas()

    assert c.fonte.lidas == [4]  # uma leitura so
    assert [x.status for x in resultados] == ["ok", "ok"]
    assert [x.sku for x in await c.estoque.listar(loja_a.loja_id)] == ["A-1", "A-2"]
    assert [x.sku for x in await c.estoque.listar(loja_b.loja_id)] == ["B-1"]
    assert (await c.estado(loja_a)).ultimo_relatorio is not None
    assert (await c.estado(loja_a)).ultimo_relatorio["outra_loja"] == 1  # type: ignore[index]


async def test_cron_unidade_compartilhada_com_falha_marca_erro_nas_duas_lojas() -> None:
    c = montar({4: UnidadeFalsa({"Loja A": [linha("A-1")], "Loja B": [linha("B-1")]})})
    loja_a = await c.ligar(filtro_loja="Loja A")
    loja_b = await c.ligar(filtro_loja="Loja B")
    await c.estoque.substituir(loja_a.loja_id, [linha("VELHO")])
    c.fonte.falhas[4] = ErroDeConexao("fora do ar")

    resultados = await c.caso.sincronizar_vencidas()

    assert c.fonte.lidas == [4]
    assert [x.status for x in resultados] == ["erro", "erro"]
    assert [x.sku for x in await c.estoque.listar(loja_a.loja_id)] == ["VELHO"]
    assert (await c.estado(loja_b)).ultimo_status == "erro"


async def test_cron_falha_de_uma_unidade_nao_impede_as_outras() -> None:
    c = montar({4: UNIDADE_4, 5: UNIDADE_4})
    ruim = await c.ligar(system_unit_id=4)
    boa = await c.ligar(system_unit_id=5)
    c.fonte.falhas[4] = ErroDeConexao("fora do ar")

    resultados = await c.caso.sincronizar_vencidas()

    assert {r.loja_id: r.status for r in resultados} == {ruim.loja_id: "erro", boa.loja_id: "ok"}
    assert len(await c.estoque.listar(boa.loja_id)) == 2


# --- catalogo limpo na entrada (#101) ------------------------------------------------------------


def _linha_cor(sku: str, cor: str, *, gb: int = 256, qtd: int = 1) -> LinhaEstoqueLocal:
    base = linha(sku)
    return LinhaEstoqueLocal(
        sku=sku,
        modelo=base.modelo,
        capacidade=Capacidade(gb),
        cor=cor,
        condicao=Condicao.NOVO,
        preco_pix=base.preco_pix,
        quantidade=qtd,
        bateria_pct=None,
    )


async def test_sincronizacao_grava_cor_normalizada_soma_iguais_e_relata_desconhecida() -> None:
    c = montar(
        {
            4: UnidadeFalsa(
                {
                    None: [
                        _linha_cor("A", "Deserte Titanium", qtd=2),
                        _linha_cor("B", "Desert Titanium", qtd=1),
                        _linha_cor("C", "Xablau", gb=512),
                    ]
                }
            )
        }
    )
    conexao = await c.ligar()

    resultado = await c.caso.sincronizar(conexao)

    gravadas = await c.estoque.listar(conexao.loja_id)
    assert [(x.sku, x.cor, x.quantidade) for x in gravadas] == [
        ("A", "Desert Titanium", 3),
        ("C", "Xablau", 1),
    ]
    assert resultado.relatorio["importados"] == 2
    assert resultado.relatorio["mesclados"] == 1
    assert resultado.relatorio["cores_desconhecidas"] == {"Xablau": 1}


async def test_estoque_ja_gravado_e_renormalizado_na_proxima_sincronizacao() -> None:
    c = montar({4: UnidadeFalsa({None: [_linha_cor("A", "Deserte Titanium")]})})
    conexao = await c.ligar()
    await c.estoque.substituir(conexao.loja_id, [_linha_cor("A", "Deserte Titanium")])
    await c.caso.sincronizar(conexao)
    assert [x.cor for x in await c.estoque.listar(conexao.loja_id)] == ["Desert Titanium"]


# --- taxas do ERP (spec 038): depois do estoque, com falha isolada ----------------------------


class TaxasEspia:
    """Faz as vezes de `SincronizarTaxasErp`: guarda as chamadas e o estoque no momento delas."""

    def __init__(self, estoque: MemoriaEstoqueLocal) -> None:
        self.estoque = estoque
        self.chamadas: list[tuple[UUID, int]] = []
        self.status = "aplicado"
        self.falha: Exception | None = None

    async def sincronizar(self, conexao: ConexaoErp) -> ResultadoTaxasErp:
        if self.falha is not None:
            raise self.falha
        self.chamadas.append((conexao.loja_id, len(await self.estoque.listar(conexao.loja_id))))
        return ResultadoTaxasErp(conexao.loja_id, self.status, ("um aviso",))  # type: ignore[arg-type]


def _com_taxas(
    unidades: Mapping[int, UnidadeFalsa] | None = None,
) -> tuple[Cenario, TaxasEspia]:
    estoque = MemoriaEstoqueLocal()
    espia = TaxasEspia(estoque)
    c = montar(unidades, estoque=estoque, taxas=espia)  # type: ignore[arg-type]
    return c, espia


async def test_botao_sincroniza_as_taxas_depois_do_estoque_e_devolve_no_relatorio() -> None:
    c, taxas = _com_taxas({4: UNIDADE_4})
    conexao = await c.ligar()

    resultado = await c.caso.sincronizar(conexao)

    assert taxas.chamadas == [(conexao.loja_id, 2)]  # o estoque ja estava gravado
    assert resultado.status == "ok"
    assert resultado.relatorio["taxas"] == {"status": "aplicado", "avisos": ["um aviso"]}
    assert resultado.relatorio["lidos"] == 2  # o relatorio do estoque continua la


async def test_cron_sincroniza_as_taxas_de_cada_conexao_vencida() -> None:
    c, taxas = _com_taxas({4: UNIDADE_4, 5: UnidadeFalsa({None: [linha("B-1", erp_id=21)]})})
    a = await c.ligar(system_unit_id=4)
    b = await c.ligar(system_unit_id=5)

    resultados = await c.caso.sincronizar_vencidas()

    assert {r.loja_id for r in resultados} == {a.loja_id, b.loja_id}
    assert sorted(x[0] for x in taxas.chamadas) == sorted([a.loja_id, b.loja_id])
    assert all("taxas" in r.relatorio for r in resultados)


async def test_cron_nao_chama_taxas_de_conexao_que_nao_venceu() -> None:
    c, taxas = _com_taxas({4: UNIDADE_4})
    await c.ligar(ultima_sincronizacao_em=AGORA, intervalo_min=15)

    assert await c.caso.sincronizar_vencidas() == []
    assert taxas.chamadas == []


async def test_taxas_rodam_mesmo_com_o_estoque_falhando() -> None:
    c, taxas = _com_taxas({4: UNIDADE_4})
    c.fonte.falhas[4] = ErroDeConexao("Mercado Phone respondeu HTTP 503")
    conexao = await c.ligar()

    resultado = await c.caso.sincronizar(conexao)

    assert resultado.status == "erro"
    assert [x[0] for x in taxas.chamadas] == [conexao.loja_id]
    assert resultado.relatorio["taxas"]["status"] == "aplicado"
    assert (await c.estado(conexao)).ultimo_status == "erro"


async def test_falha_das_taxas_nao_derruba_estoque() -> None:
    c, taxas = _com_taxas({4: UNIDADE_4})
    taxas.falha = RuntimeError("taxas quebraram")  # nem o contrato de "nunca propaga" derruba
    conexao = await c.ligar()

    resultado = await c.caso.sincronizar(conexao)

    assert resultado.status == "ok"
    assert [x.sku for x in await c.estoque.listar(conexao.loja_id)] == ["A-1", "A-2"]
    assert (await c.estado(conexao)).ultimo_status == "ok"
    assert resultado.relatorio["taxas"]["status"] == "erro"


async def test_falha_das_taxas_no_cron_nao_atrapalha_as_outras_lojas() -> None:
    c, taxas = _com_taxas({4: UNIDADE_4})
    taxas.falha = RuntimeError("taxas quebraram")
    a = await c.ligar()
    b = await c.ligar()

    resultados = await c.caso.sincronizar_vencidas()

    assert [r.status for r in resultados] == ["ok", "ok"]
    assert len(await c.estoque.listar(a.loja_id)) == 2
    assert len(await c.estoque.listar(b.loja_id)) == 2


async def test_loja_sem_chave_no_botao_nao_chama_taxas() -> None:
    c, taxas = _com_taxas({4: UNIDADE_4})
    conexao = await c.ligar()
    c.fontes.por_loja[conexao.loja_id] = None

    with pytest.raises(LojaSemChaveErp):
        await c.caso.sincronizar(conexao)
    assert taxas.chamadas == []


async def test_sem_caso_de_taxas_o_relatorio_nao_muda() -> None:
    c = montar({4: UNIDADE_4})
    resultado = await c.caso.sincronizar(await c.ligar())
    assert "taxas" not in resultado.relatorio
