"""Rotas do perfil de atendimento ("Como sua loja atende"): estado, nova versao, ativar e desativar.

O upload e multipart: `respostas` (JSON), `arquivos` (ate 5 `.txt`, 1 MB cada), `participantes`
(quem e a loja em cada arquivo, na mesma ordem) e `consentimento`. O arquivo bruto nunca vai ao
banco nem a log: aqui ele so e decodificado e entregue ao caso de uso, que anonimiza.
"""

from __future__ import annotations

from typing import Annotated, Final
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, UploadFile
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.inbound.http.schemas_perfil_atendimento import (
    EnvioPerfilSchema,
    EstadoPerfilSchema,
    RespostasAtendimentoSchema,
)
from app.application.config.modelos import ErroCampo, ErrosDeValidacao
from app.application.perfil_atendimento.casos_de_uso import (
    ARQUIVOS_MAX,
    ArquivoConversa,
    CasosPerfilDono,
)
from app.domain.perfil_atendimento import RespostasAtendimento
from app.infra.dependencias import (
    get_casos_perfil_dono,
    get_fila_leitura_perfil,
    get_session,
    loja_autorizada,
)
from app.infra.perfil_atendimento import FilaLeituraAposCommit

router = APIRouter(
    prefix="/lojas/{loja_id}/perfil-atendimento",
    tags=["perfil-atendimento"],
    dependencies=[Depends(loja_autorizada)],
)

TAMANHO_MAXIMO: Final = 1024 * 1024

Casos = Annotated[CasosPerfilDono, Depends(get_casos_perfil_dono)]
Sessao = Annotated[AsyncSession, Depends(get_session)]
Fila = Annotated[FilaLeituraAposCommit, Depends(get_fila_leitura_perfil)]


@router.get("", response_model=EstadoPerfilSchema)
async def obter_estado(loja_id: UUID, casos: Casos) -> EstadoPerfilSchema:
    return EstadoPerfilSchema.de_dominio(await casos.estado(loja_id))


def _respostas(bruto: str, erros: list[ErroCampo]) -> RespostasAtendimento | None:
    try:
        return RespostasAtendimentoSchema.model_validate_json(bruto).para_dominio()
    except ValidationError as exc:
        for e in exc.errors():
            caminho = ".".join(["respostas", *(str(p) for p in e["loc"])])
            if e["type"] == "json_invalid":
                caminho = "respostas"
            erros.append(
                ErroCampo(
                    caminho, "Campo obrigatório." if e["type"] == "missing" else "Valor inválido."
                )
            )
        return None


def _decodificar(conteudo: bytes) -> str:
    """UTF-8 (com ou sem BOM); se nao for, latin-1 (que aceita qualquer byte)."""
    try:
        return conteudo.decode("utf-8-sig")
    except UnicodeDecodeError:
        return conteudo.decode("latin-1")


async def _ler_arquivos(
    arquivos: list[UploadFile], participantes: list[str], erros: list[ErroCampo]
) -> list[ArquivoConversa]:
    if len(arquivos) > ARQUIVOS_MAX:
        erros.append(ErroCampo("arquivos", f"Envie no máximo {ARQUIVOS_MAX} conversas"))
        return []
    if len(participantes) > len(arquivos):
        erros.append(ErroCampo("participantes", "Há mais participantes do que arquivos"))
    lidos: list[ArquivoConversa] = []
    for i, arquivo in enumerate(arquivos):
        campo = f"arquivos[{i}]"
        if not (arquivo.filename or "").lower().endswith(".txt"):
            erros.append(ErroCampo(campo, "Envie o arquivo .txt exportado do WhatsApp"))
            continue
        conteudo = await arquivo.read(TAMANHO_MAXIMO + 1)
        if len(conteudo) > TAMANHO_MAXIMO:
            erros.append(ErroCampo(campo, "Arquivo maior que 1 MB"))
            continue
        quem = participantes[i].strip() if i < len(participantes) else ""
        if not quem:
            erros.append(ErroCampo(f"participantes[{i}]", "Diga quem é a loja nesta conversa"))
            continue
        lidos.append(ArquivoConversa(_decodificar(conteudo), quem))
    return lidos


@router.post(
    "/versoes",
    status_code=201,
    response_model=EnvioPerfilSchema,
    summary="Envia uma versao do perfil: questionario e, se quiser, conversas do WhatsApp",
    responses={
        422: {"description": "Questionario, arquivo, participante ou consentimento invalido."}
    },
)
async def enviar_versao(
    loja_id: UUID,
    casos: Casos,
    db: Sessao,
    fila: Fila,
    respostas: Annotated[str, Form(description="O questionario, em JSON.")],
    arquivos: Annotated[
        list[UploadFile] | None, File(description="Ate 5 `.txt`, 1 MB cada.")
    ] = None,
    participantes: Annotated[
        list[str] | None, Form(description="Quem e a loja em cada arquivo, na mesma ordem.")
    ] = None,
    consentimento: Annotated[bool, Form()] = False,
) -> EnvioPerfilSchema:
    erros: list[ErroCampo] = []
    parsed = _respostas(respostas, erros)
    conversas = await _ler_arquivos(arquivos or [], participantes or [], erros)
    if erros or parsed is None:
        raise ErrosDeValidacao(erros)
    resultado = await casos.enviar_versao(loja_id, parsed, conversas, consentimento)
    estado = await casos.estado(loja_id)
    await db.commit()
    await fila.liberar()  # so depois do commit: o worker precisa achar a versao
    return EnvioPerfilSchema(
        **EstadoPerfilSchema.de_dominio(estado).model_dump(), aviso=resultado.aviso
    )


@router.post("/ativar", response_model=EstadoPerfilSchema, summary="Liga o perfil da loja")
async def ativar(loja_id: UUID, casos: Casos, db: Sessao) -> EstadoPerfilSchema:
    estado = await casos.ativar(loja_id)
    await db.commit()
    return EstadoPerfilSchema.de_dominio(estado)


@router.post(
    "/desativar", response_model=EstadoPerfilSchema, summary="Volta ao atendimento padrao da Power"
)
async def desativar(loja_id: UUID, casos: Casos, db: Sessao) -> EstadoPerfilSchema:
    estado = await casos.desativar(loja_id)
    await db.commit()
    return EstadoPerfilSchema.de_dominio(estado)
