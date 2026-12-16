"""Casos de uso do cadastro do ERP por loja (spec 042 e 049): classificar, confirmar, corrigir,
consultar, voltar da lista de ignorados, confirmar sugestoes em lote, listar importados e alertas.

Resolvem a fila de pendentes e ajustam as regras da loja. A decisao vira regra pelo dominio
(`aplicar_decisao`); depois a fila guardada e traduzida de novo com as regras novas: o que vira
aparelho entra no estoque, o que vira descarte sai da fila e o que ainda falta continua pendente.
Cada caso de uso fecha a transacao com o `commit` recebido (regras, fila e estoque entram juntos).
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass, replace
from datetime import datetime
from uuid import UUID

from app.application.cadastro_erp_portas import RepositorioCadastroErp
from app.application.catalogo_estoque import normalizar_catalogo
from app.application.config.modelos import LinhaEstoqueLocal
from app.application.config.portas import RepositorioConexaoErp, RepositorioEstoqueLocal
from app.application.onboarding.portas import SituacaoLojas
from app.application.relogio import RelogioParedePort
from app.domain.cadastro_erp import (
    AlertaErp,
    AparelhoTraduzido,
    ClassificarDisponibilidade,
    ClassificarTipo,
    Confirmar,
    CorrecaoItem,
    Corrigir,
    Descartado,
    MotivoPendencia,
    NaoECelular,
    Pendente,
    PendenteGuardado,
    RegrasCadastroErp,
    StatusSugestao,
    VistosErp,
)
from app.domain.cadastro_erp import VoltarParaFila as DecisaoVoltarParaFila
from app.domain.cadastro_erp_traducao import aplicar_decisao, normalizar_texto, traduzir
from app.domain.cadastro_erp_validacao import avaliar_alertas, sugestao_completa
from app.domain.conexao_erp import ConexaoErp
from app.domain.estoque import Condicao
from app.domain.valores import Capacidade, Dinheiro, ModeloAparelho

Acao = Callable[[], Awaitable[None]]


async def _nada() -> None:
    return None


class PendenteJaResolvido(Exception):
    """O pendente nao esta mais na fila (alguem ja o resolveu ou ele saiu do ERP)."""

    def __init__(self, erp_produto_id: int) -> None:
        super().__init__(f"O item {erp_produto_id} não está mais na fila de pendentes.")
        self.erp_produto_id = erp_produto_id


class ConfirmacaoIncompleta(Exception):
    """Mesmo com a confirmacao o item continua pendente (falta algo que ela nao resolve)."""

    def __init__(self, motivos: tuple[MotivoPendencia, ...]) -> None:
        super().__init__("O item ainda ficaria pendente: " + ", ".join(m.value for m in motivos))
        self.motivos = motivos


class ItemNaoImportado(Exception):
    """O SKU nao e uma linha do estoque importada do ERP (so essas se corrigem aqui)."""

    def __init__(self, sku: str) -> None:
        super().__init__(f"O SKU {sku} não é um aparelho importado do ERP.")
        self.sku = sku


class NaoEstavaIgnorado(Exception):
    """O item nao esta na lista de "nao e celular" (ja voltou ou nunca foi marcado)."""

    def __init__(self, erp_produto_id: int) -> None:
        super().__init__(f"O item {erp_produto_id} não está na lista de ignorados.")
        self.erp_produto_id = erp_produto_id


class LojaSemConexaoErp(Exception):
    """A loja ainda nao configurou a conexao com o ERP."""


@dataclass(frozen=True, slots=True)
class ResultadoCadastro:
    """O que a re-traducao da fila fez (inclui o item confirmado, quando houve)."""

    entraram: int = 0
    descartados: int = 0
    pendentes: int = 0


@dataclass(frozen=True, slots=True)
class ResultadoLote:
    """Confirmar sugestoes em lote: quantos aparelhos entraram e que ids ficaram de fora
    (sem sugestao completa, ja resolvidos ou que ainda ficariam pendentes)."""

    entraram: int
    ignorados: list[int]


@dataclass(frozen=True, slots=True)
class ImportadoView:
    """Um aparelho que a sincronizacao trouxe do ERP, como a tela de importados mostra."""

    sku: str
    erp_produto_id: int
    modelo: str
    marca: str
    capacidade: Capacidade
    cor: str
    condicao: Condicao
    preco_pix: Dinheiro
    quantidade: int
    bateria_pct: int | None
    corrigido: bool
    """Ha correcao da loja para este item."""


@dataclass(frozen=True, slots=True)
class AlertasView:
    alertas: frozenset[AlertaErp]
    pendentes: int


@dataclass(frozen=True, slots=True)
class ResumoCadastro:
    regras: RegrasCadastroErp
    vistos: VistosErp | None
    pendentes: list[PendenteGuardado]
    alertas: frozenset[AlertaErp]


def linha_do_aparelho(aparelho: AparelhoTraduzido) -> LinhaEstoqueLocal:
    """Linha do estoque local de um aparelho traduzido (cor no nome canonico do catalogo)."""
    linha = LinhaEstoqueLocal(
        sku=aparelho.sku,
        modelo=aparelho.modelo,
        capacidade=aparelho.capacidade,
        cor=aparelho.cor,
        condicao=aparelho.condicao,
        preco_pix=aparelho.preco,
        quantidade=aparelho.quantidade,
        bateria_pct=aparelho.bateria_pct,
        erp_produto_id=aparelho.erp_produto_id,
    )
    return normalizar_catalogo([linha]).linhas[0]


async def _retraduzir_fila(
    cadastro: RepositorioCadastroErp,
    estoque: RepositorioEstoqueLocal,
    loja_id: UUID,
    regras: RegrasCadastroErp,
    *,
    em: datetime,
) -> ResultadoCadastro:
    """Traduz de novo os pendentes guardados com as regras dadas e aplica o resultado."""
    entraram = descartados = 0
    ainda: list[Pendente] = []
    mudou = False
    for guardado in await cadastro.listar_pendentes(loja_id):
        traducao = traduzir(guardado.pendente.item, regras)
        if isinstance(traducao, AparelhoTraduzido):
            await estoque.atualizar_linha(loja_id, traducao.sku, linha_do_aparelho(traducao))
            await cadastro.remover_pendente(loja_id, traducao.erp_produto_id)
            entraram += 1
            mudou = True
        elif isinstance(traducao, Descartado):
            await cadastro.remover_pendente(loja_id, guardado.pendente.item.erp_produto_id)
            descartados += 1
            mudou = True
        else:
            ainda.append(traducao)
            mudou = mudou or traducao != guardado.pendente
    if mudou and ainda:
        # mesma assinatura: a fila mantem a data e a sugestao e so atualiza os motivos
        vistos = await cadastro.obter_vistos(loja_id) or VistosErp(tipos=(), disponibilidades=())
        await cadastro.registrar_leitura(loja_id, ainda, vistos, em=em)
    return ResultadoCadastro(entraram, descartados, len(ainda))


class ClassificarCadastro:
    """Ensina um tipo ("ANDROID" e celular) ou um texto de disponibilidade e resolve a fila."""

    def __init__(
        self,
        cadastro: RepositorioCadastroErp,
        estoque: RepositorioEstoqueLocal,
        relogio: RelogioParedePort,
        *,
        commit: Acao | None = None,
    ) -> None:
        self._cadastro = cadastro
        self._estoque = estoque
        self._relogio = relogio
        self._commit = commit or _nada

    async def executar(
        self, loja_id: UUID, decisao: ClassificarTipo | ClassificarDisponibilidade
    ) -> ResultadoCadastro:
        em = self._relogio.agora()
        regras = aplicar_decisao(await self._cadastro.obter_regras(loja_id), decisao, None)
        await self._cadastro.salvar_regras(loja_id, regras, em=em)
        resultado = await _retraduzir_fila(self._cadastro, self._estoque, loja_id, regras, em=em)
        await self._commit()
        return resultado


class ResolverPendente:
    """Confirma um pendente (entra no estoque na hora) ou o marca como "nao e celular"."""

    def __init__(
        self,
        cadastro: RepositorioCadastroErp,
        estoque: RepositorioEstoqueLocal,
        relogio: RelogioParedePort,
        *,
        commit: Acao | None = None,
    ) -> None:
        self._cadastro = cadastro
        self._estoque = estoque
        self._relogio = relogio
        self._commit = commit or _nada

    async def executar(
        self, loja_id: UUID, erp_produto_id: int, decisao: Confirmar | NaoECelular
    ) -> ResultadoCadastro:
        if decisao.erp_produto_id != erp_produto_id:
            raise ValueError("a decisão é de outro item")
        guardado = await self._cadastro.obter_pendente(loja_id, erp_produto_id)
        if guardado is None:
            raise PendenteJaResolvido(erp_produto_id)
        item = guardado.pendente.item
        em = self._relogio.agora()
        regras = aplicar_decisao(await self._cadastro.obter_regras(loja_id), decisao, item)

        entrou = 0
        descartado = 0
        if isinstance(decisao, Confirmar):
            traducao = traduzir(item, regras)
            if isinstance(traducao, Pendente):
                raise ConfirmacaoIncompleta(traducao.motivos)  # nada foi gravado ainda
            if isinstance(traducao, AparelhoTraduzido):
                await self._estoque.atualizar_linha(
                    loja_id, traducao.sku, linha_do_aparelho(traducao)
                )
                entrou = 1
            else:
                descartado = 1
        else:
            descartado = 1

        await self._cadastro.salvar_regras(loja_id, regras, em=em)
        await self._cadastro.remover_pendente(loja_id, erp_produto_id)
        resto = await _retraduzir_fila(self._cadastro, self._estoque, loja_id, regras, em=em)
        await self._commit()
        return ResultadoCadastro(
            entraram=entrou + resto.entraram,
            descartados=descartado + resto.descartados,
            pendentes=resto.pendentes,
        )


class CorrigirItemImportado:
    """Corrige modelo, marca, capacidade, cor ou estado de um aparelho ja importado do ERP.

    Preco e quantidade nao se corrigem (nao existem em `CorrecaoItem`): vem sempre do ERP.
    """

    def __init__(
        self,
        cadastro: RepositorioCadastroErp,
        estoque: RepositorioEstoqueLocal,
        relogio: RelogioParedePort,
        *,
        commit: Acao | None = None,
    ) -> None:
        self._cadastro = cadastro
        self._estoque = estoque
        self._relogio = relogio
        self._commit = commit or _nada

    async def executar(self, loja_id: UUID, sku: str, correcao: CorrecaoItem) -> None:
        linha = next((ln for ln in await self._estoque.listar(loja_id) if ln.sku == sku), None)
        if linha is None or linha.erp_produto_id is None:
            raise ItemNaoImportado(sku)
        erp_id = linha.erp_produto_id
        regras = await self._cadastro.obter_regras(loja_id)

        anterior = regras.correcoes.get(erp_id)
        if anterior is not None:  # corrigir de novo nao apaga o que ja foi corrigido
            correcao = replace(
                correcao,
                modelo=correcao.modelo or anterior.modelo,
                marca=correcao.marca or anterior.marca,
                capacidade=correcao.capacidade or anterior.capacidade,
                condicao=correcao.condicao or anterior.condicao,
                cor=correcao.cor or anterior.cor,
            )
        if correcao.modelo or correcao.marca:
            # o painel manda so o que mudou: o campo que nao veio e o atual da linha, para a
            # regra do modelo valer para os proximos do mesmo nome (revisao do PR #484)
            correcao = replace(
                correcao,
                modelo=correcao.modelo or linha.modelo.nome,
                marca=correcao.marca or linha.modelo.marca,
            )
        pendente = await self._cadastro.obter_pendente(loja_id, erp_id)
        item = None if pendente is None else pendente.pendente.item
        chave_modelo = None
        if item is None:
            # EQ-315: a ultima sincronizacao guardou a assinatura e a chave do modelo do importado
            vistos = await self._cadastro.obter_vistos(loja_id)
            visto = None if vistos is None else vistos.importados.get(erp_id)
            if visto is not None:
                correcao = replace(correcao, assinatura=visto.assinatura)
                chave_modelo = visto.chave_modelo
        novas = aplicar_decisao(regras, Corrigir(erp_id, correcao, chave_modelo), item)

        await self._estoque.atualizar_linha(loja_id, sku, self._corrigida(linha, correcao))
        await self._cadastro.salvar_regras(loja_id, novas, em=self._relogio.agora())
        await self._commit()

    @staticmethod
    def _corrigida(linha: LinhaEstoqueLocal, correcao: CorrecaoItem) -> LinhaEstoqueLocal:
        modelo = linha.modelo
        if correcao.modelo or correcao.marca:
            modelo = ModeloAparelho.de(
                correcao.modelo or modelo.nome, correcao.marca or modelo.marca
            )
        condicao = correcao.condicao or linha.condicao
        nova = replace(
            linha,
            modelo=modelo,
            capacidade=correcao.capacidade or linha.capacidade,
            condicao=condicao,
            cor=correcao.cor or linha.cor,
            bateria_pct=linha.bateria_pct if condicao is Condicao.SEMINOVO else None,
        )
        return normalizar_catalogo([nova]).linhas[0]


async def _alertas_da_conexao(
    cadastro: RepositorioCadastroErp,
    conexao: ConexaoErp,
    loja_id: UUID,
    relogio: RelogioParedePort,
) -> frozenset[AlertaErp]:
    relatorio = conexao.ultimo_relatorio or {}
    importados = relatorio.get("importados")
    return avaliar_alertas(
        importados_ultima=importados if isinstance(importados, int) else None,
        queda_forte=bool(relatorio.get("queda_forte")),
        pendente_mais_antigo=await cadastro.pendente_mais_antigo(loja_id),
        agora=relogio.agora(),
    )


class ConsultarCadastro:
    """Regras, o que a loja tem no ERP, fila de pendentes e alertas (so leitura)."""

    def __init__(
        self,
        cadastro: RepositorioCadastroErp,
        conexoes: RepositorioConexaoErp,
        relogio: RelogioParedePort,
    ) -> None:
        self._cadastro = cadastro
        self._conexoes = conexoes
        self._relogio = relogio

    async def executar(self, loja_id: UUID) -> ResumoCadastro:
        conexao = await self._conexoes.obter(loja_id)
        if conexao is None:
            raise LojaSemConexaoErp
        return ResumoCadastro(
            regras=await self._cadastro.obter_regras(loja_id),
            vistos=await self._cadastro.obter_vistos(loja_id),
            pendentes=await self._cadastro.listar_pendentes(loja_id),
            alertas=await _alertas_da_conexao(self._cadastro, conexao, loja_id, self._relogio),
        )


class AlertasCadastro:
    """Alertas do cadastro para a faixa do painel (uma loja) e o selo da tela Lojas (varias).

    Loja sem conexao com o ERP nao tem alerta nem pendentes (nao ha o que revisar).
    """

    def __init__(
        self,
        cadastro: RepositorioCadastroErp,
        conexoes: RepositorioConexaoErp,
        relogio: RelogioParedePort,
    ) -> None:
        self._cadastro = cadastro
        self._conexoes = conexoes
        self._relogio = relogio

    async def da_loja(self, loja_id: UUID) -> AlertasView:
        conexao = await self._conexoes.obter(loja_id)
        if conexao is None:
            return AlertasView(alertas=frozenset(), pendentes=0)
        return AlertasView(
            alertas=await _alertas_da_conexao(self._cadastro, conexao, loja_id, self._relogio),
            pendentes=len(await self._cadastro.listar_pendentes(loja_id)),
        )

    async def das_lojas(self, loja_ids: Sequence[UUID]) -> dict[UUID, bool]:
        """`erp_atencao` de cada loja: ha algum alerta do cadastro."""
        atencao: dict[UUID, bool] = {}
        for loja_id in loja_ids:
            conexao = await self._conexoes.obter(loja_id)
            atencao[loja_id] = conexao is not None and bool(
                await _alertas_da_conexao(self._cadastro, conexao, loja_id, self._relogio)
            )
        return atencao


class VoltarParaFila:
    """Tira um item da lista de "nao e celular": ele volta na proxima sincronizacao."""

    def __init__(
        self,
        cadastro: RepositorioCadastroErp,
        relogio: RelogioParedePort,
        *,
        commit: Acao | None = None,
    ) -> None:
        self._cadastro = cadastro
        self._relogio = relogio
        self._commit = commit or _nada

    async def executar(self, loja_id: UUID, erp_produto_id: int) -> None:
        regras = await self._cadastro.obter_regras(loja_id)
        if erp_produto_id not in regras.ignorados:
            raise NaoEstavaIgnorado(erp_produto_id)
        novas = aplicar_decisao(regras, DecisaoVoltarParaFila(erp_produto_id), None)
        await self._cadastro.salvar_regras(loja_id, novas, em=self._relogio.agora())
        await self._commit()


class ConfirmarSugestoes:
    """Confirma de uma vez as sugestoes da IA que ja vem completas (sem digitar nada).

    So entra o pendente com sugestao `SUGERIDA` e completa (modelo, marca, capacidade e
    condicao). Cada confirmacao e o `ResolverPendente` de sempre (um commit por item), entao
    confirmar o modelo de um ensina o modelo aos demais iguais. O que nao passa volta em
    `ignorados`, para a tela mostrar. `entraram` conta tudo o que entrou no estoque, inclusive
    quem entrou pela regra recem-aprendida (esse nao volta em `ignorados`).
    """

    def __init__(self, cadastro: RepositorioCadastroErp, resolver: ResolverPendente) -> None:
        self._cadastro = cadastro
        self._resolver = resolver

    async def executar(self, loja_id: UUID, erp_ids: Sequence[int]) -> ResultadoLote:
        na_fila = {
            g.pendente.item.erp_produto_id for g in await self._cadastro.listar_pendentes(loja_id)
        }
        entraram = 0
        ignorados: list[int] = []
        for erp_id in dict.fromkeys(erp_ids):
            if erp_id not in na_fila:
                ignorados.append(erp_id)
                continue
            guardado = await self._cadastro.obter_pendente(loja_id, erp_id)
            if guardado is None:
                continue  # saiu da fila pela regra que um item anterior do lote ensinou
            confirmar = _confirmacao_da_sugestao(guardado)
            if confirmar is None:
                ignorados.append(erp_id)
                continue
            try:
                resultado = await self._resolver.executar(loja_id, erp_id, confirmar)
            except (PendenteJaResolvido, ConfirmacaoIncompleta):
                ignorados.append(erp_id)
                continue
            entraram += resultado.entraram
        return ResultadoLote(entraram=entraram, ignorados=ignorados)


def _confirmacao_da_sugestao(guardado: PendenteGuardado) -> Confirmar | None:
    sugestao = guardado.sugestao
    if guardado.status_sugestao is not StatusSugestao.SUGERIDA or sugestao is None:
        return None
    if not sugestao_completa(sugestao):
        return None
    assert sugestao.marca is not None and sugestao.capacidade is not None
    assert sugestao.condicao is not None
    return Confirmar(
        erp_produto_id=guardado.pendente.item.erp_produto_id,
        modelo=sugestao.modelo.strip(),
        marca=sugestao.marca,
        capacidade=sugestao.capacidade,
        condicao=sugestao.condicao,
        cor=sugestao.cor,
    )


class ListarImportados:
    """Aparelhos que a sincronizacao trouxe do ERP, com busca por modelo ou marca."""

    def __init__(self, cadastro: RepositorioCadastroErp, estoque: RepositorioEstoqueLocal) -> None:
        self._cadastro = cadastro
        self._estoque = estoque

    async def executar(self, loja_id: UUID, busca: str | None) -> list[ImportadoView]:
        palavras = normalizar_texto(busca or "").split()
        corrigidos = (await self._cadastro.obter_regras(loja_id)).correcoes
        views: list[ImportadoView] = []
        for linha in await self._estoque.listar(loja_id):
            if linha.erp_produto_id is None:
                continue  # planilha e painel nao se corrigem aqui
            alvo = normalizar_texto(f"{linha.modelo.marca} {linha.modelo.nome}")
            if not all(p in alvo for p in palavras):
                continue
            views.append(
                ImportadoView(
                    sku=linha.sku,
                    erp_produto_id=linha.erp_produto_id,
                    modelo=linha.modelo.nome,
                    marca=linha.modelo.marca,
                    capacidade=linha.capacidade,
                    cor=linha.cor,
                    condicao=linha.condicao,
                    preco_pix=linha.preco_pix,
                    quantidade=linha.quantidade,
                    bateria_pct=linha.bateria_pct,
                    corrigido=linha.erp_produto_id in corrigidos,
                )
            )
        return sorted(
            views,
            key=lambda v: (v.marca.casefold(), v.modelo.casefold(), int(v.capacidade), v.sku),
        )


@dataclass(frozen=True, slots=True)
class CasosCadastroErp:
    """Os casos de uso montados para uma sessao (o comando da equipe usa este pacote)."""

    classificar: ClassificarCadastro
    resolver: ResolverPendente
    corrigir: CorrigirItemImportado
    consultar: ConsultarCadastro
    voltar: VoltarParaFila
    confirmar_sugestoes: ConfirmarSugestoes
    importados: ListarImportados
    alertas: AlertasCadastro
    conexoes: RepositorioConexaoErp
    lojas: SituacaoLojas
