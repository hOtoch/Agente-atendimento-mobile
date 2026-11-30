"""Ferramenta `registrar_interesse`."""

from __future__ import annotations

from dataclasses import replace
from typing import Any

from app.application.agente.contexto import ContextoFerramentas
from app.application.agente.estado import EstadoAtendimento
from app.application.llm import DefinicaoFerramenta
from app.domain.estoque import (
    Condicao,
)
from app.domain.ficha import Ficha
from app.domain.valores import Capacidade, ModeloAparelho

from ._comum import (
    Ferramenta,
    _capacidade_opcional,
    _condicao_esquema,
    _condicao_opcional,
    _modelo_da_loja,
    _objeto,
    _Saida,
    _situacao,
    _texto_obrigatorio,
    _texto_opcional,
    _txt,
)


def _aplicar_interesse(
    ficha: Ficha,
    modelo: ModeloAparelho,
    capacidade: Capacidade | None,
    cor: str | None,
    condicao: Condicao | None = None,
) -> tuple[Ficha, bool]:
    """Atualiza o interesse; se algo mudou, a confirmacao do item cai. Devolve (ficha, mudou)."""
    atual = ficha.interesse
    mesmo_modelo = atual.modelo == modelo
    nova_cap = capacidade or (atual.capacidade if mesmo_modelo else None)
    nova_cor = cor or (atual.cor if mesmo_modelo else None)
    nova_cond = condicao or (atual.condicao if mesmo_modelo else None)
    mudou = (modelo, nova_cap, nova_cor, nova_cond) != (
        atual.modelo,
        atual.capacidade,
        atual.cor,
        atual.condicao,
    )
    campos: dict[str, Any] = {
        "modelo": modelo,
        "capacidade": nova_cap,
        "cor": nova_cor,
        "condicao": nova_cond,
    }
    if mudou:
        campos["sku_estoque_confirmado"] = None
    return ficha.com_interesse(**campos), mudou


# --- handlers -------------------------------------------------------------------------------


async def _registrar_interesse(
    entrada: dict[str, Any], estado: EstadoAtendimento, ctx: ContextoFerramentas
) -> _Saida:
    modelo = await _modelo_da_loja(_texto_obrigatorio(entrada, "modelo"), ctx)
    capacidade = _capacidade_opcional(entrada)
    cor = _texto_opcional(entrada, "cor")
    condicao = _condicao_opcional(entrada)
    ficha, mudou = _aplicar_interesse(estado.ficha, modelo, capacidade, cor, condicao)
    novo = replace(estado, ficha=ficha, estoque_consultado=estado.estoque_consultado and not mudou)
    conteudo: dict[str, Any] = {"status": "ok", **_situacao(ficha)}
    if novo.ficha.interesse.sku_estoque_confirmado is None:
        conteudo["proximo_passo"] = "Chame consultar_estoque para ver as opções disponíveis."
        # a pergunta ao cliente vem do consultar_estoque: duas fontes = pergunta duplicada
        conteudo.pop("proxima_pergunta", None)
    return _Saida(conteudo, novo)


_DEF_REGISTRAR_INTERESSE = DefinicaoFerramenta(
    nome="registrar_interesse",
    descricao=(
        "Registra na ficha o aparelho que o cliente quer comprar. Chame assim que o cliente "
        "disser o modelo (capacidade e cor quando souber; use null no que ainda não foi dito). "
        "Aceita iPhones e os modelos de outras marcas que a loja tem no estoque; se não "
        "reconhecer ou houver mais de um modelo possível, devolve erro com as opções. "
        "Depois chame consultar_estoque."
    ),
    esquema_json=_objeto(
        {
            "modelo": _txt(
                "Marca e modelo desejados, ex.: 'iPhone 16 Pro' ou 'Galaxy S24'.", nulo=False
            ),
            "capacidade": _txt("Capacidade, ex.: '128GB'; null se não informada."),
            "cor": _txt("Cor desejada; null se não informada."),
            "condicao": _condicao_esquema(),
        }
    ),
    estrita=False,
)


FERRAMENTAS: list[Ferramenta] = [
    Ferramenta(_DEF_REGISTRAR_INTERESSE, _registrar_interesse),
]
