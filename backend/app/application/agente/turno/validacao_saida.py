"""Valida o texto final contra o que o codigo sabe (#102): ultimo processador de saida.

Barra campo vazio virado texto, erro interno, escolha sem as opcoes que a ferramenta devolveu, a
chave Pix fora do fechamento e, com o perfil "emojis: nenhum", todo emoji
(`texto_resposta.validar_saida`). Cada correcao grava o evento `saida_corrigida` com o tipo.
O texto devolvido e o que vai ao canal e a transcricao.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from app.application.agente.estado import EstadoAtendimento
from app.application.agente.texto_resposta import ContextoSaida, Opcao, validar_saida
from app.application.agente.turno.tipos import ContextoTurno, SaidaProcessada
from app.domain.perfil_atendimento import UsoEmoji

EVENTO = "saida_corrigida"


def _txt(valor: Any) -> str | None:
    return valor.strip() if isinstance(valor, str) and valor.strip() else None


def _opcoes_de_estoque(saida: dict[str, Any]) -> tuple[Opcao, ...]:
    """Opcoes de uma resposta de `consultar_estoque`: itens, cores ou capacidades."""
    itens = saida.get("opcoes")
    if isinstance(itens, list):
        opcoes = []
        for i in itens:
            if not isinstance(i, dict):
                continue
            cap, cor, cond = _txt(i.get("capacidade")), _txt(i.get("cor")), _txt(i.get("condicao"))
            detalhe = [d for d in (cond,) if d]
            if isinstance(i.get("bateria_pct"), int):
                detalhe.append(f"bateria {i['bateria_pct']}%")
            nome = " ".join(p for p in (cap, cor) if p) or _txt(i.get("modelo")) or ""
            if nome:
                sufixo = f" ({', '.join(detalhe)})" if detalhe else ""
                opcoes.append(Opcao(f"{nome}{sufixo}", tuple(p for p in (cap, cor) if p)))
        return tuple(opcoes)
    cores = saida.get("cores")
    if isinstance(cores, list):
        vistas: dict[str, list[str]] = {}
        for c in cores:
            if isinstance(c, dict) and (cor := _txt(c.get("cor"))):
                vistas.setdefault(cor, [])
                if cond := _txt(c.get("condicao")):
                    vistas[cor].append(cond)
        return tuple(
            Opcao(f"{cor} ({' e '.join(dict.fromkeys(conds))})" if conds else cor, (cor,))
            for cor, conds in vistas.items()
        )
    capacidades = saida.get("capacidades")
    if isinstance(capacidades, list):
        opcoes = []
        for c in capacidades:
            if isinstance(c, dict) and (cap := _txt(c.get("capacidade"))):
                conds = [
                    k
                    for x in c.get("condicoes") or []
                    if isinstance(x, dict) and (k := _txt(x.get("condicao")))
                ]
                opcoes.append(Opcao(f"{cap} ({' e '.join(conds)})" if conds else cap, (cap,)))
        return tuple(opcoes)
    return ()


def _chave_de(pix: Any) -> str | None:
    return _txt(pix.get("chave")) if isinstance(pix, dict) else None


def _contexto(
    estado: EstadoAtendimento, resultados: Sequence[dict[str, Any]], *, sem_emoji: bool = False
) -> ContextoSaida:
    """O que a rodada devolveu: as opcoes da ultima consulta, as chaves Pix e o fechamento.

    So o `fechar_acordo` (sem erro) traz a chave Pix e a mensagem pronta de fechamento.
    """
    opcoes: tuple[Opcao, ...] = ()
    for r in reversed(resultados):
        saida = r.get("saida")
        if r.get("erro") or not isinstance(saida, dict):
            continue
        achadas = _opcoes_de_estoque(saida)
        if achadas:
            opcoes = achadas
            break
    chaves: list[str] = []
    fechamento: str | None = None
    for r in resultados:
        saida = r.get("saida")
        if r.get("nome") != "fechar_acordo" or r.get("erro") or not isinstance(saida, dict):
            continue
        if chave := _chave_de(saida.get("pix")):
            chaves.append(chave)
        fechamento = _txt(saida.get("mensagem_ao_cliente")) or fechamento
    acordo = estado.acordo
    informado = acordo.get("informado") if isinstance(acordo, dict) else None
    if isinstance(informado, dict) and (chave := _chave_de(informado.get("chave_pix"))):
        chaves.append(chave)
    return ContextoSaida(
        opcoes=opcoes,
        chaves_pix=tuple(dict.fromkeys(chaves)),
        fechamento=fechamento,
        sem_emoji=sem_emoji,
    )


async def processar(
    ctx: ContextoTurno,
    estado: EstadoAtendimento,
    texto: str,
    resultados: Sequence[dict[str, Any]],
) -> SaidaProcessada:
    # "emojis: nenhum" do perfil de atendimento e um "nunca": o codigo tira, nao o prompt
    sem_emoji = ctx.voz is not None and ctx.voz.respostas.emoji is UsoEmoji.NENHUM
    validada = validar_saida(texto, _contexto(estado, resultados, sem_emoji=sem_emoji))
    return SaidaProcessada(
        texto=validada.texto,
        eventos=tuple((EVENTO, {"tipo": tipo}) for tipo in validada.correcoes),
    )
