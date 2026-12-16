"""Rotas REST do cadastro do ERP da loja (spec 049): fila de pendentes, regras e importados.

Dono e admin geral alteram (`loja_autorizada_admin_altera`). Nada de decisao aqui: cada rota
chama um caso de uso e traduz o resultado; erros de dominio viram HTTP em `erros.py`.
"""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response

from app.adapters.inbound.http.schemas_cadastro_erp import (
    AlertasCadastroSaida,
    ClassificarEntrada,
    ConfirmarEntrada,
    ConfirmarSugestoesEntrada,
    CorrecaoSaida,
    CorrigirImportadoEntrada,
    IgnoradoSaida,
    ImportadoSaida,
    PendenteSaida,
    RegrasSaida,
    ResultadoCadastroSaida,
    ResultadoLoteSaida,
    ResumoCadastroSaida,
    SituacaoTexto,
    SugestaoSaida,
    TextoVistoSaida,
    VistosSaida,
)
from app.application.cadastro_erp import (
    CasosCadastroErp,
    ImportadoView,
    LojaSemConexaoErp,
    ResultadoCadastro,
)
from app.domain.cadastro_erp import (
    ClassificarDisponibilidade,
    ClassificarTipo,
    Confirmar,
    CorrecaoItem,
    NaoECelular,
    PendenteGuardado,
    RegrasCadastroErp,
    SugestaoCadastro,
    TextoVisto,
    VistosErp,
)
from app.domain.cadastro_erp_traducao import (
    NOMES_MARCAS_CELULAR,
    descricao_sem_numeros,
    normalizar_texto,
)
from app.domain.cadastro_erp_validacao import CAPACIDADES_CONHECIDAS, sugestao_completa
from app.domain.valores import Capacidade
from app.infra.dependencias import get_casos_cadastro_erp, loja_autorizada_admin_altera

router = APIRouter(tags=["cadastro-erp"], dependencies=[Depends(loja_autorizada_admin_altera)])

Casos = Annotated[CasosCadastroErp, Depends(get_casos_cadastro_erp)]

_BASE = "/lojas/{loja_id}/cadastro-erp"


def _gb(capacidade: Capacidade | None) -> int | None:
    return None if capacidade is None else int(capacidade)


def _correcao(c: CorrecaoItem | SugestaoCadastro) -> CorrecaoSaida:
    return CorrecaoSaida(
        modelo=c.modelo,
        marca=c.marca,
        capacidade_gb=_gb(c.capacidade),
        condicao=c.condicao,
        cor=c.cor,
    )


def _pendente(g: PendenteGuardado) -> PendenteSaida:
    item = g.pendente.item
    return PendenteSaida(
        erp_produto_id=item.erp_produto_id,
        sku=item.sku,
        descricao=descricao_sem_numeros(item),
        tipo=item.tipo,
        disponibilidade=item.disponibilidade,
        preco=None if item.preco is None else item.preco.valor,
        quantidade=item.quantidade,
        motivos=list(g.pendente.motivos),
        parcial=_correcao(g.pendente.parcial),
        sugestao=None
        if g.sugestao is None
        else SugestaoSaida(**_correcao(g.sugestao).model_dump()),
        status_sugestao=g.status_sugestao,
        sugestao_completa=g.sugestao is not None and sugestao_completa(g.sugestao),
        criado_em=g.criado_em,
    )


def _situacao(
    texto: str, certos: frozenset[str], errados: frozenset[str], nomes: tuple[str, str]
) -> SituacaoTexto:
    chave = normalizar_texto(texto)
    if chave in certos:
        return nomes[0]  # type: ignore[return-value]
    if chave in errados:
        return nomes[1]  # type: ignore[return-value]
    return "nao_classificado"


def _vistos(vistos: VistosErp, regras: RegrasCadastroErp) -> VistosSaida:
    def saida(v: TextoVisto, situacao: SituacaoTexto) -> TextoVistoSaida:
        return TextoVistoSaida(
            texto=v.texto,
            quantidade=v.quantidade,
            parecem_celular=v.parecem_celular,
            exemplos=list(v.exemplos),
            situacao=situacao,
        )

    return VistosSaida(
        tipos=[
            saida(
                v, _situacao(v.texto, regras.tipos_celular, regras.tipos_fora, ("celular", "fora"))
            )
            for v in vistos.tipos
        ],
        disponibilidades=[
            saida(
                v,
                _situacao(
                    v.texto, regras.disponiveis, regras.indisponiveis, ("a_venda", "fora_de_venda")
                ),
            )
            for v in vistos.disponibilidades
        ],
    )


def _regras(regras: RegrasCadastroErp) -> RegrasSaida:
    return RegrasSaida(
        tipos_celular=sorted(regras.tipos_celular),
        tipos_fora=sorted(regras.tipos_fora),
        disponiveis=sorted(regras.disponiveis),
        indisponiveis=sorted(regras.indisponiveis),
        ignorados=[
            IgnoradoSaida(erp_produto_id=i, descricao=regras.nomes_ignorados.get(i, ""))
            for i in sorted(regras.ignorados)
        ],
    )


def _importado(v: ImportadoView) -> ImportadoSaida:
    return ImportadoSaida(
        sku=v.sku,
        erp_produto_id=v.erp_produto_id,
        modelo=v.modelo,
        marca=v.marca,
        capacidade_gb=int(v.capacidade),
        cor=v.cor,
        condicao=v.condicao,
        preco_pix=v.preco_pix.valor,
        quantidade=v.quantidade,
        bateria_pct=v.bateria_pct,
        corrigido=v.corrigido,
    )


def _resultado(r: ResultadoCadastro) -> ResultadoCadastroSaida:
    return ResultadoCadastroSaida(
        entraram=r.entraram, descartados=r.descartados, pendentes=r.pendentes
    )


@router.get(_BASE, response_model=ResumoCadastroSaida)
async def resumo_cadastro(loja_id: UUID, casos: Casos) -> ResumoCadastroSaida:
    """Regras, o que o ERP trouxe, fila de pendentes e alertas. 409 `sem_conexao_erp` sem ERP."""
    resumo = await casos.consultar.executar(loja_id)  # 409 sem conexao
    conexao = await casos.conexoes.obter(loja_id)
    importados = await casos.importados.executar(loja_id, None)
    marcas = {m for m in NOMES_MARCAS_CELULAR} | {i.marca for i in importados}
    return ResumoCadastroSaida(
        ultima_sincronizacao_em=None if conexao is None else conexao.ultima_sincronizacao_em,
        ultimo_status=None if conexao is None else conexao.ultimo_status,
        regras=_regras(resumo.regras),
        vistos=None if resumo.vistos is None else _vistos(resumo.vistos, resumo.regras),
        pendentes=[_pendente(g) for g in resumo.pendentes],
        alertas=sorted(resumo.alertas),
        marcas=sorted(marcas, key=str.casefold),
        capacidades_gb=sorted(int(c) for c in CAPACIDADES_CONHECIDAS),
        modelos_conhecidos=sorted({i.modelo for i in importados}, key=str.casefold),
    )


@router.get(f"{_BASE}/alertas", response_model=AlertasCadastroSaida)
async def alertas_cadastro(loja_id: UUID, casos: Casos) -> AlertasCadastroSaida:
    """Leve, para a faixa do painel: sem conexao com o ERP, lista vazia e 0 pendentes."""
    view = await casos.alertas.da_loja(loja_id)
    return AlertasCadastroSaida(alertas=sorted(view.alertas), pendentes=view.pendentes)


@router.post(f"{_BASE}/classificar", response_model=ResultadoCadastroSaida)
async def classificar(
    loja_id: UUID, corpo: ClassificarEntrada, casos: Casos
) -> ResultadoCadastroSaida:
    """Ensina um tipo ou um texto de disponibilidade e reavalia a fila inteira."""
    if await casos.conexoes.obter(loja_id) is None:
        raise LojaSemConexaoErp
    decisao = (
        ClassificarTipo(corpo.texto, celular=corpo.valor)
        if corpo.campo == "tipo"
        else ClassificarDisponibilidade(corpo.texto, a_venda=corpo.valor)
    )
    return _resultado(await casos.classificar.executar(loja_id, decisao))


@router.post(f"{_BASE}/pendentes/confirmar-sugestoes", response_model=ResultadoLoteSaida)
async def confirmar_sugestoes(
    loja_id: UUID, corpo: ConfirmarSugestoesEntrada, casos: Casos
) -> ResultadoLoteSaida:
    """Confirma de uma vez as sugestoes completas da IA; o resto volta em `ignorados`."""
    lote = await casos.confirmar_sugestoes.executar(loja_id, corpo.erp_ids)
    return ResultadoLoteSaida(entraram=lote.entraram, ignorados=lote.ignorados)


@router.post(f"{_BASE}/pendentes/{{erp_id}}/confirmar", response_model=ResultadoCadastroSaida)
async def confirmar_pendente(
    loja_id: UUID, erp_id: int, corpo: ConfirmarEntrada, casos: Casos
) -> ResultadoCadastroSaida:
    """Confirma o aparelho: entra no estoque e a regra vale para os iguais. 409 `ja_resolvido`;
    422 `confirmacao_incompleta` (com `motivos`) se ainda faltaria algo que ela nao resolve."""
    decisao = Confirmar(
        erp_produto_id=erp_id,
        modelo=corpo.modelo,
        marca=corpo.marca,
        capacidade=Capacidade(corpo.capacidade_gb),
        condicao=corpo.condicao,
        cor=corpo.cor or None,
    )
    return _resultado(await casos.resolver.executar(loja_id, erp_id, decisao))


@router.post(f"{_BASE}/pendentes/{{erp_id}}/nao-celular", response_model=ResultadoCadastroSaida)
async def nao_e_celular(loja_id: UUID, erp_id: int, casos: Casos) -> ResultadoCadastroSaida:
    return _resultado(await casos.resolver.executar(loja_id, erp_id, NaoECelular(erp_id)))


@router.post(f"{_BASE}/ignorados/{{erp_id}}/voltar", status_code=204)
async def voltar_para_a_fila(loja_id: UUID, erp_id: int, casos: Casos) -> Response:
    """Tira o item de "nao e celular": volta na proxima sincronizacao. 404 se nao estava la."""
    await casos.voltar.executar(loja_id, erp_id)
    return Response(status_code=204)


@router.get(f"{_BASE}/importados", response_model=list[ImportadoSaida])
async def listar_importados(
    loja_id: UUID, casos: Casos, busca: Annotated[str | None, Query(max_length=100)] = None
) -> list[ImportadoSaida]:
    return [_importado(v) for v in await casos.importados.executar(loja_id, busca)]


@router.put(f"{_BASE}/importados/{{sku}}", response_model=ImportadoSaida)
async def corrigir_importado(
    loja_id: UUID, sku: str, corpo: CorrigirImportadoEntrada, casos: Casos
) -> ImportadoSaida:
    """Corrige modelo, marca, capacidade, cor ou estado; preco e quantidade vem sempre do ERP."""
    correcao = CorrecaoItem(
        modelo=corpo.modelo,
        marca=corpo.marca,
        capacidade=None if corpo.capacidade_gb is None else Capacidade(corpo.capacidade_gb),
        condicao=corpo.condicao,
        cor=corpo.cor,
    )
    await casos.corrigir.executar(loja_id, sku, correcao)  # 404 se nao e importado
    for v in await casos.importados.executar(loja_id, None):
        if v.sku == sku:
            return _importado(v)
    raise AssertionError("o item corrigido sumiu da lista")  # pragma: no cover
