"""Validacao e montagem dos objetos de dominio a partir das entradas (coleta erros por campo)."""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import replace
from decimal import ROUND_HALF_UP, Decimal
from typing import Final
from uuid import UUID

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
    CONDICOES,
    ConfigPagamento,
    ConfigPreco,
    ErroCampo,
    ErrosDeValidacao,
    LinhaEstoqueLocal,
    LinhaMapeamentoSku,
    Moeda,
    PerfilLoja,
)
from app.domain.bandeira import Bandeira
from app.domain.chave_pix import ChavePix, ChavePixInvalida, montar_chave_pix
from app.domain.desconto import PoliticaDesconto, RegraOportunidadeUnica
from app.domain.estoque import Condicao
from app.domain.pagamento import (
    DEBITO,
    PARCELAS_MAX,
    PARCELAS_MIN,
    ChaveTaxa,
    DescontoPix,
    DescontoPixNenhum,
    DescontoPixPercentual,
    DescontoPixValor,
    RegraDebito,
    RegrasPreco,
    TabelaTaxas,
)
from app.domain.troca import SEM, DescontoTroca, LinhaTroca, TabelaTroca
from app.domain.valores import Capacidade, Dinheiro, ModeloAparelho

_CEM: Final = Decimal(100)
_ZERO: Final = Decimal(0)
_MARCA_APPLE: Final = "Apple"


def _levantar(erros: list[ErroCampo]) -> None:
    if erros:
        raise ErrosDeValidacao(erros)


def _finito(valor: Decimal) -> bool:
    return valor.is_finite()


def _int_valido(valor: object) -> bool:
    return isinstance(valor, int) and not isinstance(valor, bool)


# --- perfil -----------------------------------------------------------------------------------

LIMITES_TEXTO_PERFIL: dict[str, int] = {
    "garantia": 500,
    "entrega_observacao": 300,
    "nome_atendente": 60,
    "papel_atendente": 60,
    "programa_indicacao": 500,
    "nota_fiscal_observacao": 200,
    "garantia_novo": 300,
    "garantia_seminovo": 300,
    "outras_informacoes": 1000,
}


def validar_perfil(perfil: PerfilLoja) -> None:
    erros: list[ErroCampo] = []
    if not perfil.nome_exibicao.strip():
        erros.append(ErroCampo("nome_exibicao", "Informe o nome de exibição da loja."))
    contato = perfil.whatsapp_contato.strip()
    if contato and not 10 <= len(re.sub(r"\D", "", contato)) <= 15:
        erros.append(ErroCampo("whatsapp_contato", "WhatsApp deve ter de 10 a 15 dígitos."))
    for campo, limite in LIMITES_TEXTO_PERFIL.items():
        texto: str | None = getattr(perfil, campo)
        if texto is not None and len(texto.strip()) > limite:
            erros.append(ErroCampo(campo, f"Use no máximo {limite} caracteres."))
    _levantar(erros)


def normalizar_perfil(perfil: PerfilLoja) -> PerfilLoja:
    """Texto opcional em branco vira `None`; os demais perdem os espacos das pontas."""
    return replace(
        perfil,
        garantia=_limpar(perfil.garantia),
        entrega_observacao=_limpar(perfil.entrega_observacao),
        nome_atendente=_limpar(perfil.nome_atendente),
        papel_atendente=_limpar(perfil.papel_atendente),
        programa_indicacao=_limpar(perfil.programa_indicacao),
        nota_fiscal_observacao=_limpar(perfil.nota_fiscal_observacao),
        garantia_novo=_limpar(perfil.garantia_novo),
        garantia_seminovo=_limpar(perfil.garantia_seminovo),
        outras_informacoes=_limpar(perfil.outras_informacoes),
    )


def _limpar(texto: str | None) -> str | None:
    return (texto or "").strip() or None


# --- pagamento --------------------------------------------------------------------------------

_CAMPOS_PIX = {
    "tipo": "chave_pix_tipo",
    "chave": "chave_pix",
    "favorecido": "chave_pix_favorecido",
}


def montar_config_pagamento(e: EntradaPagamento) -> ConfigPagamento:
    """Os tres campos da chave em branco = sem chave; qualquer um preenchido valida os tres."""
    campos = (e.chave_pix_tipo, e.chave_pix, e.chave_pix_favorecido)
    chave: ChavePix | None = None
    if any((c or "").strip() for c in campos):
        try:
            chave = montar_chave_pix(*(c or "" for c in campos))
        except ChavePixInvalida as exc:
            raise ErrosDeValidacao(
                [ErroCampo(_CAMPOS_PIX[campo], mensagem) for campo, mensagem in exc.erros]
            ) from exc
    moedas = _montar_moedas(e.moedas)
    return ConfigPagamento(e.aceita_pix, e.aceita_debito, e.aceita_credito, chave, moedas)


def _montar_moedas(entradas: Sequence[str]) -> tuple[Moeda, ...]:
    """Moeda conhecida e sem repetir; a ordem dada e mantida."""
    erros: list[ErroCampo] = []
    moedas: list[Moeda] = []
    for i, texto in enumerate(entradas):
        try:
            moeda = Moeda(str(texto).strip().lower())
        except ValueError:
            erros.append(ErroCampo(f"moedas[{i}]", "Moeda deve ser 'dolar', 'guarani' ou 'peso'."))
            continue
        if moeda in moedas:
            erros.append(ErroCampo(f"moedas[{i}]", "Moeda repetida."))
            continue
        moedas.append(moeda)
    _levantar(erros)
    return tuple(moedas)


# --- preco ------------------------------------------------------------------------------------


def _montar_regra_debito(
    regra_texto: str, pct: Decimal, erros: list[ErroCampo]
) -> tuple[RegraDebito, Decimal] | None:
    """Regra conhecida; o percentual so existe (0 < pct < 100) com `desconto`, senao e 0."""
    try:
        regra = RegraDebito(regra_texto)
    except ValueError:
        erros.append(
            ErroCampo(
                "regra_debito", "Regra do débito deve ser 'normal', 'com_taxa' ou 'desconto'."
            )
        )
        return None
    if not _finito(pct):
        erros.append(ErroCampo("desconto_debito_pct", "Informe o desconto do débito."))
        return None
    if regra is not RegraDebito.DESCONTO:
        if pct != _ZERO:
            erros.append(
                ErroCampo(
                    "desconto_debito_pct", "O desconto do débito só vale com a regra 'desconto'."
                )
            )
            return None
        return regra, _ZERO
    arredondado = pct.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    if not _ZERO < arredondado < _CEM:
        erros.append(
            ErroCampo(
                "desconto_debito_pct", "Desconto do débito deve ser maior que 0 e menor que 100."
            )
        )
        return None
    return regra, arredondado


def montar_config_preco(e: EntradaPreco) -> ConfigPreco:
    erros: list[ErroCampo] = []

    if not _int_valido(e.max_parcelas) or not PARCELAS_MIN <= e.max_parcelas <= PARCELAS_MAX:
        erros.append(
            ErroCampo(
                "max_parcelas",
                f"Máximo de parcelas deve estar entre {PARCELAS_MIN} e {PARCELAS_MAX}.",
            )
        )

    desconto_pix: DescontoPix = DescontoPixNenhum()
    valor_pix = e.desconto_pix_valor
    if e.desconto_pix_tipo == "nenhum":
        pass
    elif e.desconto_pix_tipo in ("percentual", "valor"):
        if valor_pix is None or not _finito(valor_pix):
            erros.append(ErroCampo("desconto_pix_valor", "Informe o valor do desconto Pix."))
        elif e.desconto_pix_tipo == "percentual":
            if not _ZERO <= valor_pix <= _CEM:
                erros.append(
                    ErroCampo(
                        "desconto_pix_valor", "Percentual do desconto Pix deve ser de 0 a 100."
                    )
                )
            else:
                desconto_pix = DescontoPixPercentual(valor_pix)
        elif valor_pix < _ZERO:
            erros.append(ErroCampo("desconto_pix_valor", "Desconto Pix não pode ser negativo."))
        else:
            desconto_pix = DescontoPixValor(Dinheiro.de(valor_pix))
    else:
        erros.append(
            ErroCampo("desconto_pix_tipo", "Tipo deve ser 'nenhum', 'percentual' ou 'valor'.")
        )

    teto = degrau = valor_oport = None
    if not _finito(e.desconto_teto) or e.desconto_teto < _ZERO:
        erros.append(ErroCampo("desconto_teto", "Desconto máximo não pode ser negativo."))
    else:
        teto = Dinheiro.de(e.desconto_teto)
    if not _finito(e.desconto_degrau) or e.desconto_degrau <= _ZERO:
        erros.append(ErroCampo("desconto_degrau", "Degrau do desconto deve ser maior que zero."))
    else:
        degrau = Dinheiro.de(e.desconto_degrau)
        if degrau.zerado:
            erros.append(
                ErroCampo("desconto_degrau", "Degrau do desconto deve ser de ao menos R$ 0,01.")
            )
            degrau = None
    teto_pct = e.desconto_teto_pct
    if teto_pct is not None and (not _finito(teto_pct) or not _ZERO < teto_pct <= _CEM):
        erros.append(
            ErroCampo("desconto_teto_pct", "Desconto máximo em % deve ser maior que 0 e até 100.")
        )
    if not _int_valido(e.oportunidade_dias_minimos) or e.oportunidade_dias_minimos < 0:
        erros.append(ErroCampo("oportunidade_dias_minimos", "Dias mínimos não pode ser negativo."))
    if not _finito(e.oportunidade_valor) or e.oportunidade_valor < _ZERO:
        erros.append(
            ErroCampo("oportunidade_valor", "Valor da oportunidade não pode ser negativo.")
        )
    else:
        valor_oport = Dinheiro.de(e.oportunidade_valor)

    debito = _montar_regra_debito(e.regra_debito, e.desconto_debito_pct, erros)

    if not _int_valido(e.sem_juros_ate) or e.sem_juros_ate < PARCELAS_MIN:
        erros.append(ErroCampo("sem_juros_ate", "Parcelas sem juros deve ser de 1 em diante."))
    elif _int_valido(e.max_parcelas) and e.sem_juros_ate > e.max_parcelas:
        erros.append(
            ErroCampo("sem_juros_ate", "Parcelas sem juros não pode passar do máximo de parcelas.")
        )

    _levantar(erros)
    assert teto is not None
    assert degrau is not None
    assert valor_oport is not None
    assert debito is not None
    return ConfigPreco(
        RegrasPreco(
            max_parcelas=e.max_parcelas,
            repassa_taxa=e.repassa_taxa,
            desconto_pix=desconto_pix,
            aceita_entrada_mais_cartao=e.aceita_entrada_mais_cartao,
            regra_debito=debito[0],
            desconto_debito_pct=debito[1],
            sem_juros_ate=e.sem_juros_ate,
        ),
        PoliticaDesconto(teto=teto, degrau=degrau, teto_pct=teto_pct),
        RegraOportunidadeUnica(
            ativa=e.oportunidade_ativa,
            dias_minimos=e.oportunidade_dias_minimos,
            valor=valor_oport,
            conta_no_teto=e.oportunidade_conta_no_teto,
        ),
    )


# --- taxas ------------------------------------------------------------------------------------


def _parse_chave(chave: int | str) -> ChaveTaxa | None:
    if isinstance(chave, int) and not isinstance(chave, bool):
        return chave if PARCELAS_MIN <= chave <= PARCELAS_MAX else None
    texto = str(chave).strip().lower()
    if texto == DEBITO:
        return DEBITO
    if texto.isdigit() and PARCELAS_MIN <= int(texto) <= PARCELAS_MAX:
        return int(texto)
    return None


def montar_taxas(entradas: Sequence[EntradaTaxa]) -> TabelaTaxas:
    erros: list[ErroCampo] = []
    taxas: dict[tuple[ChaveTaxa, Bandeira], Decimal | None] = {}
    for i, e in enumerate(entradas):
        base = f"taxas[{i}]"
        chave = _parse_chave(e.chave)
        if chave is None:
            erros.append(
                ErroCampo(
                    f"{base}.chave",
                    f"Chave deve ser de {PARCELAS_MIN} a {PARCELAS_MAX} ou 'debito'.",
                )
            )
        try:
            bandeira: Bandeira | None = Bandeira.parse(e.bandeira)
        except ValueError:
            bandeira = None
            erros.append(ErroCampo(f"{base}.bandeira", f"Bandeira desconhecida: {e.bandeira!r}."))
        taxa_ok = True
        if e.taxa_pct is not None and (not _finito(e.taxa_pct) or not _ZERO <= e.taxa_pct <= _CEM):
            taxa_ok = False
            erros.append(ErroCampo(f"{base}.taxa_pct", "Taxa deve estar entre 0 e 100 (%)."))
        if chave is not None and bandeira is not None:
            if (chave, bandeira) in taxas:
                erros.append(
                    ErroCampo(f"{base}.bandeira", "Taxa repetida para esta chave e bandeira.")
                )
            elif taxa_ok:
                taxas[(chave, bandeira)] = e.taxa_pct
    _levantar(erros)
    return TabelaTaxas(taxas)


# --- troca ------------------------------------------------------------------------------------


def _modelo(marca: str, modelo: str, base: str, erros: list[ErroCampo]) -> ModeloAparelho | None:
    antes = len(erros)
    if not marca.strip():
        erros.append(ErroCampo(f"{base}.marca", "Informe a marca."))
    if not modelo.strip():
        erros.append(ErroCampo(f"{base}.modelo", "Informe o modelo."))
    if len(erros) > antes:
        return None
    return ModeloAparelho.de(modelo, marca)


def _capacidade(gb: int, base: str, erros: list[ErroCampo]) -> Capacidade | None:
    try:
        return Capacidade(gb)
    except (ValueError, TypeError):
        erros.append(
            ErroCampo(f"{base}.capacidade_gb", "Capacidade deve ser um inteiro positivo em GB.")
        )
        return None


def _desconto_troca(
    campo: str,
    valor: Decimal | None,
    sem: bool,
    base_valor: Dinheiro | None,
    base: str,
    erros: list[ErroCampo],
) -> DescontoTroca | None:
    caminho = f"{base}.desconto_{campo}"
    if sem:
        if valor is not None:
            erros.append(ErroCampo(caminho, "Informe o valor ou marque SEM, não os dois."))
            return None
        return SEM
    if valor is None:
        erros.append(ErroCampo(caminho, "Informe o valor, 0 ou SEM."))
        return None
    if not _finito(valor) or valor < _ZERO:
        erros.append(ErroCampo(caminho, "Desconto não pode ser negativo."))
        return None
    desconto = Dinheiro.de(valor)
    if base_valor is not None and desconto > base_valor:
        erros.append(ErroCampo(caminho, f"Desconto maior que o valor base ({base_valor})."))
        return None
    return desconto


def montar_tabela_troca(entradas: Sequence[EntradaLinhaTroca]) -> TabelaTroca:
    erros: list[ErroCampo] = []
    apple: list[LinhaTroca] = []
    outras: list[LinhaTroca] = []
    vistos: set[tuple[str, str, int]] = set()
    for i, e in enumerate(entradas):
        base = f"tabela_troca[{i}]"
        antes = len(erros)
        modelo = _modelo(e.marca, e.modelo, base, erros)
        capacidade = _capacidade(e.capacidade_gb, base, erros)
        valor_base: Dinheiro | None = None
        if not _finito(e.valor_sem_detalhes) or e.valor_sem_detalhes < _ZERO:
            erros.append(
                ErroCampo(f"{base}.valor_sem_detalhes", "Valor sem detalhes não pode ser negativo.")
            )
        else:
            valor_base = Dinheiro.de(e.valor_sem_detalhes)
        descontos = [
            _desconto_troca(c, v, s, valor_base, base, erros)
            for c, v, s in (
                ("tela", e.desconto_tela, e.desconto_tela_sem),
                ("traseira", e.desconto_traseira, e.desconto_traseira_sem),
                ("carcaca", e.desconto_carcaca, e.desconto_carcaca_sem),
                ("bateria", e.desconto_bateria, e.desconto_bateria_sem),
            )
        ]
        if not _int_valido(e.limite_bateria_pct) or not 0 <= e.limite_bateria_pct <= 100:
            erros.append(
                ErroCampo(
                    f"{base}.limite_bateria_pct", "Limite de bateria deve ser de 0 a 100 (%)."
                )
            )
        if modelo is not None and capacidade is not None:
            chave = (modelo.marca, modelo.nome, int(capacidade))
            if chave in vistos:
                erros.append(
                    ErroCampo(f"{base}.modelo", "Linha repetida (mesmo modelo e capacidade).")
                )
            vistos.add(chave)
        if len(erros) > antes:
            continue
        assert modelo is not None
        assert capacidade is not None
        assert valor_base is not None
        tela, traseira, carcaca, bateria = descontos
        assert tela is not None
        assert traseira is not None
        assert carcaca is not None
        assert bateria is not None
        linha = LinhaTroca(
            modelo=modelo,
            capacidade=capacidade,
            valor_sem_detalhes=valor_base,
            desconto_tela=tela,
            desconto_traseira=traseira,
            desconto_carcaca=carcaca,
            desconto_bateria=bateria,
            limite_bateria_pct=e.limite_bateria_pct,
        )
        (apple if modelo.marca == _MARCA_APPLE else outras).append(linha)
    _levantar(erros)
    return TabelaTroca(linhas_apple=tuple(apple), linhas_outras_marcas=tuple(outras))


# --- estoque e mapeamento ---------------------------------------------------------------------


def _condicao(condicao: str, base: str, erros: list[ErroCampo]) -> None:
    if condicao not in CONDICOES:
        erros.append(ErroCampo(f"{base}.condicao", "Condição deve ser 'novo' ou 'seminovo'."))


def _obrigatorio(texto: str, campo: str, base: str, erros: list[ErroCampo], rotulo: str) -> None:
    if not texto.strip():
        erros.append(ErroCampo(f"{base}.{campo}", f"Informe {rotulo}."))


def montar_estoque(entradas: Sequence[EntradaLinhaEstoque]) -> list[LinhaEstoqueLocal]:
    erros: list[ErroCampo] = []
    linhas: list[LinhaEstoqueLocal] = []
    skus: set[str] = set()
    for i, e in enumerate(entradas):
        base = f"estoque[{i}]"
        antes = len(erros)
        sku = e.sku.strip()
        _obrigatorio(e.sku, "sku", base, erros, "o SKU")
        if sku and sku in skus:
            erros.append(ErroCampo(f"{base}.sku", "SKU repetido."))
        skus.add(sku)
        modelo = _modelo(e.marca, e.modelo, base, erros)
        capacidade = _capacidade(e.capacidade_gb, base, erros)
        _obrigatorio(e.cor, "cor", base, erros, "a cor")
        _condicao(e.condicao, base, erros)
        preco: Dinheiro | None = None
        if not _finito(e.preco_pix) or e.preco_pix < _ZERO:
            erros.append(ErroCampo(f"{base}.preco_pix", "Preço Pix não pode ser negativo."))
        else:
            preco = Dinheiro.de(e.preco_pix)
        if not _int_valido(e.quantidade) or e.quantidade < 0:
            erros.append(ErroCampo(f"{base}.quantidade", "Quantidade não pode ser negativa."))
        if e.bateria_pct is not None and (
            not _int_valido(e.bateria_pct) or not 0 <= e.bateria_pct <= 100
        ):
            erros.append(ErroCampo(f"{base}.bateria_pct", "Bateria deve ser de 0 a 100 (%)."))
        if len(erros) > antes:
            continue
        assert modelo is not None
        assert capacidade is not None
        assert preco is not None
        linhas.append(
            LinhaEstoqueLocal(
                sku=sku,
                modelo=modelo,
                capacidade=capacidade,
                cor=e.cor.strip(),
                condicao=Condicao(e.condicao),
                preco_pix=preco,
                quantidade=e.quantidade,
                bateria_pct=e.bateria_pct,
            )
        )
    _levantar(erros)
    return linhas


def montar_mapeamento(entradas: Sequence[EntradaLinhaMapeamento]) -> list[LinhaMapeamentoSku]:
    erros: list[ErroCampo] = []
    linhas: list[LinhaMapeamentoSku] = []
    skus: set[str] = set()
    for i, e in enumerate(entradas):
        base = f"mapeamento_sku[{i}]"
        antes = len(erros)
        sku = e.sku_externo.strip()
        _obrigatorio(e.sku_externo, "sku_externo", base, erros, "o SKU externo")
        if sku and sku in skus:
            erros.append(ErroCampo(f"{base}.sku_externo", "SKU externo repetido."))
        skus.add(sku)
        modelo = _modelo(e.marca, e.modelo, base, erros)
        capacidade = _capacidade(e.capacidade_gb, base, erros)
        _obrigatorio(e.cor, "cor", base, erros, "a cor")
        _condicao(e.condicao, base, erros)
        if len(erros) > antes:
            continue
        assert modelo is not None
        assert capacidade is not None
        linhas.append(
            LinhaMapeamentoSku(
                sku_externo=sku,
                modelo=modelo,
                capacidade=capacidade,
                cor=e.cor.strip(),
                condicao=Condicao(e.condicao),
            )
        )
    _levantar(erros)
    return linhas


# --- vendedores -------------------------------------------------------------------------------


def validar_pesos_vendedores(pesos: Sequence[Decimal]) -> list[ErroCampo]:
    """Percentual de cada vendedor deve estar em 0..100."""
    return [
        ErroCampo(f"vendedores[{i}].peso_percentual", "Percentual deve ser de 0 a 100.")
        for i, p in enumerate(pesos)
        if not _finito(p) or not _ZERO <= p <= _CEM
    ]


def validar_vendedores(
    entradas: Sequence[EntradaVendedor], ids_da_loja: set[UUID]
) -> list[ErroCampo]:
    """Nome obrigatorio, peso 0..100, telefone plausivel, ids da loja e sem repeticao.

    A soma dos pesos dos ativos precisa dar 100 (erro no caminho `vendedores`).
    """
    erros: list[ErroCampo] = []
    vistos: set[UUID] = set()
    for i, e in enumerate(entradas):
        base = f"vendedores[{i}]"
        if not e.nome.strip():
            erros.append(ErroCampo(f"{base}.nome", "Informe o nome do vendedor."))
        telefone = (e.telefone or "").strip()
        if telefone and not 10 <= len(re.sub(r"\D", "", telefone)) <= 15:
            erros.append(ErroCampo(f"{base}.telefone", "Telefone deve ter de 10 a 15 dígitos."))
        if e.id is not None:
            if e.id in vistos:
                erros.append(ErroCampo(f"{base}.id", "Vendedor repetido na lista."))
            elif e.id not in ids_da_loja:
                erros.append(ErroCampo(f"{base}.id", "Vendedor não encontrado nesta loja."))
            vistos.add(e.id)
    erros_peso = validar_pesos_vendedores([e.peso_percentual for e in entradas])
    erros.extend(erros_peso)
    erros.sort(key=lambda x: _ordem_caminho(x.caminho))
    soma = sum(
        (e.peso_percentual for e in entradas if e.ativo and _finito(e.peso_percentual)), _ZERO
    )
    if not erros_peso and soma != _CEM:
        erros.append(
            ErroCampo(
                "vendedores",
                "Os percentuais dos vendedores ativos devem somar 100% "
                f"(somam {soma.normalize():f}%).",
            )
        )
    return erros


def _ordem_caminho(caminho: str) -> int:
    achado = re.match(r"vendedores\[(\d+)\]", caminho)
    return int(achado.group(1)) if achado else -1
