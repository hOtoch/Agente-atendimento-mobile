"""O `app` le o que o `evals` grava: `tentativas_do_item` (aplicacao) sobre a saida real do
`item_para_dict` (eval de passo). Os dois lados foram feitos em paralelo (EQ-239 e EQ-240)."""

from __future__ import annotations

from decimal import Decimal

from app.application.eval_curadoria import ItemEval, tentativas_do_item
from evals.passo.caso import Gravidade
from evals.passo.relatorio import item_para_dict
from tests.unit.evals.passo._apoio import caso_basico
from tests.unit.evals.passo.test_item_para_dict import _item_do_caso


def _item_eval() -> ItemEval:
    d = item_para_dict(_item_do_caso(), caso_basico(gravidade=Gravidade.CRITICO))
    return ItemEval(
        item_id=d["item_id"],
        tipo=d["tipo"],
        titulo=d["titulo"],
        caso_hash=d["caso_hash"],
        gravidade=d["gravidade"],
        situacao=d["situacao"],
        taxa=None if d["taxa"] is None else Decimal(str(d["taxa"])),
        caso=d["caso"],
        tentativas=d["tentativas"],
        aprovado=d["aprovado"],
    )


def test_tentativas_do_item_le_o_formato_do_item_para_dict() -> None:
    t1, t2, t3 = tentativas_do_item(_item_eval())
    assert (t1.numero, t2.numero, t3.numero) == (1, 2, 3)
    assert t1.valida
    assert t1.criterios == ("tom", "preco")
    assert t1.checagens == ("sem_emoji", "preco_certo")
    assert not t2.valida  # teto: nao executada
    assert not t3.valida  # erro de execucao


def test_dict_da_tentativa_traz_passou_e_aplicavel_nas_checagens() -> None:
    """EQ-274: a regra de "revisada" le `checagens[].passou` e `aplicavel`."""
    for t in _item_eval().tentativas:
        for c in t["checagens"]:
            assert isinstance(c["passou"], bool)
            assert isinstance(c["aplicavel"], bool)


def test_tentativas_do_item_le_as_checagens_reprovadas() -> None:
    item = _item_eval()
    brutas = item.tentativas[0]["checagens"]
    esperadas = tuple(c["nome"] for c in brutas if c["aplicavel"] and not c["passou"])
    assert tentativas_do_item(item)[0].reprovadas == esperadas
