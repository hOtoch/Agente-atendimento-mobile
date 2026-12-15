"""Montagem dos casos de uso do cadastro do ERP com uma sessao do banco (spec 042).

Usada pelo comando `scripts/cadastro_erp.py`; a spec das telas monta os mesmos casos de uso nas
rotas. O commit de cada caso de uso fecha a transacao da sessao.
"""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.outbound.db.cadastro_erp import RepositorioCadastroErpSql
from app.adapters.outbound.db.conexao_erp import RepositorioConexaoErpSql
from app.adapters.outbound.db.config import RepositorioEstoqueLocalSql
from app.adapters.outbound.db.onboarding import SituacaoLojasSql
from app.application.cadastro_erp import (
    CasosCadastroErp,
    ClassificarCadastro,
    ConsultarCadastro,
    CorrigirItemImportado,
    ResolverPendente,
)
from app.application.relogio import RelogioParedePort
from app.infra.relogio import RelogioParedeSistema


def montar_casos_cadastro_erp(
    session: AsyncSession, relogio: RelogioParedePort | None = None
) -> CasosCadastroErp:
    relogio = relogio or RelogioParedeSistema()
    cadastro = RepositorioCadastroErpSql(session)
    estoque = RepositorioEstoqueLocalSql(session)
    conexoes = RepositorioConexaoErpSql(session)
    return CasosCadastroErp(
        classificar=ClassificarCadastro(cadastro, estoque, relogio, commit=session.commit),
        resolver=ResolverPendente(cadastro, estoque, relogio, commit=session.commit),
        corrigir=CorrigirItemImportado(cadastro, estoque, relogio, commit=session.commit),
        consultar=ConsultarCadastro(cadastro, conexoes, relogio),
        conexoes=conexoes,
        lojas=SituacaoLojasSql(session),
    )
