"""Injecao de dependencias do FastAPI: sessao do banco e casos de uso."""

from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from functools import lru_cache
from typing import Annotated, cast
from uuid import UUID

from arq.connections import ArqRedis
from fastapi import Cookie, Depends, Request
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.adapters.outbound.auth.acessos import RepositorioAcessosSql
from app.adapters.outbound.auth.hasher import HasherSenhaArgon2
from app.adapters.outbound.auth.limite import LimiteTentativasRedis
from app.adapters.outbound.auth.sessoes import SessoesRedis
from app.adapters.outbound.auth.turnstile import TurnstileCloudflare
from app.adapters.outbound.auth.usuarios import RepositorioUsuariosSql
from app.adapters.outbound.barramento.painel import PublicadorPainelBarramento
from app.adapters.outbound.barramento.redis import BarramentoRedis
from app.adapters.outbound.canal.enviadas import RegistroEnviadasRedis
from app.adapters.outbound.canal.evolution import EvolutionAdapter
from app.adapters.outbound.canal.evolution_api import EvolutionGateway
from app.adapters.outbound.cripto.fernet import CofreFernet
from app.adapters.outbound.db.apontamentos import RepositorioApontamentosSql
from app.adapters.outbound.db.conexao_erp import RepositorioConexaoErpSql
from app.adapters.outbound.db.config import (
    RepositorioConfigLojaSql,
    RepositorioLojasSql,
    RepositorioVendedoresSql,
)
from app.adapters.outbound.db.conversas import RepositorioConversasSql
from app.adapters.outbound.db.credencial_erp import RepositorioCredencialErpSql
from app.adapters.outbound.db.eval_curadoria import RepositorioEvalSql
from app.adapters.outbound.db.followup import RepositorioConfigFollowupSql
from app.adapters.outbound.db.horario_ia import RepositorioHorarioIaSql
from app.adapters.outbound.db.mensagens_apontaveis import LeitorMensagensApontaveisSql
from app.adapters.outbound.db.metricas import LeitorHorarioLojaSql, LeitorMetricasSql
from app.adapters.outbound.db.onboarding import SituacaoLojasSql
from app.adapters.outbound.db.painel import RepositorioPainelSql
from app.adapters.outbound.db.perfil_atendimento import RepositorioPerfisSql
from app.adapters.outbound.db.qualidade_consulta import LeituraQualidadeSql
from app.adapters.outbound.db.rastro import LeitorRastroSql
from app.adapters.outbound.db.recuperacao_turno import EntradaPendenteSql
from app.adapters.outbound.db.regras_equipe import RepositorioRegrasEquipeSql
from app.adapters.outbound.db.session import criar_engine, criar_session_factory
from app.adapters.outbound.db.simulador import LocalizadorLeadSimuladorSql
from app.adapters.outbound.mercadophone.cliente import ProvedorCliente
from app.adapters.outbound.mercadophone.vendedores import LeitorVendedoresMercadoPhone
from app.adapters.outbound.midia.disco import ArmazenamentoMidiaDisco
from app.adapters.outbound.planilhas.leitor import LeitorXlsx
from app.adapters.outbound.planilhas.modelos_xlsx import GeradorModeloXlsx
from app.adapters.outbound.simulador.sessoes_redis import SessoesSimuladorRedis
from app.application.apontamentos import CasosApontamentosAdmin, CasosApontamentosLoja
from app.application.auth.acessos import CasosAcessos, DesativarAcessosDeVendedores
from app.application.auth.admin import ConferirAdmin
from app.application.auth.modelos import (
    AdminNaoAutorizado,
    LojaNaoAutorizada,
    SessaoAtual,
    SessaoInvalida,
)
from app.application.auth.portas import (
    HasherSenha,
    LimiteTentativas,
    RepositorioUsuarios,
    Sessoes,
    VerificadorHumano,
)
from app.application.cadastro_erp import AlertasCadastro, CasosCadastroErp
from app.application.canal import BarramentoMensagens, ReceberMensagem
from app.application.config.casos_de_uso import CasosDeUsoConfig
from app.application.config.conexao_erp import ConfigurarConexaoErp
from app.application.config.credencial_erp import CofreSegredos, GerenciarCredencialErp
from app.application.config.portas import RepositorioLojas
from app.application.config.vendedores_erp import (
    ImportarVendedoresErp,
    LeitorVendedoresErp,
    LeitorVendedoresErpNaoConfigurado,
)
from app.application.estoque_erp import FontesErpPorLoja, SincronizarEstoqueErp
from app.application.eval_curadoria import (
    ConsultarEval,
    DecidirCaso,
    ExportarCuradoria,
    MarcarConcordancia,
    PedirRodada,
)
from app.application.followup import ConfigurarFollowup
from app.application.handoff import AoSolicitarHandoff
from app.application.horario_ia import ConfigurarHorarioIa
from app.application.importacao.importar import ImportarPlanilha
from app.application.importacao.portas import GeradorModelo
from app.application.metricas import MetricasAgente
from app.application.midia import ArmazenamentoMidia, ReceberMidia
from app.application.onboarding import CasosOnboarding, SessoesSimulador
from app.application.onboarding.ia_loja import CasosIaLoja
from app.application.onboarding.portas import SituacaoLojas
from app.application.painel.casos_de_uso import CasosPainel, DetalheLead
from app.application.painel.pausar_ia import PausarIAProvisorio
from app.application.painel.portas import LeadRegistro
from app.application.painel.rastro import ConsultarRastro
from app.application.perfil_atendimento.casos_de_uso import CasosPerfilDono, CasosPerfilEquipe
from app.application.qualidade.consultar import ConsultarQualidade, MarcarNaoEErro
from app.application.regras_equipe import CasosRegrasEquipe
from app.application.simulador.depuracao import ConsultarDepuracao
from app.application.taxas_erp import FontesTaxasPorLoja, PuxarTaxasErp, SincronizarTaxasErp
from app.application.whatsapp import (
    PausarIA,
    ProcessarMensagemWhatsApp,
    RegistroEnviadas,
    WhatsAppGateway,
)
from app.domain.acesso import Area, Escrita, decidir_acesso_loja
from app.infra.cadastro_erp import montar_casos_cadastro_erp
from app.infra.composicao import (
    PREFIXO_FILA,
    agora_utc,
    criar_agendador,
    criar_canal_whatsapp,
    criar_ganchos_entrada,
    criar_gateway_whatsapp,
    montar_casos_config,
    montar_casos_handoff,
    montar_casos_onboarding,
    montar_casos_painel,
    montar_gancho_handoff,
    montar_sincronizar_estoque_erp,
)
from app.infra.fila_eval import FilaEvalAposCommit, FilaEvalArq
from app.infra.mercadophone import FontesErpMercadoPhone, clientes_por_loja
from app.infra.relogio import RelogioParedeSistema
from app.infra.settings import Settings, get_settings
from app.infra.simulador import PREFIXO_SIMULADOR


@lru_cache
def _factory() -> async_sessionmaker[AsyncSession]:
    return criar_session_factory(criar_engine(get_settings().database_url))


async def get_session() -> AsyncIterator[AsyncSession]:
    """Sessao por requisicao. Quem grava chama `await session.commit()` antes de responder."""
    async with _factory()() as session:
        try:
            yield session
        except BaseException:
            await session.rollback()
            raise


def get_abrir_sessao(request: Request) -> Callable[[], AbstractAsyncContextManager[AsyncSession]]:
    """Abre sessoes curtas, fora do ciclo da requisicao (o filtro do SSE consulta o lead por
    evento sem prender uma conexao enquanto o stream esta aberto). Honra o override de
    `get_session` nos testes."""

    def abrir() -> AbstractAsyncContextManager[AsyncSession]:
        return asynccontextmanager(request.app.dependency_overrides.get(get_session, get_session))()

    return abrir


def get_configurar_followup(
    session: Annotated[AsyncSession, Depends(get_session)],
) -> ConfigurarFollowup:
    return ConfigurarFollowup(RepositorioLojasSql(session), RepositorioConfigFollowupSql(session))


def get_configurar_horario_ia(
    session: Annotated[AsyncSession, Depends(get_session)],
) -> ConfigurarHorarioIa:
    return ConfigurarHorarioIa(RepositorioLojasSql(session), RepositorioHorarioIaSql(session))


def get_metricas_agente(
    session: Annotated[AsyncSession, Depends(get_session)],
) -> MetricasAgente:
    return MetricasAgente(
        RepositorioLojasSql(session), LeitorMetricasSql(session), LeitorHorarioLojaSql(session)
    )


def get_casos_apontamentos_loja(
    session: Annotated[AsyncSession, Depends(get_session)],
) -> CasosApontamentosLoja:
    return CasosApontamentosLoja(
        RepositorioApontamentosSql(session), LeitorMensagensApontaveisSql(session)
    )


def get_casos_apontamentos_admin(
    session: Annotated[AsyncSession, Depends(get_session)],
) -> CasosApontamentosAdmin:
    return CasosApontamentosAdmin(
        RepositorioApontamentosSql(session),
        RepositorioRegrasEquipeSql(session),
        RelogioParedeSistema(),
    )


def get_casos_regras_equipe(
    session: Annotated[AsyncSession, Depends(get_session)],
) -> CasosRegrasEquipe:
    return CasosRegrasEquipe(RepositorioRegrasEquipeSql(session), RepositorioLojasSql(session))


def get_consultar_qualidade(
    session: Annotated[AsyncSession, Depends(get_session)],
) -> ConsultarQualidade:
    return ConsultarQualidade(LeituraQualidadeSql(session))


def get_marcar_nao_e_erro(
    session: Annotated[AsyncSession, Depends(get_session)],
) -> MarcarNaoEErro:
    return MarcarNaoEErro(LeituraQualidadeSql(session))


def get_casos_cadastro_erp(
    session: Annotated[AsyncSession, Depends(get_session)],
) -> CasosCadastroErp:
    """Casos de uso do cadastro do ERP na sessao da requisicao (cada um fecha o commit dele)."""
    return montar_casos_cadastro_erp(session)


def get_alertas_cadastro(
    session: Annotated[AsyncSession, Depends(get_session)],
) -> AlertasCadastro:
    """So os alertas do cadastro (selo da tela Lojas), sem montar o resto."""
    return montar_casos_cadastro_erp(session).alertas


def get_configurar_conexao_erp(
    session: Annotated[AsyncSession, Depends(get_session)],
) -> ConfigurarConexaoErp:
    return ConfigurarConexaoErp(RepositorioLojasSql(session), RepositorioConexaoErpSql(session))


@lru_cache
def get_cofre_segredos() -> CofreSegredos:
    """Cofre das chaves por loja; sem `CHAVE_MESTRA_SEGREDOS` no servidor ele fica indisponivel
    (salvar e recusado e o ERP das lojas fica desligado), mas a API sobe normalmente."""
    return CofreFernet(get_settings().chave_mestra_segredos)


def get_gerenciar_credencial_erp(
    session: Annotated[AsyncSession, Depends(get_session)],
    cofre: Annotated[CofreSegredos, Depends(get_cofre_segredos)],
) -> GerenciarCredencialErp:
    return GerenciarCredencialErp(
        RepositorioLojasSql(session), RepositorioCredencialErpSql(session, cofre)
    )


def get_provedor_cliente_erp() -> ProvedorCliente:
    """Cliente do Mercado Phone da loja (chave dela, lida do banco a cada uso); None sem chave."""
    return clientes_por_loja(_factory()).para_loja


def get_fontes_erp(
    provedor: Annotated[ProvedorCliente, Depends(get_provedor_cliente_erp)],
) -> FontesErpPorLoja:
    return FontesErpMercadoPhone(provedor)


async def get_leitor_vendedores_erp(
    loja_id: UUID,
    provedor: Annotated[ProvedorCliente, Depends(get_provedor_cliente_erp)],
) -> LeitorVendedoresErp:
    """Leitor do Mercado Phone com a chave da loja; sem chave, um que falha com mensagem."""
    cliente = await provedor(loja_id)
    if cliente is None:
        return LeitorVendedoresErpNaoConfigurado()
    return LeitorVendedoresMercadoPhone(cliente)


def get_importar_vendedores_erp(
    session: Annotated[AsyncSession, Depends(get_session)],
    leitor: Annotated[LeitorVendedoresErp, Depends(get_leitor_vendedores_erp)],
) -> ImportarVendedoresErp:
    return ImportarVendedoresErp(
        RepositorioLojasSql(session),
        RepositorioConexaoErpSql(session),
        RepositorioVendedoresSql(session),
        leitor,
    )


def get_importador(session: Annotated[AsyncSession, Depends(get_session)]) -> ImportarPlanilha:
    """Importador na sessao da requisicao: uma transacao, commit so apos validar e gravar tudo."""
    return ImportarPlanilha(
        montar_casos_config(session),
        LeitorXlsx(),
        commit=session.commit,
        rollback=session.rollback,
    )


@lru_cache
def _redis() -> Redis:
    return cast(Redis, Redis.from_url(get_settings().redis_url))


def get_barramento() -> BarramentoMensagens:
    """Barramento de mensagens (Redis pub/sub a partir de `REDIS_URL`), entre processos."""
    return BarramentoRedis(_redis())


def get_lojas(session: Annotated[AsyncSession, Depends(get_session)]) -> RepositorioLojas:
    return RepositorioLojasSql(session)


def get_lojas_antes_do_stream(
    session: Annotated[AsyncSession, Depends(get_session, scope="function")],
) -> RepositorioLojas:
    """Lojas para rotas SSE: a sessao fecha quando a rota retorna, antes do stream comecar.

    Com o escopo padrao ("request") a conexao ficava presa enquanto a aba estivesse aberta, e
    ~12 abas esgotavam o pool (5 + 10): toda rota com banco dava 500 (incidente de 2026-12-02).
    """
    return RepositorioLojasSql(session)


@lru_cache
def _redis_arq() -> ArqRedis:
    return cast(ArqRedis, ArqRedis.from_url(get_settings().redis_url))


def get_agendar() -> Callable[[UUID], Awaitable[None]]:
    """`agendar(conversa_id)` da fila arq (mesmo prefixo e janela do worker); so enfileira."""
    return criar_agendador(_redis_arq()).agendar


def get_casos_perfil_dono(
    session: Annotated[AsyncSession, Depends(get_session)],
) -> CasosPerfilDono:
    return CasosPerfilDono(RepositorioPerfisSql(session), RelogioParedeSistema())


def get_receber_mensagem(
    session: Annotated[AsyncSession, Depends(get_session)],
    agendar: Annotated[Callable[[UUID], Awaitable[None]], Depends(get_agendar)],
    barramento: Annotated[BarramentoMensagens, Depends(get_barramento)],
) -> ReceberMensagem:
    preprocessadores, apos_registrar = criar_ganchos_entrada(_factory(), get_settings())
    return ReceberMensagem(
        RepositorioConversasSql(session),
        agendar,
        painel=PublicadorPainelBarramento(barramento),
        preprocessadores=preprocessadores,
        apos_registrar=apos_registrar,
        pendencia=EntradaPendenteSql(session),
    )


def get_armazenamento_midia() -> ArmazenamentoMidia:
    return ArmazenamentoMidiaDisco(get_settings().midia_dir)


@lru_cache
def _gateway_whatsapp() -> EvolutionGateway:
    return criar_gateway_whatsapp(get_settings())


def get_whatsapp_gateway() -> WhatsAppGateway:
    """Cliente da Evolution (um por processo: reaproveita as conexoes HTTP)."""
    return _gateway_whatsapp()


def get_registro_enviadas() -> RegistroEnviadas:
    return RegistroEnviadasRedis(_redis())


def get_canal_whatsapp(
    gateway: Annotated[WhatsAppGateway, Depends(get_whatsapp_gateway)],
    registro: Annotated[RegistroEnviadas, Depends(get_registro_enviadas)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> EvolutionAdapter:
    return criar_canal_whatsapp(gateway, registro, settings)


def get_casos_painel(
    session: Annotated[AsyncSession, Depends(get_session)],
    barramento: Annotated[BarramentoMensagens, Depends(get_barramento)],
    whatsapp: Annotated[EvolutionAdapter, Depends(get_canal_whatsapp)],
) -> CasosPainel:
    return montar_casos_painel(session, barramento, whatsapp=whatsapp)


def get_pausar_ia(
    session: Annotated[AsyncSession, Depends(get_session)],
    barramento: Annotated[BarramentoMensagens, Depends(get_barramento)],
) -> PausarIA:
    """Pausa provisoria (dono = vendedor + DonoMudou); sera religada ao handoff (#32)."""
    return PausarIAProvisorio(RepositorioPainelSql(session), PublicadorPainelBarramento(barramento))


def get_aviso_handoff(
    gateway: Annotated[WhatsAppGateway, Depends(get_whatsapp_gateway)],
    registro: Annotated[RegistroEnviadas, Depends(get_registro_enviadas)],
    barramento: Annotated[BarramentoMensagens, Depends(get_barramento)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> AoSolicitarHandoff:
    """Gancho do handoff (aviso ao vendedor no WhatsApp e ERP): midia que a IA nao abre com o
    vendedor atendendo so o avisa, sem transferir (spec 031)."""
    return montar_gancho_handoff(
        _factory(),
        gateway=gateway,
        registro=registro,
        publicador=PublicadorPainelBarramento(barramento),
        settings=settings,
    )


def get_processar_whatsapp(
    session: Annotated[AsyncSession, Depends(get_session)],
    agendar: Annotated[Callable[[UUID], Awaitable[None]], Depends(get_agendar)],
    barramento: Annotated[BarramentoMensagens, Depends(get_barramento)],
    gateway: Annotated[WhatsAppGateway, Depends(get_whatsapp_gateway)],
    registro: Annotated[RegistroEnviadas, Depends(get_registro_enviadas)],
    armazenamento: Annotated[ArmazenamentoMidia, Depends(get_armazenamento_midia)],
    pausar: Annotated[PausarIA, Depends(get_pausar_ia)],
    aviso: Annotated[AoSolicitarHandoff, Depends(get_aviso_handoff)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> ProcessarMensagemWhatsApp:
    painel = PublicadorPainelBarramento(barramento)
    conversas = RepositorioConversasSql(session)
    preprocessadores, apos_registrar = criar_ganchos_entrada(_factory(), settings)
    base = settings.api_publica_url.rstrip("/")
    return ProcessarMensagemWhatsApp(
        receber=ReceberMensagem(
            conversas,
            agendar,
            painel=painel,
            preprocessadores=preprocessadores,
            apos_registrar=apos_registrar,
            pendencia=EntradaPendenteSql(session),
        ),
        mensagens_do_celular=conversas,
        nomes=conversas,
        gateway=gateway,
        receber_midia=ReceberMidia(armazenamento, settings.midia_max_bytes),
        url_midia=lambda nome: f"{base}/midias/{nome}",
        registro=registro,
        pausar=pausar,
        repo_conversas=conversas,
        painel=painel,
        graca_eco_s=settings.whatsapp_eco_graca_s,
        leitura=RepositorioPainelSql(session),
        avisar=montar_casos_handoff(session, publicador=painel, aviso=aviso),
    )


def get_casos_onboarding(
    session: Annotated[AsyncSession, Depends(get_session)],
    gateway: Annotated[WhatsAppGateway, Depends(get_whatsapp_gateway)],
) -> CasosOnboarding:
    return montar_casos_onboarding(session, gateway)


def get_sessoes_simulador() -> SessoesSimulador:
    """Sessoes do simulador no Redis (a API registra; o worker consulta, mesmo prefixo)."""
    return SessoesSimuladorRedis(_redis(), prefixo=PREFIXO_SIMULADOR)


class _PainelDepuracao:
    """`PainelDepuracao`: o detalhe vem dos casos do painel, o lead cru do repositorio."""

    def __init__(self, casos: CasosPainel, repo: RepositorioPainelSql) -> None:
        self._casos = casos
        self._repo = repo

    async def detalhe(self, loja_id: UUID, lead_id: UUID) -> DetalheLead:
        return await self._casos.detalhe(loja_id, lead_id)

    async def obter_lead(self, loja_id: UUID, lead_id: UUID) -> LeadRegistro | None:
        return await self._repo.obter_lead(loja_id, lead_id)


def get_consultar_depuracao(
    session: Annotated[AsyncSession, Depends(get_session)],
    simulador: Annotated[SessoesSimulador, Depends(get_sessoes_simulador)],
    casos: Annotated[CasosPainel, Depends(get_casos_painel)],
) -> ConsultarDepuracao:
    return ConsultarDepuracao(
        simulador,
        LocalizadorLeadSimuladorSql(session),
        _PainelDepuracao(casos, RepositorioPainelSql(session)),
        ConsultarRastro(LeitorRastroSql(session)),
    )


def get_gerador_modelo() -> GeradorModelo:
    return GeradorModeloXlsx()


def get_receber_midia() -> ReceberMidia:
    return ReceberMidia(get_armazenamento_midia(), get_settings().midia_max_bytes)


def get_fontes_taxas_erp(
    provedor: Annotated[ProvedorCliente, Depends(get_provedor_cliente_erp)],
) -> FontesTaxasPorLoja:
    return FontesErpMercadoPhone(provedor)


def get_puxar_taxas_erp(
    session: Annotated[AsyncSession, Depends(get_session)],
    fontes_taxas: Annotated[FontesTaxasPorLoja, Depends(get_fontes_taxas_erp)],
    cofre: Annotated[CofreSegredos, Depends(get_cofre_segredos)],
) -> PuxarTaxasErp:
    """O botao "Puxar taxas do ERP agora" (spec 061): so as taxas, nunca o estoque."""
    conexoes = RepositorioConexaoErpSql(session)
    sincronizar = SincronizarTaxasErp(
        conexoes,
        RepositorioConfigLojaSql(session),
        fontes_taxas,
        agora=agora_utc,
        commit=session.commit,
        rollback=session.rollback,
    )
    return PuxarTaxasErp(
        conexoes, RepositorioCredencialErpSql(session, cofre), sincronizar, commit=session.commit
    )


def get_sincronizar_estoque_erp(
    session: Annotated[AsyncSession, Depends(get_session)],
    fontes: Annotated[FontesErpPorLoja, Depends(get_fontes_erp)],
    fontes_taxas: Annotated[FontesTaxasPorLoja, Depends(get_fontes_taxas_erp)],
) -> SincronizarEstoqueErp:
    return montar_sincronizar_estoque_erp(session, fontes, fontes_taxas=fontes_taxas)


# --- autenticacao ---------------------------------------------------------------------------

COOKIE_SESSAO = "sessao"


def get_repositorio_usuarios(
    session: Annotated[AsyncSession, Depends(get_session)],
) -> RepositorioUsuarios:
    return RepositorioUsuariosSql(session)


def get_hasher_senha() -> HasherSenha:
    return HasherSenhaArgon2()


def get_sessoes(settings: Annotated[Settings, Depends(get_settings)]) -> Sessoes:
    return SessoesRedis(_redis(), ttl_s=settings.sessao_ttl_horas * 3600)


def get_casos_acessos(
    session: Annotated[AsyncSession, Depends(get_session)],
    hasher: Annotated[HasherSenha, Depends(get_hasher_senha)],
    sessoes: Annotated[Sessoes, Depends(get_sessoes)],
) -> CasosAcessos:
    return CasosAcessos(
        RepositorioAcessosSql(session), RepositorioUsuariosSql(session), hasher, sessoes
    )


def get_casos_config(
    session: Annotated[AsyncSession, Depends(get_session)],
    sessoes: Annotated[Sessoes, Depends(get_sessoes)],
) -> CasosDeUsoConfig:
    """Config da loja. Quem sai de Vendedores perde o login de vendedor (e as sessoes)."""
    return montar_casos_config(
        session,
        ao_desativar_vendedores=DesativarAcessosDeVendedores(
            RepositorioAcessosSql(session), sessoes
        ),
    )


async def sessao_atual(
    sessoes: Annotated[Sessoes, Depends(get_sessoes)],
    token: Annotated[str | None, Cookie(alias="sessao")] = None,
) -> SessaoAtual:
    """Le o cookie de sessao, renova o TTL e devolve quem esta logado; sem sessao valida, 401.

    O parametro nao se chama `sessao` para nao colidir com o `{sessao}` do caminho das rotas
    do chat do Simulador (o cookie continua se chamando `sessao`).
    """
    if not token:
        raise SessaoInvalida
    dados = await sessoes.obter(token)
    if dados is None:
        raise SessaoInvalida
    await sessoes.renovar(token)
    return SessaoAtual(
        usuario_id=dados.usuario_id,
        loja_id=dados.loja_id,
        token=token,
        papel=dados.papel,
        vendedor_id=dados.vendedor_id,
    )


def get_usuarios_da_autorizacao(
    session: Annotated[AsyncSession, Depends(get_session, scope="function")],
) -> RepositorioUsuarios:
    """Usuarios para conferir o admin nas rotas de loja (so a sessao sem loja consulta o banco).

    Escopo da funcao: a conexao volta ao pool quando a rota retorna, antes de um stream SSE comecar
    (mesmo motivo de `get_lojas_antes_do_stream`).
    """
    return RepositorioUsuariosSql(session)


async def _autorizar_loja(
    *,
    loja_id: UUID,
    atual: SessaoAtual,
    usuarios: RepositorioUsuarios,
    metodo: str,
    escrita: Escrita,
    area: Area,
) -> SessaoAtual:
    admin_ativo = False
    if atual.loja_id is None:  # a sessao do lojista nao vai ao banco
        try:
            await ConferirAdmin(usuarios)(atual.usuario_id)
            admin_ativo = True
        except AdminNaoAutorizado:
            admin_ativo = False
    if not decidir_acesso_loja(
        loja_da_url=loja_id,
        loja_da_sessao=atual.loja_id,
        papel=atual.papel,
        admin_ativo=admin_ativo,
        metodo=metodo,
        escrita=escrita,
        area=area,
    ):
        raise LojaNaoAutorizada
    return atual


async def loja_autorizada(
    loja_id: UUID,
    atual: Annotated[SessaoAtual, Depends(sessao_atual)],
    usuarios: Annotated[RepositorioUsuarios, Depends(get_usuarios_da_autorizacao)],
    request: Request,
) -> SessaoAtual:
    """A loja da URL e a loja da sessao, e o login e gerente (sem sessao 401; de outra loja, ou
    vendedor, 403). Sessao sem papel (antiga) vale como gerente.

    O admin geral (sessao sem loja, ativo no banco) so le: toda escrita dele aqui da 403.
    Rota de loja nasce so do gerente; a que o vendedor tambem usa declara `loja_autorizada_equipe`.
    """
    return await _autorizar_loja(
        loja_id=loja_id,
        atual=atual,
        usuarios=usuarios,
        metodo=request.method,
        escrita=Escrita.SO_LOJA,
        area=Area.GERENTE,
    )


async def loja_autorizada_equipe(
    loja_id: UUID,
    atual: Annotated[SessaoAtual, Depends(sessao_atual)],
    usuarios: Annotated[RepositorioUsuarios, Depends(get_usuarios_da_autorizacao)],
    request: Request,
) -> SessaoAtual:
    """Como `loja_autorizada`, mas o vendedor tambem entra: conversas, eventos e aviso de erro."""
    return await _autorizar_loja(
        loja_id=loja_id,
        atual=atual,
        usuarios=usuarios,
        metodo=request.method,
        escrita=Escrita.SO_LOJA,
        area=Area.EQUIPE,
    )


async def loja_autorizada_equipe_admin_altera(
    loja_id: UUID,
    atual: Annotated[SessaoAtual, Depends(sessao_atual)],
    usuarios: Annotated[RepositorioUsuarios, Depends(get_usuarios_da_autorizacao)],
    request: Request,
) -> SessaoAtual:
    """Gerente e vendedor da loja, e o admin geral que tambem escreve (spec 047: marcar a
    conversa como vista; para o admin a rota nao grava nada, so nao da erro "vendo como loja")."""
    return await _autorizar_loja(
        loja_id=loja_id,
        atual=atual,
        usuarios=usuarios,
        metodo=request.method,
        escrita=Escrita.ADMIN_ALTERA,
        area=Area.EQUIPE,
    )


async def loja_autorizada_admin_altera(
    loja_id: UUID,
    atual: Annotated[SessaoAtual, Depends(sessao_atual)],
    usuarios: Annotated[RepositorioUsuarios, Depends(get_usuarios_da_autorizacao)],
    request: Request,
) -> SessaoAtual:
    """Como `loja_autorizada`, mas o admin geral tambem altera (config, ERP, estoque, etc.)."""
    return await _autorizar_loja(
        loja_id=loja_id,
        atual=atual,
        usuarios=usuarios,
        metodo=request.method,
        escrita=Escrita.ADMIN_ALTERA,
        area=Area.GERENTE,
    )


async def admin_autorizada(
    atual: Annotated[SessaoAtual, Depends(sessao_atual)],
    usuarios: Annotated[RepositorioUsuarios, Depends(get_repositorio_usuarios)],
) -> SessaoAtual:
    """Rotas do admin geral: sem sessao 401; usuario inativo ou que nao e admin 403.

    O admin e lido do banco a cada requisicao (nao so da sessao): desativar vale na hora.
    """
    await ConferirAdmin(usuarios)(atual.usuario_id)
    return atual


def get_situacao_lojas(session: Annotated[AsyncSession, Depends(get_session)]) -> SituacaoLojas:
    return SituacaoLojasSql(session)


def get_casos_ia_loja(
    situacoes: Annotated[SituacaoLojas, Depends(get_situacao_lojas)],
) -> CasosIaLoja:
    return CasosIaLoja(situacoes)


def get_casos_perfil_equipe(
    session: Annotated[AsyncSession, Depends(get_session)],
) -> CasosPerfilEquipe:
    return CasosPerfilEquipe(RepositorioPerfisSql(session), RelogioParedeSistema())


def get_limite_tentativas(
    settings: Annotated[Settings, Depends(get_settings)],
) -> LimiteTentativas:
    return LimiteTentativasRedis(_redis(), janela_s=settings.login_janela_min * 60)


def get_verificador_humano(
    settings: Annotated[Settings, Depends(get_settings)],
) -> VerificadorHumano | None:
    """Turnstile so quando ha segredo configurado; sem ele (dev e testes) o login nao verifica."""
    if not settings.turnstile_secret:
        return None
    return TurnstileCloudflare(settings.turnstile_secret)


def get_fila_eval() -> FilaEvalAposCommit:
    """Fila do job da rodada do eval: so enfileira depois que a rota comitar (`liberar`)."""
    return FilaEvalAposCommit(FilaEvalArq(_redis_arq, prefixo=PREFIXO_FILA))


def get_pedir_rodada(
    session: Annotated[AsyncSession, Depends(get_session)],
    fila: Annotated[FilaEvalAposCommit, Depends(get_fila_eval)],
) -> PedirRodada:
    return PedirRodada(RepositorioEvalSql(session), fila, RelogioParedeSistema())


def get_consultar_eval(session: Annotated[AsyncSession, Depends(get_session)]) -> ConsultarEval:
    return ConsultarEval(RepositorioEvalSql(session), RelogioParedeSistema())


def get_marcar_concordancia(
    session: Annotated[AsyncSession, Depends(get_session)],
) -> MarcarConcordancia:
    return MarcarConcordancia(RepositorioEvalSql(session))


def get_decidir_caso_eval(session: Annotated[AsyncSession, Depends(get_session)]) -> DecidirCaso:
    return DecidirCaso(RepositorioEvalSql(session))


def get_exportar_curadoria(
    session: Annotated[AsyncSession, Depends(get_session)],
) -> ExportarCuradoria:
    return ExportarCuradoria(RepositorioEvalSql(session), RelogioParedeSistema())
