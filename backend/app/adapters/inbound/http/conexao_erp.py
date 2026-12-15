"""Rotas REST da conexao da loja com o ERP (tela Configuracoes do painel)."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.inbound.http.schemas_conexao_erp import (
    ChaveErpEntrada,
    ChaveErpSaida,
    ConexaoErpEntrada,
    ConexaoErpSaida,
    TesteConexaoErpSaida,
    UnidadeErpSaida,
)
from app.application.config.conexao_erp import ConfigurarConexaoErp, EntradaConexaoErp
from app.application.config.credencial_erp import EstadoCredencial, GerenciarCredencialErp
from app.application.estoque_erp import ConexaoErpNaoConfigurada, SincronizarEstoqueErp
from app.domain.conexao_erp import INTERVALO_MIN_PADRAO, PROVEDOR_MERCADOPHONE, ConexaoErp
from app.infra.dependencias import (
    get_configurar_conexao_erp,
    get_gerenciar_credencial_erp,
    get_session,
    get_sincronizar_estoque_erp,
    loja_autorizada_admin_altera,
)

router = APIRouter(tags=["config"], dependencies=[Depends(loja_autorizada_admin_altera)])

Casos = Annotated[ConfigurarConexaoErp, Depends(get_configurar_conexao_erp)]
Credenciais = Annotated[GerenciarCredencialErp, Depends(get_gerenciar_credencial_erp)]
Sessao = Annotated[AsyncSession, Depends(get_session)]
Sincronizador = Annotated[SincronizarEstoqueErp, Depends(get_sincronizar_estoque_erp)]


def _out(
    c: ConexaoErp | None, chave: EstadoCredencial, *, taxas: Mapping[str, Any] | None = None
) -> ConexaoErpSaida:
    if c is None:
        return ConexaoErpSaida(
            configurada=False,
            provedor=PROVEDOR_MERCADOPHONE,
            system_unit_id=None,
            filtro_loja=None,
            ativo=False,
            intervalo_min=INTERVALO_MIN_PADRAO,
            exportar_handoff=False,
            usar_taxas_erp=True,
            taxas_do_erp=False,
            chave_configurada=chave.configurada,
            chave_atualizada_em=chave.atualizada_em,
            ultima_sincronizacao_em=None,
            ultimo_status=None,
            ultimo_relatorio=None,
        )
    return ConexaoErpSaida(
        configurada=True,
        provedor=c.provedor,
        system_unit_id=c.system_unit_id,
        filtro_loja=c.filtro_loja,
        ativo=c.ativo,
        intervalo_min=c.intervalo_min,
        exportar_handoff=c.exportar_handoff,
        usar_taxas_erp=c.usar_taxas_erp,
        taxas_do_erp=c.taxas_do_erp,
        chave_configurada=chave.configurada,
        chave_atualizada_em=chave.atualizada_em,
        ultima_sincronizacao_em=c.ultima_sincronizacao_em,
        ultimo_status=c.ultimo_status,
        ultimo_relatorio=_relatorio(c, taxas),
    )


def _relatorio(c: ConexaoErp, taxas: Mapping[str, Any] | None) -> dict[str, Any] | None:
    """O relatorio gravado; no "Sincronizar agora" leva junto o resultado das taxas (`taxas`)."""
    if c.ultimo_relatorio is None and taxas is None:
        return None
    relatorio = dict(c.ultimo_relatorio or {})
    if taxas is not None:
        relatorio["taxas"] = dict(taxas)
    return relatorio


@router.get("/lojas/{loja_id}/config/erp", response_model=ConexaoErpSaida)
async def obter_conexao_erp(
    loja_id: UUID, casos: Casos, credenciais: Credenciais
) -> ConexaoErpSaida:
    conexao = await casos.obter(loja_id)  # 404 se a loja nao existe
    return _out(conexao, await credenciais.estado(loja_id))


@router.put("/lojas/{loja_id}/config/erp", response_model=ConexaoErpSaida)
async def atualizar_conexao_erp(
    loja_id: UUID,
    corpo: ConexaoErpEntrada,
    casos: Casos,
    credenciais: Credenciais,
    sessao: Sessao,
) -> ConexaoErpSaida:
    conexao = await casos.atualizar(
        loja_id,
        EntradaConexaoErp(
            system_unit_id=corpo.system_unit_id,
            filtro_loja=corpo.filtro_loja,
            ativo=corpo.ativo,
            intervalo_min=corpo.intervalo_min,
            exportar_handoff=corpo.exportar_handoff,
            usar_taxas_erp=corpo.usar_taxas_erp,
        ),
    )
    await sessao.commit()
    return _out(conexao, await credenciais.estado(loja_id))


@router.put("/lojas/{loja_id}/config/erp/chave", response_model=ChaveErpSaida)
async def salvar_chave_erp(
    loja_id: UUID, corpo: ChaveErpEntrada, credenciais: Credenciais, sessao: Sessao
) -> ChaveErpSaida:
    """Guarda (cifrada) a chave do Mercado Phone da loja. So escrita: nada devolve a chave.

    422 `credencial_invalida` se o texto nao for link MCP, token ou chave; 409
    `cofre_indisponivel` se o servidor nao tem chave mestra. Nos dois casos nada e gravado.
    """
    estado = await credenciais.salvar(loja_id, corpo.chave)
    await sessao.commit()
    return ChaveErpSaida(configurada=estado.configurada, atualizada_em=estado.atualizada_em)


@router.delete("/lojas/{loja_id}/config/erp/chave", status_code=204)
async def remover_chave_erp(loja_id: UUID, credenciais: Credenciais, sessao: Sessao) -> Response:
    """Apaga a chave da loja (idempotente). A conexao e o estoque salvo continuam."""
    await credenciais.remover(loja_id)
    await sessao.commit()
    return Response(status_code=204)


async def _conexao_configurada(casos: ConfigurarConexaoErp, loja_id: UUID) -> ConexaoErp:
    conexao = await casos.obter(loja_id)  # 404 se a loja nao existe
    if conexao is None:
        raise ConexaoErpNaoConfigurada(loja_id)
    return conexao


@router.post("/lojas/{loja_id}/config/erp/testar", response_model=TesteConexaoErpSaida)
async def testar_conexao_erp(
    loja_id: UUID, casos: Casos, sincronizador: Sincronizador
) -> TesteConexaoErpSaida:
    """Lista as unidades que a chave da loja enxerga. So a chave e necessaria (a conexao salva
    nao): com ela, diz tambem se a unidade salva esta entre as da chave. Nao grava nada."""
    conexao = await casos.obter(loja_id)  # 404 se a loja nao existe
    teste = await sincronizador.testar(loja_id, None if conexao is None else conexao.system_unit_id)
    return TesteConexaoErpSaida(
        ok=teste.ok,
        mensagem=teste.mensagem,
        codigo=teste.codigo,
        unidades=[
            UnidadeErpSaida(system_unit_id=u.system_unit_id, nome=u.nome) for u in teste.unidades
        ],
        unidade_salva_presente=teste.unidade_salva_presente,
    )


@router.post("/lojas/{loja_id}/config/erp/sincronizar", response_model=ConexaoErpSaida)
async def sincronizar_estoque_erp(
    loja_id: UUID, casos: Casos, credenciais: Credenciais, sincronizador: Sincronizador
) -> ConexaoErpSaida:
    """Sincroniza o estoque agora (mesmo com a conexao inativa) e devolve a conexao atualizada.

    Falha do ERP nao e erro HTTP: o estoque anterior fica, e `ultimo_status` = `erro` (ou
    `chave_recusada`) com o motivo. Sem chave da loja: 409 `sem_chave`. Depois do estoque
    sincroniza as taxas do cartao; o resultado volta em `ultimo_relatorio.taxas`
    (`{status, avisos}`), e uma falha delas nunca derruba o estoque.
    """
    resultado = await sincronizador.sincronizar(await _conexao_configurada(casos, loja_id))
    return _out(
        await casos.obter(loja_id),
        await credenciais.estado(loja_id),
        taxas=resultado.relatorio.get("taxas"),
    )
