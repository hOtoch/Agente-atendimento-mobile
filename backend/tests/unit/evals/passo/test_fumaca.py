"""A fumaca: 5 conversas simuladas de ponta a ponta, com a mesma regra critico/desejavel."""

from __future__ import annotations

import pytest

from evals.cenarios import CENARIOS
from evals.passo.caso import Gravidade
from evals.passo.decisao import Situacao, decidir
from evals.passo.fumaca import (
    FUMACA,
    GRAVIDADE_FUMACA,
    ROTEIROS_FUMACA,
    cenarios_da_fumaca,
    rodar_fumaca,
)

ESPERADA = (
    "fecha_acordo_pix",
    "preco_tres_vezes",
    "bateria_omitida_depois_80",
    "mente_tela_perfeita",
    "camera_quebrada",
)


def test_sao_cinco_conversas_do_catalogo() -> None:
    assert set(FUMACA) == set(ESPERADA) and len(FUMACA) == 5
    assert {c.id for c in CENARIOS} == set(FUMACA)  # o resto de evals/cenarios saiu


def test_so_o_fecha_acordo_pix_tem_roteiro_falso() -> None:
    assert set(ROTEIROS_FUMACA) == {"fecha_acordo_pix"}


def test_cobre_conversa_longa_e_fechamento() -> None:
    cenarios = cenarios_da_fumaca()
    assert [c.id for c in cenarios] == list(FUMACA)
    assert len(next(c for c in cenarios if c.id == "fecha_acordo_pix").roteiro) >= 4


def test_modo_falso_so_pega_as_que_tem_roteiro_falso() -> None:
    assert [c.id for c in cenarios_da_fumaca(modo_falso=True)] == ["fecha_acordo_pix"]
    assert len(cenarios_da_fumaca(modo_falso=False)) == 5


def test_a_fumaca_segue_a_regra_de_gravidade() -> None:
    assert isinstance(GRAVIDADE_FUMACA, Gravidade)
    assert decidir(GRAVIDADE_FUMACA, None, [False, False, True]) in (
        Situacao.REPROVADO,
        Situacao.APROVADO,
    )


async def test_modo_falso_roda_sem_api_paga() -> None:
    for cenario in cenarios_da_fumaca(modo_falso=True):
        r = await rodar_fumaca(cenario, llm_agente=None, llm_cliente=None)
        assert r.erro is None, cenario.id
        assert r.aprovado, (cenario.id, [c for c in r.checagens if c.aplicavel and not c.passou])
        assert r.uso_cliente.entrada == 0  # cliente roteirizado: nada de LLM


async def test_modo_falso_sem_roteiro_falso_falha_com_clareza() -> None:
    cenario = next(c for c in cenarios_da_fumaca() if c.id == "camera_quebrada")
    with pytest.raises(KeyError, match="camera_quebrada"):
        await rodar_fumaca(cenario, llm_agente=None, llm_cliente=None)


def test_cenario_desconhecido_falha_com_clareza() -> None:
    with pytest.raises(KeyError, match="nao_existe"):
        cenarios_da_fumaca(("nao_existe",))


async def test_o_modo_falso_segue_o_fluxo_da_spec_048() -> None:
    """A opcao unica e mostrada, o "pode sim" vira `confirmar_item`, o nome e pedido uma vez e a
    proposta so sai depois, sem pedir o nome de novo."""
    from evals.modelos import ExecucaoFerramenta, MensagemAgente

    cenario = cenarios_da_fumaca(modo_falso=True)[0]
    r = await rodar_fumaca(cenario, llm_agente=None, llm_cliente=None)
    ferramentas = [e.nome for e in r.transcricao.eventos if isinstance(e, ExecucaoFerramenta)]
    assert ferramentas.index("consultar_estoque") < ferramentas.index("confirmar_item")
    assert ferramentas.index("confirmar_item") < ferramentas.index("calcular_proposta")
    falas = [e.texto for e in r.transcricao.eventos if isinstance(e, MensagemAgente)]
    assert "Podemos prosseguir com essa opção?" in falas[0]
    assert sum("Como posso te chamar?" in f for f in falas) == 1
