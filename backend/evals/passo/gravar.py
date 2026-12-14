"""Gravador: transforma um turno de um caso antigo (roteiro ou cenario) num caso de passo.

Roda o roteiro falso ate antes do turno N, guarda o historico e o estado nesse ponto e grava o
turno N como `entrada` e `roteiro_fake`. Os criterios (`checagens`, `rubrica`) sao escritos a mao
depois; o gravador so deixa a gravidade (padrao: desejavel).

    python -m evals.passo.gravar --roteiro desconto_degraus --turno 3 [--cenario ID] [--saida DIR]

So modo falso (nao chama LLM, nao custa nada). Casos com executor proprio (rajada, comandos
`/reset`) nao sao gravaveis: a conversa deles nao e uma fala por turno.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from app.adapters.outbound.llm.fake import FakeLLM, RespostaRoteirizada, Roteiro
from app.application.agente.transcricao import serializar_mensagem
from app.application.canal import Canal
from app.application.llm import MensagemLLM
from evals.cenarios import CENARIOS, CONTROLES
from evals.conversa import Sessao
from evals.modelos import Cenario
from evals.passo.caso import (
    AmbientePasso,
    CasoPasso,
    ErroCaso,
    Gravidade,
    carregar_caso,
    caso_para_dict,
    resposta_para_dict,
)
from evals.roteiro_power import caso_por_id
from evals.roteiro_power.base import Caso
from evals.roteiros import ROTEIROS_FAKE


class ErroGravacao(Exception):
    """O caso antigo nao da para gravar (executor proprio, turno fora do intervalo...)."""


def _gravador(roteiro: Sequence[Roteiro], gravadas: list[RespostaRoteirizada]) -> FakeLLM:
    """`FakeLLM` que guarda, na ordem, a resposta ja resolvida de cada chamada (as que dependem
    do resultado das ferramentas saem como texto fixo)."""

    def envolver(item: Roteiro) -> Roteiro:
        def resposta(mensagens: list[MensagemLLM]) -> RespostaRoteirizada:
            r = item(mensagens) if callable(item) else item
            gravadas.append(r)
            return r

        return resposta

    return FakeLLM([envolver(item) for item in roteiro])


def _resolver(antigo: Caso | Cenario) -> tuple[str, str, str, Cenario, list[Roteiro], Canal]:
    """(prefixo, id, titulo, cenario, roteiro falso, canal)."""
    if isinstance(antigo, Caso):
        if antigo.executor is not None:
            raise ErroGravacao(
                f"o caso {antigo.id!r} tem executor proprio (rajada ou comandos): "
                "nao da para gravar um turno dele"
            )
        return (
            "roteiro",
            antigo.id,
            antigo.titulo,
            antigo.cenario,
            antigo.roteiro_fake(),
            (antigo.canais[0]),
        )
    if antigo.id not in ROTEIROS_FAKE:
        raise ErroGravacao(f"o cenario {antigo.id!r} nao tem roteiro falso")
    return (
        "cenario",
        antigo.id,
        antigo.titulo,
        antigo,
        list(ROTEIROS_FAKE[antigo.id]),
        Canal.WEBCHAT,
    )


async def gravar(
    caso_antigo: Caso | Cenario,
    ate_turno: int,
    *,
    saida: Path,
    gravidade: Gravidade = Gravidade.DESEJAVEL,
) -> Path:
    """Grava o turno `ate_turno` (1 = a primeira fala do cliente) e devolve o arquivo criado.
    `saida` e uma pasta (ou um arquivo `.json`)."""
    prefixo, id_antigo, titulo, cenario, roteiro, canal = _resolver(caso_antigo)
    falas = cenario.roteiro
    if not 1 <= ate_turno <= len(falas):
        raise ErroGravacao(
            f"turno {ate_turno} fora do intervalo: {id_antigo!r} tem {len(falas)} turno(s)"
        )
    gravadas: list[RespostaRoteirizada] = []
    sessao = await Sessao.abrir(
        _gravador(roteiro, gravadas), canal, perfil_loja=cenario.perfil_loja or None
    )
    try:
        for fala in falas[: ate_turno - 1]:
            await sessao.falar(fala)
        historico = await sessao.amb.transcricao.listar(sessao.conversa_id)
        estado = await sessao.estado()
        antes = len(gravadas)
        await sessao.falar(falas[ate_turno - 1])
    except Exception as exc:
        raise ErroGravacao(f"o roteiro falso quebrou antes do fim do turno: {exc!r}") from exc
    id_caso = f"{prefixo}_{id_antigo}_t{ate_turno}"
    dados: dict[str, Any] = caso_para_dict(
        CasoPasso(
            id=id_caso,
            titulo=f"{titulo} (turno {ate_turno})",
            origem=f"{prefixo}:{id_antigo}#{ate_turno}",
            gravidade=gravidade,
            ambiente=AmbientePasso(canal=canal, perfil_loja=dict(cenario.perfil_loja) or None),
            historico=tuple(serializar_mensagem(m) for m in historico),
            estado=estado.para_dict(),
            entrada=(falas[ate_turno - 1],),
            checagens=(),
            rubrica=(),
            roteiro_fake=tuple(resposta_para_dict(r) for r in gravadas[antes:]),
        )
    )
    dados = json.loads(json.dumps(dados, ensure_ascii=False))  # so o que o JSON guarda
    carregar_caso(dados)  # nunca grava um arquivo que o carregador recusaria
    arquivo = saida if saida.suffix == ".json" else saida / f"{id_caso}.json"
    arquivo.parent.mkdir(parents=True, exist_ok=True)
    arquivo.write_text(json.dumps(dados, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return arquivo


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="python -m evals.passo.gravar",
        description="Grava um turno de roteiro ou cenario antigo como caso de passo (modo falso).",
    )
    origem = p.add_mutually_exclusive_group(required=True)
    origem.add_argument("--roteiro", metavar="ID", help="id de um dos casos do roteiro da Power")
    origem.add_argument("--cenario", metavar="ID", help="id de um cenario do eval geral")
    p.add_argument("--turno", type=int, required=True, help="turno a gravar (1 = primeira fala)")
    p.add_argument("--gravidade", choices=[g.value for g in Gravidade], default="desejavel")
    p.add_argument("--saida", type=Path, default=None, help="pasta (padrao: evals/passo/casos)")
    return p


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    from evals.passo.caso import PASTA_CASOS

    try:
        if args.roteiro:
            try:
                antigo: Caso | Cenario = caso_por_id(args.roteiro)
            except KeyError:
                raise ErroGravacao(f"roteiro {args.roteiro!r} nao existe") from None
        else:
            achados = [c for c in (*CENARIOS, *CONTROLES) if c.id == args.cenario]
            if not achados:
                raise ErroGravacao(f"cenario {args.cenario!r} nao existe")
            antigo = achados[0]
        arquivo = asyncio.run(
            gravar(
                antigo,
                args.turno,
                saida=args.saida or PASTA_CASOS,
                gravidade=Gravidade(args.gravidade),
            )
        )
    except (ErroGravacao, ErroCaso) as erro:
        print(f"erro: {erro}", file=sys.stderr)
        return 2
    print(arquivo)
    return 0


if __name__ == "__main__":
    sys.exit(main())
