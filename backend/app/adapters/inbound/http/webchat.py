"""Chat web do Simulador (autenticado): midia, envio de mensagem (202) e stream SSE da saida.

A sessao nasce em `POST /lojas/{id}/simulador/sessoes` (ver `simulador.py`); mensagem e stream
sao recusados (404) numa sessao que nao esta registrada.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Annotated, Literal, Self
from uuid import UUID

from fastapi import APIRouter, Depends, File, HTTPException, Path, Request, UploadFile
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field, model_validator

from app.adapters.inbound.http.sse import SSE_HEADERS, eventos_sse
from app.adapters.outbound.canal.webchat import topico_webchat
from app.application.canal import (
    BarramentoMensagens,
    Canal,
    MensagemEntrada,
    ReceberMensagem,
    TipoMensagem,
)
from app.application.midia import ReceberMidia
from app.application.onboarding import SessoesSimulador
from app.infra.dependencias import (
    get_barramento,
    get_receber_mensagem,
    get_receber_midia,
    get_sessoes_simulador,
    loja_autorizada_admin_altera,
)

router = APIRouter(
    prefix="/lojas/{loja_id}/simulador",
    tags=["simulador"],
    dependencies=[Depends(loja_autorizada_admin_altera)],
)

# leads.telefone e VARCHAR(32) e a sessao vira o contato: uuid4().hex tem exatos 32 chars.
SessaoPath = Annotated[str, Path(min_length=1, max_length=32)]


class MensagemIn(BaseModel):
    id_cliente: str = Field(min_length=1, max_length=200)
    tipo: Literal["texto", "audio", "imagem"]
    texto: str | None = None
    midia_url: str | None = None

    @model_validator(mode="after")
    def _conteudo(self) -> Self:
        if self.tipo == "texto" and not (self.texto and self.texto.strip()):
            raise ValueError("texto obrigatorio para mensagens de texto")
        if self.tipo != "texto" and not self.midia_url:
            raise ValueError("midia_url obrigatoria para audio e imagem")
        return self


class MidiaSchema(BaseModel):
    midia_url: str


class RecebidaSchema(BaseModel):
    conversa_id: UUID
    nova: bool


async def _exigir_sessao(simulador: SessoesSimulador, loja_id: UUID, sessao: str) -> None:
    if not await simulador.e_simulador(loja_id, sessao):
        raise HTTPException(status_code=404, detail="Sessão do simulador não encontrada.")


@router.post(
    "/midias",
    status_code=201,
    response_model=MidiaSchema,
    summary="Envia uma imagem ou audio do cliente",
    responses={
        413: {"description": "Arquivo acima do limite."},
        415: {"description": "Tipo de arquivo nao suportado."},
    },
)
async def enviar_midia(
    request: Request,
    loja_id: UUID,
    arquivo: Annotated[UploadFile, File()],
    receber: Annotated[ReceberMidia, Depends(get_receber_midia)],
) -> MidiaSchema:
    # Le so ate o limite + 1 byte: um arquivo gigante nao vai inteiro para a memoria.
    dados = await arquivo.read(receber.limite_bytes + 1)
    nome = await receber(dados, arquivo.content_type or "")
    return MidiaSchema(midia_url=str(request.url_for("obter_midia", nome=nome)))


@router.post(
    "/sessoes/{sessao}/mensagens",
    status_code=202,
    response_model=RecebidaSchema,
    responses={404: {"description": "Sessao do simulador nao registrada."}},
)
async def enviar_mensagem(
    loja_id: UUID,
    sessao: SessaoPath,
    corpo: MensagemIn,
    simulador: Annotated[SessoesSimulador, Depends(get_sessoes_simulador)],
    receber: Annotated[ReceberMensagem, Depends(get_receber_mensagem)],
) -> RecebidaSchema:
    await _exigir_sessao(simulador, loja_id, sessao)
    conversa_id, nova = await receber(
        MensagemEntrada(
            loja_id=loja_id,
            canal=Canal.WEBCHAT,
            # O id do cliente so e unico dentro da sessao; o banco e unico por canal.
            id_externo=f"{loja_id}:{sessao}:{corpo.id_cliente}",
            remetente=sessao,
            tipo=TipoMensagem(corpo.tipo),
            texto=corpo.texto,
            midia_url=corpo.midia_url,
            recebida_em=datetime.now(UTC),
        )
    )
    return RecebidaSchema(conversa_id=conversa_id, nova=nova)


@router.get(
    "/sessoes/{sessao}/stream",
    responses={404: {"description": "Sessao do simulador nao registrada."}},
)
async def stream(
    loja_id: UUID,
    sessao: SessaoPath,
    simulador: Annotated[SessoesSimulador, Depends(get_sessoes_simulador)],
    barramento: Annotated[BarramentoMensagens, Depends(get_barramento)],
) -> StreamingResponse:
    await _exigir_sessao(simulador, loja_id, sessao)
    return StreamingResponse(
        eventos_sse(barramento.assinar(topico_webchat(loja_id, sessao))),
        media_type="text/event-stream",
        headers=SSE_HEADERS,
    )
