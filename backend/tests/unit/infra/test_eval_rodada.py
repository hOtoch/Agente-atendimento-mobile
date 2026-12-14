"""`ExecutorEvalPasso` (spec 036): a rodada do botao do admin, no worker, pela mesma funcao do CLI.

Sem API paga: a fabrica de LLM e sempre falsa (um LLM constante, sem estado).
"""

from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path

import pytest

from app.application.eval_curadoria import ItemEval, ResumoExecucao
from app.application.llm import (
    BlocoTexto,
    DefinicaoFerramenta,
    LLMPort,
    MensagemLLM,
    RespostaLLM,
    UsoTokens,
)
from app.domain.eval_curadoria import TIPO_CASO, TIPO_FUMACA
from app.infra.eval_rodada import ExecutorEvalPasso
from evals.passo.caso import carregar_casos, caso_para_dict, hash_do_caso
from evals.passo.fumaca import cenarios_da_fumaca
from evals.passo.llm import ChaveAusente
from tests.unit.evals.passo._apoio import caso_basico, cenario_so_oi

SONNET, HAIKU, JUIZ = "claude-sonnet-5-5", "claude-haiku-5-5", "gpt-6-luna"
TETO = Decimal("1.00")
TETO_FOLGADO = Decimal("10")
"""Os casos reais com Sonnet estimam mais de US$ 1: os testes deles usam um teto folgado."""


def _modelos() -> tuple[str, str, str]:
    return SONNET, HAIKU, JUIZ


class LLMConstante:
    """Responde sempre o mesmo texto, com o uso de tokens pedido (nunca toca a rede)."""

    def __init__(self, modelo: str, texto: str = "ok", entrada: int = 1_000) -> None:
        self.modelo = modelo
        self.texto = texto
        self.entrada = entrada
        self.chamadas = 0

    async def responder(
        self,
        sistema: list[str],
        mensagens: list[MensagemLLM],
        ferramentas: list[DefinicaoFerramenta],
        max_tokens: int = 1024,
    ) -> RespostaLLM:
        self.chamadas += 1
        return RespostaLLM(
            texto=self.texto,
            chamadas=[],
            mensagem_assistente=MensagemLLM("assistant", [BlocoTexto(self.texto)]),
            uso=UsoTokens(self.modelo, self.entrada, 50, 0, 0),
            motivo_parada="end_turn",
            modelo_usado=self.modelo,
        )


class Fabrica:
    def __init__(self, entrada: int = 1_000) -> None:
        self.pedidos: list[str] = []
        self.llms: list[LLMConstante] = []
        self._entrada = entrada

    def __call__(self, modelo: str) -> LLMPort:
        self.pedidos.append(modelo)
        llm = LLMConstante(modelo, entrada=self._entrada)
        self.llms.append(llm)
        return llm

    @property
    def chamadas(self) -> int:
        return sum(llm.chamadas for llm in self.llms)


def _proibida(modelo: str) -> LLMPort:
    raise AssertionError(f"a LLM nao podia ser pedida ({modelo})")


class Coletor:
    def __init__(self) -> None:
        self.itens: list[ItemEval] = []
        self.planejados: list[int] = []

    async def concluir(self, item: ItemEval) -> None:
        self.itens.append(item)

    async def planejar(self, total: int) -> None:
        self.planejados.append(total)


async def _rodar(
    executor: ExecutorEvalPasso, teto: Decimal = TETO
) -> tuple[ResumoExecucao, Coletor]:
    c = Coletor()
    resumo = await executor.executar(teto, c.concluir, c.planejar)
    return resumo, c


def _executor(fabrica: object, **kw: object) -> ExecutorEvalPasso:
    return ExecutorEvalPasso(fabrica, resolver_modelos=_modelos, **kw)  # type: ignore[arg-type]


# --- os casos reais do repositorio ---------------------------------------------------------------


async def test_um_item_por_caso_e_por_conversa_da_fumaca() -> None:
    casos = carregar_casos()
    fumaca = cenarios_da_fumaca()
    fabrica = Fabrica()
    resumo, c = await _rodar(_executor(fabrica), teto=TETO_FOLGADO)

    assert resumo.falha is None and resumo.parcial is None
    assert c.planejados == [len(casos) + len(fumaca)]
    do_caso = [i for i in c.itens if i.tipo == TIPO_CASO]
    da_fumaca = [i for i in c.itens if i.tipo == TIPO_FUMACA]
    assert [i.item_id for i in do_caso] == [k.id for k in casos]
    assert [i.item_id for i in da_fumaca] == [f"fumaca:{k.id}" for k in fumaca]
    por_id = {k.id: k for k in casos}
    for item in do_caso:
        assert item.caso_hash == hash_do_caso(por_id[item.item_id])
        assert "historico" in item.caso and item.titulo
        assert len(item.tentativas) == 3
        assert all("transcricao" in t and t["transcricao"] for t in item.tentativas)
    assert all(i.caso_hash == "" and i.caso == {} for i in da_fumaca)
    assert all(i.tentativas[0]["transcricao"] for i in da_fumaca)
    assert resumo.modelos == {"agente": SONNET, "cliente": HAIKU, "juiz": JUIZ}
    assert fabrica.pedidos[0] == SONNET


async def test_o_custo_do_item_e_a_soma_das_tentativas_e_o_do_resumo_a_da_rodada() -> None:
    resumo, c = await _rodar(_executor(Fabrica()), teto=TETO_FOLGADO)
    for item in c.itens:
        soma = sum((Decimal(t["custo_total_usd"]) for t in item.tentativas), Decimal(0))
        assert item.custo_usd == soma
    assert resumo.custo_usd > 0
    assert resumo.custo_usd >= sum((i.custo_usd for i in c.itens), Decimal(0))


# --- casos arquivados ----------------------------------------------------------------------------


async def test_caso_arquivado_no_curadoria_json_nao_roda(tmp_path: Path) -> None:
    pasta = tmp_path / "casos"
    pasta.mkdir()
    for nome, caso in (("a", caso_basico(id="caso_a")), ("b", caso_basico(id="caso_b"))):
        (pasta / f"{nome}.json").write_text(json.dumps(caso_para_dict(caso)), encoding="utf-8")
    (tmp_path / "curadoria.json").write_text(
        json.dumps(
            {
                "versao": 1,
                "casos": {"caso_b": {"situacao": "arquivado", "hash": "sha256:x"}},
            }
        ),
        encoding="utf-8",
    )
    executor = _executor(Fabrica(), pasta_casos=pasta, cenarios_fumaca=())
    resumo, c = await _rodar(executor)
    assert resumo.falha is None
    assert [i.item_id for i in c.itens] == ["caso_a"]
    assert c.planejados == [1]


# --- falhas e teto -------------------------------------------------------------------------------


async def test_sem_chave_falha_sem_gastar_nem_chamar_a_llm() -> None:
    def sem_chave(modelo: str) -> LLMPort:
        raise ChaveAusente("ANTHROPIC_API_KEY nao configurada (defina no .env ou no ambiente)")

    resumo, c = await _rodar(_executor(sem_chave, casos=[caso_basico()], cenarios_fumaca=()))
    assert resumo.falha is not None and "ANTHROPIC_API_KEY" in resumo.falha
    assert resumo.custo_usd == 0 and resumo.parcial is None
    assert c.itens == []


async def test_estimativa_acima_do_teto_falha_antes_de_gastar() -> None:
    resumo, c = await _rodar(_executor(_proibida), teto=Decimal("0.01"))
    assert resumo.falha is not None and "acima do teto" in resumo.falha
    assert resumo.custo_usd == 0
    assert c.itens == [] and c.planejados == []


async def test_modelo_sem_preco_falha_sem_gastar() -> None:
    executor = ExecutorEvalPasso(
        _proibida, resolver_modelos=lambda: ("modelo-que-nao-existe", HAIKU, JUIZ)
    )
    resumo, _ = await _rodar(executor)
    assert resumo.falha is not None and "modelo-que-nao-existe" in resumo.falha
    assert resumo.custo_usd == 0


async def test_teto_estourado_no_meio_vira_parcial() -> None:
    casos = [caso_basico(id="caso_1"), caso_basico(id="caso_2")]
    # cada tentativa gasta ~US$ 4 (2 milhoes de tokens de entrada no Sonnet): o teto de US$ 1
    # estoura na primeira, e o resto fica sem rodar
    fabrica = Fabrica(entrada=2_000_000)
    executor = _executor(fabrica, casos=casos, cenarios_fumaca=())
    resumo, c = await _rodar(executor)
    assert resumo.falha is None
    assert resumo.parcial is not None and "teto" in resumo.parcial
    assert resumo.custo_usd > TETO
    assert [i.item_id for i in c.itens] == ["caso_1", "caso_2"]
    assert c.itens[1].situacao == "nao_executado" and not c.itens[1].aprovado


async def test_excecao_da_rodada_sobe_para_o_chamador() -> None:
    class Quebra(LLMConstante):
        async def responder(self, *a: object, **k: object) -> RespostaLLM:
            raise RuntimeError("explodiu")

    def fabrica(modelo: str) -> LLMPort:
        return Quebra(modelo)

    async def concluir(item: ItemEval) -> None:
        raise RuntimeError("banco fora")

    executor = _executor(fabrica, casos=[caso_basico()], cenarios_fumaca=[cenario_so_oi()])
    with pytest.raises(RuntimeError, match="banco fora"):
        await executor.executar(TETO, concluir)
