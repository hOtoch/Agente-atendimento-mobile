"""Sugeridor do cadastro do ERP por LLM (spec 042): modelo, marca, capacidade, estado e cor.

Uma chamada por item, com uma ferramenta de saida estruturada. A resposta e crua: quem valida
(marca da lista, capacidade e estado coerentes) e o dominio. Nunca envia IMEI nem numeros longos
(possiveis IMEI, serie, CPF) para o provedor. `ErroLLM` sobe: o chamador decide tentar de novo.
"""

from __future__ import annotations

import json
import re
from collections.abc import Mapping, Sequence
from typing import Any

from app.application.llm import BlocoTexto, DefinicaoFerramenta, LLMPort, MensagemLLM, RespostaLLM
from app.domain.cadastro_erp import ItemCadastro, SugestaoCadastro
from app.domain.estoque import Condicao
from app.domain.valores import Capacidade

NOME_FERRAMENTA = "registrar_sugestao"
_MAX_TOKENS = 200

_SISTEMA = (
    "Voce converte o cadastro de um celular no estoque de uma loja em modelo, marca, "
    "capacidade, estado (novo ou seminovo) e cor. Use so o que o cadastro diz: nao invente. "
    "Deixe vazio (null) o que nao souber. A marca deve ser exatamente uma da lista enviada. "
    "O modelo e o nome comercial limpo (ex.: iPhone 13 Pro Max, Galaxy S23), sem capacidade, "
    "cor nem estado. Responda chamando a ferramenta registrar_sugestao."
)

_FERRAMENTA = DefinicaoFerramenta(
    nome=NOME_FERRAMENTA,
    descricao="Registra o modelo, a marca, a capacidade, o estado e a cor do celular.",
    esquema_json={
        "type": "object",
        "properties": {
            "modelo": {"type": "string", "description": "Nome comercial do modelo."},
            "marca": {"type": ["string", "null"], "description": "Uma marca da lista enviada."},
            "capacidade_gb": {"type": ["integer", "null"], "description": "Armazenamento em GB."},
            "estado": {"type": ["string", "null"], "enum": ["novo", "seminovo", None]},
            "cor": {"type": ["string", "null"]},
        },
        "required": ["modelo", "marca", "capacidade_gb", "estado", "cor"],
        "additionalProperties": False,
    },
)

# 8+ digitos seguidos, ou 8+ digitos com so "-" ou "." entre eles (IMEI e serie formatados).
_NUMERO_LONGO = re.compile(r"(?<!\d)\d(?:[-.]?\d){7,}(?!\d)")
_ROTULO_IMEI = re.compile(r"\bimei\s*\d?\s*[:#-]?", re.IGNORECASE)
_BLOCO_CODIGO = re.compile(r"```(?:json)?\s*(.*?)```", re.DOTALL | re.IGNORECASE)


def _limpar(texto: str | None) -> str | None:
    if not texto:
        return None
    sem_numero = _NUMERO_LONGO.sub(" ", texto)
    limpo = " ".join(_ROTULO_IMEI.sub(" ", sem_numero).split())
    return limpo or None


def _mensagem(item: ItemCadastro, marcas: Sequence[str]) -> str:
    campos = (
        ("Tipo", item.tipo),
        ("Modelo (texto do ERP)", item.modelo_texto),
        ("Descricao", item.descricao),
        ("Marca", item.marca),
        ("Estado", item.estado_texto),
        ("Capacidade", item.capacidade_texto),
        ("Cor", item.cor_texto),
    )
    linhas = [f"{nome}: {valor}" for nome, texto in campos if (valor := _limpar(texto))]
    return "\n".join(
        [
            "Marcas permitidas: " + ", ".join(marcas),
            "Cadastro do produto:",
            *(linhas or ["(sem texto)"]),
        ]
    )


def _texto(valor: object) -> str | None:
    if not isinstance(valor, str):
        return None
    return " ".join(valor.split()) or None


def _capacidade(valor: object) -> Capacidade | None:
    if isinstance(valor, bool) or not isinstance(valor, int | str):
        return None
    try:
        return Capacidade(valor)
    except ValueError:
        return None


def _condicao(valor: object) -> Condicao | None:
    if not isinstance(valor, str):
        return None
    try:
        return Condicao(valor.strip().lower())
    except ValueError:
        return None


def _converter(dados: object) -> SugestaoCadastro | None:
    if not isinstance(dados, Mapping):
        return None
    modelo = _texto(dados.get("modelo"))
    if modelo is None:
        return None
    return SugestaoCadastro(
        modelo=modelo,
        marca=_texto(dados.get("marca")),
        capacidade=_capacidade(dados.get("capacidade_gb")),
        condicao=_condicao(dados.get("estado")),
        cor=_texto(dados.get("cor")),
    )


def _json_do_texto(texto: str) -> Any:
    candidatos = [m.group(1) for m in _BLOCO_CODIGO.finditer(texto)]
    inicio, fim = texto.find("{"), texto.rfind("}")
    if inicio != -1 and fim > inicio:
        candidatos.append(texto[inicio : fim + 1])
    candidatos.append(texto)
    for candidato in candidatos:
        try:
            return json.loads(candidato.strip())
        except ValueError:
            continue
    return None


def _extrair(resposta: RespostaLLM) -> SugestaoCadastro | None:
    for chamada in resposta.chamadas:
        if chamada.nome == NOME_FERRAMENTA:
            return _converter(chamada.entrada)
    return _converter(_json_do_texto(resposta.texto))


class SugeridorCadastroLLM:
    """Implementa `SugeridorCadastro` (application/cadastro_erp_portas.py)."""

    def __init__(self, llm: LLMPort) -> None:
        self._llm = llm

    async def sugerir(self, item: ItemCadastro, marcas: Sequence[str]) -> SugestaoCadastro | None:
        resposta = await self._llm.responder(
            [_SISTEMA],
            [MensagemLLM("user", [BlocoTexto(_mensagem(item, marcas))])],
            [_FERRAMENTA],
            _MAX_TOKENS,
        )
        return _extrair(resposta)
