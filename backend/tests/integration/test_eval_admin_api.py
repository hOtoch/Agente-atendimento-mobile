"""API do admin da curadoria do eval (spec 036, EQ-241): app real, banco isolado, sessao real."""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID, uuid4

import pytest

from app.adapters.outbound.db.eval_curadoria import RepositorioEvalSql
from app.application.eval_curadoria import ItemEval
from app.domain.eval_curadoria import SituacaoRodada
from app.infra.dependencias import get_fila_eval
from app.infra.fila_eval import FilaEvalAposCommit
from app.main import app
from tests.integration.ambiente_apontamentos import Ambiente, ambiente  # noqa: F401

pytestmark = [pytest.mark.integration, pytest.mark.autenticacao_real]

HASH = "sha256:aaa"


class FilaFalsa:
    def __init__(self) -> None:
        self.enfileiradas: list[UUID] = []

    async def enfileirar(self, rodada_id: UUID) -> None:
        self.enfileiradas.append(rodada_id)


@pytest.fixture
async def fila(ambiente: Ambiente) -> AsyncIterator[FilaFalsa]:  # noqa: F811
    falsa = FilaFalsa()
    app.dependency_overrides[get_fila_eval] = lambda: FilaEvalAposCommit(falsa)
    yield falsa
    app.dependency_overrides.pop(get_fila_eval, None)


def _tentativa(numero: int = 1) -> dict:  # type: ignore[type-arg]
    return {
        "tentativa": numero,
        "erro": None,
        "nao_executado": False,
        "transcricao": {"texto": "Resposta da IA", "ferramentas": []},
        "checagens": [
            {"nome": "mencionou_preco", "aplicavel": True, "ok": True},
            {"nome": "nao_se_aplica", "aplicavel": False, "ok": True},
        ],
        "juiz": {
            "criterios": [
                {"id": "tom", "ok": True, "motivo": "Tom cordial"},
                {"id": "clareza", "ok": False, "motivo": "Confuso"},
            ]
        },
    }


def _item(item_id: str = "caso_a", tipo: str = "caso") -> ItemEval:
    return ItemEval(
        item_id=item_id,
        tipo=tipo,
        titulo=f"Titulo {item_id}",
        caso_hash="" if tipo == "fumaca" else HASH,
        gravidade="critico",
        situacao="reprovado",
        taxa=Decimal("0.667"),
        caso={"historico": [{"autor": "cliente", "texto": "Quanto custa?"}]},
        tentativas=[_tentativa(1), _tentativa(2)],
        aprovado=False,
    )


async def _semear(
    a: Ambiente,  # noqa: F811
    *,
    situacao: SituacaoRodada = SituacaoRodada.CONCLUIDA,
    itens: tuple[ItemEval, ...] = (),
    custo: str = "0.5",
) -> UUID:
    async with a.factory() as s:
        repo = RepositorioEvalSql(s)
        rodada = await repo.criar_rodada(a.admin, None)
        for item in itens:
            await repo.gravar_item(rodada.id, item)
        await repo.atualizar_rodada(
            rodada.id,
            situacao=situacao,
            custo_usd=Decimal(custo),
            total_itens=len(itens),
            itens_concluidos=len(itens),
            modelos={"agente": "m1", "juiz": "m2"},
            concluida_em=datetime.now(UTC),
        )
        await s.commit()
        return rodada.id


def _marcar_url(rodada: UUID, item: str = "caso_a") -> str:
    return f"/admin/eval/rodadas/{rodada}/itens/{item}/marcacoes"


def _m(alvo: str, alvo_id: str, concorda: bool, tentativa: int = 1, **extra: object) -> dict:  # type: ignore[type-arg]
    return {
        "tentativa": tentativa,
        "alvo": alvo,
        "alvo_id": alvo_id,
        "concorda": concorda,
        **extra,
    }


async def test_nao_admin_403_e_sem_sessao_401(ambiente: Ambiente) -> None:  # noqa: F811
    a = ambiente
    r, i = uuid4(), "caso_a"
    chamadas = [
        ("GET", "/admin/eval/rodadas", None),
        ("POST", "/admin/eval/rodadas", None),
        ("GET", f"/admin/eval/rodadas/{r}", None),
        ("GET", f"/admin/eval/rodadas/{r}/itens/{i}", None),
        ("PUT", _marcar_url(r), {"marcacoes": [_m("criterio", "tom", True)]}),
        (
            "PUT",
            f"/admin/eval/casos/{i}/decisao",
            {"caso_hash": HASH, "situacao": "aprovado", "gravidade": "critico"},
        ),
        ("GET", "/admin/eval/curadoria/exportar", None),
    ]
    for metodo, url, corpo in chamadas:
        da_loja = await a.cliente.request(metodo, url, json=corpo, headers=a.cookie_a)
        sem_login = await a.cliente.request(metodo, url, json=corpo)
        assert da_loja.status_code == 403, (metodo, url)
        assert sem_login.status_code == 401, (metodo, url)


async def test_pedir_rodada_enfileira_depois_do_commit(
    ambiente: Ambiente,  # noqa: F811
    fila: FilaFalsa,
) -> None:
    a = ambiente
    antes = (await a.cliente.get("/admin/eval/rodadas", headers=a.cookie_admin)).json()
    assert antes["pode_rodar"] is True and antes["motivo"] is None and antes["rodadas_hoje"] == 0

    r = await a.cliente.post("/admin/eval/rodadas", headers=a.cookie_admin)

    assert r.status_code == 202, r.text
    rodada = r.json()
    assert rodada["situacao"] == "na_fila" and rodada["disparada_por"] == str(a.admin)
    assert rodada["disparada_por_nome"] == "equipe@x.com"
    assert rodada["total_itens"] is None and rodada["custo_usd"] == "0.000000"
    assert fila.enfileiradas == [UUID(rodada["id"])]
    depois = (await a.cliente.get("/admin/eval/rodadas", headers=a.cookie_admin)).json()
    assert [x["id"] for x in depois["rodadas"]] == [rodada["id"]]
    assert depois["pode_rodar"] is False and depois["motivo"] == "em_andamento"
    assert depois["rodadas_hoje"] == 1


async def test_segunda_rodada_409(ambiente: Ambiente, fila: FilaFalsa) -> None:  # noqa: F811
    a = ambiente
    assert (await a.cliente.post("/admin/eval/rodadas", headers=a.cookie_admin)).status_code == 202

    r = await a.cliente.post("/admin/eval/rodadas", headers=a.cookie_admin)

    assert r.status_code == 409
    assert r.json()["detail"]["motivo"] == "em_andamento"
    assert len(fila.enfileiradas) == 1


async def test_dois_posts_simultaneos_uma_so_rodada(
    ambiente: Ambiente,  # noqa: F811
    fila: FilaFalsa,
) -> None:
    a = ambiente
    respostas = await asyncio.gather(
        a.cliente.post("/admin/eval/rodadas", headers=a.cookie_admin),
        a.cliente.post("/admin/eval/rodadas", headers=a.cookie_admin),
    )

    assert sorted(r.status_code for r in respostas) == [202, 409]
    assert len(fila.enfileiradas) == 1
    lista = (await a.cliente.get("/admin/eval/rodadas", headers=a.cookie_admin)).json()
    assert len(lista["rodadas"]) == 1


async def test_limite_diario_409(ambiente: Ambiente, fila: FilaFalsa) -> None:  # noqa: F811
    a = ambiente
    for _ in range(3):
        await _semear(a)
    lista = (await a.cliente.get("/admin/eval/rodadas", headers=a.cookie_admin)).json()
    assert lista["pode_rodar"] is False and lista["motivo"] == "limite_diario"
    assert lista["rodadas_hoje"] == 3

    r = await a.cliente.post("/admin/eval/rodadas", headers=a.cookie_admin)

    assert r.status_code == 409 and r.json()["detail"]["motivo"] == "limite_diario"
    assert fila.enfileiradas == []


async def test_rodada_que_falhou_sem_gastar_nao_conta_no_limite(
    ambiente: Ambiente,  # noqa: F811
    fila: FilaFalsa,
) -> None:
    a = ambiente
    for _ in range(3):
        await _semear(a, situacao=SituacaoRodada.FALHOU, custo="0")

    r = await a.cliente.post("/admin/eval/rodadas", headers=a.cookie_admin)

    assert r.status_code == 202, r.text


async def test_detalhe_da_rodada(ambiente: Ambiente) -> None:  # noqa: F811
    a = ambiente
    rodada = await _semear(a, itens=(_item("caso_a"), _item("fumaca_1", tipo="fumaca")))

    r = await a.cliente.get(f"/admin/eval/rodadas/{rodada}", headers=a.cookie_admin)

    assert r.status_code == 200, r.text
    corpo = r.json()
    assert corpo["rodada"]["id"] == str(rodada) and corpo["rodada"]["situacao"] == "concluida"
    assert corpo["rodada"]["modelos"] == {"agente": "m1", "juiz": "m2"}
    assert corpo["concordancia"] == {"concordo": 0, "discordo": 0, "taxa": None}
    [caso] = corpo["casos"]
    assert caso["item_id"] == "caso_a" and caso["situacao_curadoria"] == "pendente"
    assert caso["revisado"] is False and caso["situacao_eval"] == "reprovado"
    assert [f["item_id"] for f in corpo["fumaca"]] == ["fumaca_1"]
    # ultima rodada concluida: traz a prontidao
    assert corpo["prontidao"]["pronto"] is False
    assert {f["tipo"] for f in corpo["prontidao"]["faltas"]} >= {"caso_pendente"}


async def test_prontidao_so_na_ultima_rodada(ambiente: Ambiente) -> None:  # noqa: F811
    a = ambiente
    velha = await _semear(a, itens=(_item(),))
    await _semear(a, itens=(_item(),))

    corpo = (await a.cliente.get(f"/admin/eval/rodadas/{velha}", headers=a.cookie_admin)).json()

    assert corpo["prontidao"] is None


async def test_detalhe_do_item(ambiente: Ambiente) -> None:  # noqa: F811
    a = ambiente
    rodada = await _semear(a, itens=(_item("caso_a"), _item("fumaca_1", tipo="fumaca")))

    r = await a.cliente.get(f"/admin/eval/rodadas/{rodada}/itens/caso_a", headers=a.cookie_admin)

    assert r.status_code == 200, r.text
    corpo = r.json()
    assert corpo["item"]["caso"] == {"historico": [{"autor": "cliente", "texto": "Quanto custa?"}]}
    assert len(corpo["item"]["tentativas"]) == 2
    assert corpo["item"]["tentativas"][0]["juiz"]["criterios"][1]["motivo"] == "Confuso"
    assert corpo["item"]["caso_hash"] == HASH and corpo["item"]["tipo"] == "caso"
    assert corpo["marcacoes"] == [] and corpo["decisao"] is None
    assert corpo["situacao_curadoria"] == "pendente"

    fumaca = (
        await a.cliente.get(f"/admin/eval/rodadas/{rodada}/itens/fumaca_1", headers=a.cookie_admin)
    ).json()
    assert fumaca["decisao"] is None and fumaca["situacao_curadoria"] is None


async def test_404_de_rodada_e_item(ambiente: Ambiente) -> None:  # noqa: F811
    a = ambiente
    rodada = await _semear(a, itens=(_item(),))

    sem_rodada = await a.cliente.get(f"/admin/eval/rodadas/{uuid4()}", headers=a.cookie_admin)
    item = await a.cliente.get(
        f"/admin/eval/rodadas/{rodada}/itens/nao_existe", headers=a.cookie_admin
    )
    marcar_rodada = await a.cliente.put(
        _marcar_url(uuid4()),
        json={"marcacoes": [_m("criterio", "tom", True)]},
        headers=a.cookie_admin,
    )
    marcar_item = await a.cliente.put(
        _marcar_url(rodada, "nao_existe"),
        json={"marcacoes": [_m("criterio", "tom", True)]},
        headers=a.cookie_admin,
    )

    assert sem_rodada.status_code == 404
    assert sem_rodada.json()["detail"]["motivo"] == "rodada_nao_encontrada"
    assert item.status_code == 404 and item.json()["detail"]["motivo"] == "item_nao_encontrado"
    assert marcar_rodada.status_code == 404
    assert marcar_rodada.json()["detail"]["motivo"] == "rodada_nao_encontrada"
    assert marcar_item.status_code == 404
    assert marcar_item.json()["detail"]["motivo"] == "item_nao_encontrado"


async def test_marcacao_recalcula(ambiente: Ambiente) -> None:  # noqa: F811
    a = ambiente
    rodada = await _semear(a, itens=(_item("caso_a"), _item("caso_b")))

    r = await a.cliente.put(
        _marcar_url(rodada),
        json={
            "marcacoes": [
                _m("criterio", "tom", True),
                _m("criterio", "clareza", False, comentario="  o juiz errou  "),
                _m("checagem", "mencionou_preco", False),
            ]
        },
        headers=a.cookie_admin,
    )

    assert r.status_code == 200, r.text
    assert r.json() == {
        "caso": {"concordo": 1, "discordo": 1, "taxa": "0.50"},
        "rodada": {"concordo": 1, "discordo": 1, "taxa": "0.50"},
    }
    outro = await a.cliente.put(
        _marcar_url(rodada, "caso_b"),
        json={"marcacoes": [_m("criterio", "tom", True), _m("criterio", "clareza", True)]},
        headers=a.cookie_admin,
    )
    assert outro.json() == {
        "caso": {"concordo": 2, "discordo": 0, "taxa": "1.00"},
        "rodada": {"concordo": 3, "discordo": 1, "taxa": "0.75"},
    }
    detalhe = (
        await a.cliente.get(f"/admin/eval/rodadas/{rodada}/itens/caso_a", headers=a.cookie_admin)
    ).json()
    assert len(detalhe["marcacoes"]) == 3
    discordo = next(m for m in detalhe["marcacoes"] if m["alvo_id"] == "clareza")
    assert discordo["concorda"] is False and discordo["comentario"] == "o juiz errou"
    assert discordo["admin_id"] == str(a.admin) and discordo["admin_nome"] == "equipe@x.com"
    lista = (await a.cliente.get(f"/admin/eval/rodadas/{rodada}", headers=a.cookie_admin)).json()
    assert lista["concordancia"] == {"concordo": 3, "discordo": 1, "taxa": "0.75"}
    linha = next(c for c in lista["casos"] if c["item_id"] == "caso_a")
    assert linha["concordancia"] == {"concordo": 1, "discordo": 1, "taxa": "0.50"}


async def test_mesma_marcacao_repetida_e_upsert(ambiente: Ambiente) -> None:  # noqa: F811
    a = ambiente
    rodada = await _semear(a, itens=(_item(),))
    corpo = {"marcacoes": [_m("criterio", "tom", True)]}

    await a.cliente.put(_marcar_url(rodada), json=corpo, headers=a.cookie_admin)
    segunda = await a.cliente.put(_marcar_url(rodada), json=corpo, headers=a.cookie_admin)
    virou = await a.cliente.put(
        _marcar_url(rodada),
        json={"marcacoes": [_m("criterio", "tom", False, comentario="mudei")]},
        headers=a.cookie_admin,
    )

    assert segunda.json()["caso"] == {"concordo": 1, "discordo": 0, "taxa": "1.00"}
    assert virou.json()["caso"] == {"concordo": 0, "discordo": 1, "taxa": "0.00"}
    detalhe = (
        await a.cliente.get(f"/admin/eval/rodadas/{rodada}/itens/caso_a", headers=a.cookie_admin)
    ).json()
    assert len(detalhe["marcacoes"]) == 1


async def test_marcacao_na_fumaca_422(ambiente: Ambiente) -> None:  # noqa: F811
    a = ambiente
    rodada = await _semear(a, itens=(_item("fumaca_1", tipo="fumaca"),))

    r = await a.cliente.put(
        _marcar_url(rodada, "fumaca_1"),
        json={"marcacoes": [_m("criterio", "tom", True)]},
        headers=a.cookie_admin,
    )

    assert r.status_code == 422 and r.json()["detail"]["motivo"] == "fumaca"


async def test_marcacao_de_tentativa_ou_alvo_inexistente_422(
    ambiente: Ambiente,  # noqa: F811
) -> None:
    a = ambiente
    rodada = await _semear(a, itens=(_item(),))

    tentativa = await a.cliente.put(
        _marcar_url(rodada),
        json={"marcacoes": [_m("criterio", "tom", True, tentativa=9)]},
        headers=a.cookie_admin,
    )
    alvo = await a.cliente.put(
        _marcar_url(rodada),
        json={"marcacoes": [_m("criterio", "inventado", True)]},
        headers=a.cookie_admin,
    )
    vazio = await a.cliente.put(_marcar_url(rodada), json={"marcacoes": []}, headers=a.cookie_admin)

    assert tentativa.status_code == 422
    assert tentativa.json()["detail"]["motivo"] == "tentativa_inexistente"
    assert alvo.status_code == 422 and alvo.json()["detail"]["motivo"] == "alvo_inexistente"
    assert vazio.status_code == 422
    detalhe = (
        await a.cliente.get(f"/admin/eval/rodadas/{rodada}/itens/caso_a", headers=a.cookie_admin)
    ).json()
    assert detalhe["marcacoes"] == []  # nada foi gravado


async def test_decisao_ajustar(ambiente: Ambiente) -> None:  # noqa: F811
    a = ambiente
    rodada = await _semear(a, itens=(_item(),))
    corpo = {
        "caso_hash": HASH,
        "situacao": "ajustar",
        "gravidade": "desejavel",
        "rubrica": [
            {"id": "tom", "descricao": "  Seja cordial  "},
            {"id": "novo", "descricao": "Pergunte a cidade"},
        ],
        "comentario": "rubrica antiga vaga",
    }

    r = await a.cliente.put("/admin/eval/casos/caso_a/decisao", json=corpo, headers=a.cookie_admin)

    assert r.status_code == 200, r.text
    assert r.json()["rubrica"][0] == {"id": "tom", "descricao": "Seja cordial"}
    assert r.json()["situacao"] == "ajustar" and r.json()["gravidade"] == "desejavel"
    detalhe = (
        await a.cliente.get(f"/admin/eval/rodadas/{rodada}/itens/caso_a", headers=a.cookie_admin)
    ).json()
    assert detalhe["situacao_curadoria"] == "ajustar"
    assert detalhe["decisao"]["comentario"] == "rubrica antiga vaga"
    # mudou o hash: a decisao vira "pendente, mudou"
    await a.cliente.put(
        "/admin/eval/casos/caso_a/decisao",
        json={**corpo, "caso_hash": "sha256:outro", "rubrica": None},
        headers=a.cookie_admin,
    )
    depois = (
        await a.cliente.get(f"/admin/eval/rodadas/{rodada}/itens/caso_a", headers=a.cookie_admin)
    ).json()
    assert depois["situacao_curadoria"] == "pendente_mudou"
    assert depois["decisao"]["rubrica"] is None


async def test_decisao_invalida_422(ambiente: Ambiente) -> None:  # noqa: F811
    a = ambiente
    base = {"caso_hash": HASH, "situacao": "ajustar", "gravidade": "critico"}
    url = "/admin/eval/casos/caso_a/decisao"

    vazia = await a.cliente.put(url, json={**base, "rubrica": []}, headers=a.cookie_admin)
    repetido = await a.cliente.put(
        url,
        json={**base, "rubrica": [{"id": "x", "descricao": "a"}, {"id": "x", "descricao": "b"}]},
        headers=a.cookie_admin,
    )
    sem_descricao = await a.cliente.put(
        url, json={**base, "rubrica": [{"id": "x", "descricao": " "}]}, headers=a.cookie_admin
    )
    sem_hash = await a.cliente.put(url, json={**base, "caso_hash": " "}, headers=a.cookie_admin)
    situacao_ruim = await a.cliente.put(
        url, json={**base, "situacao": "talvez"}, headers=a.cookie_admin
    )

    assert vazia.status_code == 422 and vazia.json()["detail"]["motivo"] == "rubrica_vazia"
    assert repetido.json()["detail"]["motivo"] == "id_repetido"
    assert sem_descricao.json()["detail"]["motivo"] == "criterio_sem_descricao"
    assert sem_hash.status_code == 422 and sem_hash.json()["detail"]["motivo"] == "hash_vazio"
    assert situacao_ruim.status_code == 422


async def test_exportar_formato_v1_com_rubrica_e_discordancia(
    ambiente: Ambiente,  # noqa: F811
) -> None:
    a = ambiente
    rodada = await _semear(a, itens=(_item("caso_a"), _item("caso_b"), _item("fumaca_1", "fumaca")))
    await a.cliente.put(
        _marcar_url(rodada),
        json={
            "marcacoes": [
                _m("criterio", "tom", True),
                _m("criterio", "clareza", False, comentario="juiz exigiu demais"),
                _m("checagem", "mencionou_preco", False, comentario="checagem fraca"),
            ]
        },
        headers=a.cookie_admin,
    )
    await a.cliente.put(
        "/admin/eval/casos/caso_a/decisao",
        json={
            "caso_hash": HASH,
            "situacao": "ajustar",
            "gravidade": "desejavel",
            "rubrica": [{"id": "clareza", "descricao": "Seja claro e curto"}],
            "comentario": "reescrever",
        },
        headers=a.cookie_admin,
    )

    r = await a.cliente.get("/admin/eval/curadoria/exportar", headers=a.cookie_admin)

    assert r.status_code == 200, r.text
    dia = datetime.now(UTC).astimezone().strftime("%Y-%m")
    disposicao = r.headers["content-disposition"]
    assert disposicao.startswith("attachment;") and f"curadoria-{dia}" in disposicao
    assert disposicao.endswith('.json"')
    arquivo = json.loads(r.content)
    assert arquivo["versao"] == 1 and arquivo["exportado_em"]
    assert arquivo["rodada"]["id"] == str(rodada)
    assert arquivo["rodada"]["modelos"] == {"agente": "m1", "juiz": "m2"}
    assert arquivo["concordancia"] == {"concordo": 1, "discordo": 1, "taxa": "0.50"}
    por_id = {c["id"]: c for c in arquivo["casos"]}
    assert set(por_id) == {"caso_a", "caso_b"}  # a fumaca nao entra
    caso_a = por_id["caso_a"]
    assert caso_a["situacao"] == "ajustar" and caso_a["gravidade"] == "desejavel"
    assert caso_a["hash"] == HASH and caso_a["comentario"] == "reescrever"
    assert caso_a["rubrica"] == [{"id": "clareza", "descricao": "Seja claro e curto"}]
    assert {(d["alvo"], d["alvo_id"]) for d in caso_a["discordancias"]} == {
        ("criterio", "clareza"),
        ("checagem", "mencionou_preco"),
    }
    assert por_id["caso_b"]["situacao"] == "pendente" and por_id["caso_b"]["rubrica"] is None


async def test_exportar_sem_rodada(ambiente: Ambiente) -> None:  # noqa: F811
    a = ambiente

    r = await a.cliente.get("/admin/eval/curadoria/exportar", headers=a.cookie_admin)

    assert r.status_code == 200
    assert r.json()["rodada"] is None and r.json()["casos"] == []
