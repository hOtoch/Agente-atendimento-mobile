"""Cofre de segredos com Fernet (AES-128-CBC + HMAC), chave mestra vinda do `.env` (spec 025)."""

from __future__ import annotations

from cryptography.fernet import Fernet, InvalidToken

from app.application.config.credencial_erp import CofreIndisponivel, CredencialIlegivel


class CofreFernet:
    """`CofreSegredos` sobre Fernet. Sem chave mestra (ausente ou malformada) o cofre fica
    indisponivel, mas a construcao nao falha: a API sobe normalmente sem `.env`."""

    def __init__(self, chave_mestra: str | None) -> None:
        self._fernet: Fernet | None = None
        if chave_mestra and chave_mestra.strip():
            try:
                self._fernet = Fernet(chave_mestra.strip().encode())
            except ValueError:
                self._fernet = None

    def _cofre(self) -> Fernet:
        if self._fernet is None:
            raise CofreIndisponivel("chave mestra de segredos ausente ou invalida no servidor")
        return self._fernet

    def cifrar(self, texto: str) -> bytes:
        return self._cofre().encrypt(texto.encode())

    def decifrar(self, dado: bytes) -> str:
        cofre = self._cofre()
        try:
            return cofre.decrypt(dado).decode()
        except (InvalidToken, UnicodeDecodeError):
            raise CredencialIlegivel("a chave guardada nao abre com a chave mestra atual") from None
