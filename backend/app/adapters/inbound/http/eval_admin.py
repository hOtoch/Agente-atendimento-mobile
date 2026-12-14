"""Rotas do admin geral para a curadoria do eval da IA (spec 036): rodar, ver, marcar, decidir.

Erros de dominio viram `{"detail": {"motivo", "mensagem"}}`: 404 (rodada ou item), 409 (rodada
recusada: ja ha uma em andamento ou o limite do dia) e 422 (marcacao ou decisao invalida).
"""

from __future__ import annotations

import json
from typing import Annotated, Any, NoReturn
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.inbound.http import schemas_eval as s
from app.application.auth.modelos import SessaoAtual
from app.application.eval_curadoria import (
    ConsultarEval,
    DecidirCaso,
    DecisaoInvalida,
    ExportarCuradoria,
    ItemNaoEncontrado,
    MarcacaoEntrada,
    MarcacaoInvalida,
    MarcarConcordancia,
    PedirRodada,
    RodadaNaoEncontrada,
    RodadaRecusada,
)
from app.domain.eval_curadoria import CriterioRubrica
from app.infra.dependencias import (
    admin_autorizada,
    get_consultar_eval,
    get_decidir_caso_eval,
    get_exportar_curadoria,
    get_fila_eval,
    get_marcar_concordancia,
    get_pedir_rodada,
    get_session,
)
from app.infra.fila_eval import FilaEvalAposCommit

router = APIRouter(prefix="/admin/eval", tags=["eval"], dependencies=[Depends(admin_autorizada)])

Consulta = Annotated[ConsultarEval, Depends(get_consultar_eval)]
Sessao = Annotated[AsyncSession, Depends(get_session)]
Atual = Annotated[SessaoAtual, Depends(admin_autorizada)]

_MENSAGENS: dict[str, str] = {
    "em_andamento": "Já existe uma rodada na fila ou rodando.",
    "limite_diario": "O limite de rodadas de hoje já foi usado.",
    "fumaca": "A fumaça é só leitura: não tem marcação.",
    "tentativa_inexistente": "Essa tentativa não existe neste item.",
    "alvo_inexistente": "Esse critério ou checagem não existe nesta tentativa.",
    "rubrica_vazia": "A rubrica precisa de pelo menos um critério.",
    "id_repetido": "Dois critérios da rubrica têm o mesmo id.",
    "criterio_sem_descricao": "Todo critério da rubrica precisa de id e descrição.",
    "hash_vazio": "Falta o hash do caso.",
    "rodada_nao_encontrada": "Rodada não encontrada.",
    "item_nao_encontrado": "Item não encontrado.",
}


def _erro(status: int, motivo: str) -> NoReturn:
    raise HTTPException(
        status_code=status, detail={"motivo": motivo, "mensagem": _MENSAGENS.get(motivo)}
    )


_NAO_ENCONTRADO: dict[int | str, dict[str, Any]] = {404: {"model": s.ErroEvalSchema}}


@router.get("/rodadas", response_model=s.ListaRodadasSchema)
async def listar_rodadas(casos: Consulta) -> s.ListaRodadasSchema:
    """As rodadas mais recentes, se o admin pode pedir outra e quantas já contaram hoje."""
    return s.ListaRodadasSchema.de_dominio(await casos.rodadas())


@router.post(
    "/rodadas",
    status_code=202,
    response_model=s.RodadaResumoSchema,
    responses={409: {"model": s.ErroEvalSchema}},
)
async def pedir_rodada(
    casos: Annotated[PedirRodada, Depends(get_pedir_rodada)],
    fila: Annotated[FilaEvalAposCommit, Depends(get_fila_eval)],
    atual: Atual,
    sessao: Sessao,
) -> s.RodadaResumoSchema:
    """Enfileira uma rodada do eval (uma por vez, no máximo 3 por dia). 409 com o `motivo`."""
    try:
        rodada = await casos.executar(atual.usuario_id)
    except RodadaRecusada as erro:
        _erro(409, erro.motivo)
    await sessao.commit()
    await fila.liberar()  # só depois do commit: o worker precisa achar a rodada
    return s.RodadaResumoSchema.de_dominio(rodada)


@router.get("/rodadas/{rodada_id}", response_model=s.DetalheRodadaSchema, responses=_NAO_ENCONTRADO)
async def detalhe_rodada(rodada_id: UUID, casos: Consulta) -> s.DetalheRodadaSchema:
    detalhe = await casos.rodada(rodada_id)
    if detalhe is None:
        _erro(404, "rodada_nao_encontrada")
    return s.DetalheRodadaSchema.de_dominio(detalhe)


@router.get(
    "/rodadas/{rodada_id}/itens/{item_id}",
    response_model=s.DetalheItemSchema,
    responses=_NAO_ENCONTRADO,
)
async def detalhe_item(rodada_id: UUID, item_id: str, casos: Consulta) -> s.DetalheItemSchema:
    """O caso congelado, as tentativas, as marcações e a decisão (a fumaça não tem decisão)."""
    detalhe = await casos.item(rodada_id, item_id)
    if detalhe is None:
        _erro(404, "item_nao_encontrado")
    return s.DetalheItemSchema.de_dominio(detalhe)


@router.put(
    "/rodadas/{rodada_id}/itens/{item_id}/marcacoes",
    response_model=s.ResultadoMarcacaoSchema,
    responses={**_NAO_ENCONTRADO, 422: {"model": s.ErroEvalSchema}},
)
async def marcar(
    rodada_id: UUID,
    item_id: str,
    corpo: s.MarcacoesIn,
    casos: Annotated[MarcarConcordancia, Depends(get_marcar_concordancia)],
    atual: Atual,
    sessao: Sessao,
) -> s.ResultadoMarcacaoSchema:
    """Grava Concordo/Discordo (upsert: vale a última) e devolve a concordância nova.

    Recusa com 422 a fumaça e a tentativa ou o alvo que não existem.
    """
    entradas = [
        MarcacaoEntrada(m.tentativa, m.alvo, m.alvo_id, m.concorda, m.comentario)
        for m in corpo.marcacoes
    ]
    try:
        resultado = await casos.executar(rodada_id, item_id, entradas, atual.usuario_id)
    except RodadaNaoEncontrada:
        _erro(404, "rodada_nao_encontrada")
    except ItemNaoEncontrado:
        _erro(404, "item_nao_encontrado")
    except MarcacaoInvalida as erro:
        _erro(422, erro.motivo)
    await sessao.commit()
    return s.ResultadoMarcacaoSchema.de_dominio(resultado)


@router.put(
    "/casos/{caso_id}/decisao",
    response_model=s.DecisaoCasoSchema,
    responses={422: {"model": s.ErroEvalSchema}},
)
async def decidir(
    caso_id: str,
    corpo: s.DecisaoCasoIn,
    casos: Annotated[DecidirCaso, Depends(get_decidir_caso_eval)],
    atual: Atual,
    sessao: Sessao,
) -> s.DecisaoCasoSchema:
    """Decide o caso (aprovado, ajustar ou arquivado) para o hash que o admin viu."""
    rubrica = (
        None
        if corpo.rubrica is None
        else [CriterioRubrica(c.id, c.descricao) for c in corpo.rubrica]
    )
    try:
        decisao = await casos.executar(
            atual.usuario_id,
            caso_id,
            caso_hash=corpo.caso_hash,
            situacao=corpo.situacao,
            gravidade=corpo.gravidade,
            rubrica=rubrica,
            comentario=corpo.comentario,
        )
    except DecisaoInvalida as erro:
        _erro(422, erro.motivo)
    await sessao.commit()
    return s.DecisaoCasoSchema.de_dominio(decisao)


@router.get("/curadoria/exportar", response_class=Response)
async def exportar(
    casos: Annotated[ExportarCuradoria, Depends(get_exportar_curadoria)],
) -> Response:
    """Baixa o JSON da curadoria (versão 1): é o que o `evals.passo.curadoria aplicar` lê."""
    arquivo = await casos.executar()
    dia = str(arquivo["exportado_em"])[:10]
    return Response(
        content=json.dumps(arquivo, ensure_ascii=False, indent=2),
        media_type="application/json",
        headers={"Content-Disposition": f'attachment; filename="curadoria-{dia}.json"'},
    )
