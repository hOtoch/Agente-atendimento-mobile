"""`domain/nome_cliente`: o primeiro nome do perfil do WhatsApp (spec 028, criterio 6)."""

from __future__ import annotations

import pytest

from app.domain.nome_cliente import nome_a_pedir, primeiro_nome_do_perfil, valores_liberados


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


# --- o nome antes de qualquer valor (spec 048, EQ-344) ------------------------------------------


@pytest.mark.parametrize(
    ("conhecido", "pedido", "mensagens", "liberado"),
    [
        (True, None, 1, True),  # o nome do perfil ou dito: nada e segurado
        (True, 3, 3, True),
        (False, None, 5, False),  # nunca pedido: nenhum valor
        (False, 4, 4, False),  # pedido neste mesmo turno: ainda nao
        (False, 4, 5, True),  # o cliente mandou outra mensagem sem o nome: libera
        (False, 4, 9, True),
        (False, 0, 1, True),  # conversa antiga (`nome_perguntado=True`): vale como turno 0
        (False, 0, 0, False),
    ],
)
def test_valores_liberados(
    conhecido: bool, pedido: int | None, mensagens: int, liberado: bool
) -> None:
    assert (
        valores_liberados(
            nome_conhecido=conhecido,
            nome_pedido_na_mensagem=pedido,
            mensagens_cliente=mensagens,
        )
        is liberado
    )


@pytest.mark.parametrize(
    ("conhecido", "pedido", "a_pedir"),
    [
        (False, None, True),
        (False, 0, False),  # o nome e pedido uma vez so
        (False, 7, False),
        (True, None, False),
        (True, 2, False),
    ],
)
def test_nome_a_pedir(conhecido: bool, pedido: int | None, a_pedir: bool) -> None:
    assert nome_a_pedir(nome_conhecido=conhecido, nome_pedido_na_mensagem=pedido) is a_pedir
