"""Curadoria dos casos de passo: o `curadoria.json` do repositorio e o comando `aplicar`.

A curadoria acontece na tela do admin (`/eval`) e volta ao repositorio por um arquivo exportado.
`python -m evals.passo.curadoria aplicar <arquivo> [--simular]` aplica esse arquivo:

- reescreve `gravidade` e `rubrica` nos JSONs dos casos que o admin ajustou (mesma formatacao);
- grava `evals/passo/curadoria.json` com a situacao e o hash de cada caso decidido.

O `curadoria.json` (versao 1) fica ao lado da pasta `casos/`:

    {"versao": 1,
     "concordancia": {"concordo": 276, "discordo": 24, "taxa": "0.92"},
     "casos": {"<id>": {"situacao": "aprovado|ajustar|arquivado", "hash": "sha256:..."}}}

`carregar_casos` deixa de fora os `arquivado` (por id). Um caso `aprovado` cujo hash nao bate com o
do caso de hoje voltou a ser `pendente_mudou`: alguem mexeu nele depois da curadoria.
Caso `pendente` no arquivo exportado (sem decisao do admin) nao e gravado.

Codigos de saida do comando: 0 ok, 2 arquivo invalido, versao errada ou id desconhecido (nada e
escrito).
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from evals.passo.caso import (
    PASTA_CASOS,
    CasoPasso,
    ErroCaso,
    Gravidade,
    carregar_caso,
    hash_do_caso,
)

__all__ = [
    "ARQUIVO_CURADORIA",
    "VERSAO",
    "aplicar",
    "ids_arquivados",
    "ler_curadoria",
    "main",
    "situacoes_curadoria",
]

ARQUIVO_CURADORIA = "curadoria.json"
VERSAO = 1
SITUACOES_GRAVADAS = ("aprovado", "ajustar", "arquivado")
SITUACOES_EXPORTADAS = (*SITUACOES_GRAVADAS, "pendente")


def ler_curadoria(pasta_mae: Path) -> dict[str, Any] | None:
    """O `curadoria.json` da pasta (ao lado de `casos/`); `None` se nao existe. `ErroCaso` se
    estiver quebrado ou for de outra versao."""
    arquivo = pasta_mae / ARQUIVO_CURADORIA
    if not arquivo.exists():
        return None
    try:
        dados = json.loads(arquivo.read_text(encoding="utf-8"))
    except ValueError as exc:
        raise ErroCaso("(json)", f"JSON invalido: {exc}", ARQUIVO_CURADORIA) from exc
    if not isinstance(dados, dict) or dados.get("versao") != VERSAO:
        achada = dados.get("versao") if isinstance(dados, dict) else dados
        raise ErroCaso("versao", f"esperada a versao {VERSAO}, veio {achada!r}", ARQUIVO_CURADORIA)
    casos = dados.get("casos", {})
    if not isinstance(casos, dict):
        raise ErroCaso("casos", "esperado um objeto {id: {situacao, hash}}", ARQUIVO_CURADORIA)
    for id_, decisao in casos.items():
        if (
            not isinstance(decisao, dict)
            or decisao.get("situacao") not in SITUACOES_GRAVADAS
            or not isinstance(decisao.get("hash"), str)
        ):
            raise ErroCaso(
                f"casos.{id_}",
                f"esperado {{situacao: {'|'.join(SITUACOES_GRAVADAS)}, hash}}",
                ARQUIVO_CURADORIA,
            )
    return {"versao": VERSAO, "casos": casos, "concordancia": dados.get("concordancia")}


def ids_arquivados(pasta_mae: Path) -> frozenset[str]:
    """Ids dos casos arquivados; vazio sem `curadoria.json`."""
    dados = ler_curadoria(pasta_mae)
    if dados is None:
        return frozenset()
    return frozenset(i for i, d in dados["casos"].items() if d["situacao"] == "arquivado")


def situacoes_curadoria(casos: Sequence[CasoPasso], pasta: Path = PASTA_CASOS) -> dict[str, str]:
    """A situacao de curadoria de cada caso: `aprovado`, `ajustar`, `arquivado`, `pendente` (sem
    decisao gravada) ou `pendente_mudou` (decidido, mas o caso mudou depois: o hash nao bate)."""
    dados = ler_curadoria(pasta.parent)
    gravadas: Mapping[str, Any] = {} if dados is None else dados["casos"]
    saida: dict[str, str] = {}
    for caso in casos:
        decisao = gravadas.get(caso.id)
        if decisao is None:
            saida[caso.id] = "pendente"
        elif decisao["situacao"] == "arquivado":
            saida[caso.id] = "arquivado"
        elif decisao["hash"] != hash_do_caso(caso):
            saida[caso.id] = "pendente_mudou"
        else:
            saida[caso.id] = decisao["situacao"]
    return saida


# --- aplicar --------------------------------------------------------------------------------------


class ErroAplicar(ValueError):
    """O arquivo exportado nao pode ser aplicado (nada e escrito)."""


@dataclass(frozen=True, slots=True)
class _Decisao:
    id: str
    situacao: str
    hash_exportado: str | None
    gravidade: str | None
    rubrica: list[dict[str, str]] | None


def _json_de_arquivo(arquivo: Path) -> Any:
    try:
        return json.loads(arquivo.read_text(encoding="utf-8"))
    except OSError as exc:
        raise ErroAplicar(f"nao consegui ler {arquivo}: {exc.strerror or exc}") from exc
    except ValueError as exc:
        raise ErroAplicar(f"{arquivo}: JSON invalido ({exc})") from exc


def _rubrica_do_export(valor: Any, id_caso: str) -> list[dict[str, str]] | None:
    if valor is None:
        return None
    if not isinstance(valor, list) or not valor:
        raise ErroAplicar(f"{id_caso}: a rubrica precisa de ao menos um criterio (ou null)")
    saida: list[dict[str, str]] = []
    for i, c in enumerate(valor):
        if (
            not isinstance(c, dict)
            or not isinstance(c.get("id"), str)
            or not isinstance(c.get("descricao"), str)
            or not c["id"].strip()
            or not c["descricao"].strip()
        ):
            raise ErroAplicar(f"{id_caso}: rubrica[{i}] precisa de id e descricao (texto)")
        saida.append({"id": c["id"], "descricao": c["descricao"]})
    ids = [c["id"] for c in saida]
    if len(set(ids)) != len(ids):
        raise ErroAplicar(f"{id_caso}: ids repetidos na rubrica")
    return saida


def _decisoes_do_export(dados: Any) -> tuple[list[_Decisao], Any]:
    if not isinstance(dados, dict) or dados.get("versao") != VERSAO:
        achada = dados.get("versao") if isinstance(dados, dict) else dados
        raise ErroAplicar(f"versao do arquivo nao suportada: {achada!r} (esperada {VERSAO})")
    itens = dados.get("casos")
    if not isinstance(itens, list):
        raise ErroAplicar("o arquivo precisa de uma lista em 'casos'")
    decisoes: list[_Decisao] = []
    vistos: set[str] = set()
    for i, item in enumerate(itens):
        if not isinstance(item, dict) or not isinstance(item.get("id"), str):
            raise ErroAplicar(f"casos[{i}]: precisa de um objeto com 'id'")
        id_ = item["id"]
        if id_ in vistos:
            raise ErroAplicar(f"{id_}: caso repetido no arquivo")
        vistos.add(id_)
        situacao = item.get("situacao")
        if situacao not in SITUACOES_EXPORTADAS:
            aceitas = ", ".join(SITUACOES_EXPORTADAS)
            raise ErroAplicar(f"{id_}: situacao invalida {situacao!r} (aceitas: {aceitas})")
        gravidade = item.get("gravidade")
        if gravidade is not None and gravidade not in {g.value for g in Gravidade}:
            raise ErroAplicar(f"{id_}: gravidade invalida {gravidade!r}")
        hash_exportado = item.get("hash")
        decisoes.append(
            _Decisao(
                id_,
                situacao,
                hash_exportado if isinstance(hash_exportado, str) else None,
                gravidade,
                _rubrica_do_export(item.get("rubrica"), id_),
            )
        )
    return decisoes, dados.get("concordancia")


def _arquivos_dos_casos(pasta: Path) -> dict[str, tuple[Path, dict[str, Any]]]:
    """`{id: (arquivo, json)}` de todos os casos da pasta, arquivados inclusive."""
    saida: dict[str, tuple[Path, dict[str, Any]]] = {}
    for arquivo in sorted(pasta.glob("*.json")):
        try:
            dados = json.loads(arquivo.read_text(encoding="utf-8"))
            caso = carregar_caso(dados)
        except (ValueError, ErroCaso) as exc:
            raise ErroAplicar(f"{arquivo.name}: caso invalido ({exc})") from exc
        saida[caso.id] = (arquivo, dados)
    return saida


def _texto_json(dados: Mapping[str, Any]) -> str:
    """A formatacao dos casos: 2 espacos, acentos crus, quebra de linha no fim."""
    return json.dumps(dados, indent=2, ensure_ascii=False) + "\n"


def aplicar(
    arquivo: Path,
    *,
    pasta_casos: Path = PASTA_CASOS,
    simular: bool = False,
    saida: Any = None,
    erro: Any = None,
) -> int:
    """Aplica o arquivo exportado (ver o modulo). Devolve o codigo de saida."""
    out = saida or sys.stdout
    err = erro or sys.stderr
    try:
        decisoes, concordancia = _decisoes_do_export(_json_de_arquivo(arquivo))
        casos = _arquivos_dos_casos(pasta_casos)
        desconhecidos = [d.id for d in decisoes if d.id not in casos]
        if desconhecidos:
            raise ErroAplicar("caso(s) desconhecido(s): " + ", ".join(desconhecidos))
        existente = ler_curadoria(pasta_casos.parent)
    except (ErroAplicar, ErroCaso) as exc:
        print(f"erro: {exc}", file=err)
        return 2

    gravadas: dict[str, dict[str, str]] = {} if existente is None else dict(existente["casos"])
    reescritos: dict[Path, str] = {}
    linhas: list[str] = []
    avisos: list[str] = []
    for d in decisoes:
        if d.situacao == "pendente":
            linhas.append(f"  {d.id}: sem decisão (pendente), nada gravado")
            continue
        caminho, dados = casos[d.id]
        antes = carregar_caso(dados)
        novos = dict(dados)
        mudou: list[str] = []
        if d.situacao != "arquivado":
            if d.gravidade is not None and d.gravidade != dados["gravidade"]:
                novos["gravidade"] = d.gravidade
                mudou.append(f"gravidade {dados['gravidade']} -> {d.gravidade}")
            if d.rubrica is not None and d.rubrica != dados.get("rubrica", []):
                novos["rubrica"] = d.rubrica
                mudou.append("rubrica")
        try:
            depois = carregar_caso(novos) if mudou else antes
        except ErroCaso as exc:
            print(f"erro: {d.id}: o caso editado ficou invalido ({exc})", file=err)
            return 2
        if d.hash_exportado is not None and d.hash_exportado != hash_do_caso(antes):
            avisos.append(f"{d.id}: o caso mudou depois da exportação (hash diferente)")
        situacao = "ajustar" if mudou and d.situacao == "aprovado" else d.situacao
        gravadas[d.id] = {"situacao": situacao, "hash": hash_do_caso(depois)}
        if mudou:
            reescritos[caminho] = _texto_json(novos)
        detalhe = f" ({'; '.join(mudou)})" if mudou else ""
        linhas.append(f"  {d.id}: {situacao}{detalhe}")

    curadoria = {
        "versao": VERSAO,
        "concordancia": (
            concordancia
            if concordancia is not None
            else (None if existente is None else existente["concordancia"])
        ),
        "casos": dict(sorted(gravadas.items())),
    }
    prefixo = "(simulação, nada foi escrito) " if simular else ""
    print(f"{prefixo}Curadoria aplicada: {len(reescritos)} caso(s) reescrito(s).", file=out)
    for linha in linhas:
        print(linha, file=out)
    for aviso in avisos:
        print(f"aviso: {aviso}", file=err)
    if not simular:
        for caminho, texto in reescritos.items():
            caminho.write_text(texto, encoding="utf-8")
        (pasta_casos.parent / ARQUIVO_CURADORIA).write_text(
            _texto_json(curadoria), encoding="utf-8"
        )
    return 0


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="python -m evals.passo.curadoria", description="Curadoria dos casos de passo."
    )
    sub = p.add_subparsers(dest="comando", required=True)
    a = sub.add_parser("aplicar", help="aplica o arquivo exportado pela tela /eval")
    a.add_argument("arquivo", type=Path, help="o curadoria-AAAA-MM-DD.json baixado da tela")
    a.add_argument("--simular", action="store_true", help="mostra o que faria, sem escrever")
    return p


def main(argv: Sequence[str] | None = None, *, pasta_casos: Path = PASTA_CASOS) -> int:
    try:
        args = _parser().parse_args(argv)
    except SystemExit as exc:
        return int(exc.code) if isinstance(exc.code, int) else 2
    return aplicar(args.arquivo, pasta_casos=pasta_casos, simular=args.simular)


if __name__ == "__main__":
    raise SystemExit(main())
