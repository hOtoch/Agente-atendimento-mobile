"""Curadoria do eval: hash do caso, `curadoria.json`, arquivados fora e o comando `aplicar`.

Os testes usam pastas temporarias (a pasta real de casos nunca e gravada): os casos ficam em
`<tmp>/casos/` e o `curadoria.json` em `<tmp>/curadoria.json`, como no repositorio.
"""

from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path
from typing import Any

import pytest

from evals.passo.caso import carregar_caso, carregar_casos, hash_do_caso
from evals.passo.curadoria import ARQUIVO_CURADORIA, main, situacoes_curadoria

from ._apoio import caso_basico


def _dados(id: str = "caso_a", **extra: Any) -> dict[str, Any]:
    return {
        "id": id,
        "titulo": f"Caso {id}",
        "origem": "teste:curadoria#1",
        "gravidade": "critico",
        "historico": [],
        "estado": {},
        "entrada": ["oi"],
        "rubrica": [{"id": "tom", "descricao": "Tom cordial."}],
        "roteiro_fake": [{"texto": "Oi! Qual iPhone você procura?"}],
    } | extra


def _gravar(pasta: Path, dados: dict[str, Any]) -> Path:
    pasta.mkdir(parents=True, exist_ok=True)
    arquivo = pasta / f"{dados['id']}.json"
    arquivo.write_text(json.dumps(dados, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return arquivo


@pytest.fixture
def pasta(tmp_path: Path) -> Path:
    """`<tmp>/casos` com tres casos; o `curadoria.json` vive em `<tmp>`."""
    casos = tmp_path / "casos"
    for id in ("caso_a", "caso_b", "caso_c"):
        _gravar(casos, _dados(id))
    return casos


def _curadoria(pasta: Path) -> dict[str, Any]:
    return json.loads((pasta.parent / ARQUIVO_CURADORIA).read_text(encoding="utf-8"))


def _exportar(pasta: Path, casos: list[dict[str, Any]], **extra: Any) -> Path:
    corpo = {
        "versao": 1,
        "exportado_em": "2026-12-15T10:00:00-03:00",
        "rodada": {"id": "r1", "concluida_em": "2026-12-15T09:00:00-03:00", "modelos": {}},
        "concordancia": {"concordo": 276, "discordo": 24, "taxa": "0.92"},
        "casos": casos,
    } | extra
    arquivo = pasta.parent / "export.json"
    arquivo.write_text(json.dumps(corpo, ensure_ascii=False), encoding="utf-8")
    return arquivo


def _decisao(id: str, situacao: str, **extra: Any) -> dict[str, Any]:
    return {
        "id": id,
        "hash": "sha256:x",
        "situacao": situacao,
        "gravidade": "critico",
        "rubrica": None,
        "comentario": None,
        "discordancias": [],
    } | extra


def _bytes_dos_casos(pasta: Path) -> dict[str, bytes]:
    return {p.name: p.read_bytes() for p in sorted(pasta.glob("*.json"))}


# --- hash -----------------------------------------------------------------------------------------


def test_hash_tem_o_prefixo_e_e_estavel() -> None:
    h = hash_do_caso(caso_basico())
    assert h.startswith("sha256:") and len(h) == len("sha256:") + 64
    assert h == hash_do_caso(caso_basico())


def test_hash_muda_com_rubrica() -> None:
    base = _dados()
    nova = deepcopy(base)
    nova["rubrica"][0]["descricao"] = "Tom cordial e direto."
    assert hash_do_caso(carregar_caso(base)) != hash_do_caso(carregar_caso(nova))


def test_hash_muda_com_gravidade() -> None:
    nova = _dados(gravidade="desejavel")
    assert hash_do_caso(carregar_caso(_dados())) != hash_do_caso(carregar_caso(nova))


def test_hash_nao_muda_com_a_formatacao_do_json() -> None:
    compacto = json.dumps(_dados(), separators=(",", ":"))
    invertido = json.dumps(dict(reversed(list(_dados().items()))), indent=8)
    a = hash_do_caso(carregar_caso(json.loads(compacto)))
    b = hash_do_caso(carregar_caso(json.loads(invertido)))
    assert a == b


# --- carregar_casos e situacoes -------------------------------------------------------------------


def test_carregar_casos_sem_curadoria_carrega_tudo(pasta: Path) -> None:
    assert [c.id for c in carregar_casos(pasta)] == ["caso_a", "caso_b", "caso_c"]


def test_carregar_casos_sem_arquivados(pasta: Path) -> None:
    (pasta.parent / ARQUIVO_CURADORIA).write_text(
        json.dumps(
            {"versao": 1, "casos": {"caso_b": {"situacao": "arquivado", "hash": "sha256:velho"}}}
        ),
        encoding="utf-8",
    )
    # arquivar e por id: o hash antigo nao traz o caso de volta
    assert [c.id for c in carregar_casos(pasta)] == ["caso_a", "caso_c"]
    assert [c.id for c in carregar_casos(pasta, incluir_arquivados=True)] == [
        "caso_a",
        "caso_b",
        "caso_c",
    ]


def test_curadoria_de_versao_desconhecida_e_erro(pasta: Path) -> None:
    (pasta.parent / ARQUIVO_CURADORIA).write_text(json.dumps({"versao": 2}), encoding="utf-8")
    with pytest.raises(Exception, match="versao"):
        carregar_casos(pasta)


def test_situacoes_curadoria(pasta: Path) -> None:
    casos = carregar_casos(pasta)
    por_id = {c.id: c for c in casos}
    (pasta.parent / ARQUIVO_CURADORIA).write_text(
        json.dumps(
            {
                "versao": 1,
                "casos": {
                    "caso_a": {"situacao": "aprovado", "hash": hash_do_caso(por_id["caso_a"])},
                    "caso_b": {"situacao": "aprovado", "hash": "sha256:de-outra-versao"},
                    "caso_c": {"situacao": "ajustar", "hash": hash_do_caso(por_id["caso_c"])},
                },
            }
        ),
        encoding="utf-8",
    )
    assert situacoes_curadoria(casos, pasta) == {
        "caso_a": "aprovado",
        "caso_b": "pendente_mudou",
        "caso_c": "ajustar",
    }


def test_situacoes_sem_curadoria_tudo_pendente(pasta: Path) -> None:
    assert set(situacoes_curadoria(carregar_casos(pasta), pasta).values()) == {"pendente"}


# --- aplicar --------------------------------------------------------------------------------------


def test_aplicar_reescreve_rubrica_e_gravidade(
    pasta: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    nova = [
        {"id": "tom", "descricao": "Tom direto."},
        {"id": "preco", "descricao": "Cita o preço."},
    ]
    export = _exportar(
        pasta,
        [
            _decisao("caso_a", "ajustar", gravidade="desejavel", rubrica=nova),
            _decisao("caso_b", "aprovado"),
        ],
    )
    antes_b = (pasta / "caso_b.json").read_bytes()
    antes_c = (pasta / "caso_c.json").read_bytes()

    assert main(["aplicar", str(export)], pasta_casos=pasta) == 0

    escrito = json.loads((pasta / "caso_a.json").read_text(encoding="utf-8"))
    assert escrito["gravidade"] == "desejavel" and escrito["rubrica"] == nova
    # mantem a formatacao: 2 espacos, acentos crus e quebra de linha no fim
    texto = (pasta / "caso_a.json").read_text(encoding="utf-8")
    assert texto == json.dumps(escrito, indent=2, ensure_ascii=False) + "\n"
    assert "Cita o preço." in texto
    assert (pasta / "caso_b.json").read_bytes() == antes_b
    assert (pasta / "caso_c.json").read_bytes() == antes_c

    por_id = {c.id: c for c in carregar_casos(pasta)}
    cur = _curadoria(pasta)
    assert cur["versao"] == 1
    # editado: fica ajustar, com o hash do caso depois da edicao
    assert cur["casos"]["caso_a"] == {"situacao": "ajustar", "hash": hash_do_caso(por_id["caso_a"])}
    # aprovado sem edicao: aprovado com o hash do caso
    assert cur["casos"]["caso_b"] == {
        "situacao": "aprovado",
        "hash": hash_do_caso(por_id["caso_b"]),
    }
    assert "caso_c" not in cur["casos"]
    assert cur["concordancia"] == {"concordo": 276, "discordo": 24, "taxa": "0.92"}
    assert "caso_a" in capsys.readouterr().out


def test_aplicar_aprovado_com_edicao_vira_ajustar(pasta: Path) -> None:
    export = _exportar(pasta, [_decisao("caso_a", "aprovado", gravidade="desejavel")])
    assert main(["aplicar", str(export)], pasta_casos=pasta) == 0
    assert _curadoria(pasta)["casos"]["caso_a"]["situacao"] == "ajustar"


def test_aplicar_arquivado_grava_e_tira_do_eval(pasta: Path) -> None:
    export = _exportar(pasta, [_decisao("caso_c", "arquivado")])
    assert main(["aplicar", str(export)], pasta_casos=pasta) == 0
    assert _curadoria(pasta)["casos"]["caso_c"]["situacao"] == "arquivado"
    assert [c.id for c in carregar_casos(pasta)] == ["caso_a", "caso_b"]
    assert (pasta / "caso_c.json").exists()


def test_aplicar_pendente_nao_grava(pasta: Path) -> None:
    export = _exportar(pasta, [_decisao("caso_a", "pendente")])
    assert main(["aplicar", str(export)], pasta_casos=pasta) == 0
    assert "caso_a" not in _curadoria(pasta)["casos"]


def test_aplicar_mantem_o_que_ja_estava_na_curadoria(pasta: Path) -> None:
    (pasta.parent / ARQUIVO_CURADORIA).write_text(
        json.dumps(
            {"versao": 1, "casos": {"caso_c": {"situacao": "arquivado", "hash": "sha256:a"}}}
        ),
        encoding="utf-8",
    )
    export = _exportar(pasta, [_decisao("caso_a", "aprovado")])
    assert main(["aplicar", str(export)], pasta_casos=pasta) == 0
    casos = _curadoria(pasta)["casos"]
    assert casos["caso_c"] == {"situacao": "arquivado", "hash": "sha256:a"}
    assert casos["caso_a"]["situacao"] == "aprovado"


def test_aplicar_id_desconhecido_sai_2(pasta: Path, capsys: pytest.CaptureFixture[str]) -> None:
    export = _exportar(
        pasta,
        [_decisao("caso_a", "ajustar", gravidade="desejavel"), _decisao("nao_existe", "aprovado")],
    )
    antes = _bytes_dos_casos(pasta)
    assert main(["aplicar", str(export)], pasta_casos=pasta) == 2
    assert "nao_existe" in capsys.readouterr().err
    assert _bytes_dos_casos(pasta) == antes  # nada foi escrito, nem o caso valido
    assert not (pasta.parent / ARQUIVO_CURADORIA).exists()


def test_aplicar_versao_errada_sai_2(pasta: Path) -> None:
    export = _exportar(pasta, [_decisao("caso_a", "aprovado", gravidade="desejavel")], versao=2)
    antes = _bytes_dos_casos(pasta)
    assert main(["aplicar", str(export)], pasta_casos=pasta) == 2
    assert _bytes_dos_casos(pasta) == antes
    assert not (pasta.parent / ARQUIVO_CURADORIA).exists()


def test_aplicar_arquivo_invalido_sai_2(pasta: Path) -> None:
    ruim = pasta.parent / "ruim.json"
    ruim.write_text("{ nao e json", encoding="utf-8")
    assert main(["aplicar", str(ruim)], pasta_casos=pasta) == 2
    assert main(["aplicar", str(pasta.parent / "nao_ha.json")], pasta_casos=pasta) == 2


def test_aplicar_rubrica_ou_gravidade_invalida_sai_2(pasta: Path) -> None:
    antes = _bytes_dos_casos(pasta)
    for ruim in (
        _decisao("caso_a", "ajustar", gravidade="meio_termo"),
        _decisao("caso_a", "ajustar", rubrica=[]),
        _decisao("caso_a", "ajustar", rubrica=[{"id": "x"}]),
        _decisao("caso_a", "talvez"),
    ):
        export = _exportar(pasta, [ruim])
        assert main(["aplicar", str(export)], pasta_casos=pasta) == 2
    assert _bytes_dos_casos(pasta) == antes


def test_simular_nao_escreve(pasta: Path, capsys: pytest.CaptureFixture[str]) -> None:
    export = _exportar(
        pasta,
        [_decisao("caso_a", "ajustar", gravidade="desejavel"), _decisao("caso_b", "aprovado")],
    )
    antes = _bytes_dos_casos(pasta)
    assert main(["aplicar", str(export), "--simular"], pasta_casos=pasta) == 0
    assert _bytes_dos_casos(pasta) == antes
    assert not (pasta.parent / ARQUIVO_CURADORIA).exists()
    assert "caso_a" in capsys.readouterr().out  # o resumo mostra o que faria


def test_aplicar_duas_vezes_e_idempotente(pasta: Path) -> None:
    export = _exportar(
        pasta,
        [_decisao("caso_a", "ajustar", gravidade="desejavel"), _decisao("caso_b", "aprovado")],
    )
    assert main(["aplicar", str(export)], pasta_casos=pasta) == 0
    primeira = (_bytes_dos_casos(pasta), _curadoria(pasta))
    assert main(["aplicar", str(export)], pasta_casos=pasta) == 0
    assert (_bytes_dos_casos(pasta), _curadoria(pasta)) == primeira


def test_a_pasta_real_de_casos_nao_tem_curadoria_ainda() -> None:
    """O `curadoria.json` real so nasce quando o dono aplicar um export: sem ele, tudo carrega."""
    from evals.passo.caso import PASTA_CASOS

    assert not (PASTA_CASOS.parent / ARQUIVO_CURADORIA).exists()
