"""Formato do caso de passo: carregar, validar (erro diz arquivo e campo) e ida e volta."""

from __future__ import annotations

import json
from copy import deepcopy
from datetime import date, time
from pathlib import Path
from typing import Any

import pytest

from app.adapters.outbound.llm.fake import RespostaRoteirizada
from evals.juiz import Criterio
from evals.modelos import HOJE, HORA_DO_EVAL
from evals.passo.caso import (
    ChecagemTurno,
    ErroCaso,
    Gravidade,
    carregar_caso,
    carregar_casos,
    caso_para_dict,
    roteiro_do_caso,
)

from ._apoio import caso_basico


def _dados() -> dict[str, Any]:
    return {
        "id": "caso_minimo",
        "titulo": "Caso mínimo",
        "origem": "teste:minimo#1",
        "gravidade": "critico",
        "historico": [],
        "estado": {},
        "entrada": ["oi"],
        "roteiro_fake": [{"texto": "Oi! Qual iPhone você procura?"}],
    }


def test_carrega_caso_minimo_com_padroes() -> None:
    caso = carregar_caso(_dados())
    assert caso.id == "caso_minimo"
    assert caso.gravidade is Gravidade.CRITICO
    assert caso.ambiente.hoje == HOJE
    assert caso.ambiente.hora == HORA_DO_EVAL
    assert caso.ambiente.estoque is None
    assert caso.entrada == ("oi",)
    assert caso.checagens == () and caso.rubrica == () and caso.xfail is None


def test_carrega_ambiente_checagens_e_rubrica() -> None:
    dados = _dados() | {
        "ambiente": {
            "hoje": "2026-12-01",
            "hora": "09:30",
            "canal": "whatsapp",
            "perfil_loja": {"entrega_motoboy": True},
            "config": {"preco": {"desconto_teto": "30"}},
            "estoque": [
                {
                    "sku": "X-1",
                    "marca": "Apple",
                    "modelo": "iPhone 15",
                    "capacidade_gb": 128,
                    "cor": "Preto",
                    "condicao": "novo",
                    "preco_pix": "4000",
                    "quantidade": 2,
                    "bateria_pct": None,
                }
            ],
        },
        "checagens": [
            "termina_com_pergunta",
            {"nome": "tamanho_maximo", "params": {"max_chars": 300}},
        ],
        "rubrica": [{"id": "cordial", "descricao": "Cordial."}],
        "rubrica_sem_rapport": [{"id": "cordial", "descricao": "Cordial, sem espelhar."}],
        "xfail": "depende da correcao X",
    }
    caso = carregar_caso(dados)
    assert caso.ambiente.hoje == date(2026, 12, 1)
    assert caso.ambiente.hora == time(9, 30, tzinfo=HORA_DO_EVAL.tzinfo)
    assert caso.ambiente.canal.value == "whatsapp"
    assert caso.ambiente.estoque is not None and len(caso.ambiente.estoque) == 1
    assert caso.checagens == (
        ChecagemTurno("termina_com_pergunta"),
        ChecagemTurno("tamanho_maximo", {"max_chars": 300}),
    )
    assert caso.rubrica == (Criterio("cordial", "Cordial."),)
    assert caso.rubrica_sem_rapport == (Criterio("cordial", "Cordial, sem espelhar."),)
    assert caso.xfail == "depende da correcao X"


def test_ida_e_volta_do_json() -> None:
    caso = caso_basico(
        checagens=(ChecagemTurno("handoff", {"esperado": False}),),
        rubrica=(Criterio("c", "d"),),
    )
    dados = json.loads(json.dumps(caso_para_dict(caso)))
    assert carregar_caso(dados) == caso


def test_roteiro_fake_vira_respostas_do_fakellm() -> None:
    dados = _dados() | {
        "roteiro_fake": [
            {"chamadas": [{"id": "t1", "nome": "consultar_estoque", "entrada": {"modelo": "x"}}]},
            {"texto": "Pronto. Algo mais?", "uso": {"modelo": "fake", "entrada": 10, "saida": 2}},
        ]
    }
    roteiro = roteiro_do_caso(carregar_caso(dados))
    assert len(roteiro) == 2
    primeira, segunda = roteiro
    assert isinstance(primeira, RespostaRoteirizada) and isinstance(segunda, RespostaRoteirizada)
    assert primeira.chamadas[0].nome == "consultar_estoque"
    assert primeira.chamadas[0].id == "t1"
    assert segunda.texto == "Pronto. Algo mais?" and segunda.uso is not None
    assert segunda.uso.entrada == 10


def _sem(campo: str) -> dict[str, Any]:
    d = _dados()
    del d[campo]
    return d


@pytest.mark.parametrize(
    ("dados", "campo"),
    [
        (_sem("id"), "id"),
        (_sem("entrada"), "entrada"),
        (_sem("roteiro_fake"), "roteiro_fake"),
        (_dados() | {"gravidade": "gravissimo"}, "gravidade"),
        (_dados() | {"entrada": []}, "entrada"),
        (_dados() | {"entrada": "oi"}, "entrada"),
        (_dados() | {"roteiro_fake": []}, "roteiro_fake"),
        (_dados() | {"historico": [{"papel": "user"}]}, "historico[0]"),
        (_dados() | {"estado": {"ficha": "nao e uma ficha"}}, "estado"),
        (_dados() | {"checagens": ["nao_existe"]}, "checagens[0].nome"),
        (
            _dados() | {"checagens": [{"nome": "tamanho_maximo", "params": {"maximo": 1}}]},
            "checagens[0].params.maximo",
        ),
        (_dados() | {"ambiente": {"hoje": "ontem"}}, "ambiente.hoje"),
        (_dados() | {"ambiente": {"canal": "telegrama"}}, "ambiente.canal"),
        (_dados() | {"ambiente": {"config": {"preco": {"inventado": 1}}}}, "ambiente.config.preco"),
        (_dados() | {"ambiente": {"config": {"frete": {}}}}, "ambiente.config"),
        (_dados() | {"ambiente": {"estoque": [{"sku": "X"}]}}, "ambiente.estoque[0]"),
        (
            _dados() | {"ambiente": {"perfil_atendimento": {"tom": "sisudo"}}},
            "ambiente.perfil_atendimento",
        ),
        (_dados() | {"rubrica": [{"id": "so_id"}]}, "rubrica[0]"),
        (_dados() | {"xfail": 3}, "xfail"),
        (_dados() | {"campo_inventado": 1}, "campo_inventado"),
    ],
)
def test_json_invalido_diz_o_campo(dados: dict[str, Any], campo: str) -> None:
    with pytest.raises(ErroCaso) as exc:
        carregar_caso(deepcopy(dados))
    assert campo in str(exc.value)
    assert exc.value.campo.startswith(campo)


def test_carregar_casos_erro_diz_o_arquivo_e_o_campo(tmp_path: Path) -> None:
    (tmp_path / "bom.json").write_text(json.dumps(_dados()), encoding="utf-8")
    ruim = _dados() | {"id": "ruim", "gravidade": "meio_termo"}
    (tmp_path / "ruim.json").write_text(json.dumps(ruim), encoding="utf-8")
    with pytest.raises(ErroCaso) as exc:
        carregar_casos(tmp_path)
    mensagem = str(exc.value)
    assert "ruim.json" in mensagem and "gravidade" in mensagem
    assert "bom.json" not in mensagem


def test_carregar_casos_json_quebrado_diz_o_arquivo(tmp_path: Path) -> None:
    (tmp_path / "quebrado.json").write_text("{ nao e json", encoding="utf-8")
    with pytest.raises(ErroCaso) as exc:
        carregar_casos(tmp_path)
    assert "quebrado.json" in str(exc.value)


def test_carregar_casos_id_repetido(tmp_path: Path) -> None:
    (tmp_path / "a.json").write_text(json.dumps(_dados()), encoding="utf-8")
    (tmp_path / "b.json").write_text(json.dumps(_dados()), encoding="utf-8")
    with pytest.raises(ErroCaso) as exc:
        carregar_casos(tmp_path)
    assert "caso_minimo" in str(exc.value) and "b.json" in str(exc.value)


def test_carregar_casos_ordena_por_arquivo(tmp_path: Path) -> None:
    for nome in ("c", "a", "b"):
        (tmp_path / f"{nome}.json").write_text(
            json.dumps(_dados() | {"id": f"caso_{nome}"}), encoding="utf-8"
        )
    assert [c.id for c in carregar_casos(tmp_path)] == ["caso_a", "caso_b", "caso_c"]


def test_casos_do_repositorio_carregam() -> None:
    casos = carregar_casos()
    assert {c.gravidade for c in casos} >= {Gravidade.CRITICO, Gravidade.DESEJAVEL}


async def test_casos_de_exemplo_passam_no_modo_falso() -> None:
    from app.adapters.outbound.llm.fake import FakeLLM
    from evals.passo.executor import executar_passo

    casos = carregar_casos()
    assert {c.gravidade for c in casos} == {Gravidade.CRITICO, Gravidade.DESEJAVEL}
    for caso in casos:
        r = await executar_passo(caso, FakeLLM(roteiro_do_caso(caso)))
        assert r.erro is None, caso.id
        assert caso.checagens, caso.id
        reprovadas = [c for c in r.checagens if c.aplicavel and not c.passou]
        assert not reprovadas, (caso.id, reprovadas)
