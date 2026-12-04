"""Apresentacao na 1a resposta (#111): o codigo garante que o cliente sabe com quem fala.

O prompt manda a IA se apresentar na primeira resposta, mas ela as vezes abre direto no assunto
("Boa tarde! O iPhone 15 Pro Max sai por ..."). Aqui, na PRIMEIRA resposta da conversa, se o texto
nao traz apresentacao, o codigo acrescenta uma frase curta montada com o perfil da loja:
`Aqui é <nome>, <papel ou "da equipe"> da <loja>.` (sem nome: `Aqui é da equipe da <loja>.`).
Se o texto abre com uma saudacao ("Boa tarde!"), a frase entra logo depois dela.

A primeira resposta e a do turno em que a contagem de mensagens do cliente (`registro`) ainda e
so a deste turno. Roda depois das perguntas e antes da validacao da saida.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from typing import Any

from app.application.agente.estado import EstadoAtendimento, tom_da_resposta
from app.application.agente.turno.tipos import ContextoTurno, SaidaProcessada
from app.application.config.modelos import PerfilLoja
from app.domain.registro import Registro

_APRESENTACAO = re.compile(
    r"\bsou\b|\baqui\s+[ée]\b|\bme\s+chamo\b|\bmeu\s+nome\b|\bequipe\s+d[aeo]s?\b"
    r"|\bassistente\s+virtual\b",
    re.IGNORECASE,
)
_SAUDACAO = re.compile(
    r"^\W*(?:oi+|ol[áa]|opa|e\s+a[íi]|fala|bom\s+dia|boa\s+tarde|boa\s+noite|hey|hello)\b",
    re.IGNORECASE,
)
_MAX_PALAVRAS_SAUDACAO = 8
_FIM_DE_FRASE = re.compile(r"(?<=[.!])\s+")


def _e_primeira_resposta(ctx: ContextoTurno, estado: EstadoAtendimento) -> bool:
    """So as mensagens deste turno foram contadas: nenhuma resposta anterior da IA."""
    return 0 < estado.mensagens_cliente <= max(len(ctx.textos), 1)


def _se_apresenta(texto: str, perfil: PerfilLoja) -> bool:
    if _APRESENTACAO.search(texto):
        return True
    corpo = texto.lower()
    nomes = (perfil.nome_exibicao, perfil.nome_atendente)
    return any(n.strip().lower() in corpo for n in nomes if n and n.strip())


def _leve(registro: str | None) -> bool:
    """Cliente informal ou de giria: a apresentacao formal soaria estranha."""
    return registro in (Registro.INFORMAL, Registro.GIRIA)


def frase_de_apresentacao(perfil: PerfilLoja, registro: str | None = None) -> str:
    """`Aqui é Ana, especialista da Loja X.` / `Aqui é da equipe da Loja X.`

    Para cliente informal ou de giria (`registro`), a versao curta e leve: `Aqui é Ana da Loja X!`
    / `Aqui é da Loja X!`.
    """
    loja = perfil.nome_exibicao.strip()
    nome = (perfil.nome_atendente or "").strip()
    papel = (perfil.papel_atendente or "").strip()
    if _leve(registro):
        return f"Aqui é {nome} da {loja}!" if nome else f"Aqui é da {loja}!"
    if not nome:
        return f"Aqui é da equipe da {loja}."
    return f"Aqui é {nome}, {papel or 'da equipe'} da {loja}."


def _com_a_frase(texto: str, frase: str) -> str:
    """A frase depois da saudacao de abertura (se o texto abre com uma); senao, no comeco."""
    primeira, *resto = _FIM_DE_FRASE.split(texto.lstrip(), maxsplit=1)
    saudacao = (
        resto
        and _SAUDACAO.match(primeira) is not None
        and "?" not in primeira
        and len(primeira.split()) <= _MAX_PALAVRAS_SAUDACAO
    )
    if saudacao:
        return f"{primeira} {frase} {resto[0]}"
    return f"{frase} {texto.lstrip()}"


async def processar(
    ctx: ContextoTurno,
    estado: EstadoAtendimento,
    texto: str,
    resultados: Sequence[dict[str, Any]],
) -> SaidaProcessada:
    if not texto.strip() or not _e_primeira_resposta(ctx, estado):
        return SaidaProcessada(texto=texto)
    if _se_apresenta(texto, ctx.perfil) or not ctx.perfil.nome_exibicao.strip():
        return SaidaProcessada(texto=texto)
    return SaidaProcessada(
        texto=_com_a_frase(texto, frase_de_apresentacao(ctx.perfil, tom_da_resposta(estado)))
    )
