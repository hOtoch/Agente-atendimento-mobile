"""Modelos SQLAlchemy (multi-loja: `loja_id` em todas as tabelas de negocio)."""

import uuid
from datetime import date, datetime, time
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    CHAR,
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    Numeric,
    SmallInteger,
    String,
    Text,
    Time,
    UniqueConstraint,
    Uuid,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    pass


Base.metadata.naming_convention = NAMING_CONVENTION


def _pk() -> Mapped[uuid.UUID]:
    return mapped_column(Uuid, primary_key=True, default=uuid.uuid4)


def _agora() -> Mapped[datetime]:
    return mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


def _loja_fk() -> Mapped[uuid.UUID]:
    return mapped_column(Uuid, ForeignKey("lojas.id", ondelete="CASCADE"), nullable=False)


class Loja(Base):
    __tablename__ = "lojas"
    __table_args__ = (
        CheckConstraint(
            "situacao_agente IN ('aguardando_onboarding', 'aguardando_liberacao', "
            "'liberado', 'suspenso')",
            name="situacao_agente_valida",
        ),
    )

    id: Mapped[uuid.UUID] = _pk()
    nome: Mapped[str] = mapped_column(String(200), nullable=False)
    criado_em: Mapped[datetime] = _agora()
    situacao_agente: Mapped[str] = mapped_column(
        String(30), nullable=False, server_default=text("'aguardando_onboarding'")
    )
    onboarding_enviado_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ia_pausada: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    perfil_atendimento_ativo: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("true")
    )


class Vendedor(Base):
    __tablename__ = "vendedores"
    __table_args__ = (
        CheckConstraint("peso_percentual >= 0 AND peso_percentual <= 100", name="peso_valido"),
    )

    id: Mapped[uuid.UUID] = _pk()
    loja_id: Mapped[uuid.UUID] = _loja_fk()
    nome: Mapped[str] = mapped_column(String(200), nullable=False)
    telefone: Mapped[str | None] = mapped_column(String(32))
    codigo_erp: Mapped[str | None] = mapped_column(Text)
    peso_percentual: Mapped[Decimal] = mapped_column(
        Numeric(5, 2), nullable=False, server_default=text("0")
    )
    ativo: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
    criado_em: Mapped[datetime] = _agora()


class Lead(Base):
    __tablename__ = "leads"
    __table_args__ = (
        UniqueConstraint("loja_id", "canal", "telefone", name="contato"),
        CheckConstraint("dono IN ('ia', 'vendedor')", name="dono_valido"),
        Index("ix_leads_loja_id_etapa", "loja_id", "etapa"),
    )

    id: Mapped[uuid.UUID] = _pk()
    loja_id: Mapped[uuid.UUID] = _loja_fk()
    nome: Mapped[str | None] = mapped_column(String(200))
    telefone: Mapped[str] = mapped_column(String(32), nullable=False)
    canal: Mapped[str] = mapped_column(String(32), nullable=False)
    etapa: Mapped[str] = mapped_column(
        String(32), nullable=False, server_default=text("'novo_contato'")
    )
    dono: Mapped[str] = mapped_column(String(16), nullable=False, server_default=text("'ia'"))
    vendedor_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("vendedores.id", ondelete="SET NULL")
    )
    vendedor_atribuido_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    """Quando o vendedor do lead mudou (gravado pelo gatilho `leads_atribuicao`, spec 047); NULL =
    atribuicao anterior a migration 0032, que conta como vista."""
    erp_cliente_id: Mapped[int | None] = mapped_column(BigInteger)
    erp_orcamento_id: Mapped[int | None] = mapped_column(BigInteger)
    criado_em: Mapped[datetime] = _agora()
    atualizado_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )


class LeadVisto(Base):
    """A ultima vez que cada login abriu a conversa (spec 047): selo Nova e nao vistas."""

    __tablename__ = "leads_vistos"

    lead_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("leads.id", ondelete="CASCADE"), primary_key=True
    )
    usuario_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("usuarios.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    visto_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class Conversa(Base):
    __tablename__ = "conversas"

    id: Mapped[uuid.UUID] = _pk()
    loja_id: Mapped[uuid.UUID] = _loja_fk()
    # Uma conversa por lead (indice unico `ix_conversas_lead_id`, spec 031).
    lead_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("leads.id", ondelete="CASCADE"), nullable=False, index=True, unique=True
    )
    canal: Mapped[str] = mapped_column(String(32), nullable=False)
    criado_em: Mapped[datetime] = _agora()


class Mensagem(Base):
    __tablename__ = "mensagens"
    __table_args__ = (
        # Idempotencia: o mesmo (canal, id_externo) nunca entra duas vezes (NULLs nao colidem).
        UniqueConstraint("canal", "id_externo", name="canal_id_externo"),
        CheckConstraint("direcao IN ('entrada', 'saida')", name="direcao_valida"),
        CheckConstraint("autor IN ('cliente', 'ia', 'vendedor')", name="autor_valido"),
        CheckConstraint("tipo IN ('texto', 'audio', 'imagem')", name="tipo_valido"),
        Index("ix_mensagens_conversa_id_criado_em", "conversa_id", "criado_em"),
    )

    id: Mapped[uuid.UUID] = _pk()
    loja_id: Mapped[uuid.UUID] = _loja_fk()
    conversa_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("conversas.id", ondelete="CASCADE"), nullable=False
    )
    canal: Mapped[str] = mapped_column(String(32), nullable=False)
    direcao: Mapped[str] = mapped_column(String(16), nullable=False)
    autor: Mapped[str] = mapped_column(String(16), nullable=False, server_default=text("'cliente'"))
    tipo: Mapped[str] = mapped_column(String(16), nullable=False, server_default=text("'texto'"))
    conteudo: Mapped[str | None] = mapped_column(Text)
    midia_url: Mapped[str | None] = mapped_column(Text)
    transcricao: Mapped[str | None] = mapped_column(Text)
    """Texto do audio do cliente (STT); `conteudo` continua sendo o que o cliente digitou."""
    id_externo: Mapped[str | None] = mapped_column(String(255))
    perfil_versao_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("perfis_atendimento.id", ondelete="SET NULL")
    )
    """Versao do perfil de atendimento que valia na resposta da IA (NULL = sem perfil, ou
    mensagem anterior a spec 045). Sem indice: a consulta e por mensagem."""
    criado_em: Mapped[datetime] = _agora()


class Ficha(Base):
    __tablename__ = "fichas"
    __table_args__ = (UniqueConstraint("lead_id", "versao", name="lead_versao"),)

    id: Mapped[uuid.UUID] = _pk()
    loja_id: Mapped[uuid.UUID] = _loja_fk()
    lead_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("leads.id", ondelete="CASCADE"), nullable=False
    )
    versao: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("1"))
    dados: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )
    criado_em: Mapped[datetime] = _agora()


class Evento(Base):
    __tablename__ = "eventos"
    __table_args__ = (
        Index("ix_eventos_loja_id_criado_em", "loja_id", "criado_em"),
        Index(
            "ix_eventos_followup_lead",
            "lead_id",
            "criado_em",
            postgresql_where=text("tipo = 'followup'"),
        ),
    )

    id: Mapped[uuid.UUID] = _pk()
    loja_id: Mapped[uuid.UUID] = _loja_fk()
    lead_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("leads.id", ondelete="SET NULL")
    )
    tipo: Mapped[str] = mapped_column(String(64), nullable=False)
    payload: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )
    criado_em: Mapped[datetime] = _agora()


def _sem_ck(campo: str) -> CheckConstraint:
    """SEM e NULL andam juntos: `sem` => valor NULL; senao o valor e obrigatorio."""
    return CheckConstraint(
        f"(desconto_{campo}_sem AND desconto_{campo} IS NULL) "
        f"OR (NOT desconto_{campo}_sem AND desconto_{campo} IS NOT NULL)",
        name=f"desconto_{campo}_sem_ou_valor",
    )


class PerfilLojaRow(Base):
    __tablename__ = "perfil_loja"

    loja_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("lojas.id", ondelete="CASCADE"), primary_key=True
    )
    nome_exibicao: Mapped[str] = mapped_column(String(200), nullable=False)
    tom_de_voz: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("''"))
    endereco: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("''"))
    horarios: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )
    whatsapp_contato: Mapped[str] = mapped_column(
        String(32), nullable=False, server_default=text("''")
    )
    responder_em_audio: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("true")
    )
    garantia: Mapped[str | None] = mapped_column(Text)
    entrega_motoboy: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("false")
    )
    entrega_observacao: Mapped[str | None] = mapped_column(Text)
    nome_atendente: Mapped[str | None] = mapped_column(String(100))
    papel_atendente: Mapped[str | None] = mapped_column(String(100))
    comandos_cliente_ativos: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("true")
    )
    programa_indicacao: Mapped[str | None] = mapped_column(Text)
    nota_fiscal: Mapped[bool | None] = mapped_column(Boolean)
    """Nulo = a loja nao informou (a IA nao afirma nada)."""
    nota_fiscal_observacao: Mapped[str | None] = mapped_column(String(200))
    garantia_novo: Mapped[str | None] = mapped_column(String(300))
    garantia_seminovo: Mapped[str | None] = mapped_column(String(300))
    outras_informacoes: Mapped[str | None] = mapped_column(String(1000))
    horario_observacao: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("''"))


class RegrasPrecoRow(Base):
    __tablename__ = "regras_preco"
    __table_args__ = (
        CheckConstraint("max_parcelas >= 1 AND max_parcelas <= 21", name="max_parcelas_valido"),
        CheckConstraint(
            "desconto_pix_tipo IN ('nenhum', 'percentual', 'valor')",
            name="desconto_pix_tipo_valido",
        ),
        CheckConstraint(
            "regra_debito IN ('normal', 'com_taxa', 'desconto')", name="regra_debito_valida"
        ),
        CheckConstraint(
            "desconto_debito_pct >= 0 AND desconto_debito_pct < 100",
            name="desconto_debito_pct_valido",
        ),
        CheckConstraint("sem_juros_ate >= 1", name="sem_juros_ate_valido"),
    )

    loja_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("lojas.id", ondelete="CASCADE"), primary_key=True
    )
    max_parcelas: Mapped[int] = mapped_column(Integer, nullable=False)
    repassa_taxa: Mapped[bool] = mapped_column(Boolean, nullable=False)
    desconto_pix_tipo: Mapped[str] = mapped_column(String(16), nullable=False)
    desconto_pix_valor: Mapped[Decimal | None] = mapped_column(Numeric(12, 4))
    aceita_entrada_mais_cartao: Mapped[bool] = mapped_column(Boolean, nullable=False)
    desconto_teto: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    desconto_degrau: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    oportunidade_ativa: Mapped[bool] = mapped_column(Boolean, nullable=False)
    oportunidade_dias_minimos: Mapped[int] = mapped_column(Integer, nullable=False)
    oportunidade_valor: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    oportunidade_conta_no_teto: Mapped[bool] = mapped_column(Boolean, nullable=False)
    regra_debito: Mapped[str] = mapped_column(
        String(16), nullable=False, server_default=text("'com_taxa'")
    )
    desconto_debito_pct: Mapped[Decimal] = mapped_column(
        Numeric(5, 2), nullable=False, server_default=text("0")
    )
    sem_juros_ate: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("1"))
    desconto_teto_pct: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    """Teto de desconto em % do preco (spec 024); nulo = vale `desconto_teto` em reais."""


class PagamentoLojaRow(Base):
    """Formas de pagamento ligadas pela loja e chave Pix (entrada + cartao fica em regras_preco).

    Sem linha = padrao (Pix, debito e credito aceitos, sem chave). A chave e opcional, mas os tres
    campos dela andam juntos.
    """

    __tablename__ = "pagamento_loja"
    __table_args__ = (
        CheckConstraint(
            "chave_pix_tipo IS NULL OR chave_pix_tipo IN "
            "('cpf', 'cnpj', 'email', 'telefone', 'aleatoria')",
            name="chave_pix_tipo_valido",
        ),
        CheckConstraint(
            "(chave_pix_tipo IS NULL AND chave_pix IS NULL AND chave_pix_favorecido IS NULL) OR "
            "(chave_pix_tipo IS NOT NULL AND chave_pix IS NOT NULL "
            "AND chave_pix_favorecido IS NOT NULL)",
            name="chave_pix_completa_ou_vazia",
        ),
    )

    loja_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("lojas.id", ondelete="CASCADE"), primary_key=True
    )
    aceita_pix: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
    aceita_debito: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("true")
    )
    aceita_credito: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("true")
    )
    chave_pix_tipo: Mapped[str | None] = mapped_column(String(16))
    chave_pix: Mapped[str | None] = mapped_column(String(100))
    chave_pix_favorecido: Mapped[str | None] = mapped_column(String(100))
    moedas: Mapped[list[str]] = mapped_column(
        ARRAY(String(16)), nullable=False, server_default=text("'{}'")
    )
    """Moedas extras aceitas alem do real (`dolar`, `guarani`, `peso`)."""


class TaxaRow(Base):
    """`taxa_pct` NULL = "igual" (usa a Mastercard); `chave` = '1'..'21' ou 'debito'."""

    __tablename__ = "taxas"
    __table_args__ = (
        UniqueConstraint("loja_id", "chave", "bandeira", name="loja_chave_bandeira"),
        CheckConstraint("taxa_pct IS NULL OR taxa_pct >= 0", name="taxa_nao_negativa"),
    )

    id: Mapped[uuid.UUID] = _pk()
    loja_id: Mapped[uuid.UUID] = _loja_fk()
    chave: Mapped[str] = mapped_column(String(16), nullable=False)
    bandeira: Mapped[str] = mapped_column(String(16), nullable=False)
    taxa_pct: Mapped[Decimal | None] = mapped_column(Numeric(8, 4))


class TrocaLojaRow(Base):
    """Opcoes da troca da loja (uma linha por loja). Sem linha = padrao (tudo desmarcado)."""

    __tablename__ = "troca_loja"

    loja_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("lojas.id", ondelete="CASCADE"), primary_key=True
    )
    mostrar_valor_troca: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("false")
    )
    """Spec 028: a IA diz ao cliente quanto vale o aparelho da troca (padrao: desmarcada)."""


class TrocaRow(Base):
    """Linha da tabela de troca. SEM = coluna `desconto_<x>` NULL + `desconto_<x>_sem` true."""

    __tablename__ = "tabela_troca"
    __table_args__ = (
        UniqueConstraint("loja_id", "marca", "modelo", "capacidade_gb", name="loja_modelo_cap"),
        _sem_ck("tela"),
        _sem_ck("traseira"),
        _sem_ck("carcaca"),
        _sem_ck("bateria"),
        CheckConstraint("limite_bateria_pct >= 0 AND limite_bateria_pct <= 100", name="limite_ok"),
    )

    id: Mapped[uuid.UUID] = _pk()
    loja_id: Mapped[uuid.UUID] = _loja_fk()
    posicao: Mapped[int] = mapped_column(Integer, nullable=False)
    marca: Mapped[str] = mapped_column(String(100), nullable=False)
    modelo: Mapped[str] = mapped_column(String(200), nullable=False)
    capacidade_gb: Mapped[int] = mapped_column(Integer, nullable=False)
    valor_sem_detalhes: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    desconto_tela: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    desconto_tela_sem: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("false")
    )
    desconto_traseira: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    desconto_traseira_sem: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("false")
    )
    desconto_carcaca: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    desconto_carcaca_sem: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("false")
    )
    desconto_bateria: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    desconto_bateria_sem: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("false")
    )
    limite_bateria_pct: Mapped[int] = mapped_column(Integer, nullable=False)


class EstoqueLocalRow(Base):
    __tablename__ = "estoque_local"
    __table_args__ = (
        UniqueConstraint("loja_id", "sku", name="loja_sku"),
        CheckConstraint("condicao IN ('novo', 'seminovo')", name="condicao_valida"),
        CheckConstraint("quantidade >= 0", name="quantidade_nao_negativa"),
        CheckConstraint(
            "bateria_pct IS NULL OR (bateria_pct >= 0 AND bateria_pct <= 100)", name="bateria_ok"
        ),
    )

    id: Mapped[uuid.UUID] = _pk()
    loja_id: Mapped[uuid.UUID] = _loja_fk()
    posicao: Mapped[int] = mapped_column(Integer, nullable=False)
    sku: Mapped[str] = mapped_column(String(100), nullable=False)
    modelo: Mapped[str] = mapped_column(String(200), nullable=False)
    marca: Mapped[str] = mapped_column(String(100), nullable=False)
    capacidade_gb: Mapped[int] = mapped_column(Integer, nullable=False)
    cor: Mapped[str] = mapped_column(String(100), nullable=False)
    condicao: Mapped[str] = mapped_column(String(16), nullable=False)
    preco_pix: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    quantidade: Mapped[int] = mapped_column(Integer, nullable=False)
    bateria_pct: Mapped[int | None] = mapped_column(Integer)
    erp_produto_id: Mapped[int | None] = mapped_column(BigInteger)


class MapeamentoSkuRow(Base):
    __tablename__ = "mapeamento_sku"
    __table_args__ = (
        UniqueConstraint("loja_id", "sku_externo", name="loja_sku_externo"),
        CheckConstraint("condicao IN ('novo', 'seminovo')", name="condicao_valida"),
    )

    id: Mapped[uuid.UUID] = _pk()
    loja_id: Mapped[uuid.UUID] = _loja_fk()
    posicao: Mapped[int] = mapped_column(Integer, nullable=False)
    sku_externo: Mapped[str] = mapped_column(String(100), nullable=False)
    modelo: Mapped[str] = mapped_column(String(200), nullable=False)
    marca: Mapped[str] = mapped_column(String(100), nullable=False)
    capacidade_gb: Mapped[int] = mapped_column(Integer, nullable=False)
    cor: Mapped[str] = mapped_column(String(100), nullable=False)
    condicao: Mapped[str] = mapped_column(String(16), nullable=False)


class ConfigFollowupRow(Base):
    """Follow-up automatico por loja. `horas_por_etapa`: {"interesse_qualificado": 2, ...}."""

    __tablename__ = "config_followup"
    __table_args__ = (
        CheckConstraint("max_tentativas >= 1 AND max_tentativas <= 5", name="max_tentativas_ok"),
        CheckConstraint("intervalo_horas >= 1", name="intervalo_ok"),
        CheckConstraint("hora_inicio < hora_fim", name="horario_ok"),
        CheckConstraint("max_dias_parado >= 1", name="max_dias_ok"),
        CheckConstraint(
            "recontato_antecedencia_dias >= 0 AND recontato_antecedencia_dias <= 30",
            name="recontato_antecedencia_ok",
        ),
        CheckConstraint(
            "retorno_ia_minutos IS NULL OR (retorno_ia_minutos BETWEEN 2 AND 60)",
            name="retorno_ia_ok",
        ),
        CheckConstraint(
            "retorno_calado_minutos BETWEEN 5 AND 120", name="retorno_calado_minutos_ok"
        ),
    )

    loja_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("lojas.id", ondelete="CASCADE"), primary_key=True
    )
    ligado: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    horas_por_etapa: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )
    max_tentativas: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("3"))
    intervalo_horas: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("48"))
    hora_inicio: Mapped[time] = mapped_column(Time, nullable=False, server_default=text("'09:00'"))
    hora_fim: Mapped[time] = mapped_column(Time, nullable=False, server_default=text("'18:00'"))
    max_dias_parado: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("7"))
    textos_etapas: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    """`{"reabordagem": "...", "preocupacao": "...", "encerramento": "..."}`; nulo = IA redige."""
    recontato_antecedencia_dias: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("2")
    )
    retorno_ia_minutos: Mapped[int | None] = mapped_column(Integer, server_default=text("5"))
    """Minutos de silencio do vendedor ate a IA voltar (2 a 60); nulo = a IA nunca volta."""
    retorno_apos_fala_vendedor: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("true")
    )
    """Opcao A: a IA volta mesmo quando o vendedor falou antes, se o cliente escreveu depois."""
    retorno_cliente_calado: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("true")
    )
    """Opcao B: a IA retoma o cliente que ficou calado depois da transferencia."""
    retorno_calado_minutos: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("15")
    )
    """Minutos desde a transferencia ate a IA retomar o cliente calado (5 a 120)."""


class HorarioIaRow(Base):
    """Horario de atendimento da IA por loja (spec 034). Sem linha = 24h (o PUT em 24h apaga).

    `dias`: 7 itens (segunda a domingo), `{"inicio": "HH:MM", "fim": "HH:MM"}` ou `null` (fechado).
    """

    __tablename__ = "horario_ia"

    loja_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("lojas.id", ondelete="CASCADE"), primary_key=True
    )
    dias: Mapped[list[Any]] = mapped_column(JSONB, nullable=False)
    atualizado_em: Mapped[datetime] = _agora()


class ConexaoErpRow(Base):
    """Conexao da loja com o ERP. A chave de acesso fica no .env do servidor, nunca aqui."""

    __tablename__ = "conexao_erp"
    __table_args__ = (
        CheckConstraint("provedor IN ('mercadophone')", name="provedor_valido"),
        CheckConstraint("system_unit_id > 0", name="unidade_ok"),
        CheckConstraint("intervalo_min >= 5 AND intervalo_min <= 1440", name="intervalo_ok"),
    )

    loja_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("lojas.id", ondelete="CASCADE"), primary_key=True
    )
    provedor: Mapped[str] = mapped_column(
        String(32), nullable=False, server_default=text("'mercadophone'")
    )
    system_unit_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    filtro_loja: Mapped[str | None] = mapped_column(Text)
    ativo: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    intervalo_min: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("15"))
    exportar_handoff: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("false")
    )
    ultima_sincronizacao_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ultimo_status: Mapped[str | None] = mapped_column(String(32))
    ultimo_relatorio: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    usar_taxas_erp: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("true")
    )
    taxas_do_erp: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("false")
    )
    taxas_sincronizadas_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    taxas_avisos: Mapped[list[str]] = mapped_column(
        JSONB, nullable=False, server_default=text("'[]'::jsonb")
    )
    ultimo_bom_importados: Mapped[int | None] = mapped_column(Integer)
    ultimo_bom_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class CredencialErpRow(Base):
    """Chave do Mercado Phone da loja, cifrada com Fernet (a chave mestra fica no .env)."""

    __tablename__ = "credencial_erp"
    __table_args__ = (
        CheckConstraint("provedor IN ('mercadophone')", name="provedor_valido"),
        CheckConstraint("tipo IN ('token_link', 'chave')", name="tipo_valido"),
    )

    loja_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("lojas.id", ondelete="CASCADE"), primary_key=True
    )
    provedor: Mapped[str] = mapped_column(
        String(32), nullable=False, server_default=text("'mercadophone'")
    )
    tipo: Mapped[str] = mapped_column(String(16), nullable=False)
    valor_cifrado: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    atualizada_em: Mapped[datetime] = _agora()


class UsuarioRow(Base):
    """Login da loja. Sem unicidade em `loja_id`: o modelo aceita mais de um usuario por loja."""

    __tablename__ = "usuarios"
    __table_args__ = (
        CheckConstraint("email = lower(email)", name="email_minusculo"),
        # admin geral <=> sem loja
        CheckConstraint(
            "(admin AND loja_id IS NULL) OR (NOT admin AND loja_id IS NOT NULL)",
            name="admin_sem_loja",
        ),
        CheckConstraint("papel IS NULL OR papel IN ('gerente', 'vendedor')", name="papel_valido"),
        Index(
            "uq_usuarios_vendedor_id",
            "vendedor_id",
            unique=True,
            postgresql_where=text("vendedor_id IS NOT NULL"),
        ),
    )

    id: Mapped[uuid.UUID] = _pk()
    loja_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("lojas.id", ondelete="CASCADE"), nullable=True, index=True
    )
    email: Mapped[str] = mapped_column(String(320), nullable=False, unique=True)
    senha_hash: Mapped[str] = mapped_column(Text, nullable=False)
    senha_provisoria: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("false")
    )
    ativo: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
    criado_em: Mapped[datetime] = _agora()
    ultimo_login_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    admin: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    # Marca da M25, sem uso desde a M26 (spec 014): fica mapeada para o modelo bater com o banco
    # (migration so aditiva, por causa do rollback do CD); sai numa limpeza futura.
    equipe: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    # Papel do login de loja (`gerente` | `vendedor`). Nulo = admin geral ou login criado sem papel
    # (codigo antigo, no rollback do CD): num login de loja, nulo vale `gerente` na leitura.
    papel: Mapped[str | None] = mapped_column(Text)
    vendedor_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("vendedores.id", ondelete="SET NULL")
    )
    nome: Mapped[str | None] = mapped_column(Text)


class RastroTurnoRow(Base):
    """Rastro de cada rodada do agente (ferramentas, ganchos, decisoes); sem dado de cartao."""

    __tablename__ = "rastro_turno"
    __table_args__ = (
        Index("ix_rastro_turno_lead_id_criado_em", "lead_id", "criado_em"),
        Index("ix_rastro_turno_criado_em", "criado_em"),
    )

    id: Mapped[uuid.UUID] = _pk()
    loja_id: Mapped[uuid.UUID] = _loja_fk()
    lead_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("leads.id", ondelete="CASCADE"), nullable=False
    )
    conversa_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("conversas.id", ondelete="CASCADE"), nullable=False
    )
    rodada: Mapped[int] = mapped_column(Integer, nullable=False)
    criado_em: Mapped[datetime] = _agora()
    dados: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )


class FotoEstoqueRow(Base):
    """Foto de um aparelho do estoque (por modelo e, opcionalmente, cor ou SKU)."""

    __tablename__ = "fotos_estoque"
    __table_args__ = (
        Index("ix_fotos_estoque_loja_id_modelo_cor", "loja_id", "modelo", "cor"),
        Index("ix_fotos_estoque_loja_id_sku", "loja_id", "sku"),
    )

    id: Mapped[uuid.UUID] = _pk()
    loja_id: Mapped[uuid.UUID] = _loja_fk()
    modelo: Mapped[str] = mapped_column(String(200), nullable=False)
    cor: Mapped[str | None] = mapped_column(String(100))
    sku: Mapped[str | None] = mapped_column(String(100))
    midia_url: Mapped[str] = mapped_column(Text, nullable=False)
    ordem: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    criado_em: Mapped[datetime] = _agora()


class OnboardingLojaRow(Base):
    """Respostas de "Sobre o seu negocio" do onboarding (uma linha por loja).

    `abas_adiadas` ficou sem uso desde a spec 061 (nao ha mais "vou ver isso na reuniao"): ninguem
    le nem grava; a coluna continua para o rollback do CD voltar a versao anterior.
    """

    __tablename__ = "onboarding_lojas"

    loja_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("lojas.id", ondelete="CASCADE"), primary_key=True
    )
    respostas_negocio: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )
    abas_adiadas: Mapped[list[str]] = mapped_column(
        JSONB, nullable=False, server_default=text("'[]'::jsonb")
    )
    atualizado_em: Mapped[datetime] = _agora()


# `em_teste` e `em_revisao` ficam na CHECK so para o rollback do CD (o codigo anterior a spec 045
# ainda as grava); o dominio so grava `aprovado`, `recusado` e `substituido`.
SITUACOES_PERFIL = (
    "em_teste",
    "em_revisao",
    "aprovado",
    "recusado",
    "substituido",
)


class PerfilAtendimentoRow(Base):
    """Versao do perfil de atendimento da loja: o formulario, quem enviou e o aceite do dono.

    `teste`, `tentativas_teste` e `conta_no_limite` sao do antigo teste automatico: sem uso desde a
    spec 045, ficam para o rollback do CD (a migration 0030 e so aditiva).
    """

    __tablename__ = "perfis_atendimento"
    __table_args__ = (
        UniqueConstraint("loja_id", "numero"),
        CheckConstraint(
            "situacao IN (" + ", ".join(f"'{s}'" for s in SITUACOES_PERFIL) + ")",
            name="situacao_valida",
        ),
        Index("ix_perfis_atendimento_loja_id_numero", "loja_id", text("numero DESC")),
        Index("ix_perfis_atendimento_situacao", "situacao"),
    )

    id: Mapped[uuid.UUID] = _pk()
    loja_id: Mapped[uuid.UUID] = _loja_fk()
    numero: Mapped[int] = mapped_column(Integer, nullable=False)
    situacao: Mapped[str] = mapped_column(String(30), nullable=False)
    respostas: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    motivo_recusa: Mapped[str | None] = mapped_column(Text)
    teste: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    tentativas_teste: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    conta_no_limite: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("true")
    )
    criado_em: Mapped[datetime] = _agora()
    decidido_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    aprovado_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    enviado_por: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("usuarios.id", ondelete="SET NULL")
    )
    aceite_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    aceite_texto: Mapped[str | None] = mapped_column(Text)


class QualidadeDiaRow(Base):
    """Dia da producao ja analisado pela qualidade da IA (ausente = "sem analise")."""

    __tablename__ = "qualidade_dias"

    dia: Mapped[date] = mapped_column(Date, primary_key=True)
    analisado_em: Mapped[datetime] = _agora()
    conversas: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))


class QualidadeConversaRow(Base):
    """Resultado da analise de uma conversa num dia.

    `lead_id` e `conversa_id` sem FK: o lead pode ser apagado no painel e o historico fica.
    """

    __tablename__ = "qualidade_conversas"
    __table_args__ = (
        UniqueConstraint("dia", "conversa_id", name="uq_qualidade_conversas_dia_conversa_id"),
        Index("ix_qualidade_conversas_dia_loja_id", "dia", "loja_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid, primary_key=True, default=uuid.uuid4, server_default=text("gen_random_uuid()")
    )
    dia: Mapped[date] = mapped_column(Date, nullable=False)
    loja_id: Mapped[uuid.UUID] = _loja_fk()
    lead_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    conversa_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    modelo: Mapped[str | None] = mapped_column(Text)
    custo_usd: Mapped[Decimal | None] = mapped_column(Numeric(12, 6))
    custo_sem_base: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("false")
    )
    analisado_em: Mapped[datetime] = _agora()


class QualidadeViolacaoRow(Base):
    """Violacao achada numa conversa, com o trecho anonimizado e a marca "nao e erro"."""

    __tablename__ = "qualidade_violacoes"
    __table_args__ = (
        Index("ix_qualidade_violacoes_resultado_id", "resultado_id"),
        Index("ix_qualidade_violacoes_metrica", "metrica"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid, primary_key=True, default=uuid.uuid4, server_default=text("gen_random_uuid()")
    )
    resultado_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("qualidade_conversas.id", ondelete="CASCADE"), nullable=False
    )
    metrica: Mapped[str] = mapped_column(Text, nullable=False)
    checagem: Mapped[str] = mapped_column(Text, nullable=False)
    turno_indice: Mapped[int | None] = mapped_column(Integer)
    motivo: Mapped[str] = mapped_column(Text, nullable=False)
    trecho: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    nao_e_erro_por: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("usuarios.id", ondelete="SET NULL")
    )
    nao_e_erro_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


SITUACOES_APONTAMENTO = ("pendente", "virou_regra", "nao_e_erro", "resolvido")
ORIGENS_APONTAMENTO = ("conversa", "simulador")


class ApontamentoRow(Base):
    """Erro da IA apontado pela loja (spec 033). `texto_original` e copia: sobrevive a conversa.

    Conversa, mensagem e usuarios sao `SET NULL`; so apagar a loja apaga o apontamento.
    """

    __tablename__ = "apontamentos"
    __table_args__ = (
        CheckConstraint(
            "origem IN (" + ", ".join(f"'{o}'" for o in ORIGENS_APONTAMENTO) + ")",
            name="origem_valida",
        ),
        CheckConstraint(
            "situacao IN (" + ", ".join(f"'{s}'" for s in SITUACOES_APONTAMENTO) + ")",
            name="situacao_valida",
        ),
        Index("ix_apontamentos_loja_id_situacao_criado_em", "loja_id", "situacao", "criado_em"),
        Index("ix_apontamentos_situacao_criado_em", "situacao", "criado_em"),
    )

    id: Mapped[uuid.UUID] = _pk()
    loja_id: Mapped[uuid.UUID] = _loja_fk()
    conversa_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("conversas.id", ondelete="SET NULL")
    )
    mensagem_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("mensagens.id", ondelete="SET NULL")
    )
    usuario_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("usuarios.id", ondelete="SET NULL")
    )
    origem: Mapped[str] = mapped_column(String(16), nullable=False)
    texto_original: Mapped[str] = mapped_column(Text, nullable=False)
    correcao: Mapped[str] = mapped_column(Text, nullable=False)
    motivo: Mapped[str | None] = mapped_column(Text)
    situacao: Mapped[str] = mapped_column(
        String(16), nullable=False, server_default=text("'pendente'")
    )
    nota_equipe: Mapped[str | None] = mapped_column(Text)
    decidido_por: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("usuarios.id", ondelete="SET NULL")
    )
    decidido_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    criado_em: Mapped[datetime] = _agora()
    atualizado_em: Mapped[datetime] = _agora()


class RegraEquipeRow(Base):
    """Regra que a equipe escreveu para a IA de uma loja (spec 033; o limite de 30 e do dominio)."""

    __tablename__ = "regras_equipe"
    __table_args__ = (
        CheckConstraint("char_length(texto) BETWEEN 1 AND 300", name="texto_tamanho"),
        Index("ix_regras_equipe_loja_id", "loja_id"),
    )

    id: Mapped[uuid.UUID] = _pk()
    loja_id: Mapped[uuid.UUID] = _loja_fk()
    texto: Mapped[str] = mapped_column(Text, nullable=False)
    apontamento_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("apontamentos.id", ondelete="SET NULL")
    )
    criado_por: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("usuarios.id", ondelete="SET NULL")
    )
    criado_em: Mapped[datetime] = _agora()
    atualizado_em: Mapped[datetime] = _agora()


SITUACOES_RODADA_EVAL = ("na_fila", "rodando", "concluida", "parcial", "falhou")
SITUACOES_CASO_EVAL = ("aprovado", "ajustar", "arquivado")
GRAVIDADES_EVAL = ("critico", "desejavel")
TIPOS_ITEM_EVAL = ("caso", "fumaca")
ALVOS_EVAL = ("criterio", "checagem")


def _lista_sql(valores: tuple[str, ...]) -> str:
    return ", ".join(f"'{v}'" for v in valores)


class EvalRodadaRow(Base):
    """Rodada do eval de passo disparada pelo admin (spec 036). Sem loja: e da plataforma.

    O indice unico parcial sobre uma constante impede duas rodadas `na_fila`/`rodando` juntas.
    """

    __tablename__ = "eval_rodadas"
    __table_args__ = (
        CheckConstraint(
            f"situacao IN ({_lista_sql(SITUACOES_RODADA_EVAL)})", name="situacao_valida"
        ),
        Index("ix_eval_rodadas_criada_em", "criada_em"),
        Index(
            "uq_eval_rodadas_em_andamento",
            text("(1)"),
            unique=True,
            postgresql_where=text("situacao IN ('na_fila', 'rodando')"),
        ),
    )

    id: Mapped[uuid.UUID] = _pk()
    situacao: Mapped[str] = mapped_column(String(10), nullable=False)
    motivo: Mapped[str | None] = mapped_column(Text)
    disparada_por: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("usuarios.id", ondelete="SET NULL")
    )
    modelos: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )
    total_itens: Mapped[int | None] = mapped_column(Integer)
    itens_concluidos: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    aprovados: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    custo_usd: Mapped[Decimal] = mapped_column(
        Numeric(10, 6), nullable=False, server_default=text("0")
    )
    conta_no_limite: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("true")
    )
    avisos: Mapped[list[str]] = mapped_column(
        JSONB, nullable=False, server_default=text("'[]'::jsonb")
    )
    criada_em: Mapped[datetime] = _agora()
    iniciada_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    concluida_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class EvalItemRow(Base):
    """Um caso (ou conversa da fumaca) executado numa rodada: caso congelado e tentativas."""

    __tablename__ = "eval_itens"
    __table_args__ = (
        CheckConstraint(f"tipo IN ({_lista_sql(TIPOS_ITEM_EVAL)})", name="tipo_valido"),
        UniqueConstraint("rodada_id", "item_id", name="rodada_item"),
    )

    id: Mapped[uuid.UUID] = _pk()
    rodada_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("eval_rodadas.id", ondelete="CASCADE"), nullable=False
    )
    item_id: Mapped[str] = mapped_column(String(120), nullable=False)
    tipo: Mapped[str] = mapped_column(String(6), nullable=False)
    titulo: Mapped[str] = mapped_column(Text, nullable=False)
    caso_hash: Mapped[str] = mapped_column(String(80), nullable=False)
    gravidade: Mapped[str] = mapped_column(String(10), nullable=False)
    situacao: Mapped[str] = mapped_column(String(16), nullable=False)
    taxa: Mapped[Decimal | None] = mapped_column(Numeric(4, 3))
    aprovado: Mapped[bool] = mapped_column(Boolean, nullable=False)
    caso: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    tentativas: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, nullable=False)


class EvalMarcacaoRow(Base):
    """Concordo/Discordo do admin num criterio do juiz ou checagem de uma tentativa."""

    __tablename__ = "eval_marcacoes"
    __table_args__ = (
        CheckConstraint(f"alvo IN ({_lista_sql(ALVOS_EVAL)})", name="alvo_valido"),
        UniqueConstraint(
            "rodada_id", "item_id", "tentativa", "alvo", "alvo_id", name="rodada_item_alvo"
        ),
    )

    id: Mapped[uuid.UUID] = _pk()
    rodada_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("eval_rodadas.id", ondelete="CASCADE"), nullable=False
    )
    item_id: Mapped[str] = mapped_column(String(120), nullable=False)
    tentativa: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    alvo: Mapped[str] = mapped_column(String(9), nullable=False)
    alvo_id: Mapped[str] = mapped_column(String(120), nullable=False)
    concorda: Mapped[bool] = mapped_column(Boolean, nullable=False)
    comentario: Mapped[str | None] = mapped_column(Text)
    admin_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("usuarios.id"), nullable=False)
    marcada_em: Mapped[datetime] = _agora()


class EvalDecisaoCasoRow(Base):
    """Decisao do admin sobre um caso do eval (vale enquanto o hash do caso for o mesmo)."""

    __tablename__ = "eval_decisoes_caso"
    __table_args__ = (
        CheckConstraint(f"situacao IN ({_lista_sql(SITUACOES_CASO_EVAL)})", name="situacao_valida"),
        CheckConstraint(f"gravidade IN ({_lista_sql(GRAVIDADES_EVAL)})", name="gravidade_valida"),
    )

    caso_id: Mapped[str] = mapped_column(String(120), primary_key=True)
    caso_hash: Mapped[str] = mapped_column(String(80), nullable=False)
    situacao: Mapped[str] = mapped_column(String(9), nullable=False)
    gravidade: Mapped[str] = mapped_column(String(10), nullable=False)
    rubrica: Mapped[list[dict[str, str]] | None] = mapped_column(JSONB)
    comentario: Mapped[str | None] = mapped_column(Text)
    admin_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("usuarios.id"), nullable=False)
    atualizada_em: Mapped[datetime] = _agora()


STATUS_SUGESTAO_CADASTRO = ("sugerida", "invalida", "erro", "teto")


class CadastroErpRegrasRow(Base):
    """Regras de cadastro do ERP da loja (jsonb, uma linha por loja) e o que se viu na leitura.

    Loja sem linha usa as regras padrao do dominio. `sugestoes_dia`/`sugestoes_qtd` contam as
    sugestoes da IA gastas no dia (Brasilia) para o teto diario.
    """

    __tablename__ = "cadastro_erp_regras"

    loja_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("lojas.id", ondelete="CASCADE"), primary_key=True
    )
    regras: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    vistos: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    vistos_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    sugestoes_dia: Mapped[date | None] = mapped_column(Date)
    sugestoes_qtd: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    atualizado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class CadastroErpPendenteRow(Base):
    """Item do ERP que a loja precisa confirmar antes de entrar no estoque."""

    __tablename__ = "cadastro_erp_pendentes"
    __table_args__ = (
        CheckConstraint(
            f"status_sugestao IN ({_lista_sql(STATUS_SUGESTAO_CADASTRO)})",
            name="status_valido",
        ),
        UniqueConstraint("loja_id", "erp_produto_id", name="loja_produto"),
        Index("ix_cadastro_erp_pendentes_loja_id", "loja_id"),
    )

    id: Mapped[uuid.UUID] = _pk()
    loja_id: Mapped[uuid.UUID] = _loja_fk()
    erp_produto_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    sku: Mapped[str] = mapped_column(String(100), nullable=False)
    assinatura: Mapped[str] = mapped_column(CHAR(64), nullable=False)
    item: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    motivos: Mapped[list[str]] = mapped_column(JSONB, nullable=False)
    parcial: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    sugestao: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    status_sugestao: Mapped[str | None] = mapped_column(String(16))
    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    sugerido_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
