"""Aprovacao da escolha (#111, 6a rodada real): o item escolhido no turno sempre ganha um elogio.

O prompt e o `proximo_passo` de `confirmar_item`/`enviar_foto` pedem um elogio curto ligado a um
atributo real, mas o modelo as vezes so descreve o aparelho. Se neste turno um item foi confirmado
(`confirmar_item`, ou `consultar_estoque` com uma opcao so) e o texto nao aprova a escolha, o
codigo acrescenta o elogio de `domain/elogio` (versao leve para cliente informal ou de giria)
DEPOIS da abertura da resposta (`domain/abertura`: cumprimento e apresentacao; sem abertura, no
comeco). Mensagem pronta de ferramenta (ficha, fechamento) nunca e tocada. A cor so entra no
elogio se o cliente falou dela no turno (spec 010: nunca escolhemos a cor pelo cliente).
Roda antes da `apresentacao`, que entra logo depois do cumprimento, antes do elogio.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from typing import Any

from app.application.agente.estado import EstadoAtendimento, tom_da_resposta
from app.application.agente.turno.tipos import ContextoTurno, SaidaProcessada
from app.domain.abertura import separar_abertura
from app.domain.elogio import aprova_a_escolha, elogio_do_item
from app.domain.registro import Registro
from app.domain.repeticao import AssuntoPergunta, respondeu

_GB = re.compile(r"(\d+)\s*(GB|TB)", re.IGNORECASE)
_SEM_COR = re.compile(r"tanto faz|qualquer|indiferente|n[aã]o (sei|importa)", re.IGNORECASE)


def _cliente_citou_cor(textos: Sequence[str]) -> bool:
    """O cliente falou de cor neste turno ("quero o azul"); "tanto faz" nao conta (spec 010)."""
    citou = [t for t in textos if _SEM_COR.search(t) is None]
    return respondeu(AssuntoPergunta.COR, citou)


def _item_confirmado(resultados: Sequence[dict[str, Any]]) -> dict[str, Any] | None:
    """O ultimo item confirmado neste turno (confirmar_item ou estoque com uma opcao so)."""
    achado: dict[str, Any] | None = None
    for r in resultados:
        saida = r.get("saida")
        if r.get("erro") or not isinstance(saida, dict):
            continue
        if r.get("nome") == "confirmar_item" and isinstance(saida.get("item"), dict):
            achado = saida["item"]
        elif r.get("nome") == "consultar_estoque" and saida.get("confirmado") is True:
            opcoes = saida.get("opcoes")
            if isinstance(opcoes, list) and opcoes and isinstance(opcoes[0], dict):
                achado = opcoes[0]
    return achado


def _e_mensagem_pronta(texto: str, resultados: Sequence[dict[str, Any]]) -> bool:
    """O texto e a mensagem pronta de uma ferramenta (ficha, fechamento): o codigo nao mexe."""
    for r in resultados:
        saida = r.get("saida")
        pronta = saida.get("mensagem_ao_cliente") if isinstance(saida, dict) else None
        if isinstance(pronta, str) and pronta.strip() and pronta.strip() in texto:
            return True
    return False


def _gb(capacidade: Any) -> int | None:
    m = _GB.search(str(capacidade or ""))
    if m is None:
        return None
    valor = int(m.group(1))
    return valor * 1024 if m.group(2).upper() == "TB" else valor


async def processar(
    ctx: ContextoTurno,
    estado: EstadoAtendimento,
    texto: str,
    resultados: Sequence[dict[str, Any]],
) -> SaidaProcessada:
    item = _item_confirmado(resultados)
    if (
        item is None
        or not texto.strip()
        or aprova_a_escolha(texto)
        or _e_mensagem_pronta(texto, resultados)
    ):
        return SaidaProcessada(texto=texto)
    bateria = item.get("bateria_pct")
    cor = item.get("cor")
    cor_elogiavel = isinstance(cor, str) and _cliente_citou_cor(ctx.textos)
    elogio = elogio_do_item(
        capacidade_gb=_gb(item.get("capacidade")),
        condicao=item.get("condicao"),
        bateria_pct=bateria if isinstance(bateria, int) else None,
        cor=cor if cor_elogiavel else None,
        leve=tom_da_resposta(estado) in (Registro.INFORMAL, Registro.GIRIA),
    )
    abertura, resto = separar_abertura(
        texto, (ctx.perfil.nome_exibicao, ctx.perfil.nome_atendente or "")
    )
    return SaidaProcessada(texto=" ".join(p for p in (abertura, elogio, resto) if p))
