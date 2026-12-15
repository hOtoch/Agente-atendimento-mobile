"""Servidor MCP do Mercado Phone falso, em memoria (httpx.MockTransport), com dados SINTETICOS.

Atende `initialize`, `notifications/initialized` e `tools/call` de `list_my_stores`, `list_brands`
e `list_inventory` (paginado como o real: `page`, `limit` <= 300, `total`). Registra cada chamada
de ferramenta em `chamadas` e permite injetar falha numa pagina do inventario.

Tambem atende o lado do handoff: `list_customers` (busca parcial por telefone), `create_customer`,
`create_estimate` e `list_payment_methods` (paginada como as outras listagens; `formas_pagamento`
traz `id`, `name`, `snAtivo` e `taxas: [{parcela, percentual}]`, vazia sem taxa
cadastrada). As ESCRITAS ficam em `clientes` e `orcamentos`; o formato da resposta de escrita
(que nao foi conferido no servidor real) e escolhido por
`formato_escrita` ("topo", "data" ou "item") ou quebrado de proposito ("sem_id").
`falha_ferramentas` injeta uma resposta HTTP de erro para uma ferramenta.
"""

from __future__ import annotations

import json
import re
from collections.abc import Mapping, Sequence
from typing import Any

import httpx

URL = "https://mp.exemplo.test/mcp/platform/"
CHAVE = "chave-de-teste-123"
MARCAS_PADRAO: list[dict[str, Any]] = [
    {"id": 501, "name": "Apple"},
    {"id": 502, "name": "Samsung"},
]


def item(
    erp_id: int,
    *,
    sku: str | None = None,
    modelo: str = "IPHONE 15 PRO",
    obs: str = "Loja A",
    quantidade: float = 1.0,
    estado: str = "SEMINOVO",
    capacidade: str = "256gb",
    preco: float = 4200,
    marca_id: int = 501,
    tipo: str = "Celular",
    disponibilidade: str = "Disponível para venda",
) -> dict[str, Any]:
    """Item sintetico no formato cru de `list_inventory`."""
    return {
        "id": erp_id,
        "sku": sku if sku is not None else f"TESTE-{erp_id:05d}",
        "aparelhoDescricao": modelo,
        "quantidade": quantidade,
        "disponibilidade": disponibilidade,
        "marcaId": marca_id,
        "tipoProdutoDescricao": tipo,
        "gbDescricao": capacidade,
        "corDescricao": "PRETO",
        "estadoProdutoDescricao": estado,
        "saudeBateria": None,
        "valorVenda": preco,
        "obs": obs,
        "snAcessorio": 0,
        "snPeca": 0,
        "snServico": 0,
    }


FORMAS_PADRAO: list[dict[str, Any]] = [
    {"id": 31, "name": "PIX", "snAtivo": 1, "taxas": []},
    {"id": 30, "name": "PIX", "snAtivo": 1, "taxas": []},
    {
        "id": 35,
        "name": "Cartão de Crédito",
        "snAtivo": 1,
        "taxas": [
            {"parcela": 1, "percentual": 3.19},
            {"parcela": 2, "percentual": 5.39},
            {"parcela": 3, "percentual": 6.1},
        ],
    },
    {
        "id": 36,
        "name": "CARTAO DEBITO",
        "snAtivo": 1,
        "taxas": [{"parcela": 1, "percentual": 1.39}],
    },
    {"id": 40, "name": "APARELHO", "snAtivo": 1, "taxas": []},
]


def cliente_erp(erp_id: int, telefone: str, nome: str = "CLIENTE TESTE") -> dict[str, Any]:
    """Cliente sintetico no formato cru de `list_customers` (telefone ja formatado, como no ERP)."""
    return {"id": erp_id, "nome": nome, "telefone": telefone}


def resposta_sse(corpo: dict[str, Any]) -> httpx.Response:
    return httpx.Response(
        200,
        headers={"content-type": "text/event-stream"},
        text=f"event: message\ndata: {json.dumps(corpo)}\n\n",
    )


class McpFalso:
    """`unidades`: `{system_unit_id: [itens crus]}`. Cada instancia e um `MockTransport` handler."""

    def __init__(
        self,
        unidades: Mapping[int, Sequence[dict[str, Any]]],
        *,
        marcas: Sequence[dict[str, Any]] = MARCAS_PADRAO,
        falha_na_pagina: Mapping[int, httpx.Response] | None = None,
        lojas_da_chave: Sequence[int] | None = None,
        marcas_exigem_loja: bool = False,
        clientes: Sequence[dict[str, Any]] = (),
        formas_pagamento: Sequence[dict[str, Any]] = FORMAS_PADRAO,
        formato_escrita: str = "topo",
        falha_ferramentas: Mapping[str, httpx.Response] | None = None,
    ) -> None:
        self.unidades = {k: list(v) for k, v in unidades.items()}
        self.marcas = list(marcas)
        self.falha_na_pagina = dict(falha_na_pagina or {})
        self.lojas_da_chave = list(lojas_da_chave) if lojas_da_chave is not None else list(unidades)
        self.marcas_exigem_loja = marcas_exigem_loja
        self.chamadas: list[tuple[str, dict[str, Any]]] = []
        self.clientes = [dict(c) for c in clientes]
        self.orcamentos: list[dict[str, Any]] = []
        self.formas_pagamento = list(formas_pagamento)
        self.formato_escrita = formato_escrita
        self.falha_ferramentas = dict(falha_ferramentas or {})
        self.lojas_cruas: list[dict[str, Any]] | None = None
        """Se definido, `list_my_stores` devolve estas lojas (ex.: uma sem nome)."""
        self.payload_lojas: Any | None = None
        """Se definido (e sem `lojas_cruas`), a resposta inteira de `list_my_stores`."""

    def chamadas_de(self, ferramenta: str) -> list[dict[str, Any]]:
        return [a for n, a in self.chamadas if n == ferramenta]

    def cliente_http(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(transport=httpx.MockTransport(self))

    def paginas_lidas(self, unidade: int) -> list[int]:
        return [
            a["page"]
            for nome, a in self.chamadas
            if nome == "list_inventory" and a.get("system_unit_id") == unidade
        ]

    def leituras_do_inventario(self) -> int:
        """Quantas leituras completas comecaram (chamadas a `list_inventory` pagina 1)."""
        return sum(1 for n, a in self.chamadas if n == "list_inventory" and a.get("page") == 1)

    def __call__(self, request: httpx.Request) -> httpx.Response:
        corpo = json.loads(request.content)
        metodo = corpo["method"]
        if metodo == "notifications/initialized":
            return httpx.Response(202)
        if metodo == "initialize":
            return resposta_sse(
                {
                    "jsonrpc": "2.0",
                    "id": corpo["id"],
                    "result": {"protocolVersion": "2025-06-18", "capabilities": {}},
                }
            )
        nome = corpo["params"]["name"]
        args = corpo["params"]["arguments"]
        self.chamadas.append((nome, args))
        if nome in self.falha_ferramentas:
            return self.falha_ferramentas[nome]
        if nome == "list_inventory":
            falha = self.falha_na_pagina.get(args.get("page", 1))
            if falha is not None:
                return falha
        payload = self._payload(nome, args)
        resultado: dict[str, Any] = {"content": [{"type": "text", "text": json.dumps(payload)}]}
        if isinstance(payload, dict) and "code" in payload and "error" in payload:
            resultado["isError"] = True
        return resposta_sse({"jsonrpc": "2.0", "id": corpo["id"], "result": resultado})

    def _payload(self, nome: str, args: dict[str, Any]) -> Any:
        if nome == "list_my_stores":
            # Formato real: {"cross_unit", "stores": [{"system_unit_id", "name"}], "note"}.
            if self.payload_lojas is not None and self.lojas_cruas is None:
                return self.payload_lojas
            lojas = (
                self.lojas_cruas
                if self.lojas_cruas is not None
                else [{"system_unit_id": u, "name": f"Unidade {u}"} for u in self.lojas_da_chave]
            )
            return {"cross_unit": len(lojas) > 1, "stores": lojas, "note": None}
        if nome == "list_brands":
            if self.marcas_exigem_loja and "system_unit_id" not in args:
                return {
                    "error": "informe system_unit_id",
                    "status": 422,
                    "code": "store_selection_required",
                }
            return self._pagina(self.marcas, args)
        if nome == "list_inventory":
            return self._pagina(self._inventario(args), args)
        if nome == "list_customers":
            return self._listar_clientes(args)
        if nome == "create_customer":
            return self._gravar(self.clientes, args)
        if nome == "create_estimate":
            return self._gravar(self.orcamentos, args)
        if nome == "list_payment_methods":
            return self._pagina(self.formas_pagamento, args)
        raise AssertionError(f"ferramenta inesperada: {nome}")

    def _listar_clientes(self, args: dict[str, Any]) -> dict[str, Any]:
        busca = re.sub(r"\D", "", str(args.get("telefone", "")))
        achados = [
            c for c in self.clientes if busca in re.sub(r"\D", "", str(c.get("telefone") or ""))
        ]
        return {"total": len(achados), "items": achados, "page": 1, "limit": args.get("limit", 20)}

    def _gravar(self, tabela: list[dict[str, Any]], args: dict[str, Any]) -> Any:
        """Cria (id novo) ou edita (id dado) e responde no formato escolhido."""
        dados = {k: v for k, v in args.items() if k != "system_unit_id"}
        existente = next((r for r in tabela if r["id"] == dados.get("id")), None)
        if existente is not None:
            existente.update(dados)
            registro = existente
        else:
            registro = {**dados, "id": dados.get("id") or 9000 + len(tabela) + 1}
            tabela.append(registro)
        match self.formato_escrita:
            case "data":
                return {"success": True, "data": {"id": registro["id"]}}
            case "item":
                return {"item": {"id": registro["id"]}}
            case "sem_id":
                return {"success": True}
            case _:
                return {"id": registro["id"], "success": True}

    def _inventario(self, args: dict[str, Any]) -> list[dict[str, Any]]:
        """Como o real: `sku` e busca PARCIAL e, so nessa consulta, esconde quantidade <= 0."""
        todos = self.unidades.get(args.get("system_unit_id"), [])  # type: ignore[arg-type]
        sku = args.get("sku")
        if sku is None:
            return todos
        return [
            i
            for i in todos
            if str(sku).lower() in str(i.get("sku", "")).lower() and float(i["quantidade"]) > 0
        ]

    @staticmethod
    def _pagina(todos: list[dict[str, Any]], args: dict[str, Any]) -> dict[str, Any]:
        pagina, limite = args.get("page", 1), args.get("limit", 300)
        inicio = (pagina - 1) * limite
        return {
            "total": len(todos),
            "page": pagina,
            "limit": limite,
            "items": todos[inicio : inicio + limite],
        }
