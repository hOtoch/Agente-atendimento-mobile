"""`item_para_dict`: o item do eval no formato que o worker grava no banco (jsonb)."""

from __future__ import annotations

import json
from decimal import Decimal

from app.application.llm import UsoTokens
from evals.juiz import VeredictoCriterio, Veredito
from evals.modelos import (
    Checagem,
    ExecucaoFerramenta,
    MensagemAgente,
    MensagemCliente,
    Transcricao,
)
from evals.passo.caso import Gravidade, caso_para_dict, hash_do_caso
from evals.passo.relatorio import item_para_dict
from evals.passo.runner import ResultadoItem, Tentativa

from ._apoio import caso_basico


def _veredito() -> Veredito:
    return Veredito(
        criterios=(
            VeredictoCriterio("tom", True, "Cordial e curto."),
            VeredictoCriterio("preco", False, "Não citou o preço."),
        ),
        uso=UsoTokens("fake", 10, 5, 0, 0),
    )


def _transcricao() -> Transcricao:
    return Transcricao(
        (
            MensagemCliente("quanto custa o 15?"),
            ExecucaoFerramenta(
                "consultar_estoque",
                {"modelo": "iPhone 15"},
                {"itens": [{"modelo": "iPhone 15", "preco": "4999.00"}]},
            ),
            MensagemAgente("O iPhone 15 sai por R$ 4.999."),
        ),
        "interesse_qualificado",
        False,
    )


def _item_do_caso() -> ResultadoItem:
    caso = caso_basico(gravidade=Gravidade.CRITICO)
    t1 = Tentativa(
        1,
        False,
        checagens=[Checagem("sem_emoji", True, ""), Checagem("preco_certo", False, "preço errado")],
        veredito=_veredito(),
        transcricao=_transcricao(),
        custo=Decimal("0.01"),
    )
    t2 = Tentativa(2, None, nao_executado="teto de custo atingido")
    t3 = Tentativa(3, None, erro="TimeoutError: provedor fora")
    return ResultadoItem(caso.id, caso.titulo, "passo", caso.gravidade, None, [t1, t2, t3])


def test_o_dict_e_json_puro() -> None:
    d = item_para_dict(_item_do_caso(), caso_basico(gravidade=Gravidade.CRITICO))
    assert json.loads(json.dumps(d)) == d


def test_cabecalho_do_item_do_caso() -> None:
    caso = caso_basico(gravidade=Gravidade.CRITICO)
    d = item_para_dict(_item_do_caso(), caso)
    assert d["item_id"] == "teste_basico"
    assert d["tipo"] == "caso"
    assert d["titulo"] == "Caso de teste"
    assert d["caso_hash"] == hash_do_caso(caso)
    assert d["gravidade"] == "critico"
    assert d["situacao"] == "reprovado"  # critico: 1 falha em 1 tentativa executada
    assert d["aprovado"] is False


def test_caso_congelado() -> None:
    caso = caso_basico(gravidade=Gravidade.CRITICO)
    d = item_para_dict(_item_do_caso(), caso)["caso"]
    completo = caso_para_dict(caso)
    for chave in ("historico", "estado", "ambiente", "entrada", "checagens", "rubrica"):
        assert d[chave] == completo[chave]
    assert "roteiro_fake" not in d  # o roteiro do modo falso nao e parte do que se cura


def test_tentativa_traz_a_justificativa_de_cada_criterio_do_juiz() -> None:
    d = item_para_dict(_item_do_caso(), caso_basico())
    juiz = d["tentativas"][0]["juiz"]
    assert juiz["criterios"] == [
        {"id": "tom", "aprovado": True, "motivo": "Cordial e curto."},
        {"id": "preco", "aprovado": False, "motivo": "Não citou o preço."},
    ]


def test_tentativa_traz_argumentos_e_resultado_das_ferramentas() -> None:
    d = item_para_dict(_item_do_caso(), caso_basico())
    eventos = d["tentativas"][0]["transcricao"]["eventos"]
    assert eventos == [
        {"tipo": "cliente", "texto": "quanto custa o 15?"},
        {
            "tipo": "ferramenta",
            "nome": "consultar_estoque",
            "entrada": {"modelo": "iPhone 15"},
            "resultado": {"itens": [{"modelo": "iPhone 15", "preco": "4999.00"}]},
            "erro": False,
            "erro_interno": False,
        },
        {"tipo": "agente", "texto": "O iPhone 15 sai por R$ 4.999."},
    ]
    t = d["tentativas"][0]["transcricao"]
    assert (t["etapa_final"], t["handoff"], t["motivo_handoff"]) == (
        "interesse_qualificado",
        False,
        None,
    )


def test_tentativa_mantem_as_chaves_da_linha_do_relatorio() -> None:
    t1 = item_para_dict(_item_do_caso(), caso_basico())["tentativas"][0]
    assert t1["tentativa"] == 1
    assert t1["erro"] is None
    assert t1["checagens"] == [
        {"nome": "sem_emoji", "passou": True, "aplicavel": True, "motivo": ""},
        {"nome": "preco_certo", "passou": False, "aplicavel": True, "motivo": "preço errado"},
    ]
    assert set(t1["juiz"]) >= {"aprovado", "erro", "indisponivel", "criterios"}
    assert t1["passou"] is False


def test_tentativas_que_nao_contaram() -> None:
    _, t2, t3 = item_para_dict(_item_do_caso(), caso_basico())["tentativas"]
    assert t2["passou"] is None and t2["nao_executado"] == "teto de custo atingido"
    assert t2["transcricao"] is None and t2["juiz"] is None
    assert t3["passou"] is None and t3["erro"] == "TimeoutError: provedor fora"


def test_resultado_de_ferramenta_fora_do_json_vira_texto() -> None:
    t = Tentativa(
        1,
        True,
        transcricao=Transcricao(
            (ExecucaoFerramenta("x", {"valor": Decimal("1.50")}, {"total": Decimal("2.00")}),),
            "etapa",
            False,
        ),
    )
    item = ResultadoItem("c", "C", "passo", Gravidade.DESEJAVEL, None, [t])
    d = item_para_dict(item, caso_basico())
    assert json.loads(json.dumps(d)) == d
    evento = d["tentativas"][0]["transcricao"]["eventos"][0]
    assert evento["entrada"] == {"valor": "1.50"} and evento["resultado"] == {"total": "2.00"}


def test_item_da_fumaca_nao_tem_caso_nem_hash() -> None:
    t = Tentativa(1, True, transcricao=_transcricao())
    item = ResultadoItem("fumaca:so_oi", "Só oi", "fumaca", Gravidade.CRITICO, None, [t])
    d = item_para_dict(item, None)
    assert d["item_id"] == "fumaca:so_oi"
    assert d["tipo"] == "fumaca"
    assert d["caso_hash"] == ""
    assert d["caso"] == {}
    assert d["aprovado"] is True
    assert len(d["tentativas"]) == 1


def test_taxa_do_item() -> None:
    caso = caso_basico()
    item = ResultadoItem(
        caso.id,
        caso.titulo,
        "passo",
        Gravidade.DESEJAVEL,
        None,
        [Tentativa(1, True), Tentativa(2, False), Tentativa(3, True)],
    )
    d = item_para_dict(item, caso)
    assert d["taxa"] == round(2 / 3, 4)
    assert d["situacao"] == "aprovado" and d["aprovado"] is True
