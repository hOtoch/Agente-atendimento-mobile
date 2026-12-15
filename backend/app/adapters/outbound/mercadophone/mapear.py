"""Mapeamento puro (sem IO) do item cru de `list_inventory` do Mercado Phone.

O adaptador so traduz o item cru num `ItemCadastro` neutro (spec 042); quem decide se ele vira
aparelho, pendente ou descarte e o dominio (`app.domain.cadastro_erp_traducao.traduzir`), com as
regras de cada loja. Itens de outra loja (`filtro_loja`) nao contam como descarte de qualidade.

Decisoes:
- `valorVenda` e o preco base (`preco_pix`); `valorVenda2/3` e `valorCusto` sao ignorados.
- `saudeBateria` aceita fracao (0..1) ou percentual (>1, ate 100); so vale para seminovo.
- Marca: pelo mapa `marcaId -> nome` (de `list_brands`); sem marca resolvida o dominio decide.
- `imei`/`imei2` so entram como "tem IMEI" (o numero nunca sai do adaptador).
"""

from __future__ import annotations

import unicodedata
from collections.abc import Iterable, Mapping
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any

from app.application.config.modelos import LinhaEstoqueLocal
from app.domain.cadastro_erp import AparelhoTraduzido, ItemCadastro
from app.domain.taxas_erp import FormaPagamentoErp
from app.domain.valores import Dinheiro

# --- helpers de leitura tolerante ---


def _sem_acento(texto: str) -> str:
    return unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()


def _norm(texto: Any) -> str:
    """Minusculas, sem acento, espacos colapsados; '' se nao for texto."""
    if not isinstance(texto, str):
        return ""
    return " ".join(_sem_acento(texto).lower().split())


def _texto(valor: Any) -> str | None:
    if not isinstance(valor, str):
        return None
    limpo = " ".join(valor.split())
    return limpo or None


def _inteiro(valor: Any) -> int | None:
    if isinstance(valor, bool):
        return None
    if isinstance(valor, int):
        return valor
    if isinstance(valor, str) and valor.strip().isdigit():
        return int(valor.strip())
    return None


def _decimal(valor: Any) -> Decimal | None:
    """Numero do JSON (int/float/Decimal/str numerica) como Decimal exato; None se invalido."""
    if valor is None or isinstance(valor, bool):
        return None
    try:
        numero = Decimal(str(valor).strip())
    except InvalidOperation:
        return None
    return numero if numero.is_finite() else None


def _dinheiro(valor: Any) -> Dinheiro | None:
    numero = _decimal(valor)
    return None if numero is None else Dinheiro.de(numero)


def _quantidade(valor: Any) -> int:
    numero = _decimal(valor)
    return 0 if numero is None else int(numero)


def _bateria_pct(valor: Any) -> int | None:
    """Fracao 0..1 (0.86) ou percentual (86) -> % inteiro; vazio/zero/invalido -> None."""
    numero = _decimal(valor)
    if numero is None or numero <= 0:
        return None
    pct = numero * 100 if numero <= 1 else numero
    if pct > 100:
        return None
    return int(pct.quantize(Decimal(1), rounding=ROUND_HALF_UP))


def _sku(item: Mapping[str, Any], erp_id: int | None) -> str:
    sku = _texto(item.get("sku"))
    if sku is not None:
        return sku
    return f"MP-{erp_id}" if erp_id is not None else "<sem id>"


def _da_loja(item: Mapping[str, Any], filtro_loja: str) -> bool:
    """Casa o comeco do `obs` (antes de '|') com o filtro, respeitando limite de palavra."""
    obs = item.get("obs")
    if not isinstance(obs, str):
        return False
    inicio = _norm(obs.split("|", 1)[0])
    alvo = _norm(filtro_loja)
    if not inicio.startswith(alvo):
        return False
    return len(inicio) == len(alvo) or not inicio[len(alvo)].isalnum()


# --- API publica ---


def mapa_de_marcas(brands: Iterable[Mapping[str, Any]]) -> dict[int, str]:
    """`list_brands` (`[{"id": 501, "name": "Apple"}]`) -> `{501: "Apple"}`; ignora lixo."""
    mapa: dict[int, str] = {}
    for brand in brands:
        if not isinstance(brand, Mapping):
            continue
        marca_id = _inteiro(brand.get("id"))
        nome = _texto(brand.get("name"))
        if marca_id is not None and nome is not None:
            mapa[marca_id] = nome
    return mapa


def _flag(item: Mapping[str, Any], chave: str) -> bool:
    return item.get(chave) in (1, True, "1")


def _preenchido(valor: Any) -> bool:
    return (isinstance(valor, str) and bool(valor.strip())) or (
        isinstance(valor, int) and not isinstance(valor, bool) and valor != 0
    )


def item_cadastro(bruto: Any, marcas: Mapping[int, str]) -> ItemCadastro | None:
    """Item cru de `list_inventory` -> `ItemCadastro`; None se malformado (sem id ou nao objeto)."""
    if not isinstance(bruto, Mapping):
        return None
    erp_id = _inteiro(bruto.get("id"))
    if erp_id is None:
        return None
    marca_id = _inteiro(bruto.get("marcaId"))
    return ItemCadastro(
        erp_produto_id=erp_id,
        sku=_sku(bruto, erp_id),
        tipo=_texto(bruto.get("tipoProdutoDescricao")),
        acessorio=_flag(bruto, "snAcessorio"),
        peca=_flag(bruto, "snPeca"),
        servico=_flag(bruto, "snServico"),
        disponibilidade=_texto(bruto.get("disponibilidade")),
        quantidade=_quantidade(bruto.get("quantidade")),
        preco=_dinheiro(bruto.get("valorVenda")),
        modelo_texto=_texto(bruto.get("aparelhoDescricao")),
        descricao=_texto(bruto.get("descricao")),
        marca=marcas.get(marca_id) if marca_id is not None else None,
        estado_texto=_texto(bruto.get("estadoProdutoDescricao")),
        estado_id=_inteiro(bruto.get("estadoProdutoId")),
        capacidade_texto=_texto(bruto.get("gbDescricao")),
        capacidade_id=_inteiro(bruto.get("gbId")),
        cor_texto=_texto(bruto.get("corDescricao")),
        bateria_pct=_bateria_pct(bruto.get("saudeBateria")),
        tem_imei=_preenchido(bruto.get("imei")) or _preenchido(bruto.get("imei2")),
    )


def item_da_loja(bruto: Any, filtro_loja: str | None) -> bool:
    """O item e da loja do filtro? Sem filtro (ou em branco), todas as lojas entram."""
    if filtro_loja is None or not filtro_loja.strip():
        return True
    return isinstance(bruto, Mapping) and _da_loja(bruto, filtro_loja)


def linha_de_estoque(aparelho: AparelhoTraduzido) -> LinhaEstoqueLocal:
    """Aparelho ja traduzido pelas regras da loja -> linha do estoque local (com id do ERP)."""
    return LinhaEstoqueLocal(
        sku=aparelho.sku,
        modelo=aparelho.modelo,
        capacidade=aparelho.capacidade,
        cor=aparelho.cor,
        condicao=aparelho.condicao,
        preco_pix=aparelho.preco,
        quantidade=aparelho.quantidade,
        bateria_pct=aparelho.bateria_pct,
        erp_produto_id=aparelho.erp_produto_id,
    )


def _percentual(valor: Any) -> Decimal | None:
    """Percentual em numero ou texto ("2,99", " 4,5% "); None se nao for numero."""
    if isinstance(valor, str):
        valor = valor.strip().removesuffix("%").strip().replace(",", ".")
    return _decimal(valor)


def _ativa(valor: Any) -> bool:
    """`snAtivo` 1/0 (numero, texto ou booleano); ausente ou irreconhecivel = ativa."""
    if isinstance(valor, bool):
        return valor
    numero = _inteiro(valor)
    return True if numero is None else numero != 0


def _taxa_da_forma(taxa: Any) -> tuple[int, Decimal] | None:
    if not isinstance(taxa, Mapping):
        return None
    parcela = _inteiro(taxa.get("parcela"))
    percentual = _percentual(taxa.get("percentual"))
    if parcela is None or percentual is None:
        return None
    return parcela, percentual


def mapear_forma_pagamento(item: Any) -> FormaPagamentoErp | None:
    """Item cru de `list_payment_methods` -> `FormaPagamentoErp`; None se nao tem nome.

    Tolerante: `snAtivo` ausente = ativa; percentual em numero ou texto com virgula; taxa
    malformada e descartada (so ela). Nao valida a regra de negocio (faixa de parcela, percentual
    negativo): isso e do dominio (`montar_taxas_erp`).
    """
    if not isinstance(item, Mapping):
        return None
    nome = _texto(item.get("name"))
    if nome is None:
        return None
    brutas = item.get("taxas")
    taxas = (
        tuple(t for t in (_taxa_da_forma(b) for b in brutas) if t is not None)
        if isinstance(brutas, list)
        else ()
    )
    return FormaPagamentoErp(nome=nome, ativa=_ativa(item.get("snAtivo")), taxas=taxas)
