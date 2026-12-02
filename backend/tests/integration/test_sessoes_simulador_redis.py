"""Sessoes do simulador no Redis real, com prefixo proprio por teste."""

from __future__ import annotations

from uuid import UUID

import pytest
from arq.connections import ArqRedis
from redis.asyncio import Redis

from app.adapters.outbound.simulador.sessoes_redis import TTL_PADRAO_S, SessoesSimuladorRedis

pytestmark = pytest.mark.integration

LOJA = UUID(int=7)


async def test_registrar_e_consultar_por_loja_e_sessao(
    redis_pool: ArqRedis, prefixo_redis: str
) -> None:
    sessoes = SessoesSimuladorRedis(redis_pool, prefixo=prefixo_redis)  # type: ignore[arg-type]
    assert await sessoes.e_simulador(LOJA, "abc") is False
    await sessoes.registrar(LOJA, "abc")
    assert await sessoes.e_simulador(LOJA, "abc") is True
    assert await sessoes.e_simulador(LOJA, "outra") is False
    assert await sessoes.e_simulador(UUID(int=8), "abc") is False


async def test_a_chave_segue_o_padrao_e_tem_ttl_de_30_dias(
    redis_pool: ArqRedis, prefixo_redis: str
) -> None:
    redis: Redis = redis_pool  # type: ignore[assignment]
    sessoes = SessoesSimuladorRedis(redis, prefixo=prefixo_redis)
    await sessoes.registrar(LOJA, "abc")
    chave = f"{prefixo_redis}simulador:{LOJA}:abc"
    ttl = await redis.ttl(chave)
    assert TTL_PADRAO_S - 60 < ttl <= TTL_PADRAO_S == 30 * 24 * 3600


async def test_registrar_de_novo_renova_o_ttl(redis_pool: ArqRedis, prefixo_redis: str) -> None:
    redis: Redis = redis_pool  # type: ignore[assignment]
    sessoes = SessoesSimuladorRedis(redis, prefixo=prefixo_redis)
    await sessoes.registrar(LOJA, "abc")
    chave = f"{prefixo_redis}simulador:{LOJA}:abc"
    await redis.expire(chave, 100)
    await sessoes.registrar(LOJA, "abc")
    assert await redis.ttl(chave) > 100
