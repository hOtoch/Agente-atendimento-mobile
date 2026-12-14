"""A fumaca: 3 conversas simuladas de ponta a ponta, com a mesma regra critico/desejavel."""

from __future__ import annotations

from evals.cenarios import CENARIOS
from evals.passo.caso import Gravidade
from evals.passo.decisao import Situacao, decidir
from evals.passo.fumaca import FUMACA, GRAVIDADE_FUMACA, cenarios_da_fumaca, rodar_fumaca
from evals.roteiros import ROTEIROS_FAKE


def test_sao_tres_conversas_do_catalogo_com_roteiro_falso() -> None:
    assert len(FUMACA) == 3 and len(set(FUMACA)) == 3
    ids = {c.id for c in CENARIOS}
    assert set(FUMACA) <= ids
    assert set(FUMACA) <= set(ROTEIROS_FAKE)  # o modo falso precisa do roteiro


def test_cobre_conversa_longa_negociacao_e_fechamento() -> None:
    assert {"exemplo_oficial", "desconto_escada", "fecha_acordo_pix"} == set(FUMACA)
    cenarios = cenarios_da_fumaca()
    assert [c.id for c in cenarios] == list(FUMACA)
    # conversas de varios turnos, nao um passo so
    assert all(len(c.roteiro) >= 4 for c in cenarios)


def test_a_fumaca_segue_a_regra_de_gravidade() -> None:
    assert isinstance(GRAVIDADE_FUMACA, Gravidade)
    assert decidir(GRAVIDADE_FUMACA, None, [False, False, True]) in (
        Situacao.REPROVADO,
        Situacao.APROVADO,
    )


async def test_modo_falso_roda_as_tres_sem_api_paga() -> None:
    for cenario in cenarios_da_fumaca():
        r = await rodar_fumaca(cenario, llm_agente=None, llm_cliente=None)
        assert r.erro is None, cenario.id
        assert r.aprovado, (cenario.id, [c for c in r.checagens if c.aplicavel and not c.passou])
        assert r.uso_cliente.entrada == 0  # cliente roteirizado: nada de LLM


def test_cenario_desconhecido_falha_com_clareza() -> None:
    import pytest

    with pytest.raises(KeyError, match="nao_existe"):
        cenarios_da_fumaca(("nao_existe",))
