"""API das regras da equipe (spec 033): a loja le; so o admin cria, edita e apaga."""

from __future__ import annotations

from uuid import uuid4

import pytest

from tests.integration.ambiente_apontamentos import Ambiente, ambiente  # noqa: F401

pytestmark = [pytest.mark.integration, pytest.mark.autenticacao_real]


async def _criar(a: Ambiente, loja: object, texto: str):  # type: ignore[no-untyped-def]
    return await a.cliente.post(
        f"/admin/lojas/{loja}/regras-equipe", json={"texto": texto}, headers=a.cookie_admin
    )


async def test_admin_cria_lista_edita_e_apaga(ambiente: Ambiente) -> None:  # noqa: F811
    a = ambiente
    criada = await _criar(a, a.loja_a, "  Nunca prometa prazo de entrega.  ")
    assert criada.status_code == 201, criada.text
    regra = criada.json()
    assert regra["texto"] == "Nunca prometa prazo de entrega."
    assert regra["apontamento_id"] is None
    await _criar(a, a.loja_a, "Cumprimente pelo nome.")
    url = f"/admin/lojas/{a.loja_a}/regras-equipe"

    lista = (await a.cliente.get(url, headers=a.cookie_admin)).json()
    assert [r["texto"] for r in lista] == [
        "Nunca prometa prazo de entrega.",
        "Cumprimente pelo nome.",
    ]

    editada = await a.cliente.put(
        f"{url}/{regra['id']}", json={"texto": "Sem prazo."}, headers=a.cookie_admin
    )
    assert editada.status_code == 200 and editada.json()["texto"] == "Sem prazo."

    apagada = await a.cliente.delete(f"{url}/{regra['id']}", headers=a.cookie_admin)
    assert apagada.status_code == 204
    restante = (await a.cliente.get(url, headers=a.cookie_admin)).json()
    assert [r["texto"] for r in restante] == ["Cumprimente pelo nome."]


async def test_loja_le_regras(ambiente: Ambiente) -> None:  # noqa: F811
    a = ambiente
    await _criar(a, a.loja_a, "Da loja A.")
    await _criar(a, a.loja_b, "Da loja B.")

    da_a = await a.cliente.get(f"/lojas/{a.loja_a}/regras-equipe", headers=a.cookie_a)
    assert da_a.status_code == 200
    assert [r["texto"] for r in da_a.json()] == ["Da loja A."]
    assert set(da_a.json()[0]) == {"id", "texto", "apontamento_id", "criado_em", "atualizado_em"}
    # a loja de outro nao ve, e o admin geral pode ler a loja
    assert (
        await a.cliente.get(f"/lojas/{a.loja_a}/regras-equipe", headers=a.cookie_b)
    ).status_code == 403
    do_admin = await a.cliente.get(f"/lojas/{a.loja_a}/regras-equipe", headers=a.cookie_admin)
    assert [r["texto"] for r in do_admin.json()] == ["Da loja A."]


async def test_loja_nao_edita_regras(ambiente: Ambiente) -> None:  # noqa: F811
    a = ambiente
    regra = (await _criar(a, a.loja_a, "Da equipe.")).json()
    # nao existe rota de escrita na API da loja: o caminho so aceita leitura
    for metodo in ("POST", "PUT", "PATCH", "DELETE"):
        url = f"/lojas/{a.loja_a}/regras-equipe"
        if metodo in ("PUT", "PATCH", "DELETE"):
            url += f"/{regra['id']}"
        r = await a.cliente.request(metodo, url, json={"texto": "x"}, headers=a.cookie_a)
        assert r.status_code in (404, 405), (metodo, r.status_code)
    # e as rotas do admin recusam o login da loja
    r = await a.cliente.put(
        f"/admin/lojas/{a.loja_a}/regras-equipe/{regra['id']}",
        json={"texto": "x"},
        headers=a.cookie_a,
    )
    assert r.status_code == 403


async def test_regra_acima_de_300_caracteres_422(ambiente: Ambiente) -> None:  # noqa: F811
    a = ambiente
    r = await _criar(a, a.loja_a, "x" * 301)
    assert r.status_code == 422 and r.json()["erros"][0]["caminho"] == "regra"
    no_limite = await _criar(a, a.loja_a, "x" * 300)
    assert no_limite.status_code == 201
    vazia = await _criar(a, a.loja_a, "   ")
    assert vazia.status_code == 422 and vazia.json()["erros"][0]["caminho"] == "regra"


async def test_limite_de_30_regras_409(ambiente: Ambiente) -> None:  # noqa: F811
    a = ambiente
    for i in range(30):
        assert (await _criar(a, a.loja_a, f"regra {i}")).status_code == 201
    r = await _criar(a, a.loja_a, "a 31a")
    assert r.status_code == 409 and r.json()["codigo"] == "limite_regras"
    assert (await _criar(a, a.loja_b, "a loja B tem o seu limite")).status_code == 201


async def test_editar_com_texto_longo_422_e_de_outra_loja_404(ambiente: Ambiente) -> None:  # noqa: F811
    a = ambiente
    regra = (await _criar(a, a.loja_a, "antiga")).json()
    longa = await a.cliente.put(
        f"/admin/lojas/{a.loja_a}/regras-equipe/{regra['id']}",
        json={"texto": "x" * 301},
        headers=a.cookie_admin,
    )
    assert longa.status_code == 422
    de_outra = await a.cliente.put(
        f"/admin/lojas/{a.loja_b}/regras-equipe/{regra['id']}",
        json={"texto": "nova"},
        headers=a.cookie_admin,
    )
    assert de_outra.status_code == 404
    apagar = await a.cliente.delete(
        f"/admin/lojas/{a.loja_b}/regras-equipe/{regra['id']}", headers=a.cookie_admin
    )
    assert apagar.status_code == 404
    sem = await a.cliente.delete(
        f"/admin/lojas/{a.loja_a}/regras-equipe/{uuid4()}", headers=a.cookie_admin
    )
    assert sem.status_code == 404


async def test_loja_inexistente_404(ambiente: Ambiente) -> None:  # noqa: F811
    a = ambiente
    assert (await _criar(a, uuid4(), "regra")).status_code == 404
    lista = await a.cliente.get(f"/admin/lojas/{uuid4()}/regras-equipe", headers=a.cookie_admin)
    assert lista.status_code == 404
