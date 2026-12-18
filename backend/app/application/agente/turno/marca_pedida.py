"""Gancho `marca_pedida` (spec 060, EQ-464): a marca que o cliente disse vale ate a recomendacao.

Caso de 2026-12-18: a marca veio na 1a mensagem ("to procurando uma sugestao de iphone para minha
mae") e o uso, duas mensagens depois ("mais pra trabalho mesmo"). So a marca ("um iPhone") nao vira
modelo na ficha, e a recomendacao lia a marca so da fala do turno: no turno do uso ou do orcamento
("ate 1000") ela nao a achava e listava aparelho de outra marca.

Roda antes do LLM (e antes da abertura, que pode responder sem o LLM): a cada mensagem em que
`domain/recomendacao.marca_desejada` acha UMA marca, grava `estado.marca_pedida`; a ultima marca
dita vale. Duas marcas na fala (`MarcaAmbigua`) e fala sem marca nao mudam nada. A leitura e do
`recomendar_aparelho` (`ferramentas/recomendacao._marca_pedida`). Nao ha nota ao LLM.
"""

from __future__ import annotations

from dataclasses import replace

from app.application.agente.estado import EstadoAtendimento
from app.application.agente.turno.tipos import ContextoTurno, ResultadoEntrada
from app.domain.recomendacao import marca_desejada


async def processar(ctx: ContextoTurno, estado: EstadoAtendimento) -> ResultadoEntrada:
    marca = estado.marca_pedida
    for texto in ctx.textos:
        achada = marca_desejada(texto)
        if isinstance(achada, str):
            marca = achada
    if marca == estado.marca_pedida:
        return ResultadoEntrada(estado=estado)
    return ResultadoEntrada(estado=replace(estado, marca_pedida=marca))
