"""Fabrica do preprocessador de comandos do cliente (dono: #103). No-op por enquanto."""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.application.entrada import PreprocessadorEntrada
from app.application.entrada import comandos as comandos_entrada
from app.infra.settings import Settings


def criar(factory: async_sessionmaker[AsyncSession], settings: Settings) -> PreprocessadorEntrada:
    return comandos_entrada.processar
