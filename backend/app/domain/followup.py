"""Follow-up automatico: QUEM recebe e QUANDO (funcao pura; o LLM so redige o texto).

O relogio e o parametro `agora` (datetime com fuso); o horario comercial usa o fuso fixo de
Brasilia (UTC-3, sem DST desde 2019), o mesmo que define "hoje" no resto do sistema.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta, timezone
from enum import StrEnum
from types import MappingProxyType

from app.domain.kanban import Etapa

FUSO_LOJA = timezone(timedelta(hours=-3))

ETAPAS_COM_FOLLOWUP: tuple[Etapa, ...] = (
    Etapa.NOVO_CONTATO,
    Etapa.INTERESSE_IDENTIFICADO,
    Etapa.INTERESSE_QUALIFICADO,
)
"""Etapas em que a IA e dona do lead; de "Com o vendedor" em diante o follow-up e humano."""

MAX_TENTATIVAS_PERMITIDO = 5

ETAPAS_DE_TEXTO: tuple[str, ...] = ("reabordagem", "preocupacao", "encerramento")
"""Etapas da sequencia de follow-up que a loja pode redigir (a IA usa o texto como base)."""

TEXTO_ETAPA_MAX = 500
RECONTATO_ANTECEDENCIA_MAX_DIAS = 30

RETORNO_IA_MIN_MINUTOS = 2
RETORNO_IA_MAX_MINUTOS = 60
RETORNO_IA_PADRAO_MINUTOS = 5
"""Espera, apos o vendedor assumir e ficar calado, antes de a IA voltar a atender."""

RETORNO_CALADO_MIN_MINUTOS = 5
RETORNO_CALADO_MAX_MINUTOS = 120
RETORNO_CALADO_PADRAO_MINUTOS = 15
"""Espera, com ninguem falando depois da transferencia, antes de a IA retomar (opcao B)."""

ETAPA_REABORDAGEM, ETAPA_PREOCUPACAO, ETAPA_ENCERRAMENTO = ETAPAS_DE_TEXTO

COMPRA_PROXIMA_DIAS = 7
"""Compra em ate 7 dias: e a hora da melhor oferta, nao de agendar recontato."""

RECONTATO_TOLERANCIA_DIAS = 3
"""Recontato atrasado alem disso (worker parado, lead ocupado) expira em vez de sair tardio."""

RECONTATO_PARADO_MIN_HORAS = 12
"""O recontato nao interrompe uma conversa que acabou de acontecer."""


class MotivoRetorno(StrEnum):
    """Por que o cliente vai ser procurado de novo (`EstadoAtendimento.motivo_retorno`)."""

    COMPRA_FUTURA = "compra_futura"
    PEDIU_PARA_FALAR_DEPOIS = "pediu_para_falar_depois"
    DECISOR_AUSENTE = "decisor_ausente"


class Decisor(StrEnum):
    """O cliente decide a compra? (`EstadoAtendimento.decisor`)."""

    SIM = "sim"
    NAO = "nao"
    DESCONHECIDO = "desconhecido"


def agendar_recontato(
    data_prevista_compra: date, hoje: date, antecedencia_dias: int = 2
) -> date | None:
    """Quando procurar o cliente de novo por causa da data da compra.

    Compra a mais de 7 dias: `antecedencia_dias` antes da data (nunca antes de amanha).
    Compra em ate 7 dias: sem recontato, e a hora de fazer a melhor oferta.
    """
    if (data_prevista_compra - hoje).days <= COMPRA_PROXIMA_DIAS:
        return None
    return max(data_prevista_compra - timedelta(days=antecedencia_dias), hoje + timedelta(days=1))


def etapa_da_sequencia(tentativa: int, max_tentativas: int) -> str:
    """Etapa do remarketing: reabordagem leve, depois preocupacao, e a ultima encerra."""
    if tentativa <= 1:
        return ETAPA_REABORDAGEM
    if tentativa >= max_tentativas:
        return ETAPA_ENCERRAMENTO
    return ETAPA_PREOCUPACAO


_VALOR = re.compile(
    r"R\$|\breais\b|\d[\d.]*,\d{2}\b|\b\d+\s*x\b|\d+\s*%",
    re.IGNORECASE,
)


def texto_tem_valor(texto: str) -> bool:
    """Preco, parcela ou desconto no texto? O recontato e o remarketing nunca falam de valores."""
    return _VALOR.search(texto) is not None


class ConfigFollowupInvalida(ValueError):
    """Configuracao de follow-up que o dominio nao aceita (`campo` = nome no painel/API)."""

    def __init__(self, campo: str, mensagem: str) -> None:
        super().__init__(f"{campo}: {mensagem}")
        self.campo = campo
        self.mensagem = mensagem


class MotivoEspera(StrEnum):
    DESLIGADO = "desligado"
    DONO_VENDEDOR = "dono_vendedor"
    ETAPA_NAO_CONFIGURADA = "etapa_nao_configurada"
    AGUARDANDO_IA = "aguardando_ia"
    MAXIMO_DE_TENTATIVAS = "maximo_de_tentativas"
    ABANDONADO = "abandonado"
    AINDA_NAO_PARADO = "ainda_nao_parado"
    INTERVALO = "intervalo"
    FORA_DO_HORARIO = "fora_do_horario"
    RECONTATO_AGENDADO = "recontato_agendado"
    SEM_RECONTATO = "sem_recontato"
    RECONTATO_JA_ENVIADO = "recontato_ja_enviado"
    RECONTATO_EXPIRADO = "recontato_expirado"


@dataclass(frozen=True, slots=True)
class ConfigFollowup:
    """Configuracao por loja. `horas_por_etapa`: horas parado ate o primeiro follow-up.

    `textos_etapas`: texto base de cada etapa da sequencia (`ETAPAS_DE_TEXTO`); `None` = a IA
    redige sozinha. `recontato_antecedencia_dias`: com quantos dias de antecedencia avisar do
    recontato combinado com o cliente. `retorno_ia_minutos`: minutos de silencio do vendedor
    ate a IA voltar a atender (2 a 60); `None` = a IA nunca volta sozinha (desliga as opcoes
    abaixo). `retorno_apos_fala_vendedor` (opcao A): a IA tambem volta quando o vendedor falou e o
    cliente escreveu depois sem resposta. `retorno_cliente_calado` (opcao B): a IA retoma o
    cliente que nao escreveu depois da transferencia, `retorno_calado_minutos` (5 a 120) depois
    dela, com a loja aberta.
    """

    ligado: bool = False
    horas_por_etapa: Mapping[Etapa, int] = field(default_factory=dict)
    max_tentativas: int = 3
    intervalo_horas: int = 48
    hora_inicio: time = time(9, 0)
    hora_fim: time = time(18, 0)
    max_dias_parado: int = 7
    textos_etapas: Mapping[str, str] | None = None
    recontato_antecedencia_dias: int = 2
    retorno_ia_minutos: int | None = RETORNO_IA_PADRAO_MINUTOS
    retorno_apos_fala_vendedor: bool = True
    retorno_cliente_calado: bool = True
    retorno_calado_minutos: int = RETORNO_CALADO_PADRAO_MINUTOS

    def __post_init__(self) -> None:
        for etapa, horas in self.horas_por_etapa.items():
            if etapa not in ETAPAS_COM_FOLLOWUP:
                raise ConfigFollowupInvalida(
                    "horas_por_etapa", f"etapa sem follow-up da IA: {etapa.value}"
                )
            if horas < 1:
                raise ConfigFollowupInvalida(
                    "horas_por_etapa", f"horas deve ser >= 1 ({etapa.value})"
                )
        if not 1 <= self.max_tentativas <= MAX_TENTATIVAS_PERMITIDO:
            raise ConfigFollowupInvalida(
                "max_tentativas", f"deve estar entre 1 e {MAX_TENTATIVAS_PERMITIDO}"
            )
        if self.intervalo_horas < 1:
            raise ConfigFollowupInvalida("intervalo_horas", "deve ser >= 1")
        if self.hora_inicio >= self.hora_fim:
            raise ConfigFollowupInvalida("hora_inicio", "deve ser anterior ao fim do horário")
        if self.max_dias_parado < 1:
            raise ConfigFollowupInvalida("max_dias_parado", "deve ser >= 1")
        if not 0 <= self.recontato_antecedencia_dias <= RECONTATO_ANTECEDENCIA_MAX_DIAS:
            raise ConfigFollowupInvalida(
                "recontato_antecedencia_dias",
                f"deve estar entre 0 e {RECONTATO_ANTECEDENCIA_MAX_DIAS}",
            )
        if self.retorno_ia_minutos is not None and not (
            RETORNO_IA_MIN_MINUTOS <= self.retorno_ia_minutos <= RETORNO_IA_MAX_MINUTOS
        ):
            raise ConfigFollowupInvalida(
                "retorno_ia_minutos",
                f"deve estar entre {RETORNO_IA_MIN_MINUTOS} e {RETORNO_IA_MAX_MINUTOS}",
            )
        if not (
            RETORNO_CALADO_MIN_MINUTOS <= self.retorno_calado_minutos <= RETORNO_CALADO_MAX_MINUTOS
        ):
            raise ConfigFollowupInvalida(
                "retorno_calado_minutos",
                f"deve estar entre {RETORNO_CALADO_MIN_MINUTOS} e {RETORNO_CALADO_MAX_MINUTOS}",
            )
        if self.textos_etapas is not None:
            _validar_textos(self.textos_etapas)
            object.__setattr__(self, "textos_etapas", MappingProxyType(dict(self.textos_etapas)))
        object.__setattr__(self, "horas_por_etapa", MappingProxyType(dict(self.horas_por_etapa)))

    @classmethod
    def padrao(cls) -> ConfigFollowup:
        """Desligada; ao ligar: qualificado em 2 h, interesse identificado em 24 h."""
        return cls(
            ligado=False,
            horas_por_etapa={Etapa.INTERESSE_QUALIFICADO: 2, Etapa.INTERESSE_IDENTIFICADO: 24},
        )


def _validar_textos(textos: Mapping[str, str]) -> None:
    for etapa, texto in textos.items():
        campo = f"textos_etapas.{etapa}"
        if etapa not in ETAPAS_DE_TEXTO:
            raise ConfigFollowupInvalida(campo, "etapa desconhecida")
        if not texto.strip():
            raise ConfigFollowupInvalida(campo, "informe o texto ou remova a etapa")
        if len(texto) > TEXTO_ETAPA_MAX:
            raise ConfigFollowupInvalida(campo, f"no máximo {TEXTO_ETAPA_MAX} caracteres")


@dataclass(frozen=True, slots=True)
class FatosFollowup:
    """O que o repositorio sabe do lead. `tentativas` conta os follow-ups enviados DEPOIS da
    ultima mensagem do cliente (quando ele responde, o ciclo recomeca)."""

    etapa: Etapa
    dono_e_ia: bool
    ultima_mensagem_em: datetime
    ultima_mensagem_do_cliente: bool
    tentativas: int
    ultimo_followup_em: datetime | None
    data_retorno: date | None = None
    """Recontato combinado com o cliente (estado do atendimento)."""
    data_prevista_compra: date | None = None
    """Data prevista da compra (ficha); de compra distante sai um recontato."""
    ultimo_recontato_em: datetime | None = None


@dataclass(frozen=True, slots=True)
class DecisaoRecontato:
    enviar: bool
    motivo: MotivoEspera | None = None


@dataclass(frozen=True, slots=True)
class DecisaoFollowup:
    enviar: bool
    motivo: MotivoEspera | None = None
    tentativa: int = 0
    """Numero da tentativa a enviar (1-based); 0 quando espera."""


def _espera(motivo: MotivoEspera) -> DecisaoFollowup:
    return DecisaoFollowup(False, motivo)


def dentro_do_horario(config: ConfigFollowup, agora: datetime) -> bool:
    """Horario comercial no fuso da loja; inicio inclusivo, fim exclusivo."""
    _exigir_fuso(agora)
    hora = agora.astimezone(FUSO_LOJA).time()
    return config.hora_inicio <= hora < config.hora_fim


def _exigir_fuso(agora: datetime) -> None:
    if agora.tzinfo is None:
        raise ValueError("`agora` precisa ter fuso (timezone-aware)")


def decidir_followup(
    config: ConfigFollowup, fatos: FatosFollowup, agora: datetime
) -> DecisaoFollowup:
    _exigir_fuso(agora)
    if not config.ligado:
        return _espera(MotivoEspera.DESLIGADO)
    if not fatos.dono_e_ia:
        return _espera(MotivoEspera.DONO_VENDEDOR)
    horas = config.horas_por_etapa.get(fatos.etapa)
    if horas is None:
        return _espera(MotivoEspera.ETAPA_NAO_CONFIGURADA)
    if _recontato_pendente(config, fatos, agora):
        return _espera(MotivoEspera.RECONTATO_AGENDADO)
    if fatos.ultima_mensagem_do_cliente:
        return _espera(MotivoEspera.AGUARDANDO_IA)
    if fatos.tentativas >= config.max_tentativas:
        return _espera(MotivoEspera.MAXIMO_DE_TENTATIVAS)
    parado = agora - fatos.ultima_mensagem_em
    if parado > timedelta(days=config.max_dias_parado):
        return _espera(MotivoEspera.ABANDONADO)
    if parado < timedelta(hours=horas):
        return _espera(MotivoEspera.AINDA_NAO_PARADO)
    if fatos.ultimo_followup_em is not None and (
        agora - fatos.ultimo_followup_em < timedelta(hours=config.intervalo_horas)
    ):
        return _espera(MotivoEspera.INTERVALO)
    if not dentro_do_horario(config, agora):
        return _espera(MotivoEspera.FORA_DO_HORARIO)
    return DecisaoFollowup(True, None, fatos.tentativas + 1)


def _hoje(agora: datetime) -> date:
    return agora.astimezone(FUSO_LOJA).date()


def data_do_recontato(fatos: FatosFollowup, config: ConfigFollowup) -> date | None:
    """Dia do recontato: a data combinada com o cliente ou, sem ela, a derivada da compra futura.

    O "hoje" do registro da compra e o dia da ultima mensagem (o lead com recontato agendado nao
    recebe remarketing, entao a conversa nao anda ate la)."""
    if fatos.data_retorno is not None:
        return fatos.data_retorno
    if fatos.data_prevista_compra is None:
        return None
    registrada_em = _hoje(fatos.ultima_mensagem_em)
    return agendar_recontato(
        fatos.data_prevista_compra, registrada_em, config.recontato_antecedencia_dias
    )


def _situacao_recontato(
    config: ConfigFollowup, fatos: FatosFollowup, agora: datetime
) -> MotivoEspera | None:
    """`None` = o recontato esta no ponto de sair; senao, por que ainda nao (ou nunca)."""
    data = data_do_recontato(fatos, config)
    if data is None:
        return MotivoEspera.SEM_RECONTATO
    hoje = _hoje(agora)
    if hoje < data:
        return MotivoEspera.RECONTATO_AGENDADO
    if fatos.ultimo_recontato_em is not None and _hoje(fatos.ultimo_recontato_em) >= data:
        return MotivoEspera.RECONTATO_JA_ENVIADO
    if (hoje - data).days > RECONTATO_TOLERANCIA_DIAS:
        return MotivoEspera.RECONTATO_EXPIRADO
    return None


def _recontato_pendente(config: ConfigFollowup, fatos: FatosFollowup, agora: datetime) -> bool:
    """Ha um recontato combinado por vir (ou saindo agora): o remarketing espera."""
    return _situacao_recontato(config, fatos, agora) in (None, MotivoEspera.RECONTATO_AGENDADO)


def decidir_recontato(
    config: ConfigFollowup, fatos: FatosFollowup, agora: datetime
) -> DecisaoRecontato:
    """O recontato combinado (data de retorno ou compra distante) esta na hora de sair?"""
    _exigir_fuso(agora)
    if not config.ligado:
        return DecisaoRecontato(False, MotivoEspera.DESLIGADO)
    if not fatos.dono_e_ia:
        return DecisaoRecontato(False, MotivoEspera.DONO_VENDEDOR)
    if fatos.etapa not in ETAPAS_COM_FOLLOWUP:
        return DecisaoRecontato(False, MotivoEspera.ETAPA_NAO_CONFIGURADA)
    motivo = _situacao_recontato(config, fatos, agora)
    if motivo is not None:
        return DecisaoRecontato(False, motivo)
    if fatos.ultima_mensagem_do_cliente:
        return DecisaoRecontato(False, MotivoEspera.AGUARDANDO_IA)
    if agora - fatos.ultima_mensagem_em < timedelta(hours=RECONTATO_PARADO_MIN_HORAS):
        return DecisaoRecontato(False, MotivoEspera.AINDA_NAO_PARADO)
    if not dentro_do_horario(config, agora):
        return DecisaoRecontato(False, MotivoEspera.FORA_DO_HORARIO)
    return DecisaoRecontato(True)
