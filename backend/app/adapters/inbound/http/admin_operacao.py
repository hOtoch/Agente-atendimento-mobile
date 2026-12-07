"""Operacao das lojas pelo admin geral (`/admin/lojas/...`): as mesmas regras dos comandos da VPS.

`liberar_loja.py`, `criar_loja.py`, `redefinir_senha.py` e `perfil_atendimento.py` (aprovar e
recusar) viram rotas para a tela Lojas. O parametro do caminho e `{id}` (nao `{loja_id}`: estas
rotas nao sao da loja da sessao). Senha provisoria so aparece no corpo da resposta, nunca em log.
"""

from __future__ import annotations

from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Path, status
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.inbound.http.schemas_perfil_atendimento import SituacaoPerfil
from app.adapters.outbound.db.onboarding import RepositorioOnboardingSql
from app.application.auth.contas import CriarLojaComLogin, RedefinirSenha
from app.application.auth.portas import HasherSenha, RepositorioUsuarios, Sessoes
from app.application.config.casos_de_uso import CasosDeUsoConfig
from app.application.config.modelos import LojaNaoEncontrada
from app.application.onboarding.casos_de_uso import CasosLiberacao
from app.application.onboarding.portas import SituacaoLojas
from app.application.perfil_atendimento.casos_de_uso import CasosPerfilEquipe
from app.domain.onboarding import SituacaoAgente
from app.domain.perfil_atendimento import SituacaoPerfil as SituacaoDominio
from app.domain.perfil_atendimento import VersaoPerfil
from app.infra.dependencias import (
    admin_autorizada,
    get_casos_config,
    get_casos_perfil_equipe,
    get_hasher_senha,
    get_repositorio_usuarios,
    get_session,
    get_sessoes,
    get_situacao_lojas,
)

router = APIRouter(prefix="/admin/lojas", tags=["admin"], dependencies=[Depends(admin_autorizada)])

LojaId = Annotated[UUID, Path(alias="id")]
Sessao = Annotated[AsyncSession, Depends(get_session)]

_ERRO_404: dict[int | str, dict[str, Any]] = {404: {"description": "Loja nao encontrada."}}


# --- montagem dos casos de uso (a partir dos getters que ja existem) ---------------------------


def get_casos_liberacao(
    situacoes: Annotated[SituacaoLojas, Depends(get_situacao_lojas)], db: Sessao
) -> CasosLiberacao:
    return CasosLiberacao(situacoes, RepositorioOnboardingSql(db))


def get_criar_loja_com_login(
    casos: Annotated[CasosDeUsoConfig, Depends(get_casos_config)],
    usuarios: Annotated[RepositorioUsuarios, Depends(get_repositorio_usuarios)],
    hasher: Annotated[HasherSenha, Depends(get_hasher_senha)],
) -> CriarLojaComLogin:
    return CriarLojaComLogin(casos.criar_loja, usuarios, hasher)


def get_redefinir_senha(
    usuarios: Annotated[RepositorioUsuarios, Depends(get_repositorio_usuarios)],
    hasher: Annotated[HasherSenha, Depends(get_hasher_senha)],
    sessoes: Annotated[Sessoes, Depends(get_sessoes)],
) -> RedefinirSenha:
    return RedefinirSenha(usuarios, hasher, sessoes)


Liberacao = Annotated[CasosLiberacao, Depends(get_casos_liberacao)]
Perfis = Annotated[CasosPerfilEquipe, Depends(get_casos_perfil_equipe)]


# --- schemas -----------------------------------------------------------------------------------


class NovaLojaIn(BaseModel):
    nome: str = Field(min_length=1, max_length=120)
    email: str = Field(min_length=3, max_length=320)

    @field_validator("nome")
    @classmethod
    def _nome_preenchido(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("Informe o nome da loja.")
        return v

    @field_validator("email")
    @classmethod
    def _email_valido(cls, v: str) -> str:
        usuario, _, dominio = v.strip().partition("@")
        if not usuario or "." not in dominio or " " in v.strip():
            raise ValueError("Informe um e-mail válido.")
        return v


class LojaCriadaSchema(BaseModel):
    loja_id: UUID
    email: str
    senha_provisoria: str


class LiberarIn(BaseModel):
    forcar: bool = False


class SituacaoSchema(BaseModel):
    situacao: SituacaoAgente


class NovaSenhaSchema(BaseModel):
    email: str
    senha_provisoria: str


class PerfilEmAnaliseSchema(BaseModel):
    versao: int
    tentativas: int
    falha: str | None
    testado: bool


class PerfilAdminSchema(BaseModel):
    em_analise: PerfilEmAnaliseSchema | None
    vigente_versao: int | None


class RecusarIn(BaseModel):
    motivo: str = Field(min_length=1, max_length=500)


class DecisaoPerfilSchema(BaseModel):
    versao: int
    situacao: SituacaoPerfil


def _falha(versao: VersaoPerfil) -> str | None:
    """Por que a versao foi parar na equipe (mesmo texto do `perfil_atendimento.py --listar`)."""
    teste = versao.teste
    if teste is None:
        return "sem resultado (erro do testador)"
    if teste.get("interrompido"):
        return str(teste["interrompido"])
    if teste.get("controle_ok") is False:
        return "controle do juiz falhou"
    if teste.get("completo") is False:
        return "teste incompleto"
    return None


# --- rotas -------------------------------------------------------------------------------------


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    response_model=LojaCriadaSchema,
    summary="Cria a loja e o login do dono (IA desligada ate a liberacao)",
    responses={409: {"description": "E-mail ja cadastrado (`codigo=email_ja_cadastrado`)."}},
)
async def criar_loja(
    corpo: NovaLojaIn,
    criar: Annotated[CriarLojaComLogin, Depends(get_criar_loja_com_login)],
    db: Sessao,
) -> LojaCriadaSchema:
    conta = await criar(corpo.nome, corpo.email)
    await db.commit()
    return LojaCriadaSchema(
        loja_id=conta.loja_id, email=conta.usuario.email, senha_provisoria=conta.senha
    )


@router.post(
    "/{id}/liberar",
    response_model=SituacaoSchema,
    responses={**_ERRO_404, 409: {"description": "`sem_envio` ou `transicao_invalida`."}},
)
async def liberar(
    loja: LojaId, casos: Liberacao, db: Sessao, corpo: LiberarIn | None = None
) -> SituacaoSchema:
    nova = await casos.liberar_loja(loja, forcar=corpo.forcar if corpo else False)
    await db.commit()
    return SituacaoSchema(situacao=nova)


@router.post(
    "/{id}/suspender",
    response_model=SituacaoSchema,
    responses={**_ERRO_404, 409: {"description": "`transicao_invalida`."}},
)
async def suspender(loja: LojaId, casos: Liberacao, db: Sessao) -> SituacaoSchema:
    nova = await casos.suspender_loja(loja)
    await db.commit()
    return SituacaoSchema(situacao=nova)


@router.post(
    "/{id}/redefinir-senha",
    response_model=NovaSenhaSchema,
    summary="Nova senha provisoria do dono e encerra as sessoes dele",
    responses={404: {"description": "Loja nao encontrada ou sem login de dono."}},
)
async def redefinir_senha(
    loja: LojaId,
    casos: Liberacao,
    redefinir: Annotated[RedefinirSenha, Depends(get_redefinir_senha)],
    db: Sessao,
) -> NovaSenhaSchema:
    email = await casos.email_do_dono(loja)
    senha = await redefinir(email)
    await db.commit()
    return NovaSenhaSchema(email=email, senha_provisoria=senha)


async def _conferir_loja(situacoes: SituacaoLojas, loja: UUID) -> None:
    if await situacoes.obter(loja) is None:
        raise LojaNaoEncontrada(loja)


Situacoes = Annotated[SituacaoLojas, Depends(get_situacao_lojas)]

_RESPOSTAS_PERFIL: dict[int | str, dict[str, Any]] = {
    404: {"description": "Loja ou versao em analise nao encontrada."},
    409: {"description": "`aprovacao_bloqueada` ou `transicao_invalida`."},
}


@router.get("/{id}/perfil", response_model=PerfilAdminSchema, responses=_ERRO_404)
async def ver_perfil(loja: LojaId, perfis: Perfis, situacoes: Situacoes) -> PerfilAdminSchema:
    await _conferir_loja(situacoes, loja)
    estado = await perfis.ver(loja)
    andamento = estado.em_andamento
    em_analise = (
        PerfilEmAnaliseSchema(
            versao=andamento.numero,
            tentativas=andamento.tentativas_teste,
            falha=_falha(andamento),
            testado=andamento.teste is not None,
        )
        if andamento is not None and andamento.situacao is SituacaoDominio.EM_REVISAO
        else None
    )
    return PerfilAdminSchema(
        em_analise=em_analise,
        vigente_versao=estado.vigente.numero if estado.vigente else None,
    )


@router.post(
    "/{id}/perfil/aprovar", response_model=DecisaoPerfilSchema, responses=_RESPOSTAS_PERFIL
)
async def aprovar_perfil(
    loja: LojaId, perfis: Perfis, situacoes: Situacoes, db: Sessao, corpo: LiberarIn | None = None
) -> DecisaoPerfilSchema:
    await _conferir_loja(situacoes, loja)
    versao = await perfis.aprovar(loja, forcar=corpo.forcar if corpo else False)
    await db.commit()
    return DecisaoPerfilSchema(
        versao=versao.numero, situacao=SituacaoPerfil.de_dominio(versao.situacao)
    )


@router.post(
    "/{id}/perfil/recusar", response_model=DecisaoPerfilSchema, responses=_RESPOSTAS_PERFIL
)
async def recusar_perfil(
    loja: LojaId, corpo: RecusarIn, perfis: Perfis, situacoes: Situacoes, db: Sessao
) -> DecisaoPerfilSchema:
    await _conferir_loja(situacoes, loja)
    versao = await perfis.recusar(loja, corpo.motivo)
    await db.commit()
    return DecisaoPerfilSchema(
        versao=versao.numero, situacao=SituacaoPerfil.de_dominio(versao.situacao)
    )
