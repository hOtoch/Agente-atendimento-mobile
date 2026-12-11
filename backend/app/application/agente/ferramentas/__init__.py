"""Ferramentas do agente. O LLM conversa e chama estas funcoes; o CODIGO decide.

A trava de preco vive em `calcular_proposta`: com a ficha incompleta ela devolve so as
pendencias (nunca um valor). `consultar_estoque` nunca devolve preco. O estado e imutavel:
cada execucao devolve um novo `EstadoAtendimento`; persistir e registrar eventos fica com o
orquestrador.
"""

from __future__ import annotations

import json
from typing import Any

from app.application.agente.aceite import parece_aceite
from app.application.agente.contexto import ContextoFerramentas, ErroFerramenta
from app.application.agente.estado import EstadoAtendimento
from app.application.agente.proposta import FRASE_OBRIGATORIA
from app.application.config.modelos import LojaNaoEncontrada
from app.application.estoque import EstoqueIndisponivel
from app.application.llm import DefinicaoFerramenta

from . import (
    cliente,
    compra,
    concorrente,
    estoque,
    fechamento,
    foto,
    interesse,
    negociacao,
    preco,
    recomendacao,
    recontato,
    retirada,
    usado,
)
from ._comum import (
    Ferramenta,
    ResultadoFerramenta,
    _com_formas_na_pergunta,
    _Handler,
    _sem_acordo_velho,
    _sem_confirmacao_velha,
)
from .usado import cliente_falou_de_troca

__all__ = [
    "FRASE_OBRIGATORIA",
    "CatalogoFerramentas",
    "ContextoFerramentas",
    "ErroFerramenta",
    "Ferramenta",
    "ResultadoFerramenta",
    "cliente_falou_de_troca",
    "parece_aceite",
]

_RESUMO_MAX = 400

# Erros das ferramentas: o LLM recebe a frase pronta para o cliente (sem termo tecnico) e a ordem de
# nunca falar de erro ou sistema (M21, #220). So vai em resultado com `erro=True`.
INSTRUCAO_SEM_TERMO_TECNICO = (
    "Nunca fale de erro ou sistema ao cliente: use a mensagem_ao_cliente (ou algo parecido, "
    "curto e natural), sem citar valores, e siga a conversa."
)
MSG_CLIENTE_ESTOQUE = "Não consegui ver isso agora, já te confirmo."
MSG_CLIENTE_GENERICA = "Só um instante, já te confirmo isso."

# Ordem fixa das definicoes oferecidas ao LLM (cache do prefixo: nunca reordenar). Primeiro as
# ferramentas que ja existiam, na ordem de sempre; depois as dos modulos reservados.
_ORDEM_ORIGINAL = (
    "registrar_interesse",
    "consultar_estoque",
    "confirmar_item",
    "registrar_usado",
    "registrar_compra",
    "registrar_leitura_imagem",
    "calcular_proposta",
    "liberar_desconto",
    "confirmar_pedido",
    "fechar_acordo",
    "chamar_vendedor",
)


def _juntar(*grupos: list[Ferramenta]) -> list[Ferramenta]:
    todas = {f.definicao.nome: f for grupo in grupos for f in grupo}
    originais = [todas[nome] for nome in _ORDEM_ORIGINAL]
    novas = [f for f in todas.values() if f.definicao.nome not in _ORDEM_ORIGINAL]
    return originais + novas


FERRAMENTAS: list[Ferramenta] = _juntar(
    interesse.FERRAMENTAS,
    estoque.FERRAMENTAS,
    usado.FERRAMENTAS,
    compra.FERRAMENTAS,
    negociacao.FERRAMENTAS,
    fechamento.FERRAMENTAS,
    cliente.FERRAMENTAS,
    preco.FERRAMENTAS,
    recomendacao.FERRAMENTAS,
    retirada.FERRAMENTAS,
    foto.FERRAMENTAS,
    recontato.FERRAMENTAS,
    concorrente.FERRAMENTAS,
)


def _erro_ao_cliente(
    conteudo: dict[str, Any], mensagem: str = MSG_CLIENTE_GENERICA
) -> dict[str, Any]:
    """O conteudo de erro com a frase para o cliente e a instrucao; o que ja veio fica."""
    conteudo.setdefault("mensagem_ao_cliente", mensagem)
    conteudo.setdefault("instrucao", INSTRUCAO_SEM_TERMO_TECNICO)
    return conteudo


def _resumir(conteudo: dict[str, Any]) -> str:
    texto = json.dumps(conteudo, ensure_ascii=False)
    return texto if len(texto) <= _RESUMO_MAX else texto[: _RESUMO_MAX - 1] + "…"


class CatalogoFerramentas:
    """Definicoes oferecidas ao LLM e execucao delas (sem excecao para erro do LLM)."""

    def __init__(self) -> None:
        self._handlers: dict[str, _Handler] = {f.definicao.nome: f.handler for f in FERRAMENTAS}

    def definicoes(self) -> list[DefinicaoFerramenta]:
        return [f.definicao for f in FERRAMENTAS]

    async def executar(
        self,
        nome: str,
        entrada: dict[str, Any],
        estado: EstadoAtendimento,
        ctx: ContextoFerramentas,
    ) -> ResultadoFerramenta:
        conteudo, novo, erro = await self._rodar(nome, entrada, estado, ctx)
        evento = {
            "tipo": "ferramenta",
            "nome": nome,
            "entrada": entrada,
            "resultado_resumido": _resumir(conteudo),
            "erro": erro,
        }
        return ResultadoFerramenta(conteudo, novo, [evento], erro)

    async def _rodar(
        self,
        nome: str,
        entrada: dict[str, Any],
        estado: EstadoAtendimento,
        ctx: ContextoFerramentas,
    ) -> tuple[dict[str, Any], EstadoAtendimento, bool]:
        handler = self._handlers.get(nome)
        if handler is None:
            return _erro_ao_cliente({"erro": f"Ferramenta desconhecida: {nome}."}), estado, True
        if not isinstance(entrada, dict):
            erro = {"erro": "A entrada da ferramenta deve ser um objeto JSON."}
            return _erro_ao_cliente(erro), estado, True
        try:
            saida = await handler(entrada, estado, ctx)
            conteudo = await _com_formas_na_pergunta(saida, ctx)
        except ErroFerramenta as exc:
            return _erro_ao_cliente({"erro": str(exc), **exc.extras}), estado, True
        except EstoqueIndisponivel:
            return (
                _erro_ao_cliente(
                    {
                        "erro": "resposta pendente",
                        "status": "estoque_indisponivel",
                        "mensagem": (
                            "Não consegui confirmar isso agora. Diga ao cliente que você já "
                            "confirma, sem citar valores, e tente de novo em instantes ou chame "
                            "o vendedor."
                        ),
                    },
                    MSG_CLIENTE_ESTOQUE,
                ),
                estado,
                True,
            )
        except LojaNaoEncontrada:
            erro = {"erro": "Loja não encontrada. Chame o vendedor."}
            return _erro_ao_cliente(erro), estado, True
        novo = _sem_confirmacao_velha(estado, saida.estado)
        return conteudo, _sem_acordo_velho(estado, novo), False
