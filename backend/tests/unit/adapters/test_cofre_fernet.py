"""Cofre Fernet (spec 025): cifra e decifra com a chave mestra do servidor."""

import pytest
from cryptography.fernet import Fernet

from app.adapters.outbound.cripto.fernet import CofreFernet
from app.application.config.credencial_erp import CofreIndisponivel, CredencialIlegivel

MESTRA = Fernet.generate_key().decode()


def test_ida_e_volta_e_o_dado_nao_traz_o_texto() -> None:
    cofre = CofreFernet(MESTRA)
    dado = cofre.cifrar("mpl_abc12345")
    assert isinstance(dado, bytes)
    assert b"mpl_abc12345" not in dado
    assert cofre.decifrar(dado) == "mpl_abc12345"


def test_cifrar_duas_vezes_gera_dados_diferentes() -> None:
    cofre = CofreFernet(MESTRA)
    assert cofre.cifrar("mpl_abc12345") != cofre.cifrar("mpl_abc12345")


@pytest.mark.parametrize("mestra", [None, "", "   "])
def test_sem_chave_mestra_cifrar_levanta_indisponivel(mestra: str | None) -> None:
    with pytest.raises(CofreIndisponivel):
        CofreFernet(mestra).cifrar("mpl_abc12345")


def test_sem_chave_mestra_decifrar_levanta_indisponivel() -> None:
    dado = CofreFernet(MESTRA).cifrar("mpl_abc12345")
    with pytest.raises(CofreIndisponivel):
        CofreFernet(None).decifrar(dado)


def test_chave_mestra_malformada_nao_quebra_a_criacao_e_vira_indisponivel() -> None:
    cofre = CofreFernet("isso-nao-e-uma-chave-fernet")
    with pytest.raises(CofreIndisponivel):
        cofre.cifrar("mpl_abc12345")


def test_chave_mestra_diferente_levanta_ilegivel() -> None:
    dado = CofreFernet(MESTRA).cifrar("mpl_abc12345")
    outra = CofreFernet(Fernet.generate_key().decode())
    with pytest.raises(CredencialIlegivel):
        outra.decifrar(dado)


def test_dado_corrompido_levanta_ilegivel() -> None:
    with pytest.raises(CredencialIlegivel):
        CofreFernet(MESTRA).decifrar(b"lixo")


def test_erro_nao_vaza_a_chave_mestra() -> None:
    dado = CofreFernet(MESTRA).cifrar("mpl_abc12345")
    outra = Fernet.generate_key().decode()
    with pytest.raises(CredencialIlegivel) as exc:
        CofreFernet(outra).decifrar(dado)
    assert MESTRA not in str(exc.value)
    assert outra not in str(exc.value)
