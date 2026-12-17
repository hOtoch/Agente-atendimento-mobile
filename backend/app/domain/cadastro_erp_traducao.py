"""Traducao do item do ERP pelas regras da loja (spec 042).

Funcoes puras: decidem se o item vira aparelho, pendente (alguem da loja precisa confirmar) ou
descarte, e como cada decisao da loja muda as `RegrasCadastroErp`. Nada aqui conhece nome de
campo de ERP: o adaptador converte o item cru em `ItemCadastro` antes.
"""

from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from dataclasses import replace
from types import MappingProxyType
from typing import Final

from app.domain.cadastro_erp import (
    AparelhoTraduzido,
    ClassificarDisponibilidade,
    ClassificarTipo,
    Confirmar,
    CorrecaoItem,
    Corrigir,
    Decisao,
    Descartado,
    ItemCadastro,
    ModeloDaLoja,
    MotivoPendencia,
    NaoECelular,
    Pendente,
    RegrasCadastroErp,
    Traducao,
    VoltarParaFila,
)
from app.domain.estoque import Condicao
from app.domain.oferta import PRECO_MINIMO_OFERTAVEL, MotivoDescarte
from app.domain.parser_sku import ACESSORIOS, CORES_RE
from app.domain.valores import Capacidade, ModeloAparelho

COR_NAO_INFORMADA: Final = "não informada"

MARCAS_CELULAR: Final[dict[str, str]] = {
    "motorola": "Motorola",
    "moto": "Motorola",
    "samsung": "Samsung",
    "galaxy": "Samsung",
    "xiaomi": "Xiaomi",
    "redmi": "Xiaomi",
    "poco": "Xiaomi",
    "apple": "Apple",
    "iphone": "Apple",
    "lg": "LG",
    "realme": "Realme",
    "asus": "Asus",
    "nokia": "Nokia",
    "oppo": "Oppo",
    "vivo": "Vivo",
    "infinix": "Infinix",
    "tecno": "Tecno",
    "honor": "Honor",
    "huawei": "Huawei",
}
"""Palavra do nome do aparelho -> marca (so para sugerir a marca e reconhecer celular)."""

NOMES_MARCAS_CELULAR: Final = frozenset(MARCAS_CELULAR.values())

_PALAVRAS_ESTADO: Final = frozenset({"novo", "seminovo", "semi", "lacrado", "usado", "estado"})
_ARMAZENAMENTO: Final = re.compile(r"(?<![a-z0-9])(\d{1,4})\s*(gb|tb)(?![a-z0-9])")
_CAPACIDADE_NO_TEXTO: Final = re.compile(r"\b\d+\s*(?:gb|tb)\b")
_IMEI: Final = re.compile(r"imei[\s:]*\d*")
_NUMERO_LONGO: Final = re.compile(r"\d{8,}")
_IDENTIFICADOR: Final = re.compile(r"\b(?:imei|sn|serial|serie)(?![a-z])")
_CODIGO_NO_INICIO: Final = re.compile(r"^\d{4,}\s*-\s*")
_ESTADO_ROTULADO: Final = re.compile(r"\bestado\s*:\s*([a-z]+(?:[\s-]+novo)?)")
_SEMINOVO: Final = re.compile(r"\bsemi[\s-]?novo\b")
_NOVO: Final = re.compile(r"\b(?:novo|lacrado)\b")
_NAO_ALFANUM: Final = re.compile(r"[^a-z0-9]+")
_RAM_ROM: Final = re.compile(r"\b(?:ram|rom)\b")
_PALAVRA_ESTADO: Final = re.compile(r"\b(?:semi[\s-]?novo|novo|seminovo|lacrado|usado|estado)\b")


def normalizar_texto(texto: str) -> str:
    """Minusculas, sem acento, espacos colapsados (a forma em que as regras guardam textos)."""
    ascii_ = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return " ".join(ascii_.lower().split())


def _texto_do_modelo(item: ItemCadastro) -> str | None:
    for texto in (item.modelo_texto, item.descricao):
        if texto is not None and texto.strip():
            return " ".join(texto.split())
    return None


def chave_modelo_do_item(item: ItemCadastro) -> str | None:
    """`chave_modelo` do texto do modelo do item (`None` se ele nao traz texto)."""
    texto = _texto_do_modelo(item)
    return None if texto is None else chave_modelo(texto)


def tem_identificador(texto: str) -> bool:
    """IMEI, "SN"/serial ou numero de 8+ digitos no texto (IMEI nunca faz parte do nome)."""
    t = normalizar_texto(texto)
    return _IDENTIFICADOR.search(t) is not None or _NUMERO_LONGO.search(t) is not None


def sem_marca_no_inicio(nome: str, marca: str) -> str:
    """Tira `marca` do comeco de `nome` (palavra inteira, sem caixa nem acento). Nunca devolve
    vazio: se nao sobrar nada, devolve `nome` como veio. "Moto G9"/"Motorola" fica igual."""
    palavras_nome = nome.split()
    palavras_marca = marca.split()
    n = len(palavras_marca)
    if n == 0 or len(palavras_nome) <= n:
        return nome
    inicio = [normalizar_texto(p) for p in palavras_nome[:n]]
    if inicio != [normalizar_texto(p) for p in palavras_marca]:
        return nome
    return " ".join(palavras_nome[n:])


def descricao_sem_numeros(item: ItemCadastro) -> str:
    """Descricao para a loja reconhecer o item, sem numeros longos (IMEI, serie)."""
    texto = item.descricao or item.modelo_texto or ""
    return " ".join(_NUMERO_LONGO.sub(" ", texto).split())


def _palavras(texto: str) -> list[str]:
    return [p for p in _NAO_ALFANUM.split(normalizar_texto(texto)) if p]


def marca_do_nome(texto: str) -> str | None:
    """Marca sugerida pela primeira palavra do texto que seja marca de celular conhecida."""
    for palavra in _palavras(texto):
        marca = MARCAS_CELULAR.get(palavra)
        if marca is not None:
            return marca
    return None


def _sem_cores(texto_normalizado: str) -> str:
    maiusculo = texto_normalizado.upper().replace("/", " ")
    for padrao, _nome in CORES_RE:
        maiusculo = padrao.sub(" ", maiusculo)
    return maiusculo.lower()


def chave_modelo(texto: str) -> str:
    """Chave estavel do modelo: sem IMEI, numeros longos, capacidade, RAM/ROM, estado e cor."""
    t = _CODIGO_NO_INICIO.sub("", normalizar_texto(texto))
    t = _IMEI.sub(" ", t)
    t = _NUMERO_LONGO.sub(" ", t)
    t = _CAPACIDADE_NO_TEXTO.sub(" ", t)
    t = _RAM_ROM.sub(" ", t)
    t = _PALAVRA_ESTADO.sub(" ", t)
    t = _sem_cores(t)
    return " ".join(_NAO_ALFANUM.sub(" ", t).split())


def modelo_limpo(texto: str) -> bool:
    """True se o texto e so o nome do modelo (sem IMEI, capacidade, estado, RAM/ROM)."""
    t = normalizar_texto(texto)
    if not t:
        return False
    if "imei" in t or _NUMERO_LONGO.search(t) or _CAPACIDADE_NO_TEXTO.search(t):
        return False
    return not (_RAM_ROM.search(t) or _PALAVRA_ESTADO.search(t))


def parece_celular(item: ItemCadastro) -> bool:
    """Sinal de celular num item de tipo desconhecido (IMEI, marca no nome ou iPhone conhecido)."""
    if item.tem_imei:
        return True
    texto = _texto_do_modelo(item)
    if texto is None:
        return False
    if {p.upper() for p in _palavras(texto)} & ACESSORIOS:
        return False
    if marca_do_nome(texto) is not None:
        return True
    return ModeloAparelho.de(texto).conhecido


def _e_ram(antes: str, depois: str) -> bool:
    """O valor esta rotulado como RAM ("4GB RAM" ou "RAM 4GB")."""
    if re.match(r"\s*(?:de\s+)?ram\b", depois):
        return True
    rotulo_antes = re.search(r"\bram\s*[:/-]?\s*$", antes) is not None
    # "2GB RAM 32GB ROM": o "RAM" anterior ja pertence ao valor anterior
    ja_usado = re.search(r"\d\s*(?:gb|tb)\s*ram\s*[:/-]?\s*$", antes) is not None
    return rotulo_antes and not ja_usado


def capacidade_da_descricao(texto: str) -> Capacidade | None:
    """Armazenamento citado no texto: ignora RAM, "ROM" confirma; so vale um valor distinto."""
    t = normalizar_texto(texto)
    valores: set[int] = set()
    for casou in _ARMAZENAMENTO.finditer(t):
        antes, depois = t[: casou.start()], t[casou.end() :]
        if _e_ram(antes, depois):
            continue
        numero = int(casou.group(1))
        gb = numero * 1024 if casou.group(2) == "tb" else numero
        if gb > 0:
            valores.add(gb)
    return Capacidade(next(iter(valores))) if len(valores) == 1 else None


def _condicao_do_texto(texto: str) -> Condicao | None:
    t = normalizar_texto(texto).replace("-", "").replace(" ", "")
    if t in {"novo", "lacrado"}:
        return Condicao.NOVO
    if t == "seminovo":
        return Condicao.SEMINOVO
    return None


def estado_da_descricao(texto: str) -> Condicao | None:
    """Condicao citada no texto ("Estado: X" ou uma unica palavra de estado)."""
    t = normalizar_texto(texto)
    rotulado = _ESTADO_ROTULADO.search(t)
    if rotulado is not None:
        condicao = _condicao_do_texto(rotulado.group(1))
        if condicao is not None:
            return condicao
    achou_seminovo = _SEMINOVO.search(t) is not None
    achou_novo = _NOVO.search(_SEMINOVO.sub(" ", t)) is not None
    if achou_seminovo and not achou_novo:
        return Condicao.SEMINOVO
    if achou_novo and not achou_seminovo:
        return Condicao.NOVO
    return None


def _cor_da_descricao(texto: str) -> str | None:
    maiusculo = normalizar_texto(texto).upper().replace("/", " ")
    for padrao, nome in CORES_RE:
        if padrao.search(maiusculo):
            return nome
    return None


def assinatura(item: ItemCadastro) -> str:
    """sha256 dos campos do item que a traducao le para classificar (nao inclui preco/estoque)."""
    campos = [
        item.tipo,
        item.acessorio,
        item.peca,
        item.servico,
        item.disponibilidade,
        item.modelo_texto,
        item.descricao,
        item.marca,
        item.estado_texto,
        item.estado_id,
        item.capacidade_texto,
        item.capacidade_id,
        item.cor_texto,
        item.tem_imei,
    ]
    bruto = json.dumps(campos, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(bruto.encode("utf-8")).hexdigest()


def _descartar(item: ItemCadastro, motivo: MotivoDescarte) -> Descartado:
    return Descartado(item.sku, motivo, item.erp_produto_id)


def _correcao_valida(item: ItemCadastro, regras: RegrasCadastroErp) -> CorrecaoItem | None:
    correcao = regras.correcoes.get(item.erp_produto_id)
    if correcao is None:
        return None
    if correcao.assinatura is not None and correcao.assinatura != assinatura(item):
        return None
    return correcao


def _cadastro_estruturado(item: ItemCadastro) -> bool:
    """Estado e capacidade vêm em campo próprio do ERP: o texto do modelo vale como no
    mapeamento antigo, mesmo trazendo capacidade ou estado no nome."""
    return bool(item.estado_texto and item.capacidade_texto)


def _comeca_com_iphone(texto: str) -> bool:
    """Sem marca do ERP, o mapeamento antigo deduzia Apple por este prefixo."""
    return normalizar_texto(texto).startswith("iphone")


def _modelo_do_erp_vale(item: ItemCadastro, texto: str) -> bool:
    """Nome limpo com marca do ERP; ou cadastro estruturado com marca resolvida como antes."""
    if item.marca and modelo_limpo(texto):
        return True
    return _cadastro_estruturado(item) and bool(item.marca or _comeca_com_iphone(texto))


def _modelo_e_marca(
    item: ItemCadastro, regras: RegrasCadastroErp, correcao: CorrecaoItem | None
) -> tuple[str | None, str | None, bool, bool]:
    """(modelo, marca, modelo_certo, modelo_com_identificador). `marca` None = nenhuma pista."""
    texto = _texto_do_modelo(item)
    aprendido = regras.modelos.get(chave_modelo(texto)) if texto else None
    modelo: str | None = None
    certo = False
    apple_conhecido = False
    com_identificador = False
    aceito_do_erp = False
    if correcao is not None and correcao.modelo:
        modelo, certo = correcao.modelo, True
    elif aprendido is not None:
        modelo, certo = aprendido.modelo, True
    elif texto is not None:
        if tem_identificador(texto):
            com_identificador = True
        elif ModeloAparelho.de(texto).conhecido:
            modelo, certo, apple_conhecido = texto, True, True
            aceito_do_erp = True
        elif _modelo_do_erp_vale(item, texto):
            modelo, certo = texto, True
            aceito_do_erp = True
    marca: str | None = None
    if correcao is not None and correcao.marca:
        marca = correcao.marca
    elif aprendido is not None:
        marca = aprendido.marca
    elif apple_conhecido:
        marca = "Apple"
    else:
        marca = item.marca or (marca_do_nome(texto) if texto else None)
    if aceito_do_erp and modelo is not None and marca is not None:
        modelo = sem_marca_no_inicio(modelo, marca)
    return modelo, marca, certo, com_identificador


def _capacidade(
    item: ItemCadastro, regras: RegrasCadastroErp, correcao: CorrecaoItem | None
) -> Capacidade | None:
    if correcao is not None and correcao.capacidade is not None:
        return correcao.capacidade
    if item.capacidade_texto:
        try:
            return Capacidade(item.capacidade_texto)
        except ValueError:
            pass
    if item.capacidade_id is not None and item.capacidade_id in regras.capacidades:
        return regras.capacidades[item.capacidade_id]
    textos = [t for t in (item.modelo_texto, item.descricao) if t]
    return capacidade_da_descricao(" | ".join(textos)) if textos else None


def _condicao(
    item: ItemCadastro, regras: RegrasCadastroErp, correcao: CorrecaoItem | None
) -> Condicao | None:
    if correcao is not None and correcao.condicao is not None:
        return correcao.condicao
    if item.estado_texto:
        condicao = _condicao_do_texto(item.estado_texto)
        if condicao is not None:
            return condicao
    if item.estado_id is not None and item.estado_id in regras.estados:
        return regras.estados[item.estado_id]
    textos = [t for t in (item.modelo_texto, item.descricao) if t]
    return estado_da_descricao(" | ".join(textos)) if textos else None


def _cor(item: ItemCadastro, correcao: CorrecaoItem | None) -> str | None:
    if correcao is not None and correcao.cor:
        return correcao.cor
    if item.cor_texto and item.cor_texto.strip():
        return " ".join(item.cor_texto.split()).title()
    textos = [t for t in (item.modelo_texto, item.descricao) if t]
    return _cor_da_descricao(" | ".join(textos)) if textos else None


def traduzir(item: ItemCadastro, regras: RegrasCadastroErp) -> Traducao:
    """Aparelho, pendente ou descarte, na ordem de decisao da spec 042 (o 1o que casar vale)."""
    if item.erp_produto_id in regras.ignorados:
        return _descartar(item, MotivoDescarte.NAO_E_CELULAR)
    if item.acessorio or item.peca or item.servico:
        return _descartar(item, MotivoDescarte.NAO_E_CELULAR)

    motivos: set[MotivoPendencia] = set()
    tipo = normalizar_texto(item.tipo or "")
    if tipo in regras.tipos_celular:
        pass
    elif not tipo or tipo in regras.tipos_fora:
        return _descartar(item, MotivoDescarte.NAO_E_CELULAR)
    elif parece_celular(item):
        motivos.add(MotivoPendencia.TIPO_NAO_CLASSIFICADO)
    else:
        return _descartar(item, MotivoDescarte.NAO_E_CELULAR)

    if item.quantidade <= 0:
        return _descartar(item, MotivoDescarte.SEM_QUANTIDADE)
    if item.preco is None or item.preco <= PRECO_MINIMO_OFERTAVEL:
        return _descartar(item, MotivoDescarte.SEM_PRECO)

    disponibilidade = normalizar_texto(item.disponibilidade or "")
    if disponibilidade in regras.disponiveis:
        pass
    elif not disponibilidade or disponibilidade in regras.indisponiveis:
        return _descartar(item, MotivoDescarte.INDISPONIVEL)
    else:
        motivos.add(MotivoPendencia.DISPONIBILIDADE_NAO_CLASSIFICADA)

    correcao = _correcao_valida(item, regras)
    modelo, marca, certo, com_identificador = _modelo_e_marca(item, regras, correcao)
    if not certo:
        motivos.add(MotivoPendencia.MODELO_INCERTO)
    if com_identificador:
        motivos.add(MotivoPendencia.MODELO_COM_IMEI)
    if marca is None:
        motivos.add(MotivoPendencia.MARCA_INCERTA)
    capacidade = _capacidade(item, regras, correcao)
    if capacidade is None:
        motivos.add(MotivoPendencia.CAPACIDADE_INCERTA)
    condicao = _condicao(item, regras, correcao)
    if condicao is None:
        motivos.add(MotivoPendencia.ESTADO_INCERTO)
    cor = _cor(item, correcao)

    if motivos:
        ordenados = tuple(m for m in MotivoPendencia if m in motivos)
        parcial = CorrecaoItem(
            modelo=modelo if certo else None,
            marca=marca,
            capacidade=capacidade,
            condicao=condicao,
            cor=cor,
        )
        return Pendente(item, ordenados, parcial, assinatura(item))

    assert modelo is not None and marca is not None
    assert capacidade is not None and condicao is not None and item.preco is not None
    return AparelhoTraduzido(
        sku=item.sku,
        erp_produto_id=item.erp_produto_id,
        modelo=ModeloAparelho.de(modelo, marca),
        capacidade=capacidade,
        cor=cor or COR_NAO_INFORMADA,
        condicao=condicao,
        preco=item.preco,
        quantidade=item.quantidade,
        bateria_pct=item.bateria_pct if condicao is Condicao.SEMINOVO else None,
    )


def aplicar_decisao(
    regras: RegrasCadastroErp, decisao: Decisao, item: ItemCadastro | None
) -> RegrasCadastroErp:
    """Regras novas depois de uma decisao da loja (puro: devolve outra instancia)."""
    if isinstance(decisao, NaoECelular):
        nomes = dict(regras.nomes_ignorados)
        if item is not None:
            nomes[decisao.erp_produto_id] = descricao_sem_numeros(item)
        return replace(
            regras,
            ignorados=regras.ignorados | {decisao.erp_produto_id},
            nomes_ignorados=MappingProxyType(nomes),
        )
    if isinstance(decisao, VoltarParaFila):
        nomes = dict(regras.nomes_ignorados)
        nomes.pop(decisao.erp_produto_id, None)
        return replace(
            regras,
            ignorados=regras.ignorados - {decisao.erp_produto_id},
            nomes_ignorados=MappingProxyType(nomes),
        )
    if isinstance(decisao, ClassificarTipo):
        tipo = normalizar_texto(decisao.tipo)
        if decisao.celular:
            return replace(
                regras,
                tipos_celular=regras.tipos_celular | {tipo},
                tipos_fora=regras.tipos_fora - {tipo},
            )
        return replace(
            regras,
            tipos_celular=regras.tipos_celular - {tipo},
            tipos_fora=regras.tipos_fora | {tipo},
        )
    if isinstance(decisao, ClassificarDisponibilidade):
        texto = normalizar_texto(decisao.texto)
        if decisao.a_venda:
            return replace(
                regras,
                disponiveis=regras.disponiveis | {texto},
                indisponiveis=regras.indisponiveis - {texto},
            )
        return replace(
            regras,
            disponiveis=regras.disponiveis - {texto},
            indisponiveis=regras.indisponiveis | {texto},
        )
    if isinstance(decisao, Confirmar):
        return _confirmar(regras, decisao, item)
    return _corrigir(regras, decisao, item)


def _confirmar(
    regras: RegrasCadastroErp, decisao: Confirmar, item: ItemCadastro | None
) -> RegrasCadastroErp:
    modelos = dict(regras.modelos)
    estados = dict(regras.estados)
    capacidades = dict(regras.capacidades)
    if item is not None:
        texto = _texto_do_modelo(item)
        if texto is not None:
            modelos[chave_modelo(texto)] = ModeloDaLoja(decisao.modelo, decisao.marca)
        if item.estado_id is not None and not item.estado_texto:
            estados[item.estado_id] = decisao.condicao
        if item.capacidade_id is not None and not item.capacidade_texto:
            capacidades[item.capacidade_id] = decisao.capacidade
    correcao = CorrecaoItem(
        modelo=decisao.modelo,
        marca=decisao.marca,
        capacidade=decisao.capacidade,
        condicao=decisao.condicao,
        cor=decisao.cor,
        assinatura=assinatura(item) if item is not None else None,
    )
    correcoes = dict(regras.correcoes)
    correcoes[decisao.erp_produto_id] = correcao
    return replace(
        regras,
        modelos=MappingProxyType(modelos),
        estados=MappingProxyType(estados),
        capacidades=MappingProxyType(capacidades),
        correcoes=MappingProxyType(correcoes),
    )


def _corrigir(
    regras: RegrasCadastroErp, decisao: Corrigir, item: ItemCadastro | None
) -> RegrasCadastroErp:
    correcao = decisao.correcao
    if item is not None:
        correcao = replace(correcao, assinatura=assinatura(item))
    correcoes = dict(regras.correcoes)
    correcoes[decisao.erp_produto_id] = correcao
    modelos = dict(regras.modelos)
    if correcao.modelo and correcao.marca:
        chave = chave_modelo_do_item(item) if item is not None else decisao.chave_modelo
        if chave:
            modelos[chave] = ModeloDaLoja(correcao.modelo, correcao.marca)
    return replace(
        regras,
        modelos=MappingProxyType(modelos),
        correcoes=MappingProxyType(correcoes),
    )
