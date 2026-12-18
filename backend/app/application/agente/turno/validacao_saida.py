"""Valida o texto final contra o que o codigo sabe (#102): ultimo processador de saida.

Barra campo vazio virado texto, erro interno, a chave Pix fora do fechamento e, com o perfil
"emojis: nenhum", todo emoji (`texto_resposta.validar_saida`). A frase ruim e apagada (a frase
fixa so entra se o texto ficar vazio); o codigo nao cola lista de opcoes (spec 017). Cada correcao
grava o evento `saida_corrigida` com o tipo. A frase que nega um modelo ("nao temos iPhone 13 nem
14") e retirada quando o estoque da rodada tem o modelo (`negou_estoque`, spec 024); com o estoque
fora do ar ou ausente o codigo nao mexe. A frase que cita um prazo de garantia diferente do
cadastrado e trocada pela garantia cadastrada (sem cadastro: "o vendedor confirma"; spec 029).
O texto devolvido e o que vai ao canal e a transcricao.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from app.application.agente.estado import EstadoAtendimento
from app.application.agente.texto_resposta import (
    _FIM_DE_FRASE,
    FRASE_NEUTRA,
    ContextoSaida,
    _apagar_frases,
    validar_saida,
)
from app.application.agente.turno.tipos import ContextoTurno, SaidaProcessada
from app.application.estoque import EstoqueIndisponivel
from app.domain.aparelho import ModeloAparelho
from app.domain.garantia import CadastroGarantia, frase_da_garantia, garantia_divergente
from app.domain.negacao_estoque import modelos_negados
from app.domain.perfil_atendimento import UsoEmoji

EVENTO = "saida_corrigida"
NEGOU_ESTOQUE = "negou_estoque"
GARANTIA_DIVERGENTE = "garantia_divergente"
FRASE_GARANTIA_SEM_CADASTRO = "O vendedor confirma a garantia certinho pra você."


def _txt(valor: Any) -> str | None:
    return valor.strip() if isinstance(valor, str) and valor.strip() else None


def _chave_de(pix: Any) -> str | None:
    return _txt(pix.get("chave")) if isinstance(pix, dict) else None


def _contexto(
    estado: EstadoAtendimento, resultados: Sequence[dict[str, Any]], *, sem_emoji: bool = False
) -> ContextoSaida:
    """O que a rodada devolveu: as chaves Pix, o fechamento e as mensagens prontas (a lacuna nao
    as toca).

    So o `fechar_acordo` (sem erro) traz a chave Pix e a mensagem pronta de fechamento.
    """
    chaves: list[str] = []
    fechamento: str | None = None
    prontas: list[str] = []
    for r in resultados:
        saida = r.get("saida")
        pronta = (
            _txt(saida.get("mensagem_ao_cliente"))
            if not r.get("erro") and isinstance(saida, dict)
            else None
        )
        if pronta:
            prontas.append(pronta)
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
        chaves_pix=tuple(dict.fromkeys(chaves)),
        fechamento=fechamento,
        mensagens_prontas=tuple(dict.fromkeys(prontas)),
        sem_emoji=sem_emoji,
    )


async def _tira_negacao_de_modelo_disponivel(ctx: ContextoTurno, texto: str) -> tuple[str, bool]:
    """Apaga a frase que diz nao ter um modelo que o estoque tem (so remove, nunca escreve)."""
    estoque = ctx.estoque
    if estoque is None:
        return texto, False
    disponivel: dict[ModeloAparelho, bool] = {}

    async def ha(modelo: ModeloAparelho) -> bool:
        if modelo not in disponivel:
            disponivel[modelo] = bool(await estoque.buscar(ctx.loja_id, modelo))
        return disponivel[modelo]

    falsas: set[str] = set()
    try:
        for frase in _frases(texto):
            modelos = modelos_negados(frase)
            if modelos and any([await ha(m) for m in modelos]):
                falsas.add(frase)
    except EstoqueIndisponivel:
        return texto, False
    if not falsas:
        return texto, False
    return _apagar_frases(texto, falsas.__contains__, FRASE_NEUTRA)


def _troca_garantia_divergente(ctx: ContextoTurno, texto: str) -> tuple[str, bool]:
    """Troca a frase com garantia diferente da cadastrada pela garantia cadastrada (uma vez só)."""
    cadastro = CadastroGarantia(
        ctx.perfil.garantia, ctx.perfil.garantia_novo, ctx.perfil.garantia_seminovo
    )
    if not any(garantia_divergente(f, cadastro) for f in _frases(texto)):
        return texto, False
    correta = frase_da_garantia(cadastro) or FRASE_GARANTIA_SEM_CADASTRO
    colocada = False
    linhas: list[str] = []
    for linha in texto.split("\n"):
        mantidas: list[str] = []
        for frase in _FIM_DE_FRASE.split(linha):
            if not garantia_divergente(frase, cadastro):
                mantidas.append(frase)
            elif not colocada:
                mantidas.append(correta)
                colocada = True
        if mantidas:
            linhas.append(" ".join(mantidas))
        elif not linha.strip():
            linhas.append(linha)
    return "\n".join(linhas).strip(), True


def _frases(texto: str) -> list[str]:
    return [f for linha in texto.split("\n") for f in _FIM_DE_FRASE.split(linha)]


async def processar(
    ctx: ContextoTurno,
    estado: EstadoAtendimento,
    texto: str,
    resultados: Sequence[dict[str, Any]],
) -> SaidaProcessada:
    # "emojis: nenhum" do perfil de atendimento e um "nunca": o codigo tira, nao o prompt
    sem_emoji = ctx.voz is not None and ctx.voz.respostas.emoji is UsoEmoji.NENHUM
    validada = validar_saida(texto, _contexto(estado, resultados, sem_emoji=sem_emoji))
    texto_final, negou = await _tira_negacao_de_modelo_disponivel(ctx, validada.texto)
    texto_final, garantia = _troca_garantia_divergente(ctx, texto_final)
    tipos = (
        *validada.correcoes,
        *((NEGOU_ESTOQUE,) if negou else ()),
        *((GARANTIA_DIVERGENTE,) if garantia else ()),
    )
    return SaidaProcessada(
        texto=texto_final,
        eventos=tuple((EVENTO, {"tipo": tipo}) for tipo in tipos),
    )
