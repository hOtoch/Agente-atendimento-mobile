"""Sessoes do simulador no Redis: API (que registra) e worker (que consulta) sao processos."""

from __future__ import annotations

from uuid import UUID

from redis.asyncio import Redis

TTL_PADRAO_S = 30 * 24 * 3600


class SessoesSimuladorRedis:
    """Implementa `SessoesSimulador`: `[prefixo]simulador:<loja>:<sessao>`, TTL renovado."""

    def __init__(self, redis: Redis, *, prefixo: str = "", ttl_s: int = TTL_PADRAO_S) -> None:
        self._redis = redis
        self._p = prefixo
        self._ttl_s = ttl_s

    def _chave(self, loja_id: UUID, sessao: str) -> str:
        return f"{self._p}simulador:{loja_id}:{sessao}"

    async def registrar(self, loja_id: UUID, sessao: str) -> None:
        await self._redis.set(self._chave(loja_id, sessao), "1", ex=self._ttl_s)

    async def e_simulador(self, loja_id: UUID, sessao: str) -> bool:
        return bool(await self._redis.exists(self._chave(loja_id, sessao)))
