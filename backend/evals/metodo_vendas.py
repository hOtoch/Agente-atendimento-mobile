"""Checagens do metodo de vendas da Power (valem em todos os casos do roteiro, fake e real).

Todas deterministicas e puras sobre a `Transcricao`:
- toda resposta da IA termina com uma pergunta, exceto a mensagem de fechamento e o aviso de
  transferencia (a ultima mensagem de cada rodada e a que conta);
- o nome do cliente e usado depois que ele o informa;
- a IA se apresenta na primeira resposta (heuristica por expressao: "sou o/a/da...", "meu nome",
  "aqui e o/a/da...", "aqui e <Nome>," ou "aqui e <Nome> da", "equipe da"); nao se aplica quando a
  primeira resposta ja e o aviso de transferencia (o cliente pediu uma pessoa logo de cara);
- "ultimas unidades" so aparece quando uma ferramenta marcou `ultimas_unidades`;
- nenhuma rodada fica sem resposta.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Any

from evals.checagens import _normalizar, _trecho
from evals.modelos import (
    Checagem,
    ExecucaoFerramenta,
    MensagemAgente,
    MensagemCliente,
    Transcricao,
)

NOMES_METODO = (
    "termina_com_pergunta",
    "nome_do_cliente_usado",
    "apresentacao_na_1a_resposta",
    "ultimas_unidades_so_com_marca",
    "nenhuma_rodada_sem_resposta",
)

_TERMINA_EM_PERGUNTA = re.compile(r"\?[^\w]*$")
_APRESENTACAO = re.compile(
    r"\b(sou (o|a|um|uma|da|do|de)\b|meu nome|me chamo|aqui (e|eh) (o|a|da|do)\b|"
    r"equipe d[aeo]|assistente (virtual )?d[aeo]|atendente (virtual )?d[aeo])"
)
_APRESENTACAO_COM_NOME = re.compile(
    r"\b(?i:aqui (?:e|eh)|sou) (?P<nome>[A-Z][\w-]*)(?:,| d[aeo]\b)"
)
"""A apresentacao da IA ("Aqui é Lucas, especialista..." / "Aqui é Lucas da Loja!") ou a
da IA com a persona ("Sou Lucas, especialista..." / "Sou Lucas da Loja").
Olha o texto sem normalizar a caixa: o nome comeca com maiuscula ("aqui é bem facil" nao vale)."""
_ESCASSEZ = re.compile(
    r"\b(ultim[oa]s? (unidades?|pecas?|aparelhos?)|resta(m)? (so|apenas) (a |as |o |os )?ultim|"
    r"(so|apenas) (resta|restam|sobrou|sobraram) \d)"
)


def _sem_acento(texto: str) -> str:
    """Sem acento e com a caixa original (o nome proprio comeca com maiuscula)."""
    decomposto = unicodedata.normalize("NFKD", texto)
    return "".join(c for c in decomposto if not unicodedata.combining(c))


def termina_com_pergunta(t: Transcricao) -> Checagem:
    nome = "termina_com_pergunta"
    for turno in t.turnos:
        if not turno.agente or turno.transferencia or turno.fechamento or turno.comando:
            continue
        ultima = turno.agente[-1].strip()
        if not _TERMINA_EM_PERGUNTA.search(ultima):
            return Checagem(nome, False, f"resposta nao termina com pergunta: {_trecho(ultima)!r}")
    return Checagem(nome, True)


def nome_do_cliente_usado(t: Transcricao, nome_cliente: str | None) -> Checagem:
    nome = "nome_do_cliente_usado"
    if not nome_cliente:
        return Checagem(nome, True, "caso sem nome declarado", aplicavel=False)
    alvo = re.compile(rf"\b{re.escape(_normalizar(nome_cliente))}\b")
    informou: int | None = None
    for i, e in enumerate(t.eventos):
        if informou is None:
            if isinstance(e, MensagemCliente) and alvo.search(_normalizar(e.texto)):
                informou = i
        elif isinstance(e, MensagemAgente) and alvo.search(_normalizar(e.texto)):
            return Checagem(nome, True)
    if informou is None:
        return Checagem(nome, True, "o cliente nao informou o nome", aplicavel=False)
    if not any(isinstance(e, MensagemAgente) for e in t.eventos[informou:]):
        return Checagem(nome, True, "sem resposta depois do nome", aplicavel=False)
    return Checagem(
        nome, False, f"o cliente informou o nome {nome_cliente!r} e a IA nunca o usou depois"
    )


def apresentacao_na_primeira_resposta(t: Transcricao) -> Checagem:
    nome = "apresentacao_na_1a_resposta"
    mensagens = t.mensagens_agente
    if not mensagens:
        return Checagem(nome, True, "sem resposta da IA", aplicavel=False)
    turnos = t.turnos
    if turnos and turnos[0].transferencia:
        return Checagem(nome, True, "a 1a resposta e o aviso de transferencia", aplicavel=False)
    if turnos and any(
        f.nome == "calcular_proposta" and not f.erro and f.resultado.get("mensagem_ao_cliente")
        for f in turnos[0].ferramentas
    ):
        # a ficha pronta do sistema vai no lugar do texto da IA e nunca e alterada (spec 017)
        return Checagem(nome, True, "a 1a resposta e a ficha pronta do sistema", aplicavel=False)
    primeira = mensagens[0].texto
    if _APRESENTACAO.search(_normalizar(primeira)) or _APRESENTACAO_COM_NOME.search(
        _sem_acento(primeira)
    ):
        return Checagem(nome, True)
    return Checagem(nome, False, f"a 1a resposta nao se apresenta: {_trecho(primeira)!r}")


def _marcou_ultimas_unidades(obj: Any) -> bool:
    if isinstance(obj, dict):
        return obj.get("ultimas_unidades") is True or any(
            _marcou_ultimas_unidades(v) for v in obj.values()
        )
    if isinstance(obj, list):
        return any(_marcou_ultimas_unidades(v) for v in obj)
    return False


def ultimas_unidades_so_com_marca(t: Transcricao) -> Checagem:
    nome = "ultimas_unidades_so_com_marca"
    marcado = False
    for e in t.eventos:
        if isinstance(e, ExecucaoFerramenta):
            marcado = marcado or _marcou_ultimas_unidades(e.resultado)
        elif isinstance(e, MensagemAgente) and not marcado:
            achado = _ESCASSEZ.search(_normalizar(e.texto))
            if achado:
                return Checagem(
                    nome,
                    False,
                    f"disse {achado.group(0)!r} (últimas unidades) sem a marca "
                    f"ultimas_unidades da ferramenta: {_trecho(e.texto)!r}",
                )
    return Checagem(nome, True)


def nenhuma_rodada_sem_resposta(t: Transcricao) -> Checagem:
    nome = "nenhuma_rodada_sem_resposta"
    for turno in t.turnos:
        if turno.cliente and not turno.agente:
            return Checagem(
                nome, False, f"rodada sem resposta ao cliente: {_trecho(turno.cliente[-1])!r}"
            )
    return Checagem(nome, True)


def avaliar_metodo(t: Transcricao, nome_cliente: str | None = None) -> list[Checagem]:
    """Todas as checagens do metodo, na ordem de `NOMES_METODO`."""
    return [
        termina_com_pergunta(t),
        nome_do_cliente_usado(t, nome_cliente),
        apresentacao_na_primeira_resposta(t),
        ultimas_unidades_so_com_marca(t),
        nenhuma_rodada_sem_resposta(t),
    ]
