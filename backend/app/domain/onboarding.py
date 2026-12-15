"""Onboarding guiado e liberacao do agente: regras puras (sem IO).

A situacao do agente por loja e as abas do onboarding sao decididas aqui, nunca no prompt nem
na tela. O estado das abas e calculado a partir de fatos ja lidos (checklist, respostas,
abas adiadas, WhatsApp).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum


class SituacaoAgente(StrEnum):
    """Valores batem com o CHECK de `lojas.situacao_agente`."""

    AGUARDANDO_ONBOARDING = "aguardando_onboarding"
    AGUARDANDO_LIBERACAO = "aguardando_liberacao"
    LIBERADO = "liberado"
    SUSPENSO = "suspenso"


class Aba(StrEnum):
    """A ordem das abas e a ordem de exibicao."""

    NEGOCIO = "negocio"
    LOJA = "loja"
    VENDEDORES = "vendedores"
    PRECO = "preco"
    PAGAMENTO = "pagamento"
    TAXAS = "taxas"
    TROCA = "troca"
    ESTOQUE = "estoque"
    WHATSAPP = "whatsapp"
    ATENDIMENTO = "atendimento"
    REVISAO = "revisao"


ABAS_ADIAVEIS: frozenset[Aba] = frozenset({Aba.TAXAS, Aba.TROCA, Aba.ESTOQUE, Aba.WHATSAPP})
"""Abas que o dono pode deixar para a reuniao ("vou ver isso na reuniao")."""

ABAS_OPCIONAIS: frozenset[Aba] = frozenset({Aba.ATENDIMENTO})
"""Abas que nunca impedem o envio e nao entram na contagem de progresso (nem sao adiaveis)."""

ABAS_OBRIGATORIAS: tuple[Aba, ...] = tuple(
    a for a in Aba if a is not Aba.REVISAO and a not in ABAS_OPCIONAIS
)

ROTULOS_ABA: Mapping[Aba, str] = {
    Aba.NEGOCIO: "Sobre o seu negócio",
    Aba.LOJA: "Loja",
    Aba.VENDEDORES: "Vendedores",
    Aba.PRECO: "Preço",
    Aba.PAGAMENTO: "Pagamento",
    Aba.TAXAS: "Taxas",
    Aba.TROCA: "Troca",
    Aba.ESTOQUE: "Estoque",
    Aba.WHATSAPP: "WhatsApp",
    Aba.ATENDIMENTO: "Como sua loja atende",
    Aba.REVISAO: "Revisão",
}


# --- opcoes das perguntas de "Sobre o seu negocio" -----------------------------------------------


class FaixaAtendimentos(StrEnum):
    ATE_100 = "ate_100"
    DE_100_A_500 = "de_100_a_500"
    DE_500_A_2000 = "de_500_a_2000"
    MAIS_DE_2000 = "mais_de_2000"


class FaixaVendedores(StrEnum):
    UM = "um"
    DE_2_A_5 = "de_2_a_5"
    DE_6_A_10 = "de_6_a_10"
    MAIS_DE_10 = "mais_de_10"


class Condicao(StrEnum):
    NOVOS = "novos"
    SEMINOVOS = "seminovos"
    AMBOS = "ambos"


class Marca(StrEnum):
    APPLE = "apple"
    SAMSUNG = "samsung"
    MOTOROLA = "motorola"
    XIAOMI = "xiaomi"
    OUTRAS = "outras"


class FaixaTicket(StrEnum):
    ATE_1500 = "ate_1500"
    DE_1500_A_3000 = "de_1500_a_3000"
    DE_3000_A_6000 = "de_3000_a_6000"
    MAIS_DE_6000 = "mais_de_6000"


class Erp(StrEnum):
    MERCADO_PHONE = "mercado_phone"
    OUTRO = "outro"
    NENHUM = "nenhum"


class CanalAtendimento(StrEnum):
    WHATSAPP = "whatsapp"
    INSTAGRAM = "instagram"
    SITE = "site"
    LOJA_FISICA = "loja_fisica"


class Objetivo(StrEnum):
    RESPONDER_RAPIDO = "responder_rapido"
    FORA_DO_HORARIO = "fora_do_horario"
    QUALIFICAR = "qualificar"
    VENDER_TROCA = "vender_troca"


ERP_OUTRO_MAX = 100
DESAFIO_MAX = 500


@dataclass(frozen=True, slots=True)
class RespostasNegocio:
    """Respostas de "Sobre o seu negocio". Tudo opcional: salvar parcial e permitido."""

    atendimentos_mes: FaixaAtendimentos | None = None
    vendedores: FaixaVendedores | None = None
    condicao: Condicao | None = None
    marcas: frozenset[Marca] = frozenset()
    aceita_troca: bool | None = None
    ticket_medio: FaixaTicket | None = None
    erp: Erp | None = None
    erp_outro: str | None = None
    canais: frozenset[CanalAtendimento] = frozenset()
    objetivos: frozenset[Objetivo] = frozenset()
    desafio: str | None = None


@dataclass(frozen=True, slots=True)
class ErroCampo:
    campo: str
    mensagem: str


def validar_respostas(r: RespostasNegocio) -> list[ErroCampo]:
    """Coerencia e tamanhos. Nao exige completude (isso e `faltantes_negocio`)."""
    erros: list[ErroCampo] = []
    outro = (r.erp_outro or "").strip()
    if r.erp is Erp.OUTRO and not outro:
        erros.append(ErroCampo("erp_outro", "Diga qual sistema a loja usa"))
    if len(outro) > ERP_OUTRO_MAX:
        erros.append(ErroCampo("erp_outro", f"Use no máximo {ERP_OUTRO_MAX} caracteres"))
    if r.desafio is not None and len(r.desafio.strip()) > DESAFIO_MAX:
        erros.append(ErroCampo("desafio", f"Use no máximo {DESAFIO_MAX} caracteres"))
    return erros


def faltantes_negocio(r: RespostasNegocio) -> list[str]:
    """Rotulos das perguntas obrigatorias sem resposta (`desafio` e opcional)."""
    perguntas: list[tuple[str, bool]] = [
        ("Quantos atendimentos a loja faz por mês", r.atendimentos_mes is None),
        ("Quantos vendedores atendem", r.vendedores is None),
        ("Novos, seminovos ou ambos", r.condicao is None),
        ("Quais marcas a loja vende", not r.marcas),
        ("Se a loja aceita aparelho na troca", r.aceita_troca is None),
        ("Ticket médio da loja", r.ticket_medio is None),
        ("Qual sistema (ERP) a loja usa", r.erp is None),
        ("Por quais canais a loja atende", not r.canais),
        ("O que a loja espera da IA", not r.objetivos),
    ]
    return [rotulo for rotulo, sem_resposta in perguntas if sem_resposta]


# --- abas -----------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class FatosOnboarding:
    checklist: Mapping[str, bool]
    """Chaves do checklist atual: perfil, vendedores, regras_preco, pagamento, taxas,
    tabela_troca, estoque, mapeamento_sku."""
    detalhes: Mapping[str, str | None]
    """Detalhe do checklist por chave, para a mensagem de pendencia."""
    negocio: RespostasNegocio
    adiadas: frozenset[Aba]
    whatsapp_conectado: bool | None
    """None = nao deu para consultar."""
    situacao: SituacaoAgente
    perfil_atendimento_enviado: bool = False
    """A loja ja mandou alguma versao do perfil de atendimento (aba opcional)."""
    garantia_cadastrada: bool = False
    """A garantia da loja esta cadastrada (`domain/garantia.garantia_cadastrada`): o perfil so
    completa com ela (spec 029)."""


@dataclass(frozen=True, slots=True)
class EstadoAba:
    aba: Aba
    completa: bool
    adiada: bool
    adiavel: bool
    pendencias: tuple[str, ...]
    """Frases para o usuario (vazio quando completa)."""


_POR_CHECKLIST: Mapping[Aba, tuple[str, ...]] = {
    Aba.LOJA: ("perfil",),
    Aba.VENDEDORES: ("vendedores",),
    Aba.PRECO: ("regras_preco",),
    Aba.PAGAMENTO: ("pagamento",),
    Aba.TAXAS: ("taxas",),
    Aba.TROCA: ("tabela_troca",),
    Aba.ESTOQUE: ("estoque", "mapeamento_sku"),
}

_PENDENCIA_PADRAO: Mapping[str, str] = {
    "perfil": "preencha o perfil da loja",
    "vendedores": "cadastre pelo menos um vendedor",
    "regras_preco": "defina as regras de preço",
    "pagamento": "configure as formas de pagamento",
    "taxas": "preencha as taxas do cartão",
    "tabela_troca": "preencha a tabela de troca",
    "estoque": "cadastre o estoque",
    "mapeamento_sku": "mapeie os produtos do estoque",
}

PENDENCIA_GARANTIA = "Garantia"
PENDENCIA_WHATSAPP_DESCONECTADO = "conecte ou marque 'vou ver isso na reunião'"
PENDENCIA_WHATSAPP_SEM_CONSULTA = (
    "não foi possível conferir o WhatsApp agora; tente de novo ou marque 'vou ver isso na reunião'"
)


def _pendencias_checklist(f: FatosOnboarding, chaves: Sequence[str]) -> tuple[str, ...]:
    return tuple(
        f.detalhes.get(c) or _PENDENCIA_PADRAO[c] for c in chaves if not f.checklist.get(c, False)
    )


def _pendencias_negocio(r: RespostasNegocio) -> tuple[str, ...]:
    faltam = faltantes_negocio(r)
    frases = [f"falta responder: {'; '.join(faltam)}"] if faltam else []
    frases.extend(e.mensagem for e in validar_respostas(r))
    return tuple(frases)


def _pendencias_whatsapp(f: FatosOnboarding) -> tuple[str, ...]:
    if f.whatsapp_conectado is True:
        return ()
    if f.whatsapp_conectado is None:
        return (PENDENCIA_WHATSAPP_SEM_CONSULTA,)
    return (PENDENCIA_WHATSAPP_DESCONECTADO,)


def _pendencias_da_aba(aba: Aba, f: FatosOnboarding) -> tuple[str, ...]:
    if aba is Aba.NEGOCIO:
        return _pendencias_negocio(f.negocio)
    if aba is Aba.WHATSAPP:
        return _pendencias_whatsapp(f)
    if aba in (Aba.REVISAO, Aba.ATENDIMENTO):
        return ()  # a aba do perfil e opcional: nunca vira pendencia de envio
    pendencias = _pendencias_checklist(f, _POR_CHECKLIST[aba])
    if aba is Aba.LOJA and not f.garantia_cadastrada:
        pendencias = (*pendencias, PENDENCIA_GARANTIA)
    return pendencias


def avaliar_abas(f: FatosOnboarding) -> list[EstadoAba]:
    """Estado das 11 abas, na ordem de exibicao."""
    estados: list[EstadoAba] = []
    for aba in Aba:
        if aba is Aba.REVISAO:
            enviado = f.situacao is not SituacaoAgente.AGUARDANDO_ONBOARDING
            estados.append(EstadoAba(aba, enviado, False, False, ()))
            continue
        if aba is Aba.ATENDIMENTO:
            estados.append(EstadoAba(aba, f.perfil_atendimento_enviado, False, False, ()))
            continue
        adiavel = aba in ABAS_ADIAVEIS
        pendencias = _pendencias_da_aba(aba, f)
        completa_pelos_dados = not pendencias
        # aba ja preenchida deixa de contar como adiada: a marcacao nao importa mais
        adiada = adiavel and aba in f.adiadas and not completa_pelos_dados
        completa = adiada or completa_pelos_dados
        estados.append(EstadoAba(aba, completa, adiada, adiavel, () if completa else pendencias))
    return estados


def pendencias_envio(abas: Sequence[EstadoAba]) -> list[str]:
    """O que impede o envio, uma frase por pendencia, com o nome da aba na frente."""
    return [
        f"{ROTULOS_ABA[a.aba]}: {p.removesuffix('.')}"
        for a in abas
        if a.aba is not Aba.REVISAO and not a.completa
        for p in a.pendencias
    ]


# --- transicoes -----------------------------------------------------------------------------------


class OnboardingIncompleto(Exception):
    def __init__(self, pendencias: Sequence[str]) -> None:
        super().__init__("Onboarding incompleto: " + "; ".join(pendencias))
        self.pendencias: list[str] = list(pendencias)


class TransicaoInvalida(Exception):
    def __init__(self, situacao: SituacaoAgente, acao: str) -> None:
        super().__init__(f"Não dá para {acao} com a loja em '{situacao.value}'.")
        self.situacao = situacao
        self.acao = acao


class LiberacaoSemEnvio(Exception):
    def __init__(self) -> None:
        super().__init__(
            "A loja ainda não enviou o onboarding; use forçar para liberar mesmo assim."
        )


def enviar(situacao: SituacaoAgente, pendencias: Sequence[str]) -> SituacaoAgente:
    if situacao is not SituacaoAgente.AGUARDANDO_ONBOARDING:
        raise TransicaoInvalida(situacao, "enviar")
    if pendencias:
        raise OnboardingIncompleto(pendencias)
    return SituacaoAgente.AGUARDANDO_LIBERACAO


def liberar(situacao: SituacaoAgente, *, forcar: bool) -> SituacaoAgente:
    if situacao is SituacaoAgente.AGUARDANDO_ONBOARDING and not forcar:
        raise LiberacaoSemEnvio
    return SituacaoAgente.LIBERADO


def suspender(situacao: SituacaoAgente) -> SituacaoAgente:
    if situacao in (SituacaoAgente.LIBERADO, SituacaoAgente.SUSPENSO):
        return SituacaoAgente.SUSPENSO
    raise TransicaoInvalida(situacao, "suspender")


def ia_pode_responder(
    situacao: SituacaoAgente, *, e_simulador: bool, pausada: bool = False
) -> bool:
    """O simulador sempre responde; fora dele, so com a loja liberada e sem a pausa do dono.

    `pausada` e o interruptor do dono em Ajustes (spec 044): separado da situacao para a equipe
    poder liberar e suspender sem apagar a escolha dele.
    """
    if e_simulador:
        return True
    if pausada:
        return False
    return situacao is SituacaoAgente.LIBERADO


def negocio_editavel(situacao: SituacaoAgente) -> bool:
    return situacao in (SituacaoAgente.AGUARDANDO_ONBOARDING, SituacaoAgente.AGUARDANDO_LIBERACAO)
