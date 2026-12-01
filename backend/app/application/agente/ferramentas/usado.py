"""Ferramentas `registrar_usado` e `registrar_leitura_imagem`."""

from __future__ import annotations

from dataclasses import replace
from typing import Any

from app.application.agente.contexto import ContextoFerramentas, ErroFerramenta, RecusaDeNegocio
from app.application.agente.estado import EstadoAtendimento
from app.application.agente.imagem import LeituraImagem, TipoImagem, decidir_leitura
from app.application.llm import DefinicaoFerramenta
from app.domain.evidencia import Assunto, afirma_troca, fala_cita
from app.domain.ficha import Ficha, UsadoInformado
from app.domain.troca import MotivoLoja, motivo_fora_da_tabela
from app.domain.valores import ModeloAparelho

from ._comum import (
    _P,
    _TEXTOS_PENDENCIA,
    Ferramenta,
    _bool,
    _bool_opcional,
    _capacidade_opcional,
    _int_opcional,
    _objeto,
    _Saida,
    _situacao,
    _texto_obrigatorio,
    _texto_opcional,
    _txt,
)

_MARCAS_OUTRAS = {
    "samsung": "Samsung",
    "motorola": "Motorola",
    "xiaomi": "Xiaomi",
    "lg": "LG",
    "huawei": "Huawei",
    "asus": "Asus",
    "oneplus": "OnePlus",
    "realme": "Realme",
    "oppo": "Oppo",
    "google": "Google",
}


def _modelo_usado(texto: str) -> ModeloAparelho:
    primeira, _, resto = texto.partition(" ")
    marca = _MARCAS_OUTRAS.get(primeira.lower())
    try:
        if marca is not None and resto.strip():
            return ModeloAparelho.de(resto, marca)
        return ModeloAparelho.de(texto)
    except ValueError:
        raise ErroFerramenta("Informe o modelo do aparelho usado.") from None


def cliente_falou_de_troca(fala: str) -> bool:
    """O cliente mencionou troca/usado nesta mensagem (sem acento e sem caixa)."""
    return fala_cita(Assunto.TROCA, fala)


def _nao_presuma_a_troca() -> RecusaDeNegocio:
    return RecusaDeNegocio(
        "O cliente ainda não disse se tem aparelho para dar na troca: não presuma. Pergunte a "
        "ele com a proxima_pergunta e só registre depois que ele responder.",
        proxima_pergunta=_TEXTOS_PENDENCIA[_P.TEM_TROCA][1],
    )


def _perguntou_da_troca(estado: EstadoAtendimento) -> bool:
    return estado.troca_perguntada or Assunto.TROCA.value in estado.assuntos_perguntados


def _exigir_que_o_cliente_disse_sem_troca(
    estado: EstadoAtendimento, ctx: ContextoFerramentas
) -> None:
    """ "Sem troca" so vale se o cliente disse: a IA ja perguntou ou ele falou de troca agora.

    O modelo as vezes presume que nao ha troca e pula a pergunta; aqui o codigo recusa.
    """
    if ctx.fala_do_cliente is None or _perguntou_da_troca(estado):
        return
    if cliente_falou_de_troca(ctx.fala_do_cliente):
        return
    raise _nao_presuma_a_troca()


def _exigir_que_o_cliente_disse_que_tem_troca(
    estado: EstadoAtendimento, ctx: ContextoFerramentas
) -> None:
    """ "Tem troca" tambem precisa de prova (teste manual, 2026-12-01: "quero o cinza" virou
    troca): o cliente falou de troca, ou a IA perguntou e ele respondeu sim ou com o aparelho.
    Com a troca ja na ficha, o checklist do usado segue sem exigir nada."""
    if ctx.fala_do_cliente is None or estado.ficha.tem_troca is True:
        return
    if afirma_troca(ctx.fala_do_cliente, perguntou=_perguntou_da_troca(estado)):
        return
    raise _nao_presuma_a_troca()


async def _registrar_usado(
    entrada: dict[str, Any], estado: EstadoAtendimento, ctx: ContextoFerramentas
) -> _Saida:
    tem_troca = entrada.get("tem_troca")
    if not isinstance(tem_troca, bool):
        raise ErroFerramenta("O campo 'tem_troca' é obrigatório (verdadeiro ou falso).")
    if not tem_troca:
        _exigir_que_o_cliente_disse_sem_troca(estado, ctx)
        ficha = replace(estado.ficha.com(tem_troca=False), usado=UsadoInformado())
        return _Saida({"status": "ok", **_situacao(ficha)}, replace(estado, ficha=ficha))

    _exigir_que_o_cliente_disse_que_tem_troca(estado, ctx)
    campos: dict[str, Any] = {}
    texto_modelo = _texto_opcional(entrada, "modelo")
    if texto_modelo is not None:
        campos["modelo"] = _modelo_usado(texto_modelo)
    capacidade = _capacidade_opcional(entrada)
    if capacidade is not None:
        campos["capacidade"] = capacidade
    for nome in (
        "tela_danificada",
        "traseira_danificada",
        "carcaca_marcada",
        "camera_ok",
        "peca_trocada",
    ):
        valor = _bool_opcional(entrada, nome)
        if valor is not None:
            campos[nome] = valor
    bateria = _int_opcional(entrada, "bateria_pct")
    if bateria is not None:
        if not 0 <= bateria <= 100:
            raise ErroFerramenta(
                "A saúde da bateria deve estar entre 0 e 100 (%). Confirme com o cliente."
            )
        campos["bateria_pct"] = bateria
    defeitos = entrada.get("outros_defeitos")
    if defeitos is not None:
        if not isinstance(defeitos, list) or not all(isinstance(d, str) for d in defeitos):
            raise ErroFerramenta("O campo 'outros_defeitos' deve ser uma lista de textos.")
        campos["outros_defeitos"] = tuple(d.strip() for d in defeitos if d.strip())

    ficha = estado.ficha.com(tem_troca=True).com_usado(**campos)
    motivo = await _fora_da_tabela(ficha, ctx)
    if motivo is not None:
        return _troca_nao_aceita(estado, ficha, motivo)
    ficha = ficha.com_usado(avaliacao_na_loja=False)
    return _Saida({"status": "ok", **_situacao(ficha)}, replace(estado, ficha=ficha))


_MOTIVOS_RECUSA: dict[MotivoLoja, str] = {
    MotivoLoja.MODELO_FORA_DA_TABELA: "modelo fora da tabela de troca da loja",
    MotivoLoja.OUTRA_MARCA: "a loja não tem essa marca na tabela de troca",
    MotivoLoja.CAPACIDADE_ABAIXO_DA_TABELA: "capacidade fora da tabela de troca da loja",
}


async def _fora_da_tabela(ficha: Ficha, ctx: ContextoFerramentas) -> MotivoLoja | None:
    """O codigo confere na tabela da loja (lida agora) se ela aceita esse usado na troca."""
    u = ficha.usado
    if u.modelo is None:
        return None
    tabela = await ctx.config.obter_troca(ctx.loja_id)
    return motivo_fora_da_tabela(tabela, u.modelo, u.capacidade)


def _troca_nao_aceita(estado: EstadoAtendimento, ficha: Ficha, motivo: MotivoLoja) -> _Saida:
    """Aparelho fora da tabela de troca: a loja nao aceita, e a ficha segue SEM troca."""
    u = ficha.usado
    assert u.modelo is not None
    nome = u.modelo.nome if u.modelo.marca == "Apple" else f"{u.modelo.marca} {u.modelo.nome}"
    aparelho = f"{nome} {u.capacidade}" if u.capacidade is not None else nome
    sem_troca = replace(ficha.com(tem_troca=False), usado=UsadoInformado())
    conteudo: dict[str, Any] = {
        "status": "ok",
        "troca": {
            "status": "nao_aceito",
            "aparelho": aparelho,
            "motivo": _MOTIVOS_RECUSA[motivo],
            "mensagem": (
                f"A loja não aceita o {aparelho} na troca. Avise o cliente, em uma frase, que "
                "a loja não aceita esse aparelho na troca e siga para a próxima pergunta, sem "
                "perguntar o estado dele. O atendimento continua sem troca; se o cliente tiver "
                "outro aparelho para dar, registre com registrar_usado."
            ),
        },
        **_situacao(sem_troca),
    }
    return _Saida(conteudo, replace(estado, ficha=sem_troca))


async def _registrar_leitura_imagem(
    entrada: dict[str, Any], estado: EstadoAtendimento, ctx: ContextoFerramentas
) -> _Saida:
    """O LLM so le a imagem; `decidir_leitura` (codigo) diz se grava ou manda confirmar."""
    texto_tipo = _texto_obrigatorio(entrada, "tipo")
    try:
        tipo = TipoImagem(texto_tipo.lower())
    except ValueError:
        validos = ", ".join(t.value for t in TipoImagem)
        raise ErroFerramenta(
            f"Tipo de imagem inválido: {texto_tipo!r}. Use um de: {validos}."
        ) from None
    bateria = _int_opcional(entrada, "bateria_pct")
    if bateria is not None and not 0 <= bateria <= 100:
        raise ErroFerramenta(
            "A saúde da bateria deve estar entre 0 e 100 (%). Se não estiver legível, "
            "use null e peça outro print."
        )
    confianca = entrada.get("confianca")
    if (
        isinstance(confianca, bool)
        or not isinstance(confianca, int | float)
        or not 0 <= confianca <= 1
    ):
        raise ErroFerramenta("O campo 'confianca' deve ser um número entre 0 e 1.")
    texto_modelo = _texto_opcional(entrada, "modelo_provavel")
    leitura = LeituraImagem(
        tipo=tipo,
        bateria_pct=bateria,
        tela_danificada=_bool_opcional(entrada, "tela_danificada"),
        traseira_danificada=_bool_opcional(entrada, "traseira_danificada"),
        carcaca_marcada=_bool_opcional(entrada, "carcaca_marcada"),
        modelo=_modelo_usado(texto_modelo) if texto_modelo is not None else None,
        confianca=float(confianca),
    )
    decisao = decidir_leitura(estado.ficha, leitura)
    if decisao.gravado:
        conteudo: dict[str, Any] = {
            "status": "ok",
            "registrado": list(decisao.campos),
            **_situacao(decisao.ficha),
        }
        return _Saida(conteudo, replace(estado, ficha=decisao.ficha))
    if decisao.pergunta is not None:
        return _Saida(
            {
                "status": "confirmar",
                "pergunta": decisao.pergunta,
                "mensagem": (
                    "Nada foi gravado na ficha. Faça essa pergunta ao cliente e, só se ele "
                    "confirmar, registre com registrar_usado."
                ),
            },
            estado,
        )
    return _Saida(
        {
            "status": "nada_registrado",
            "mensagem": (
                "Não deu para aproveitar a imagem. Peça com educação uma foto ou print mais "
                "nítido (para a bateria: Ajustes > Bateria > Saúde da Bateria) ou pergunte "
                "a informação por texto."
            ),
        },
        estado,
    )


_DEF_REGISTRAR_USADO = DefinicaoFerramenta(
    nome="registrar_usado",
    descricao=(
        "Registra na ficha o aparelho usado que o cliente dará na troca, ou que ele não tem "
        "troca (tem_troca=false). Só use tem_troca=false quando o cliente disser que não tem "
        "aparelho para a troca; nunca presuma. Pode ser chamada várias vezes, conforme o "
        "cliente responde: "
        "preencha só o que foi dito e use null no resto (null não apaga o que já foi "
        "registrado). bateria_pct é a saúde da bateria de 0 a 100. camera_ok, "
        "outros_defeitos e peca_trocada não são perguntados: preencha só se o cliente contar "
        "por conta própria (null no resto)."
    ),
    esquema_json=_objeto(
        {
            "tem_troca": _bool("true se vai dar um aparelho na troca; false se não.", nulo=False),
            "modelo": _txt("Modelo do aparelho usado; null se não informado."),
            "capacidade": _txt("Capacidade do usado, ex.: '128GB'; null se não informada."),
            "tela_danificada": _bool("Tela/vidro frontal trincado ou danificado?"),
            "traseira_danificada": _bool("Vidro traseiro trincado ou danificado?"),
            "carcaca_marcada": _bool("Carcaça com marcas ou amassados?"),
            "bateria_pct": {
                "type": ["integer", "null"],
                "description": "Saúde da bateria em %, de 0 a 100; null se não informada.",
            },
            "camera_ok": _bool("Só se o cliente contar: a câmera funciona?"),
            "outros_defeitos": {
                "type": ["array", "null"],
                "items": {"type": "string"},
                "description": (
                    "Só se o cliente contar: outros defeitos (Face ID, alto-falante...); "
                    "null se ele não falou nada."
                ),
            },
            "peca_trocada": _bool("Só se o cliente contar: alguma peça já foi trocada?"),
        }
    ),
)

_DEF_REGISTRAR_LEITURA_IMAGEM = DefinicaoFerramenta(
    nome="registrar_leitura_imagem",
    descricao=(
        "Use quando o cliente mandar uma imagem: registra o que VOCÊ enxergou nela. tipo: "
        "print_bateria (tela de Ajustes > Bateria > Saúde da Bateria), foto_aparelho ou "
        "outro. Preencha só o que está visível e legível; use null no resto (um vidro "
        "traseiro que não aparece na foto é null, nunca false). modelo_provavel só se "
        "der para identificar. confianca de 0 a 1 é o quanto você tem certeza da leitura "
        "(imagem borrada, cortada ou número duvidoso = baixa). O sistema decide: com "
        "confiança alta grava na ficha do aparelho usado; com baixa devolve "
        "status=confirmar e a pergunta que você deve fazer ao cliente antes de gravar. "
        "Nunca informe valores ao cliente a partir da imagem."
    ),
    esquema_json=_objeto(
        {
            "tipo": {
                "type": "string",
                "enum": [t.value for t in TipoImagem],
                "description": "O que a imagem mostra.",
            },
            "bateria_pct": {
                "type": ["integer", "null"],
                "description": "Saúde da bateria em %, lida do print; null se não visível.",
            },
            "tela_danificada": _bool("Tela trincada ou danificada? null se não visível."),
            "traseira_danificada": _bool(
                "Vidro traseiro trincado ou danificado? null se não visível."
            ),
            "carcaca_marcada": _bool("Carcaça com marcas ou amassados? null se não visível."),
            "modelo_provavel": _txt("Modelo provável do aparelho; null se incerto."),
            "confianca": {
                "type": "number",
                "description": "Certeza da leitura, de 0 (nenhuma) a 1 (total).",
            },
        }
    ),
    # Campos anulaveis: sem strict para caber no limite de unioes da API (o handler valida).
    estrita=False,
)


FERRAMENTAS: list[Ferramenta] = [
    Ferramenta(_DEF_REGISTRAR_USADO, _registrar_usado),
    Ferramenta(_DEF_REGISTRAR_LEITURA_IMAGEM, _registrar_leitura_imagem),
]
