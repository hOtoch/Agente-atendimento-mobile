"""Rotas REST da configuracao da loja e do checklist de onboarding."""

from __future__ import annotations

from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.inbound.http import schemas_config as s
from app.application.config.casos_de_uso import CasosDeUsoConfig, EstadoTaxas
from app.application.config.entradas import (
    EntradaLinhaEstoque,
    EntradaLinhaMapeamento,
    EntradaLinhaTroca,
    EntradaPagamento,
    EntradaPreco,
    EntradaTaxa,
    EntradaVendedor,
)
from app.application.config.modelos import (
    ConfigPreco,
    LinhaEstoqueLocal,
    LinhaMapeamentoSku,
    PagamentoLoja,
    PerfilLoja,
    VendedorLoja,
)
from app.application.taxas_erp import PuxarTaxasErp
from app.domain.desconto import PoliticaDesconto, RegraOportunidadeUnica
from app.domain.pagamento import (
    DescontoPix,
    DescontoPixNenhum,
    DescontoPixPercentual,
    DescontoPixValor,
    ParcelaAte,
    TabelaTaxas,
)
from app.domain.troca import SEM, DescontoTroca, LinhaTroca, TabelaTroca
from app.domain.valores import Dinheiro
from app.infra.dependencias import (
    get_casos_config,
    get_puxar_taxas_erp,
    get_session,
    loja_autorizada_admin_altera,
)

router = APIRouter(tags=["config"], dependencies=[Depends(loja_autorizada_admin_altera)])

Casos = Annotated[CasosDeUsoConfig, Depends(get_casos_config)]
Sessao = Annotated[AsyncSession, Depends(get_session)]
Puxar = Annotated[PuxarTaxasErp, Depends(get_puxar_taxas_erp)]


# --- dominio -> schema ------------------------------------------------------------------------


def _perfil_out(p: PerfilLoja) -> s.PerfilSchema:
    return s.PerfilSchema(
        nome_exibicao=p.nome_exibicao,
        tom_de_voz=p.tom_de_voz,
        endereco=p.endereco,
        horarios=dict(p.horarios),
        whatsapp_contato=p.whatsapp_contato,
        responder_em_audio=p.responder_em_audio,
        garantia=p.garantia,
        entrega_motoboy=p.entrega_motoboy,
        entrega_observacao=p.entrega_observacao,
        nome_atendente=p.nome_atendente,
        papel_atendente=p.papel_atendente,
        comandos_cliente_ativos=p.comandos_cliente_ativos,
        programa_indicacao=p.programa_indicacao,
        nota_fiscal=p.nota_fiscal,
        nota_fiscal_observacao=p.nota_fiscal_observacao,
        garantia_novo=p.garantia_novo,
        garantia_seminovo=p.garantia_seminovo,
        outras_informacoes=p.outras_informacoes,
    )


def _pix(d: DescontoPix) -> tuple[str, Decimal | None]:
    match d:
        case DescontoPixNenhum():
            return "nenhum", None
        case DescontoPixPercentual(percentual=p):
            return "percentual", p
        case DescontoPixValor(valor=v):
            return "valor", v.valor


def _preco_out(c: ConfigPreco) -> s.PrecoSchema:
    tipo, valor = _pix(c.regras.desconto_pix)
    pol: PoliticaDesconto = c.politica
    op: RegraOportunidadeUnica = c.oportunidade
    return s.PrecoSchema(
        max_parcelas=c.regras.max_parcelas,
        repassa_taxa=c.regras.repassa_taxa,
        desconto_pix_tipo=tipo,
        desconto_pix_valor=valor,
        aceita_entrada_mais_cartao=c.regras.aceita_entrada_mais_cartao,
        desconto_teto=pol.teto.valor,
        desconto_degrau=pol.degrau.valor,
        desconto_teto_pct=pol.teto_pct,
        oportunidade_ativa=op.ativa,
        oportunidade_dias_minimos=op.dias_minimos,
        oportunidade_valor=op.valor.valor,
        oportunidade_conta_no_teto=op.conta_no_teto,
        regra_debito=c.regras.regra_debito.value,
        desconto_debito_pct=c.regras.desconto_debito_pct,
        sem_juros_ate=c.regras.sem_juros_ate,
    )


def _pagamento_out(p: PagamentoLoja) -> s.PagamentoSchema:
    chave = p.chave_pix
    return s.PagamentoSchema(
        aceita_pix=p.formas.pix,
        aceita_debito=p.formas.debito,
        aceita_credito=p.formas.credito,
        aceita_entrada_mais_credito=p.formas.entrada_mais_credito,
        chave_pix_tipo=None if chave is None else chave.tipo.value,
        chave_pix=None if chave is None else chave.chave,
        chave_pix_favorecido=None if chave is None else chave.favorecido,
        moedas=[m.value for m in p.moedas],
    )


def taxas_out(t: TabelaTaxas, estado: EstadoTaxas, *, erp_conectado: bool) -> s.TaxasSchema:
    itens = sorted(t.taxas.items(), key=lambda kv: (str(kv[0][0]).zfill(2), kv[0][1].value))
    return s.TaxasSchema(
        taxas=[
            s.TaxaSchema(chave=chave, bandeira=bandeira.value, taxa_pct=pct)
            for (chave, bandeira), pct in itens
        ],
        origem=estado.origem,
        sincronizadas_em=estado.sincronizadas_em,
        avisos=list(estado.avisos),
        erp_conectado=erp_conectado,
    )


def _desc(d: DescontoTroca) -> tuple[Decimal | None, bool]:
    if d is SEM:
        return None, True
    if not isinstance(d, Dinheiro):
        raise TypeError(f"desconto de troca inesperado: {d!r}")
    return d.valor, False


def _linha_troca_out(x: LinhaTroca) -> s.LinhaTrocaSchema:
    tela, tela_sem = _desc(x.desconto_tela)
    traseira, traseira_sem = _desc(x.desconto_traseira)
    carcaca, carcaca_sem = _desc(x.desconto_carcaca)
    bateria, bateria_sem = _desc(x.desconto_bateria)
    return s.LinhaTrocaSchema(
        marca=x.modelo.marca,
        modelo=x.modelo.nome,
        capacidade_gb=int(x.capacidade),
        valor_sem_detalhes=x.valor_sem_detalhes.valor,
        desconto_tela=tela,
        desconto_tela_sem=tela_sem,
        desconto_traseira=traseira,
        desconto_traseira_sem=traseira_sem,
        desconto_carcaca=carcaca,
        desconto_carcaca_sem=carcaca_sem,
        desconto_bateria=bateria,
        desconto_bateria_sem=bateria_sem,
        limite_bateria_pct=x.limite_bateria_pct,
    )


def _troca_out(t: TabelaTroca) -> s.TrocaSchema:
    return s.TrocaSchema(
        tabela_troca=[_linha_troca_out(x) for x in (*t.linhas_apple, *t.linhas_outras_marcas)],
        mostrar_valor_troca=t.mostrar_valor_troca,
    )


def _estoque_out(
    linhas: list[LinhaEstoqueLocal], origem: Literal["erp", "loja"] = "loja"
) -> s.EstoqueSaidaSchema:
    return s.EstoqueSaidaSchema(
        origem=origem,
        estoque=[
            s.LinhaEstoqueSchema(
                sku=x.sku,
                marca=x.modelo.marca,
                modelo=x.modelo.nome,
                capacidade_gb=int(x.capacidade),
                cor=x.cor,
                condicao=x.condicao.value,
                preco_pix=x.preco_pix.valor,
                quantidade=x.quantidade,
                bateria_pct=x.bateria_pct,
            )
            for x in linhas
        ],
    )


def _mapeamento_out(linhas: list[LinhaMapeamentoSku]) -> s.MapeamentoSchema:
    return s.MapeamentoSchema(
        mapeamento_sku=[
            s.LinhaMapeamentoSchema(
                sku_externo=x.sku_externo,
                marca=x.modelo.marca,
                modelo=x.modelo.nome,
                capacidade_gb=int(x.capacidade),
                cor=x.cor,
                condicao=x.condicao.value,
            )
            for x in linhas
        ]
    )


def _vendedores_out(vendedores: list[VendedorLoja]) -> s.VendedoresSchema:
    return s.VendedoresSchema(
        vendedores=[
            s.VendedorSchema(
                id=v.id,
                nome=v.nome,
                telefone=v.telefone,
                peso_percentual=v.peso_percentual,
                ativo=v.ativo,
                codigo_erp=v.codigo_erp,
            )
            for v in vendedores
        ]
    )


# --- rotas ------------------------------------------------------------------------------------


@router.get("/lojas/{loja_id}/config/perfil", response_model=s.PerfilSchema | None)
async def obter_perfil(loja_id: UUID, casos: Casos) -> s.PerfilSchema | None:
    perfil = await casos.obter_perfil(loja_id)
    return None if perfil is None else _perfil_out(perfil)


@router.put("/lojas/{loja_id}/config/perfil", response_model=s.PerfilSchema)
async def atualizar_perfil(
    loja_id: UUID, corpo: s.PerfilSchema, casos: Casos, sessao: Sessao
) -> s.PerfilSchema:
    perfil = await casos.atualizar_perfil_sem_horario(loja_id, PerfilLoja(**corpo.model_dump()))
    await sessao.commit()
    return _perfil_out(perfil)


@router.get("/lojas/{loja_id}/config/preco", response_model=s.PrecoSchema | None)
async def obter_preco(loja_id: UUID, casos: Casos) -> s.PrecoSchema | None:
    config = await casos.obter_preco(loja_id)
    return None if config is None else _preco_out(config)


@router.put("/lojas/{loja_id}/config/preco", response_model=s.PrecoSchema)
async def atualizar_preco(
    loja_id: UUID, corpo: s.PrecoSchema, casos: Casos, sessao: Sessao
) -> s.PrecoSchema:
    config = await casos.atualizar_preco(loja_id, EntradaPreco(**corpo.model_dump()))
    await sessao.commit()
    return _preco_out(config)


def _parcela_exemplo(p: ParcelaAte | None) -> s.ParcelaExemploSchema | None:
    if p is None:
        return None
    return s.ParcelaExemploSchema(parcelas=p.parcelas, valor_parcela=p.valor_parcela.valor)


@router.post("/lojas/{loja_id}/config/preco/exemplo", response_model=s.ExemploPrecoSchema)
async def exemplo_preco(
    loja_id: UUID, corpo: s.ExemploPrecoIn, casos: Casos
) -> s.ExemploPrecoSchema:
    """Calcula o "Como o cliente vai ver" com as regras do formulario, sem gravar nada."""
    dados = corpo.model_dump(exclude={"preco_exemplo"})
    ex = await casos.exemplo_preco(loja_id, EntradaPreco(**dados), corpo.preco_exemplo)
    return s.ExemploPrecoSchema(
        preco=ex.preco.valor,
        pix=ex.pix.valor,
        debito=None if ex.debito is None else ex.debito.valor,
        parcela_maxima=_parcela_exemplo(ex.parcela_maxima),
        sem_juros=_parcela_exemplo(ex.sem_juros),
        depende_de_taxas=ex.depende_de_taxas,
    )


@router.get("/lojas/{loja_id}/config/pagamento", response_model=s.PagamentoSchema)
async def obter_pagamento(loja_id: UUID, casos: Casos) -> s.PagamentoSchema:
    return _pagamento_out(await casos.obter_pagamento(loja_id))


@router.put("/lojas/{loja_id}/config/pagamento", response_model=s.PagamentoSchema)
async def atualizar_pagamento(
    loja_id: UUID, corpo: s.PagamentoIn, casos: Casos, sessao: Sessao
) -> s.PagamentoSchema:
    pagamento = await casos.atualizar_pagamento(loja_id, EntradaPagamento(**corpo.model_dump()))
    await sessao.commit()
    return _pagamento_out(pagamento)


@router.get("/lojas/{loja_id}/config/taxas", response_model=s.TaxasSchema)
async def obter_taxas(loja_id: UUID, casos: Casos, puxar: Puxar) -> s.TaxasSchema:
    return taxas_out(
        await casos.obter_taxas(loja_id),
        await casos.estado_taxas(loja_id),
        erp_conectado=await puxar.disponivel(loja_id),
    )


@router.put("/lojas/{loja_id}/config/taxas", response_model=s.TaxasSchema)
async def atualizar_taxas(
    loja_id: UUID, corpo: s.TaxasSchema, casos: Casos, sessao: Sessao, puxar: Puxar
) -> s.TaxasSchema:
    # so `taxas` entra: origem, datas, avisos e `erp_conectado` sao somente leitura
    taxas = await casos.atualizar_taxas(
        loja_id, [EntradaTaxa(**t.model_dump()) for t in corpo.taxas]
    )
    await sessao.commit()
    return taxas_out(
        taxas, await casos.estado_taxas(loja_id), erp_conectado=await puxar.disponivel(loja_id)
    )


@router.get("/lojas/{loja_id}/config/troca", response_model=s.TrocaSchema)
async def obter_troca(loja_id: UUID, casos: Casos) -> s.TrocaSchema:
    return _troca_out(await casos.obter_troca(loja_id))


@router.put("/lojas/{loja_id}/config/troca", response_model=s.TrocaSchema)
async def atualizar_troca(
    loja_id: UUID, corpo: s.TrocaSchema, casos: Casos, sessao: Sessao
) -> s.TrocaSchema:
    tabela = await casos.atualizar_troca(
        loja_id,
        [EntradaLinhaTroca(**x.model_dump()) for x in corpo.tabela_troca],
        mostrar_valor_troca=corpo.mostrar_valor_troca,
    )
    await sessao.commit()
    return _troca_out(tabela)


@router.get("/lojas/{loja_id}/config/estoque", response_model=s.EstoqueSaidaSchema)
async def obter_estoque(loja_id: UUID, casos: Casos) -> s.EstoqueSaidaSchema:
    da_loja = await casos.obter_estoque_da_loja(loja_id)
    return _estoque_out(da_loja.linhas, da_loja.origem)


@router.put("/lojas/{loja_id}/config/estoque", response_model=s.EstoqueSaidaSchema)
async def atualizar_estoque(
    loja_id: UUID, corpo: s.EstoqueSchema, casos: Casos, sessao: Sessao
) -> s.EstoqueSaidaSchema:
    linhas = await casos.atualizar_estoque(
        loja_id, [EntradaLinhaEstoque(**x.model_dump()) for x in corpo.estoque]
    )
    await sessao.commit()
    return _estoque_out(linhas)


@router.get("/lojas/{loja_id}/config/mapeamento-sku", response_model=s.MapeamentoSchema)
async def obter_mapeamento(loja_id: UUID, casos: Casos) -> s.MapeamentoSchema:
    return _mapeamento_out(await casos.obter_mapeamento(loja_id))


@router.put("/lojas/{loja_id}/config/mapeamento-sku", response_model=s.MapeamentoSchema)
async def atualizar_mapeamento(
    loja_id: UUID, corpo: s.MapeamentoSchema, casos: Casos, sessao: Sessao
) -> s.MapeamentoSchema:
    linhas = await casos.atualizar_mapeamento(
        loja_id, [EntradaLinhaMapeamento(**x.model_dump()) for x in corpo.mapeamento_sku]
    )
    await sessao.commit()
    return _mapeamento_out(linhas)


@router.get("/lojas/{loja_id}/config/vendedores", response_model=s.VendedoresSchema)
async def obter_vendedores(loja_id: UUID, casos: Casos) -> s.VendedoresSchema:
    return _vendedores_out(await casos.obter_vendedores(loja_id))


@router.put("/lojas/{loja_id}/config/vendedores", response_model=s.VendedoresSchema)
async def atualizar_vendedores(
    loja_id: UUID, corpo: s.VendedoresIn, casos: Casos, sessao: Sessao
) -> s.VendedoresSchema:
    vendedores = await casos.atualizar_vendedores(
        loja_id, [EntradaVendedor(**v.model_dump()) for v in corpo.vendedores]
    )
    await sessao.commit()
    return _vendedores_out(vendedores)


@router.get("/lojas/{loja_id}/onboarding/checklist", response_model=s.ChecklistSchema)
async def checklist(loja_id: UUID, casos: Casos) -> s.ChecklistSchema:
    itens = await casos.checklist(loja_id)
    return s.ChecklistSchema(
        itens=[
            s.ItemChecklistSchema(
                chave=i.chave, rotulo_ptbr=i.rotulo_ptbr, completo=i.completo, detalhe=i.detalhe
            )
            for i in itens
        ]
    )
