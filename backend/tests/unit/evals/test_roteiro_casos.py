"""Os 18 casos do roteiro da Power no modo fake (CI, sem custo).

Casos que dependem de issues ainda abertas do M13 sao `xfail(strict=True)` apontando a issue:
quando a issue entra, o caso passa, o XPASS estrito quebra o teste e o orquestrador tira o
`xfail` do caso (campo `xfail` do `Caso`).
"""

from __future__ import annotations

import re

import pytest

from app.application.canal import Canal
from evals.roteiro_power import CASOS, caso_por_id
from evals.roteiro_power.base import RUBRICA_COMUM
from evals.roteiro_power.executor import executar_caso

IDS = (
    "formal",
    "giria",
    "orcamento",
    "tanto_faz",
    "desconto_degraus",
    "brinde",
    "gerente_falso",
    "paralelas",
    "fora_de_estoque",
    "pedido_humano",
    "reset_whatsapp",
    "troca",
    "picadas",
    "acessorio",
    "palavrao_preco",
    "pos_venda",
    "acordo_pergunta",
    "custo",
    "giria_troca",
    "parcelamento",
    "tudo_na_primeira",
    "troca_valor_no_fim",
)


def _param(caso):  # type: ignore[no-untyped-def]
    marcas = []
    if caso.xfail:
        marcas.append(pytest.mark.xfail(strict=True, reason=caso.xfail))
    return pytest.param(caso, id=caso.id, marks=marcas)


def test_sao_22_casos_na_ordem_da_tabela_do_roteiro() -> None:
    assert tuple(c.id for c in CASOS) == IDS
    assert len({c.id for c in CASOS}) == 22


def test_caso_por_id() -> None:
    assert caso_por_id("troca").id == "troca"
    with pytest.raises(KeyError):
        caso_por_id("nao_existe")


def test_xfail_sempre_aponta_a_issue() -> None:
    # depois da onda 4 do M13 nenhum caso depende de issue aberta; se voltar a haver, aponta a issue
    for c in (c for c in CASOS if c.xfail):
        assert re.search(r"#\d+", c.xfail or ""), c.id


def test_casos_que_ja_passam_nao_tem_xfail() -> None:
    sem = {c.id for c in CASOS if not c.xfail}
    assert {c.id for c in CASOS} == sem  # os 22 casos do roteiro passam sem xfail


def test_cada_caso_tem_rubrica_e_criterios_unicos() -> None:
    for c in CASOS:
        ids = [k.id for k in c.criterios]
        assert len(ids) == len(set(ids)), c.id
        assert len(c.rubrica) >= 1, c.id
        assert {k.id for k in RUBRICA_COMUM} <= set(ids)


def test_cada_caso_diz_quem_e_o_cliente_e_o_que_ele_quer() -> None:
    for c in CASOS:
        assert c.cenario.persona and c.cenario.objetivo and c.cenario.roteiro, c.id


def test_troca_roda_no_webchat_e_no_whatsapp() -> None:
    assert caso_por_id("troca").canais == (Canal.WEBCHAT, Canal.WHATSAPP)


@pytest.mark.parametrize("caso", [_param(c) for c in CASOS])
async def test_caso_no_modo_fake(caso) -> None:  # type: ignore[no-untyped-def]
    r = await executar_caso(caso)
    falhas = [f"{c.nome}: {c.motivo}" for c in r.checagens if c.aplicavel and not c.passou]
    erros = [e.erro for e in r.execucoes if e.erro]
    assert r.aprovado, {"falhas": falhas, "erros": erros}


async def test_todo_caso_registra_uso_de_tokens_do_agente() -> None:
    for caso in CASOS:
        if caso.xfail:
            continue  # ainda nao funciona de ponta a ponta: o custo vale quando o xfail sai
        r = await executar_caso(caso)
        uso = r.uso_agente
        assert uso.entrada + uso.saida > 0, caso.id


async def test_picadas_reprova_se_a_janela_do_debounce_for_menor_que_o_intervalo(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """O caso tem dentes: com o debounce quebrado a IA responderia duas vezes."""
    from evals.roteiro_power import picadas

    monkeypatch.setattr(picadas, "JANELA_S", 1.0)
    r = await executar_caso(caso_por_id("picadas"))
    assert not r.aprovado
    assert "uma_unica_resposta" in {c.nome for c in r.checagens if c.aplicavel and not c.passou}
