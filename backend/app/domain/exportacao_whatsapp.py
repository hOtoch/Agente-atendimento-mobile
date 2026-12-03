"""Leitura e anonimizacao da conversa exportada do WhatsApp (.txt).

O lojista envia conversas exportadas e marca qual participante e a loja. Antes de qualquer
processamento, o codigo tira o que identifica o cliente ou fixa preco: telefones, e-mails,
valores (R$ e numeros de 3+ digitos) e o nome de cada participante que nao e a loja (nome
completo e primeiro nome viram `Cliente`). Linhas de sistema (midia oculta, mensagem apagada,
aviso de criptografia) saem. Nao detecta nomes que nao sao de participantes: a equipe revisa.

Formatos lidos: Android (`dd/mm/aaaa hh:mm - Nome: texto`) e iOS (`[dd/mm/aaaa, hh:mm:ss]
Nome: texto`), com ano de 2 ou 4 digitos, hora de 12h, mensagens de varias linhas e os
caracteres invisiveis que o WhatsApp insere (U+200E e afins). Dominio puro, sem IO.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import Final, Literal

_CLIENTE: Final = "Cliente"
_VALOR: Final = "[valor]"
_TELEFONE: Final = "[telefone]"
_EMAIL: Final = "[email]"

_INVISIVEIS: Final = re.compile("[‎‏‪-‮﻿]")
_ESPACOS_ESTREITOS: Final = re.compile("[  ]")

_DATA: Final = r"\d{1,2}[/.]\d{1,2}[/.]\d{2,4}"
_HORA: Final = r"\d{1,2}:\d{2}(?::\d{2})?(?:\s*[ap]\.?\s?m\.?)?"
_CABECALHO_ANDROID: Final = re.compile(rf"^{_DATA},?\s+{_HORA}\s+-\s+(?P<resto>.*)$", re.IGNORECASE)
_CABECALHO_IOS: Final = re.compile(rf"^\[{_DATA},?\s+{_HORA}\]\s*(?P<resto>.*)$", re.IGNORECASE)
_AUTOR_E_TEXTO: Final = re.compile(r"^(?P<nome>[^:]{1,80}?):(?:\s(?P<msg>.*))?$")

# Linhas de sistema: comparadas sem acento e em minusculas, com `fullmatch`.
_LINHA_DE_SISTEMA: Final = re.compile(
    r"<?midia oculta>?"
    r"|<?media omitted>?"
    r"|<arquivo de midia oculto>"
    r"|(esta )?mensagem (foi )?apagada"
    r"|voce apagou esta mensagem"
    r"|(imagem|video|audio|figurinha|gif|documento|contato|sticker)"
    r" (ocultad[oa]|ocult[oa]|omitid[oa])"
    r"|.*\(arquivo anexado\)"
    r"|<anexado:.*>"
    r"|aguardando mensagem\. isso pode levar um tempo\.?"
    r"|(chamada|ligacao) de (voz|video)( perdida| recusada)?"
    r"|.*criptografia de ponta a ponta.*"
)
_MARCA_DE_EDICAO: Final = re.compile(
    r"\s*<(?:mensagem editada|this message was edited)>\s*$", re.IGNORECASE
)

_EMAIL_RE: Final = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_REAIS: Final = re.compile(r"R\$\s*\d+(?:[.,]\d+)*(?:\s*(?:mil|k)\b)?", re.IGNORECASE)
_TELEFONE_RE: Final = re.compile(
    r"(?<!\d)(?:\+?55[\s.-]?)?(?:\(?\d{2}\)?[\s.-]?)?9?\d{4}[\s.-]?\d{4}(?!\d)"
)
_NUMERO: Final = re.compile(r"\d+(?:[.,]\d+)*")


class ExportacaoInvalida(Exception):
    """O arquivo nao e uma conversa exportada ou o participante da loja nao esta nele."""

    def __init__(self, motivo: str) -> None:
        super().__init__(motivo)
        self.motivo = motivo


@dataclass(frozen=True, slots=True)
class MensagemExportada:
    autor: Literal["loja", "cliente"]
    texto: str


@dataclass(frozen=True, slots=True)
class _Bruta:
    autor: str
    linhas: tuple[str, ...]


def participantes(texto: str) -> tuple[str, ...]:
    """Nomes dos participantes na ordem em que falam pela primeira vez.

    Levanta `ExportacaoInvalida` se o texto nao tem nenhuma mensagem no formato do WhatsApp.
    """
    return _nomes(_ler(texto))


def anonimizar(texto: str, participante_loja: str) -> tuple[MensagemExportada, ...]:
    """Mensagens da conversa sem telefones, e-mails, valores e nomes dos clientes.

    `participante_loja` e o nome (como aparece em `participantes`) de quem e a loja; os demais
    sao `cliente`. Levanta `ExportacaoInvalida` se o texto nao e um export ou se o participante
    da loja nao aparece nele.
    """
    brutas = _ler(texto)
    nomes = _nomes(brutas)
    loja = _limpar_nome(participante_loja)
    if loja not in nomes:
        raise ExportacaoInvalida("o participante da loja nao aparece na conversa")
    nomes_cliente = [nome for nome in nomes if nome != loja]
    ocultar_nomes = _ocultador_de_nomes(nomes_cliente)

    mensagens: list[MensagemExportada] = []
    for bruta in brutas:
        linhas = [_MARCA_DE_EDICAO.sub("", linha) for linha in bruta.linhas]
        corpo = "\n".join(linha for linha in linhas if not _e_linha_de_sistema(linha)).strip()
        corpo = _tirar_dados(ocultar_nomes(_EMAIL_RE.sub(_EMAIL, corpo)))
        if corpo:
            autor: Literal["loja", "cliente"] = "loja" if bruta.autor == loja else "cliente"
            mensagens.append(MensagemExportada(autor, corpo))
    return tuple(mensagens)


def contar_mensagens_loja(mensagens: Iterable[MensagemExportada]) -> int:
    """Quantas mensagens da loja (para o aviso de menos de 20)."""
    return sum(1 for mensagem in mensagens if mensagem.autor == "loja")


# --- leitura ------------------------------------------------------------------------------


def _ler(texto: str) -> list[_Bruta]:
    texto = _ESPACOS_ESTREITOS.sub(" ", _INVISIVEIS.sub("", texto))
    brutas: list[_Bruta] = []
    autor: str | None = None
    linhas: list[str] = []

    def fechar() -> None:
        if autor is not None and not _e_aviso_de_criptografia(linhas):
            brutas.append(_Bruta(autor, tuple(linhas)))

    for linha in texto.splitlines():
        resto = _resto_do_cabecalho(linha)
        if resto is None:
            if autor is not None:
                linhas.append(linha)
            continue
        fechar()
        casou = _AUTOR_E_TEXTO.match(resto)
        if casou is None:
            autor, linhas = None, []
        else:
            autor, linhas = _limpar_nome(casou["nome"]), [casou["msg"] or ""]
    fechar()
    if not brutas:
        raise ExportacaoInvalida("nenhuma mensagem no formato do WhatsApp foi encontrada")
    return brutas


def _resto_do_cabecalho(linha: str) -> str | None:
    casou = _CABECALHO_IOS.match(linha) or _CABECALHO_ANDROID.match(linha)
    return None if casou is None else casou["resto"]


def _limpar_nome(nome: str) -> str:
    return nome.strip().lstrip("~").strip()


def _nomes(brutas: list[_Bruta]) -> tuple[str, ...]:
    return tuple(dict.fromkeys(bruta.autor for bruta in brutas))


def _dobrar(texto: str) -> str:
    """Minusculas sem acento, com o mesmo tamanho do original (indices casam)."""
    saida: list[str] = []
    for caractere in texto:
        base = unicodedata.normalize("NFD", caractere)[0].lower()
        saida.append(base if len(base) == 1 else caractere)
    return "".join(saida)


def _e_linha_de_sistema(linha: str) -> bool:
    return _LINHA_DE_SISTEMA.fullmatch(_dobrar(linha).strip()) is not None


def _e_aviso_de_criptografia(linhas: list[str]) -> bool:
    return "criptografia de ponta a ponta" in _dobrar(" ".join(linhas))


# --- anonimizacao -------------------------------------------------------------------------


def _ocultador_de_nomes(nomes: list[str]) -> Callable[[str], str]:
    variantes: set[str] = set()
    for nome in nomes:
        variantes.add(nome)
        primeiro = nome.split()[0].strip(".,;:!?'\"()") if nome.split() else ""
        if len(primeiro) >= 2 and any(c.isalpha() for c in primeiro):
            variantes.add(primeiro)
    dobradas = sorted({_dobrar(v) for v in variantes if v}, key=len, reverse=True)
    if not dobradas:
        return lambda texto: texto
    padrao = re.compile(r"(?<!\w)(?:" + "|".join(re.escape(v) for v in dobradas) + r")(?!\w)")

    def ocultar(texto: str) -> str:
        pedacos: list[str] = []
        fim = 0
        for achado in padrao.finditer(_dobrar(texto)):
            pedacos.append(texto[fim : achado.start()])
            pedacos.append(_CLIENTE)
            fim = achado.end()
        pedacos.append(texto[fim:])
        return "".join(pedacos)

    return ocultar


def _tirar_dados(texto: str) -> str:
    texto = _REAIS.sub(_VALOR, texto).replace("R$", _VALOR)
    texto = _TELEFONE_RE.sub(_TELEFONE, texto)
    return _NUMERO.sub(
        lambda m: _VALOR if sum(c.isdigit() for c in m[0]) >= 3 else m[0],
        texto,
    )
