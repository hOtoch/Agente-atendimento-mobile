"""`domain/nome_cliente`: o primeiro nome do perfil do WhatsApp (spec 028, criterio 6)."""

from __future__ import annotations

import pytest

from app.domain.nome_cliente import primeiro_nome_do_perfil


@pytest.mark.parametrize(
    ("perfil", "esperado"),
    [
        ("Murillo Pinna", "Murillo"),
        ("🔥Mari🔥", "Mari"),
        ("  ✨ Ricardo Alves ✨ ", "Ricardo"),
        ("joão silva", "João"),
        ("CARLA", "Carla"),
        ("Dr. Paulo Souza", "Paulo"),
        ("Zé", "Zé"),
        ("Maria-Clara Lima", "Maria-Clara"),
        ("D'Avila", "D'Avila"),
    ],
)
def test_perfil_de_pessoa_vira_o_primeiro_nome(perfil: str, esperado: str) -> None:
    assert primeiro_nome_do_perfil(perfil) == esperado


@pytest.mark.parametrize(
    "perfil",
    [
        "Loja do Zé",
        "Assistência 24h",
        "Celulares Silva",
        "Mega Store",
        "JR Imports Oficial",
        "Acessórios Premium",
        "Silva Cell",
        "Fulano LTDA",
        "🔥🔥🔥",
        "5511999998888",
        "+55 11 99999-8888",
        "J",
        "😀 J",
        "",
        "   ",
        None,
        "Pai do João",
        ".",
    ],
)
def test_perfil_que_nao_parece_pessoa_vira_none(perfil: str | None) -> None:
    assert primeiro_nome_do_perfil(perfil) is None
