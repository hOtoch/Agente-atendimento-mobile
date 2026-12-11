"""Credencial do Mercado Phone (spec 025): reconhece link MCP, token `mpl_` e chave `mpk_`."""

import pytest

from app.domain.credencial_erp import (
    CredencialInvalida,
    CredencialMercadoPhone,
    TipoCredencial,
    interpretar_credencial,
)

LINK = "https://platform.mercadophone.tech/mcp/platform/?key=mpl_abc12345"


@pytest.mark.parametrize(
    ("texto", "tipo", "valor"),
    [
        ("mpk_abc12345", TipoCredencial.CHAVE, "mpk_abc12345"),
        ("mpl_abc12345", TipoCredencial.TOKEN_LINK, "mpl_abc12345"),
        (f"  {LINK}\n", TipoCredencial.TOKEN_LINK, "mpl_abc12345"),
        ("\n\t mpk_Ab-_9xyz \r\n", TipoCredencial.CHAVE, "mpk_Ab-_9xyz"),
        (
            "https://platform.mercadophone.tech/mcp/platform?key=mpl_abc12345&x=1",
            TipoCredencial.TOKEN_LINK,
            "mpl_abc12345",
        ),
        ("mpl_" + "a" * 252, TipoCredencial.TOKEN_LINK, "mpl_" + "a" * 252),
    ],
)
def test_aceita(texto: str, tipo: TipoCredencial, valor: str) -> None:
    credencial = interpretar_credencial(texto)
    assert credencial == CredencialMercadoPhone(tipo=tipo, valor=valor)


@pytest.mark.parametrize(
    "texto",
    [
        "",
        "   \n",
        "minha senha",
        "https://outro-site.com/mcp/platform/?key=mpl_abc12345",
        "https://platform.mercadophone.tech.evil.com/mcp/?key=mpl_abc12345",
        "https://evil.com/?u=platform.mercadophone.tech&key=mpl_abc12345",
        "https://platform.mercadophone.tech/mcp/platform/?key=",
        "https://platform.mercadophone.tech/mcp/platform/",
        "https://platform.mercadophone.tech/mcp/platform/?key=abc12345",
        "https://platform.mercadophone.tech/mcp/platform/?key=mpk_abc12345",
        "abc12345",
        "xyz_abc12345",
        "mpl_",
        "mpl_abc",  # corpo curto (< 8)
        "mpk_" + "a" * 257,  # corpo longo (> 256)
        "mpl_abc 12345",
        "mpl_abc!@#12345",
        "mpk_abc12345 mpl_abc12345",
    ],
)
def test_recusa(texto: str) -> None:
    with pytest.raises(CredencialInvalida):
        interpretar_credencial(texto)


def test_mensagem_de_erro_nao_traz_o_texto_colado() -> None:
    with pytest.raises(CredencialInvalida) as exc:
        interpretar_credencial("segredo-colado-errado")
    assert "segredo-colado-errado" not in str(exc.value)
    assert "Cole o link MCP ou a chave" in str(exc.value)


@pytest.mark.parametrize("texto", ["mpk_abc12345", "mpl_abc12345", LINK])
def test_valor_nunca_aparece_em_repr_str_e_fstring(texto: str) -> None:
    credencial = interpretar_credencial(texto)
    for saida in (repr(credencial), str(credencial), f"{credencial}", f"{credencial!r}"):
        assert "abc12345" not in saida
        assert "****" in saida
    assert credencial.mascarada() in (repr(credencial), str(credencial))


def test_mascarada_mostra_so_o_prefixo() -> None:
    assert interpretar_credencial("mpl_abc12345").mascarada() == "mpl_****"
    assert interpretar_credencial("mpk_abc12345").mascarada() == "mpk_****"


def test_valor_e_acessivel_para_quem_precisa_usar() -> None:
    assert interpretar_credencial(LINK).valor == "mpl_abc12345"
