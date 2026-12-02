"""Fabrica do preprocessador de comandos do cliente (`/reset` e `/ia`; dono: #103).

Cada comando abre sessao propria e recursos de rede curtos (Redis do barramento e, no WhatsApp, o
cliente da Evolution), fechados ao fim: comandos sao raros e a fabrica e chamada por requisicao.
"""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from functools import lru_cache
from typing import cast
from uuid import UUID

import httpx
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.adapters.outbound.barramento.redis import BarramentoRedis
from app.adapters.outbound.canal.enviadas import RegistroEnviadasRedis
from app.adapters.outbound.canal.evolution import EvolutionAdapter
from app.adapters.outbound.canal.evolution_api import EvolutionGateway, criar_cliente_http
from app.adapters.outbound.canal.webchat import WebChatAdapter
from app.adapters.outbound.db.config import RepositorioConfigLojaSql
from app.adapters.outbound.db.conversas import RepositorioConversasSql
from app.adapters.outbound.db.painel import RepositorioPainelSql
from app.adapters.outbound.midia.disco import ArmazenamentoMidiaDisco
from app.adapters.outbound.simulador.sessoes_redis import SessoesSimuladorRedis
from app.application.canal import (
    BarramentoMensagens,
    Canal,
    CanalPort,
    MensagemEntrada,
    MensagemSaida,
    TipoMensagem,
)
from app.application.comandos_cliente import ExecutarComandoCliente
from app.application.entrada import PreprocessadorEntrada
from app.application.entrada.comandos import criar_preprocessador
from app.application.onboarding import GuardaLiberacao
from app.domain.comandos import ComandoCliente
from app.infra.settings import Settings
from app.infra.simulador import PREFIXO_SIMULADOR
from app.infra.situacao_lojas import SituacaoLojasPorFabrica

log = logging.getLogger(__name__)


@lru_cache
def _redis_da_guarda(url: str) -> Redis:
    return cast(Redis, Redis.from_url(url))


@asynccontextmanager
async def _recursos(
    settings: Settings,
    barramento: BarramentoMensagens | None,
    canal_whatsapp: CanalPort | None,
) -> AsyncIterator[tuple[BarramentoMensagens, dict[Canal, CanalPort]]]:
    """Barramento e canais de saida; so fecha o que criou (os injetados sao do chamador)."""
    redis: Redis | None = None
    cliente: httpx.AsyncClient | None = None
    try:
        if barramento is None or canal_whatsapp is None:
            redis = Redis.from_url(settings.redis_url)
        if barramento is None:
            assert redis is not None
            barramento = BarramentoRedis(redis)
        if canal_whatsapp is None:
            assert redis is not None
            cliente = criar_cliente_http(settings.evolution_api_url, settings.evolution_api_key)
            # O EvolutionAdapter registra o id enviado: sem isso o eco da resposta chegaria pelo
            # webhook como "vendedor digitou no celular" e pausaria a IA.
            canal_whatsapp = EvolutionAdapter(
                EvolutionGateway(
                    cliente,
                    webhook_url=settings.evolution_webhook_url,
                    webhook_token=settings.evolution_webhook_token,
                ),
                RegistroEnviadasRedis(redis),
                armazenamento=ArmazenamentoMidiaDisco(settings.midia_dir),
                base_midia=settings.api_publica_url,
            )
        canais: dict[Canal, CanalPort] = {
            Canal.WEBCHAT: WebChatAdapter(barramento),
            Canal.WHATSAPP: canal_whatsapp,
        }
        yield barramento, canais
    finally:
        if cliente is not None:
            await cliente.aclose()
        if redis is not None:
            await redis.aclose()


def criar(
    factory: async_sessionmaker[AsyncSession],
    settings: Settings,
    *,
    barramento: BarramentoMensagens | None = None,
    canal_whatsapp: CanalPort | None = None,
    redis: Redis | None = None,
    prefixo_simulador: str = PREFIXO_SIMULADOR,
) -> PreprocessadorEntrada:
    """`barramento`, `canal_whatsapp` e `redis` so existem para os testes injetarem fakes."""
    guarda = GuardaLiberacao(
        SituacaoLojasPorFabrica(factory),
        SessoesSimuladorRedis(
            redis or _redis_da_guarda(settings.redis_url), prefixo=prefixo_simulador
        ),
    )

    async def ativos(loja_id: UUID) -> bool:
        async with factory() as session:
            perfil = await RepositorioConfigLojaSql(session).obter_perfil(loja_id)
        return True if perfil is None else perfil.comandos_cliente_ativos

    async def executar(msg: MensagemEntrada, comando: ComandoCliente) -> str:
        # import local: `composicao` importa esta fabrica
        from app.infra.composicao import montar_casos_painel

        async with _recursos(settings, barramento, canal_whatsapp) as (bus, _), factory() as s:
            return await ExecutarComandoCliente(
                leads=RepositorioConversasSql(s),
                casos=montar_casos_painel(s, bus),
                eventos=RepositorioPainelSql(s),
            )(msg, comando)

    async def responder(msg: MensagemEntrada, texto: str) -> None:
        async with _recursos(settings, barramento, canal_whatsapp) as (_, canais):
            canal = canais.get(msg.canal)
            if canal is None:
                log.warning("canal %s sem saida para responder o comando", msg.canal.value)
                return
            await canal.enviar(
                MensagemSaida(
                    loja_id=msg.loja_id,
                    canal=msg.canal,
                    destinatario=msg.remetente,
                    tipo=TipoMensagem.TEXTO,
                    texto=texto,
                    midia_url=None,
                )
            )

    return criar_preprocessador(
        ativos=ativos, executar=executar, responder=responder, guarda=guarda
    )
