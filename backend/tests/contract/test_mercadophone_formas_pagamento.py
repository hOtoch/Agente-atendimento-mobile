"""Contrato de `FonteEstoqueMercadoPhone.ler_formas_pagamento` (spec 038, EQ-265).

Duas respostas gravadas em `tests/fixtures/mercadophone/` (sem dado de cliente):
- `formas_pagamento_real.json`: a resposta real da loja do hackathon lida em 2026-12-15 (so
  leitura; 3 formas, todas com `taxas: []`; ids trocados por inteiros ficticios);
- `formas_pagamento_com_taxas.json`: o formato documentado da ferramenta com taxas (forma
  generica, por bandeira, debito e inativa).
"""

from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path
from typing import Any

import httpx
import pytest

from app.adapters.outbound.mercadophone.cliente import (
    ClienteMercadoPhone,
    MercadoPhoneIndisponivel,
    MercadoPhoneUsoIndevido,
)
from app.adapters.outbound.mercadophone.fonte import FonteEstoqueMercadoPhone
from app.application.relogio import RelogioFalso
from app.domain.taxas_erp import FormaPagamentoErp
from tests.mercadophone_falso import CHAVE, URL, McpFalso

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "mercadophone"


def _formas(nome: str) -> list[dict[str, Any]]:
    corpo = json.loads((FIXTURES / nome).read_text(encoding="utf-8"))
    return list(corpo["items"])


def _fonte(mcp: McpFalso) -> FonteEstoqueMercadoPhone:
    cliente = ClienteMercadoPhone(mcp.cliente_http(), URL, CHAVE, relogio=RelogioFalso())
    return FonteEstoqueMercadoPhone(cliente)


async def test_resposta_real_sem_taxas() -> None:
    mcp = McpFalso({4: []}, formas_pagamento=_formas("formas_pagamento_real.json"))
    formas = await _fonte(mcp).ler_formas_pagamento(4)
    assert formas == [
        FormaPagamentoErp(nome="PIX", ativa=True, taxas=()),
        FormaPagamentoErp(nome="APARELHO", ativa=True, taxas=()),
        FormaPagamentoErp(nome="PIX", ativa=True, taxas=()),
    ]
    assert mcp.chamadas_de("list_payment_methods") == [
        {"system_unit_id": 4, "page": 1, "limit": 300}
    ]


async def test_formato_documentado_com_taxas() -> None:
    mcp = McpFalso({4: []}, formas_pagamento=_formas("formas_pagamento_com_taxas.json"))
    formas = await _fonte(mcp).ler_formas_pagamento(4)
    assert [f.nome for f in formas] == [
        "PIX",
        "Cartão de Crédito",
        "CREDITO VISA",
        "CARTAO DEBITO",
        "CREDITO ELO ANTIGO",
    ]
    generica, visa, debito, inativa = formas[1], formas[2], formas[3], formas[4]
    assert generica.taxas == (
        (1, Decimal("3.19")),
        (2, Decimal("5.39")),
        (3, Decimal("6.10")),
    )
    assert visa.taxas == ((1, Decimal("2.99")), (12, Decimal("11.5")))
    assert debito.taxas == ((1, Decimal("1.39")),)
    assert [f.ativa for f in formas] == [True, True, True, True, False]
    assert inativa.taxas == ((1, Decimal("4.5")),)


async def test_le_todas_as_paginas() -> None:
    todas = [{"id": i, "name": f"Forma {i}", "snAtivo": 1, "taxas": []} for i in range(1, 306)]
    mcp = McpFalso({4: []}, formas_pagamento=todas)
    formas = await _fonte(mcp).ler_formas_pagamento(4)
    assert len(formas) == 305
    assert formas[0].nome == "Forma 1" and formas[-1].nome == "Forma 305"
    paginas = [a["page"] for a in mcp.chamadas_de("list_payment_methods")]
    assert paginas == [1, 2]
    assert {a["system_unit_id"] for a in mcp.chamadas_de("list_payment_methods")} == {4}


async def test_item_malformado_e_descartado_sem_derrubar_a_leitura() -> None:
    mcp = McpFalso(
        {4: []},
        formas_pagamento=[
            {"id": 1, "name": "   ", "snAtivo": 1, "taxas": []},
            {"id": 2, "snAtivo": 1},
            {"id": 3, "name": "CREDITO", "taxas": "quebrado"},
            {"id": 4, "name": "DEBITO", "snAtivo": 1, "taxas": [{"parcela": 1, "percentual": 1.5}]},
        ],
    )
    formas = await _fonte(mcp).ler_formas_pagamento(4)
    assert formas == [
        FormaPagamentoErp(nome="CREDITO", ativa=True, taxas=()),
        FormaPagamentoErp(nome="DEBITO", ativa=True, taxas=((1, Decimal("1.5")),)),
    ]


async def test_erro_do_servico_sobe_como_erro_do_cliente() -> None:
    mcp = McpFalso({4: []}, falha_ferramentas={"list_payment_methods": httpx.Response(503)})
    with pytest.raises(MercadoPhoneIndisponivel):
        await _fonte(mcp).ler_formas_pagamento(4)


async def test_erro_de_uso_do_erp_sobe() -> None:
    corpo = {"error": "unidade invalida", "status": 422, "code": "store_selection_required"}
    mcp = McpFalso({4: []})
    mcp._payload = lambda nome, args: corpo  # type: ignore[method-assign]
    with pytest.raises(MercadoPhoneUsoIndevido):
        await _fonte(mcp).ler_formas_pagamento(4)
