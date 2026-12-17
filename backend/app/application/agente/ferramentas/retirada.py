"""Ferramenta `agendar_retirada`: retirada na loja com dia e horario, ou entrega por motoboy.

Depois do "sim" do cliente (`confirmar_pedido`) e antes do `fechar_acordo`. O codigo valida o dia e
o horario contra o funcionamento da loja (dominio `retirada`), exige o endereco da entrega e nunca
inventa taxa nem horario do motoboy: quem confirma e o vendedor.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import replace
from datetime import date, datetime, time, timedelta, timezone
from typing import Any

from app.application.agente.acordo import (
    AVISO_TAXA_E_HORARIO,
    quando_da_retirada,
    resumo_retirada,
)
from app.application.agente.contexto import ContextoFerramentas, ErroFerramenta, RecusaDeNegocio
from app.application.agente.estado import EstadoAtendimento
from app.application.config.modelos import PerfilLoja
from app.application.llm import DefinicaoFerramenta
from app.domain.proximo_passo import Candidato, Passo
from app.domain.retirada import (
    ANTECEDENCIA_MIN_PADRAO,
    MAX_DIAS_PADRAO,
    HorarioFuncionamento,
    MotivoPeriodo,
    MotivoRetirada,
    Periodo,
    PeriodoInvalido,
    RetiradaInvalida,
    periodo_da_hora,
    validar_entrega,
    validar_periodo,
    validar_retirada,
)

from ._comum import (
    Ferramenta,
    _bool_opcional,
    _objeto,
    _Saida,
    _texto_obrigatorio,
    _texto_opcional,
    _txt,
)

_BRASILIA = timezone(timedelta(hours=-3))  # sem horario de verao desde 2019
_ENDERECO_MAX = 200
_HORA = re.compile(r"^(\d{1,2})(?:[:h](\d{2}))?h?$")

_MOTIVOS_RETIRADA: dict[MotivoRetirada, str] = {
    MotivoRetirada.PASSADO: "Esse dia e horário já passou.",
    MotivoRetirada.MUITO_CEDO: (
        f"Esse horário está muito em cima da hora: a loja precisa de pelo menos "
        f"{ANTECEDENCIA_MIN_PADRAO} minutos de antecedência."
    ),
    MotivoRetirada.LOJA_FECHADA: "A loja está fechada nesse dia.",
    MotivoRetirada.FORA_DO_HORARIO: "Esse horário está fora do horário de funcionamento da loja.",
    MotivoRetirada.LONGE_DEMAIS: (
        f"A data está longe demais: só dá para agendar até {MAX_DIAS_PADRAO} dias à frente."
    ),
}
_MOTIVOS_PERIODO: dict[MotivoPeriodo, str] = {
    MotivoPeriodo.SEM_MOTOBOY: ("A loja não faz entrega por motoboy: só há retirada na loja."),
    MotivoPeriodo.PASSADO: "Esse dia ou período já passou (ou não dá mais tempo hoje).",
    MotivoPeriodo.LONGE_DEMAIS: (
        f"A data está longe demais: só dá para agendar até {MAX_DIAS_PADRAO} dias à frente."
    ),
    MotivoPeriodo.LOJA_FECHADA: "A loja está fechada nesse dia.",
    MotivoPeriodo.FORA_DO_HORARIO: "A loja não funciona nesse período do dia.",
}


def _agora_local(ctx: ContextoFerramentas) -> datetime:
    """A data da conversa (`ctx.hoje`) com a hora do relogio em Brasilia (sem fuso)."""
    relogio = ctx.agora().astimezone(_BRASILIA)
    return datetime.combine(ctx.hoje, relogio.time().replace(second=0, microsecond=0))


def _hora_curta(hora: time) -> str:
    """9h, 18h30."""
    return f"{hora.hour}h" if hora.minute == 0 else f"{hora.hour}h{hora.minute:02d}"


def _dia_da_retirada(data: date, hoje: date) -> str:
    if data == hoje:
        return "hoje"
    if data == hoje + timedelta(days=1):
        return "amanhã"
    return f"no dia {data:%d/%m}"


FALTA_DIA_E_HORARIO = {"falta": "dia e horário"}


def passo_do_horario_da_retirada(
    ctx: ContextoFerramentas,
    perfil: PerfilLoja | None,
    data_prevista: date | None,
    origem: str,
    **extra: str,
) -> Candidato:
    """O passo de combinar a retirada na loja, com os fatos que a pergunta precisa: o dia e o
    funcionamento da loja quando a data prevista ainda vale; senao, falta o dia e o horario."""
    horarios = HorarioFuncionamento.de_mapa(perfil.horarios if perfil else {})
    agora = _agora_local(ctx)
    detalhe = dict(FALTA_DIA_E_HORARIO)
    if data_prevista is not None and data_prevista >= agora.date() and horarios.cadastrado:
        faixa = horarios.faixa_do_dia(data_prevista)
        if faixa is not None and (data_prevista > agora.date() or agora.time() < faixa.fecha):
            detalhe = {
                "dia": _dia_da_retirada(data_prevista, agora.date()),
                "funcionamento": f"das {_hora_curta(faixa.abre)} às {_hora_curta(faixa.fecha)}",
            }
    return Candidato(Passo.HORARIO_RETIRADA, origem, {**detalhe, **extra})


def _sem_acento(texto: str) -> str:
    base = unicodedata.normalize("NFD", texto.strip().lower())
    return "".join(c for c in base if not unicodedata.combining(c))


def _data(entrada: dict[str, Any]) -> date | None:
    texto = _texto_opcional(entrada, "data")
    if texto is None:
        return None
    try:
        return date.fromisoformat(texto)
    except ValueError:
        raise ErroFerramenta(
            f"Data inválida: {texto!r}. Use o formato AAAA-MM-DD (converta 'sábado', 'amanhã' "
            "etc. a partir da data de hoje do estado)."
        ) from None


def _hora(entrada: dict[str, Any]) -> time | None:
    texto = _texto_opcional(entrada, "hora")
    if texto is None:
        return None
    casou = _HORA.match(texto.lower())
    hora, minuto = (int(casou.group(1)), int(casou.group(2) or 0)) if casou else (99, 99)
    if hora > 23 or minuto > 59:
        raise ErroFerramenta(f"Hora inválida: {texto!r}. Use o formato HH:MM (ex.: 10:00).")
    return time(hora, minuto)


def _periodo(entrada: dict[str, Any]) -> Periodo | None:
    texto = _texto_opcional(entrada, "periodo")
    if texto is None:
        return None
    try:
        return Periodo(_sem_acento(texto))
    except ValueError:
        raise ErroFerramenta(
            f"Período inválido: {texto!r}. Use 'manha', 'tarde' ou 'noite' (ou null)."
        ) from None


def _endereco(entrada: dict[str, Any]) -> str | None:
    texto = _texto_opcional(entrada, "endereco_entrega")
    if texto is None:
        return None
    return " ".join(texto.split())[:_ENDERECO_MAX]


def _legivel(data: date, hora: time | None = None, periodo: Periodo | None = None) -> str:
    return quando_da_retirada(
        {
            "data": data.isoformat(),
            "hora": None if hora is None else hora.strftime("%H:%M"),
            "periodo": None if periodo is None else periodo.value,
            "modo": "loja" if hora is not None else "motoboy",
        }
    )


def _erro_de_validacao(
    resultado: RetiradaInvalida | PeriodoInvalido,
) -> RecusaDeNegocio:
    if isinstance(resultado, RetiradaInvalida):
        motivo = _MOTIVOS_RETIRADA[resultado.motivo]
        sugestoes = [
            {
                "data": s.date().isoformat(),
                "hora": s.strftime("%H:%M"),
                "legivel": _legivel(s.date(), s.time()),
            }
            for s in resultado.sugestoes
        ]
    else:
        motivo = _MOTIVOS_PERIODO[resultado.motivo]
        sugestoes = [
            {"data": d.isoformat(), "periodo": p.value, "legivel": _legivel(d, None, p)}
            for d, p in resultado.sugestoes
        ]
    if sugestoes:
        detalhe = {"opcoes": "; ".join(s["legivel"] for s in sugestoes)}
    else:
        detalhe = dict(FALTA_DIA_E_HORARIO)
    passo = Candidato(Passo.HORARIO_RETIRADA, "agendar_retirada", detalhe)
    return RecusaDeNegocio(motivo, sugestoes=sugestoes, passo=passo)


def _horarios_do_dia(horarios: HorarioFuncionamento, dia: date) -> str:
    faixa = horarios.faixa_do_dia(dia)
    if not horarios.cadastrado:
        return "a loja não cadastrou os horários: o vendedor confirma"
    if faixa is None:
        return "fechada"
    return f"{faixa.abre:%H:%M}-{faixa.fecha:%H:%M}"


def _registro(
    modo: str,
    *,
    data: date | None = None,
    hora: time | None = None,
    periodo: Periodo | None = None,
    endereco: str | None = None,
    horario_a_confirmar: bool = False,
) -> dict[str, Any]:
    return {
        "modo": modo,
        "a_combinar": data is None,
        "data": None if data is None else data.isoformat(),
        "hora": None if hora is None else hora.strftime("%H:%M"),
        "periodo": None if periodo is None else periodo.value,
        "endereco": endereco,
        "horario_a_confirmar": horario_a_confirmar,
    }


async def _agendar_retirada(
    entrada: dict[str, Any], estado: EstadoAtendimento, ctx: ContextoFerramentas
) -> _Saida:
    if not estado.pedido_confirmado:
        raise ErroFerramenta(
            "O cliente ainda não confirmou a ficha do pedido. Mostre a ficha, e só depois do "
            "'sim' dele (confirmar_pedido) combine a retirada ou a entrega."
        )
    modo = _sem_acento(_texto_obrigatorio(entrada, "modo"))
    if modo not in ("loja", "motoboy"):
        raise ErroFerramenta(f"Modo inválido: {modo!r}. Use 'loja' ou 'motoboy'.")
    sem_data = _bool_opcional(entrada, "sem_data") or False
    data, hora, periodo, endereco = (
        _data(entrada),
        _hora(entrada),
        _periodo(entrada),
        _endereco(entrada),
    )
    if sem_data and (data or hora or periodo):
        sem_data = False  # o cliente deu o dia: a data vale e o `sem_data` do modelo e ignorado

    perfil = await ctx.config.obter_perfil(ctx.loja_id)
    aceita_motoboy = perfil is not None and perfil.entrega_motoboy
    horarios = HorarioFuncionamento.de_mapa(perfil.horarios if perfil else {})
    motoboy = modo == "motoboy"
    if motoboy:
        if not aceita_motoboy:
            raise ErroFerramenta(
                _MOTIVOS_PERIODO[MotivoPeriodo.SEM_MOTOBOY],
                passo=Candidato(Passo.HORARIO_RETIRADA, "agendar_retirada", FALTA_DIA_E_HORARIO),
            )
        if endereco is None:
            raise ErroFerramenta(
                "A entrega por motoboy exige o endereço de entrega do cliente (rua, número, "
                "bairro): chame de novo com 'endereco_entrega' quando ele informar."
            )
    elif endereco is not None:
        endereco = None  # na retirada o cliente vai a loja

    if sem_data:
        registro = _registro(modo, endereco=endereco)
        a_confirmar = False
    else:
        if data is None:
            raise ErroFerramenta(
                "Informe a 'data' (AAAA-MM-DD). Se o cliente ainda não sabe quando, chame com "
                "sem_data=true."
            )
        agora = _agora_local(ctx)
        if not motoboy and hora is not None:
            valida = validar_retirada(datetime.combine(data, hora), horarios, agora)
            if isinstance(valida, RetiradaInvalida):
                raise _erro_de_validacao(valida)
            registro = _registro(
                modo, data=data, hora=hora, horario_a_confirmar=valida.horario_a_confirmar
            )
            a_confirmar = valida.horario_a_confirmar
        else:
            periodo = periodo or (None if hora is None else periodo_da_hora(hora))
            if periodo is None:
                if motoboy:
                    raise ErroFerramenta(
                        "Falta o período da entrega (manhã, tarde ou noite): chame de novo com "
                        "'periodo' quando o cliente escolher."
                    )
                # orientacao, nao falha: nada e gravado e o modelo pergunta a hora
                faixa = _horarios_do_dia(horarios, data)
                return _Saida(
                    {
                        "status": "falta_horario",
                        "orientacao": (
                            f"Falta o horário da retirada (a loja funciona: {faixa}): chame de "
                            "novo com 'hora' quando o cliente disser."
                        ),
                        "horarios_do_dia": faixa,
                    },
                    estado,
                    passo_do_horario_da_retirada(ctx, perfil, data, "agendar_retirada"),
                )
            valido = (
                validar_entrega(data, periodo, horarios, agora, aceita_motoboy=True)
                if motoboy
                else validar_periodo(data, periodo, horarios, agora)
            )
            if isinstance(valido, PeriodoInvalido):
                raise _erro_de_validacao(valido)
            registro = _registro(
                modo,
                data=data,
                periodo=periodo,
                endereco=endereco,
                horario_a_confirmar=valido.horario_a_confirmar,
            )
            a_confirmar = valido.horario_a_confirmar

    conteudo: dict[str, Any] = {
        "status": "ok",
        "retirada": resumo_retirada(registro),
        "proximo_passo": (
            "Agendado. Chame fechar_acordo agora (o sistema envia a mensagem final) e depois "
            "chamar_vendedor com motivo 'acordo_fechado'."
        ),
    }
    avisos = []
    if motoboy:
        avisos.append(AVISO_TAXA_E_HORARIO + " Não prometa valor de taxa nem horário exato.")
    if a_confirmar:
        avisos.append("A loja não cadastrou os horários: o vendedor confirma o horário.")
    if avisos:
        conteudo["aviso"] = " ".join(avisos)
    return _Saida(conteudo, replace(estado, retirada=registro))


_DEF_AGENDAR_RETIRADA = DefinicaoFerramenta(
    nome="agendar_retirada",
    descricao=(
        "Combina com o cliente como ele recebe o aparelho: retirada na loja (dia e horário) ou "
        "entrega por motoboy (dia, período e endereço; só se a loja entrega). Chame depois do "
        "'sim' à ficha (confirmar_pedido) e antes de fechar_acordo. Converta 'amanhã', 'sábado' "
        "etc. para a data ISO a partir de hoje (veja o estado) e '10h' para '10:00'. Retirada: "
        "data + hora; se ele só disse o período (manhã/tarde/noite), passe hora null e o "
        "período. Motoboy: data + período (ou hora) + endereco_entrega. Se o cliente ainda não "
        "sabe quando, sem_data=true (fica a combinar com o vendedor). O sistema confere o "
        "funcionamento da loja: se recusar, ofereça as sugestões que ele devolver. Nunca invente "
        "taxa ou horário de entrega: o vendedor confirma."
    ),
    esquema_json=_objeto(
        {
            "modo": {
                "type": "string",
                "enum": ["loja", "motoboy"],
                "description": "'loja' (retirada) ou 'motoboy' (só se a loja entrega).",
            },
            "data": _txt("Dia combinado, AAAA-MM-DD; null com sem_data=true."),
            "hora": _txt("Horário da retirada, HH:MM; null se só há período ou sem_data."),
            "periodo": _txt("manha, tarde ou noite (entrega, ou retirada sem horário)."),
            "endereco_entrega": _txt("Endereço de entrega (motoboy); null na retirada."),
            "sem_data": {
                "type": ["boolean", "null"],
                "description": "true se o cliente ainda não sabe quando; null caso contrário.",
            },
        }
    ),
    estrita=False,
)

FERRAMENTAS: list[Ferramenta] = [Ferramenta(_DEF_AGENDAR_RETIRADA, _agendar_retirada)]
