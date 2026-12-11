"""Ferramentas `consultar_estoque` e `confirmar_item`."""

from __future__ import annotations

import asyncio
from dataclasses import replace
from typing import Any

from app.application.agente.contexto import ContextoFerramentas, ErroFerramenta
from app.application.agente.estado import EstadoAtendimento, chave_aparelho
from app.application.config.modelos import LojaNaoEncontrada
from app.application.llm import DefinicaoFerramenta
from app.domain.catalogo import (
    chave_cor,
    equivalentes,
    inferir_marca,
    normalizar_cor,
    ultimas_unidades,
)
from app.domain.cores import cor_ao_cliente, familia_da_cor, formatar_lista_cores, lista_de_cores
from app.domain.estoque import (
    Condicao,
    ItemEstoque,
    ModeloForaDoEstoque,
    ModeloResolvido,
    filtrar,
    resolver_modelo,
)
from app.domain.pagamento import PixDinheiro, calcular_pagamento
from app.domain.preferencia import CampoPreferencia, resolver_sem_preferencia
from app.domain.recomendacao import formatar_orcamento, teto_da_busca
from app.domain.valores import Capacidade, Dinheiro, ModeloAparelho

from ._comum import (
    Ferramenta,
    _bool,
    _bool_opcional,
    _capacidade_opcional,
    _condicao_esquema,
    _condicao_opcional,
    _int_opcional,
    _modelo_da_loja,
    _modelos_em_estoque,
    _nome_exibicao,
    _objeto,
    _Saida,
    _situacao,
    _texto_obrigatorio,
    _texto_opcional,
    _txt,
)
from .interesse import (
    _aplicar_interesse,
    preferencias_do_turno,
    sem_preferencia_esquema,
)
from .preco import _config_preco


async def itens_da_loja(ctx: ContextoFerramentas) -> list[ItemEstoque]:
    """Todo o estoque disponivel, da fonte viva (um `buscar` por modelo que a loja trabalha)."""
    modelos = await _modelos_em_estoque(ctx)
    listas = await asyncio.gather(*(ctx.estoque.buscar(ctx.loja_id, m) for m in modelos))
    por_sku = {i.sku: i for lista in listas for i in lista}
    return list(por_sku.values())


async def com_preco_a_vista(
    ctx: ContextoFerramentas, itens: list[ItemEstoque]
) -> list[ItemEstoque]:
    """Os mesmos itens com `preco_pix` = o valor a vista que o cliente paga (a regra da #105).

    E o valor que se compara com o orcamento do cliente; os itens de entrada nao sao alterados.
    """
    if not itens:
        return []
    config = await _config_preco(ctx)
    taxas = await ctx.config.obter_taxas(ctx.loja_id)
    zero = Dinheiro.zero()
    return [
        replace(
            i,
            preco_pix=calcular_pagamento(
                i.preco_pix, zero, zero, PixDinheiro(), config.regras, taxas
            ).total_pago,
        )
        for i in itens
    ]


async def dentro_do_orcamento(
    ctx: ContextoFerramentas, itens: list[ItemEstoque], orcamento: Dinheiro
) -> list[ItemEstoque]:
    """So os itens cujo valor a vista cabe no orcamento do cliente com a folga da opcao "um pouco
    acima" (`teto_da_busca`, 15%): o que a recomendacao oferece a busca tambem acha. Ordem mantida.
    """
    teto = teto_da_busca(orcamento)
    a_vista = await com_preco_a_vista(ctx, itens)
    return [i for i, av in zip(itens, a_vista, strict=True) if av.preco_pix <= teto]


_ACIMA_DO_ORCAMENTO = (
    "Nada do que o cliente pediu cabe no orçamento que ele informou ({orcamento}). Não cite "
    "valores nem ofereça esse aparelho: diga com honestidade que passa do que ele comentou e "
    "ofereça o que cabe chamando recomendar_aparelho. Se o cliente disser que pode passar do "
    "orçamento, registre o novo teto (ou 'sem limite') com registrar_interesse e consulte de novo."
)


def _acima_do_orcamento(orcamento: Dinheiro) -> dict[str, Any]:
    return {
        "status": "ok",
        "total_opcoes": 0,
        "confirmado": False,
        "acima_do_orcamento": True,
        "mensagem": "Nenhuma opção deste pedido cabe no orçamento do cliente.",
        "instrucao": _ACIMA_DO_ORCAMENTO.format(orcamento=formatar_orcamento(orcamento)),
    }


_MAX_OPCOES = 3
"""Opções (sku) e capacidades por resposta; o resto vira a frase `outras`. Cores não têm limite:
vão todas, em lista, no `texto_pronto` (spec 023)."""

_INSTRUCAO_ATE_3 = (
    "Regra desta resposta (vale mais que qualquer orientação de listar todas): apresente no "
    "máximo 3 opções, exatamente as listadas. Se houver `outras` (frase pronta) ou "
    "`outras_capacidades` (quantas ficaram de fora), termine dizendo ao cliente que existem "
    "mais, sem listar mais nada e sem esconder que existem."
)
_INSTRUCAO_LISTA_DE_CORES = (
    "Envie o texto_pronto ao cliente como está: a lista com todas as cores, uma por linha, e a "
    "pergunta da cor. Não corte a lista, não junte as cores numa frase e não invente cor que "
    "não esteja nela."
)
_PERGUNTA_DA_COR = "Qual cor você prefere?"
_COR_A_CONFIRMAR = (
    "A cor deste aparelho não veio do cadastro: diga ao cliente que a cor é a confirmar com o "
    'vendedor ("cor a confirmar com o vendedor") e siga o atendimento; não cite cor nem invente.'
)
_INSTRUCAO_ULTIMAS = (
    " Só fale em 'últimas unidades' nas opções marcadas com ultimas_unidades: true; nas demais "
    "não crie escassez."
)


def _condicao_do_rotulo(condicao: Condicao, bateria_pct: int | None) -> str:
    if condicao is Condicao.SEMINOVO and bateria_pct is not None:
        return f"{condicao.value}, bateria {bateria_pct}%"
    return condicao.value


def _rotulo(item: ItemEstoque) -> str:
    """O nome completo da opção para a lista: '<modelo> <capacidade> <cor> (<condição>[, bateria
    N%])', com a cor em português; sem cor informada, sem a cor."""
    cor = f" {cor_ao_cliente(item.cor or '')}" if _informada(item) else ""
    condicao = _condicao_do_rotulo(item.condicao, item.bateria_pct)
    return f"{_nome_exibicao(item.modelo)} {item.capacidade}{cor} ({condicao})"


def _opcao(item: ItemEstoque) -> dict[str, Any]:
    """Item para o LLM: sem preco, de proposito."""
    opcao: dict[str, Any] = {
        "sku": item.sku,
        "modelo": item.modelo.nome,
        "capacidade": str(item.capacidade),
        "cor": cor_ao_cliente(item.cor or "") if _informada(item) else None,
        "condicao": item.condicao.value,
        "rotulo": _rotulo(item),
    }
    if not _informada(item):
        opcao["cor_a_confirmar"] = True
    if item.condicao is Condicao.SEMINOVO:
        # sem o dado, `null` explicito: o LLM nao pode inventar nem travar procurando
        opcao["bateria_pct"] = item.bateria_pct
        opcao["bateria_informada"] = item.bateria_pct is not None
    if item.desatualizado:
        opcao["dados_desatualizados"] = True
    if ultimas_unidades(item.quantidade):
        opcao["ultimas_unidades"] = True
    return opcao


_INSTRUCAO_SEM_BATERIA = (
    "O vendedor confirma a saúde da bateria deste seminovo na loja: diga isso ao cliente e "
    "siga o atendimento; não invente percentual."
)


def _sem_bateria(item: ItemEstoque) -> bool:
    return item.condicao is Condicao.SEMINOVO and item.bateria_pct is None


def _filtrar_bateria_minima(
    itens: list[ItemEstoque], minima: int, avisados: frozenset[str] = frozenset()
) -> tuple[list[ItemEstoque], str | None, list[str]]:
    """Seminovos com bateria conhecida >= minima (novos ficam; sem dado nao entram no filtro).

    Sem nenhum que atenda devolve o de maior bateria conhecida; sem nenhuma bateria conhecida
    nao filtra (a resposta nunca fica vazia por falta do dado). Devolve tambem o aviso e os skus
    sem dado que ele cita: o aviso so fala dos que ainda nao foram avisados (`avisados`).
    """
    seminovos = [i for i in itens if i.condicao is Condicao.SEMINOVO]
    if not seminovos:
        return itens, None, []
    sem_dado = [i for i in seminovos if _sem_bateria(i) and i.sku not in avisados]
    conhecidos = [i for i in seminovos if i.bateria_pct is not None]
    avisos: list[str] = []
    if sem_dado:
        n = len(sem_dado)
        plural = "seminovos" if n > 1 else "seminovo"
        avisos.append(f"Há {n} {plural} cuja saúde da bateria o vendedor confirma na loja.")
    citados = [i.sku for i in sem_dado]
    if not conhecidos:
        return itens, " ".join(avisos), citados
    atendem = [i for i in conhecidos if (i.bateria_pct or 0) >= minima]
    if atendem:
        mantidos = atendem
    else:
        melhor = max(conhecidos, key=lambda i: i.bateria_pct or 0)
        mantidos = [melhor]
        avisos.insert(
            0,
            f"Não há seminovo com bateria de {minima}% ou mais; o melhor disponível tem "
            f"{melhor.bateria_pct}%. Ofereça uma alternativa (esse seminovo, o novo ou o vendedor "
            "confirmar na loja) e siga a conversa.",
        )
    escolhidos = {i.sku for i in mantidos}
    resultado = [i for i in itens if i.condicao is not Condicao.SEMINOVO or i.sku in escolhidos]
    return resultado, " ".join(avisos), citados


def _ordem_condicao(condicao: Condicao) -> int:
    return 0 if condicao is Condicao.NOVO else 1


def _resumo_capacidades(itens: list[ItemEstoque]) -> list[dict[str, Any]]:
    """Todas as capacidades em ordem crescente, com condicoes e unidades. Sem preco."""
    por_cap: dict[Capacidade, dict[Condicao, int]] = {}
    for i in itens:
        unidades = por_cap.setdefault(i.capacidade, {})
        unidades[i.condicao] = unidades.get(i.condicao, 0) + i.quantidade
    return [
        {
            "capacidade": str(cap),
            "condicoes": [
                {"condicao": c.value, "unidades": n, **_marca_ultimas(n)}
                for c, n in sorted(por_cap[cap].items(), key=lambda par: _ordem_condicao(par[0]))
            ],
        }
        for cap in sorted(por_cap)
    ]


def _marca_ultimas(unidades: int) -> dict[str, bool]:
    return {"ultimas_unidades": True} if ultimas_unidades(unidades) else {}


def _e(frases: list[str]) -> str:
    """'a', 'a e b', 'a, b e c'."""
    return frases[0] if len(frases) == 1 else ", ".join(frases[:-1]) + " e " + frases[-1]


def _outras(restantes: list[str]) -> dict[str, str]:
    """A frase curta (montada pelo código) das opções que ficaram de fora; nada se não houver."""
    return {"outras": f"também tem {_e(restantes)}"} if restantes else {}


def _resumo_cores(itens: list[ItemEstoque]) -> list[dict[str, Any]]:
    """Cores (por condicao), das com mais unidades para as com menos. Sem preco nem sku."""
    por_cor: dict[tuple[str, Condicao], list[ItemEstoque]] = {}
    for i in itens:
        if not _informada(i):
            continue  # cor que o ERP nao informou nao e opcao para o cliente
        por_cor.setdefault((_chave_cor(i), i.condicao), []).append(i)
    somadas = [
        (cond, cor_ao_cliente(_cor_exibida(grupo)), sum(i.quantidade for i in grupo))
        for (_, cond), grupo in por_cor.items()
    ]
    ordenadas = sorted(somadas, key=lambda s: -s[2])  # estavel: empate = ordem do estoque
    return [
        {"cor": cor, "condicao": cond.value, "unidades": n, **_marca_ultimas(n)}
        for cond, cor, n in ordenadas
    ]


def _informada(item: ItemEstoque) -> bool:
    """O ERP informou a cor (vazio e "não informada" nao contam)."""
    return bool(item.cor) and normalizar_cor(item.cor or "", item.modelo).informada


def _cor_exibida(itens: list[ItemEstoque]) -> str:
    """O nome da cor que o cliente le: o canonico se algum item ja o traz ('Desert Titanium' junto
    de 'Desert'), senao a cor como a loja a escreve."""
    for i in itens:
        if i.cor and normalizar_cor(i.cor, i.modelo).nome == " ".join(i.cor.split()):
            return " ".join(i.cor.split())
    return itens[0].cor or ""


def _chave_cor(item: ItemEstoque) -> str:
    """Mesma cor para o cliente: ignora idioma, caixa e erro de digitacao ('Preto' = 'Black').

    Toda cor nao informada tem a mesma chave vazia (e a mesma "opcao": nenhuma).
    """
    if not _informada(item):
        return ""
    return chave_cor(item.cor, item.modelo) or (item.cor or "").strip().lower()


def _por_cor(
    itens: list[ItemEstoque], cores: list[str], modelo: ModeloAparelho
) -> list[ItemEstoque]:
    """So as unidades de alguma das cores pedidas; sem cor pedida, todas."""
    if not cores:
        return itens
    alvos = {chave_cor(c, modelo) for c in cores}
    return [i for i in itens if i.cor is not None and _chave_cor(i) in alvos]


def _recusada(item: ItemEstoque, recusadas: tuple[str, ...]) -> bool:
    """A cor da unidade e de uma familia que o cliente recusou ("nada de preto")."""
    return _informada(item) and familia_da_cor(item.cor or "") in recusadas


def _cores_da_entrada(entrada: dict[str, Any], modelo: ModeloAparelho) -> list[str]:
    """As cores que o cliente pediu: `cor` e `cores` juntas, sem repetir a mesma cor."""
    valor = entrada.get("cores")
    if valor is None:
        extras: list[Any] = []
    elif isinstance(valor, str):
        extras = [valor]
    elif isinstance(valor, list):
        extras = valor
    else:
        raise ErroFerramenta("O campo 'cores' deve ser uma lista de cores (ex.: ['rosa', 'azul']).")
    if not all(isinstance(c, str) for c in extras):
        raise ErroFerramenta("O campo 'cores' deve ser uma lista de textos, ex.: ['rosa', 'azul'].")
    unica = _texto_opcional(entrada, "cor")
    pedidas: dict[str, str] = {}
    for c in [*([unica] if unica else []), *extras]:
        texto = c.strip()
        if texto:
            pedidas.setdefault(chave_cor(texto, modelo) or texto.lower(), texto)
    return list(pedidas.values())


_SO_COR_RECUSADA = (
    "Neste modelo só tem {cores}, {cor_que} o cliente disse que não quer. Não ofereça {essa} "
    "como se fosse a escolha dele: diga que nesse modelo só tem {essa} e pergunte se ele "
    "aceita, ou ofereça outro modelo (chame consultar_estoque com outro modelo)."
)


def _so_cor_recusada(removidos: list[ItemEstoque], estado: EstadoAtendimento) -> _Saida:
    nomes = list(dict.fromkeys(cor_ao_cliente(i.cor or "") for i in removidos))
    uma = len(nomes) == 1
    conteudo = {
        "status": "ok",
        "total_opcoes": 0,
        "confirmado": False,
        "so_cor_recusada": True,
        "mensagem": "Só há unidades da cor que o cliente recusou.",
        "instrucao": _SO_COR_RECUSADA.format(
            cores=_e(nomes),
            cor_que="cor que" if uma else "cores que",
            essa="essa cor" if uma else "essas cores",
        ),
    }
    return _Saida(conteudo, replace(estado, estoque_consultado=True))


def _ordem_opcoes(itens: list[ItemEstoque]) -> list[ItemEstoque]:
    """Novos primeiro; seminovos da maior bateria para a menor (sem dado por ultimo)."""
    return sorted(
        itens,
        key=lambda i: (
            _ordem_condicao(i.condicao),
            -(i.bateria_pct if i.bateria_pct is not None else -1),
        ),
    )


def _descricao_opcao(item: ItemEstoque) -> str:
    if item.condicao is Condicao.NOVO:
        return "novo"
    if item.bateria_pct is None:
        return "seminovo com a bateria confirmada na loja"
    return f"seminovo com {item.bateria_pct}% de bateria"


def _etapa_capacidades(itens: list[ItemEstoque], aviso: str = "") -> dict[str, Any]:
    todas = _resumo_capacidades(itens)
    resto = len(todas) - _MAX_OPCOES
    return {
        "etapa": "capacidades",
        "capacidades": todas[:_MAX_OPCOES],
        **({"outras_capacidades": resto} if resto > 0 else {}),
        "mensagem": (
            f"{aviso}Apresente as capacidades listadas, com a condição de cada uma "
            "(novo/seminovo), sem falar de cor ainda. Pergunte qual capacidade o "
            "cliente prefere; não escolha por ele. Depois chame consultar_estoque com a "
            "capacidade escolhida."
        ),
    }


def _etapa_cores(
    itens: list[ItemEstoque],
    capacidade: Capacidade,
    aviso: str = "",
    unica: bool = False,
    nao_tem: str = "",
) -> dict[str, Any]:
    """Todas as cores da capacidade, em lista pronta (`texto_pronto`). `nao_tem`: a(s) cor(es) que
    o cliente pediu e nao existe(m): o texto diz isso e lista as que existem (spec 023)."""
    ja_dito = "Esta é a única capacidade do modelo; avise o cliente. " if unica else ""
    todas = _resumo_cores(itens)
    if not todas:
        # so ha unidade sem cor informada: nao ha cor para oferecer
        return {
            "etapa": "cores",
            "capacidade": str(capacidade),
            "cores": [],
            "cor_a_confirmar": True,
            "instrucao_cor": _COR_A_CONFIRMAR,
            "mensagem": (
                f"{aviso}{ja_dito}Não há cor para listar da capacidade {capacidade}: siga a "
                "instrucao_cor e o atendimento."
            ),
        }
    lista = formatar_lista_cores(lista_de_cores(itens))
    abertura = f"Não temos {nao_tem} nessa versão, mas temos:\n" if nao_tem else ""
    return {
        "etapa": "cores",
        "capacidade": str(capacidade),
        "cores": todas,
        "texto_pronto": f"{abertura}{lista}\n{_PERGUNTA_DA_COR}",
        "mensagem": (
            f"{aviso}{ja_dito}Envie o texto_pronto, com todas as cores da capacidade {capacidade}. "
            "Pergunte qual cor o cliente prefere (a pergunta já está no texto). Depois chame "
            "consultar_estoque de novo com a capacidade e a cor escolhidas."
        ),
    }


async def _consultar_estoque(
    entrada: dict[str, Any], estado: EstadoAtendimento, ctx: ContextoFerramentas
) -> _Saida:
    """Estoque em etapas: capacidades, depois cores, depois as opcoes (sku) do que ele escolheu."""
    texto_modelo = _texto_obrigatorio(entrada, "modelo")
    resolucao = resolver_modelo(texto_modelo, await _modelos_em_estoque(ctx))
    if isinstance(resolucao, ModeloResolvido):
        modelo = resolucao.modelo
    elif isinstance(resolucao, ModeloForaDoEstoque):
        # a loja nao trabalha com esse modelo: diz que nao tem e oferece um equivalente
        pedido = ModeloAparelho.de(texto_modelo, inferir_marca(texto_modelo) or "Outra")
        sem_modelo = {"status": "ok", "total_opcoes": 0, "confirmado": False}
        sem_modelo.update(await _nao_tem(pedido, texto_modelo, ctx))
        return _Saida(sem_modelo, replace(estado, estoque_consultado=True))
    else:
        modelo = await _modelo_da_loja(texto_modelo, ctx)  # ambiguo: levanta o erro com as opcoes
    capacidade = _capacidade_opcional(entrada)
    recusadas = estado.cores_recusadas
    # a cor recusada nao e pedida de novo pela IA: sai das cores que a busca vai procurar
    pedidas = [c for c in _cores_da_entrada(entrada, modelo) if familia_da_cor(c) not in recusadas]
    varias = len(pedidas) > 1
    cor = pedidas[0] if len(pedidas) == 1 else None
    condicao = _condicao_opcional(entrada)
    bateria_minima = _int_opcional(entrada, "bateria_minima")
    _bool_opcional(entrada, "todas_as_cores")  # aceito por compatibilidade, sem efeito (spec 023)
    if bateria_minima is not None and not 0 <= bateria_minima <= 100:
        raise ErroFerramenta(
            "A bateria mínima deve estar entre 0 e 100 (%). Confirme com o cliente."
        )
    atual = estado.ficha.interesse
    cor_da_ficha = atual.cor if familia_da_cor(atual.cor or "") not in recusadas else None
    prefs = preferencias_do_turno(
        entrada, estado.ficha, ctx, modelo, capacidade, cor, bateria_minima
    )
    if atual.modelo == modelo:
        if CampoPreferencia.CAPACIDADE not in prefs:
            capacidade = capacidade or atual.capacidade
        if CampoPreferencia.COR not in prefs and not varias:
            cor = cor or cor_da_ficha
        condicao = condicao or atual.condicao
    if CampoPreferencia.BATERIA in prefs:
        bateria_minima = None

    todos = await ctx.estoque.buscar(ctx.loja_id, modelo)
    removidos = [i for i in todos if _recusada(i, recusadas)]
    if removidos:
        todos = [i for i in todos if not _recusada(i, recusadas)]
        if not any(capacidade in (None, i.capacidade) for i in todos) and any(
            capacidade in (None, i.capacidade) for i in removidos
        ):
            # so ha unidades da cor recusada (no modelo ou na capacidade pedida)
            return _so_cor_recusada(removidos, estado)
    orcamento = estado.ficha.orcamento_max
    if orcamento is not None and todos:
        # a busca filtra antes do LLM: nada alem do teto do cliente com a folga de 15%
        dentro = await dentro_do_orcamento(ctx, todos, orcamento)
        pedidos = [i for i in filtrar(todos, modelo, capacidade) if condicao in (None, i.condicao)]
        if not dentro or (pedidos and not any(i in dentro for i in pedidos)):
            return _Saida(_acima_do_orcamento(orcamento), replace(estado, estoque_consultado=True))
        todos = dentro
    aviso_condicao = ""
    if condicao is not None and not any(
        i.condicao is condicao and (capacidade is None or i.capacidade == capacidade)
        for i in filtrar(todos, modelo)
    ):
        # o cliente quer novo/seminovo e nao ha: avisa e mostra o que existe
        da_cap = f" {capacidade}" if capacidade else ""
        aviso_condicao = f"Não há {condicao.value}{da_cap} deste modelo. "
        condicao, capacidade, cor = None, None, None
    itens = [
        i
        for i in _por_cor(
            filtrar(todos, modelo, capacidade), pedidas if varias else [cor] if cor else [], modelo
        )
        if condicao in (None, i.condicao)
    ]
    aviso_bateria: str | None = None
    avisados = frozenset(estado.bateria_avisada)
    citados_no_aviso: list[str] = []
    if bateria_minima is not None and itens:
        itens, aviso_bateria, citados_no_aviso = _filtrar_bateria_minima(
            itens, bateria_minima, avisados
        )

    resolvidos = prefs if itens else frozenset()
    if resolvidos:
        itens = _resolver_preferencias(itens, resolvidos, estado)

    ficha, _ = _aplicar_interesse(estado.ficha, modelo, capacidade, cor, condicao, prefs)
    if aviso_condicao:
        ficha = ficha.com_interesse(
            capacidade=None, cor=None, condicao=None, sku_estoque_confirmado=None
        )
    elif varias or (cor is None and ficha.interesse.cor != cor_da_ficha):
        # varias cores pedidas (ainda nao ha uma escolhida) ou cor da ficha que o cliente recusou
        ficha = ficha.com_interesse(cor=None)
    confirmado = ficha.interesse.sku_estoque_confirmado
    if confirmado is not None and confirmado not in {i.sku for i in itens}:
        ficha = ficha.com_interesse(sku_estoque_confirmado=None)

    etapa: dict[str, Any]
    if not todos:
        etapa = await _nao_tem(modelo, _nome_exibicao(modelo), ctx)
    elif aviso_condicao:
        etapa = _etapa_capacidades(filtrar(todos, modelo), aviso_condicao)
    elif capacidade is not None and not any(i.capacidade == capacidade for i in todos):
        # a capacidade pedida nao existe: diz quais existem e nao grava a escolha
        ficha = ficha.com_interesse(capacidade=None, cor=None, sku_estoque_confirmado=None)
        etapa = _etapa_capacidades(todos, f"Não há {capacidade} disponível deste modelo. ")
    elif not itens:
        # a capacidade existe, mas nao nessa cor
        ficha = ficha.com_interesse(cor=None, sku_estoque_confirmado=None)
        da_capacidade = [
            i
            for i in todos
            if capacidade in (None, i.capacidade) and condicao in (None, i.condicao)
        ]
        faltou = _e(pedidas) if pedidas else str(cor)
        if capacidade is not None:
            etapa = _etapa_cores(
                da_capacidade,
                capacidade,
                f"Não há a cor {faltou} nessa capacidade. ",
                nao_tem=faltou,
            )
        else:
            etapa, unica = _etapa_apos_filtros(
                da_capacidade,
                None,
                aviso=f"Não há a cor {faltou} neste modelo. ",
                nao_tem=faltou,
            )
            if unica is not None:
                ficha = ficha.com_interesse(capacidade=unica)
    elif len(itens) == 1 or _novos_iguais(itens):
        i = itens[0]
        ficha = ficha.com_interesse(
            capacidade=i.capacidade,
            cor=i.cor if _informada(i) else None,
            sku_estoque_confirmado=i.sku,
        )
        etapa = {
            "sku_confirmado": i.sku,
            "mensagem": (
                "Só existe uma opção compatível e ela já foi confirmada; confirme com o cliente."
            ),
        }
    else:
        etapa, unica = _etapa_apos_filtros(itens, capacidade)
        if unica is not None:
            ficha = ficha.com_interesse(capacidade=unica)

    conteudo: dict[str, Any] = {
        "status": "ok",
        "total_opcoes": len(itens),
        "confirmado": ficha.interesse.sku_estoque_confirmado is not None,
        **etapa,
    }
    if "etapa" not in conteudo:
        conteudo.update(_opcoes_visiveis(itens))
    exibidos = _ordem_opcoes(itens)[:_MAX_OPCOES] if "opcoes" in conteudo else []
    if "sku_confirmado" in conteudo:
        exibidos = [i for i in itens if i.sku == conteudo["sku_confirmado"]]
    _instrucao_de_opcoes(conteudo, exibidos)
    if any(not _informada(i) for i in exibidos):
        conteudo["cor_a_confirmar"] = True
        conteudo["instrucao_cor"] = _COR_A_CONFIRMAR
    # o aviso da bateria sem dado sai uma vez por aparelho (sku): quem ja foi avisado nao repete
    a_avisar = [i.sku for i in exibidos if _sem_bateria(i) and i.sku not in avisados]
    if a_avisar:
        conteudo["instrucao_bateria"] = _INSTRUCAO_SEM_BATERIA
    if aviso_bateria:
        conteudo["aviso_bateria"] = aviso_bateria
    novos_avisados = _sem_repetir(estado.bateria_avisada, [*a_avisar, *citados_no_aviso])
    if resolvidos:
        conteudo["instrucao_preferencia"] = _instrucao_preferencia(resolvidos)
    return _Saida(
        conteudo,
        replace(estado, ficha=ficha, estoque_consultado=True, bateria_avisada=novos_avisados),
    )


def _sem_repetir(atuais: tuple[str, ...], novos: list[str]) -> tuple[str, ...]:
    return tuple(dict.fromkeys([*atuais, *novos]))


_NOME_DO_CAMPO = {
    CampoPreferencia.COR: "a cor",
    CampoPreferencia.CAPACIDADE: "o armazenamento",
    CampoPreferencia.BATERIA: "a bateria",
}


def _resolver_preferencias(
    itens: list[ItemEstoque], campos: frozenset[CampoPreferencia], estado: EstadoAtendimento
) -> list[ItemEstoque]:
    """O cliente disse "tanto faz": o codigo escolhe (cor de mais estoque, bateria, preco)."""
    escolha = resolver_sem_preferencia(itens, campos, estado.ficha.orcamento_max)
    if isinstance(escolha, ItemEstoque):
        return [escolha]
    return escolha or itens


def _instrucao_preferencia(campos: frozenset[CampoPreferencia]) -> str:
    nomes = _e([_NOME_DO_CAMPO[c] for c in CampoPreferencia if c in campos])
    return (
        f"O cliente deixou {nomes} a seu critério (tanto faz) e o sistema já escolheu. "
        f"Não pergunte {nomes} de novo: aceite a resposta, diga numa frase curta o que foi "
        "separado e siga para a próxima etapa."
    )


def _opcoes_visiveis(itens: list[ItemEstoque]) -> dict[str, Any]:
    """Ate 3 opcoes (novos primeiro, seminovos pela bateria) e a frase das que ficaram de fora."""
    ordenados = _ordem_opcoes(itens)
    return {
        "opcoes": [_opcao(i) for i in ordenados[:_MAX_OPCOES]],
        **_outras([_descricao_opcao(i) for i in ordenados[_MAX_OPCOES:]]),
    }


def _instrucao_de_opcoes(conteudo: dict[str, Any], exibidos: list[ItemEstoque]) -> None:
    """Orienta o LLM (ate 3, `outras`, escassez so com a marca) quando o resultado lista opcoes."""
    listadas = [
        *conteudo.get("capacidades", []),
        *conteudo.get("cores", []),
        *conteudo.get("opcoes", []),
    ]
    if not listadas:
        return
    marcadas = any(o.get("ultimas_unidades") for o in listadas) or any(
        c.get("ultimas_unidades") for o in conteudo.get("capacidades", []) for c in o["condicoes"]
    )
    base = _INSTRUCAO_LISTA_DE_CORES if "texto_pronto" in conteudo else _INSTRUCAO_ATE_3
    conteudo["instrucao"] = base + (_INSTRUCAO_ULTIMAS if marcadas else "")


def _como_item(linha: Any) -> ItemEstoque:
    return ItemEstoque(
        sku=linha.sku,
        modelo=linha.modelo,
        capacidade=linha.capacidade,
        cor=linha.cor,
        condicao=linha.condicao,
        preco_pix=linha.preco_pix,
        quantidade=linha.quantidade,
        bateria_pct=linha.bateria_pct,
    )


async def _nao_tem(pedido: ModeloAparelho, citado: str, ctx: ContextoFerramentas) -> dict[str, Any]:
    """A loja nao tem o modelo: `nao_tem` + ate 3 equivalentes (sem preco) e a orientacao."""
    try:
        linhas = await ctx.config.obter_estoque(ctx.loja_id)
    except LojaNaoEncontrada:
        linhas = []
    achados = equivalentes(pedido, [_como_item(linha) for linha in linhas])
    lista = [{"modelo": _nome_exibicao(i.modelo), "marca": i.modelo.marca} for i in achados]
    if lista:
        instrucao = (
            f"A loja não tem {citado}. Diga isso com clareza, sem inventar estoque, e ofereça o "
            "equivalente (mesmo nível) numa frase, terminando com uma pergunta. Não fale de "
            "preço agora; se o cliente topar, chame consultar_estoque com o modelo equivalente."
        )
    else:
        instrucao = (
            f"A loja não tem {citado} e não há aparelho do mesmo nível no estoque agora. Diga "
            "isso com clareza, não sugira outro aparelho e pergunte quanto o cliente pretende "
            "investir (o orçamento) para você buscar o que cabe."
        )
    return {
        "nao_tem": True,
        "modelo_pedido": citado,
        "equivalentes": lista,
        "mensagem": "Modelo indisponível na loja.",
        "instrucao": instrucao,
    }


def _novos_iguais(itens: list[ItemEstoque]) -> bool:
    """Todos novos, mesma capacidade e cor: sao a mesma opcao para o cliente (sem bateria)."""
    return all(i.condicao is Condicao.NOVO for i in itens) and (
        len({(i.capacidade, _chave_cor(i)) for i in itens}) == 1
    )


def _etapa_apos_filtros(
    itens: list[ItemEstoque],
    capacidade: Capacidade | None,
    aviso: str = "",
    nao_tem: str = "",
) -> tuple[dict[str, Any], Capacidade | None]:
    """Varios itens compativeis: capacidades se ainda houver mais de uma, depois cores.

    Devolve a etapa e, se o modelo so tem uma capacidade (nao ha o que escolher), qual e.
    """
    unica: Capacidade | None = None
    if capacidade is None:
        capacidades = {i.capacidade for i in itens}
        if len(capacidades) > 1:
            return _etapa_capacidades(itens, aviso), None
        capacidade = unica = next(iter(capacidades))
    if len({_chave_cor(i) for i in itens}) > 1:
        etapa_cores = _etapa_cores(
            itens, capacidade, aviso, unica=unica is not None, nao_tem=nao_tem
        )
        return etapa_cores, unica
    etapa = {
        "etapa": "opcoes",
        **_opcoes_visiveis(itens),
        "mensagem": (
            f"{aviso}Há mais de uma opção da mesma cor: mostre as listadas ao cliente (seminovo "
            "com a bateria), pergunte qual prefere e use confirmar_item com o sku escolhido."
        ),
    }
    return etapa, unica


_PROXIMO_PASSO_ITEM_CONFIRMADO = (
    "Aprove a escolha do cliente com um elogio curto e verdadeiro, ligado a um atributo real do "
    "item (cor, câmera, memória, bateria); não invente atributo. Chame enviar_foto uma vez por "
    "aparelho, e a aprovação vale mesmo que não haja foto."
)


async def _confirmar_item(
    entrada: dict[str, Any], estado: EstadoAtendimento, ctx: ContextoFerramentas
) -> _Saida:
    sku = _texto_obrigatorio(entrada, "sku")
    item = await ctx.estoque.obter(ctx.loja_id, sku)
    if item is None:
        raise ErroFerramenta(
            f"O sku '{sku}' não existe no estoque. "
            "Use apenas um sku devolvido por consultar_estoque."
        )
    if not item.disponivel:
        raise ErroFerramenta(
            "Esse item está esgotado. Consulte o estoque e ofereça outra opção ao cliente."
        )
    ficha = estado.ficha.com_interesse(
        modelo=item.modelo,
        capacidade=item.capacidade,
        cor=item.cor,
        sku_estoque_confirmado=item.sku,
    )
    conteudo = {
        "status": "ok",
        "item": _opcao(item),
        "proximo_passo": _PROXIMO_PASSO_ITEM_CONFIRMADO,
        **_situacao(ficha),
    }
    avisados = estado.bateria_avisada
    if _sem_bateria(item) and item.sku not in avisados:
        conteudo["instrucao_bateria"] = _INSTRUCAO_SEM_BATERIA
        avisados = _sem_repetir(avisados, [item.sku])
    novo = replace(estado, ficha=ficha, estoque_consultado=True, bateria_avisada=avisados)
    # o elogio da escolha sai na resposta deste turno; o turno seguinte avisa que ja foi feito
    return _Saida(conteudo, replace(novo, elogiado=chave_aparelho(novo)))


_DEF_CONSULTAR_ESTOQUE = DefinicaoFerramenta(
    nome="consultar_estoque",
    descricao=(
        "Consulta o estoque do modelo em etapas. Sem capacidade: devolve as capacidades "
        "(ordem crescente, com condição e unidades); pergunte qual ele prefere. "
        "Com capacidade e sem cor: devolve as cores dessa capacidade; pergunte a cor. "
        "Com capacidade e cor: devolve os itens (sku, condição e bateria do seminovo) para ele "
        "escolher com confirmar_item. Se o cliente pediu mais de uma cor ('rosa ou azul'), "
        "passe todas em cores: a consulta traz só elas. A cor que o cliente recusou ('nada de "
        "preto') o sistema já guarda e nunca devolve; se vier so_cor_recusada, o modelo só tem "
        "essa cor: diga isso e pergunte se ele aceita ou ofereça outro modelo. Cada opção traz "
        "o rotulo completo (modelo, capacidade, cor em português, condição e bateria): use-o "
        "como o nome da opção na lista. Só existindo um item compatível ele já é confirmado. "
        "Se o cliente disse que quer novo ou seminovo, passe condicao: a consulta traz só "
        "essa condição (e lembra dela nas próximas). Se ele pediu bateria mínima em um "
        "seminovo, passe bateria_minima: a consulta filtra pelos que têm bateria cadastrada "
        "e avisa dos sem dado ou da falta de um que atenda (siga o aviso e a "
        "instrucao_bateria). "
        "Se o cliente disser 'tanto faz' para cor, capacidade ou bateria, passe o campo em "
        "sem_preferencia (ex.: ['cor']): o sistema escolhe (cor de mais estoque, maior "
        "bateria, armazenamento de menor preço) e você não pergunta aquele campo de novo. "
        "Se o cliente informou um orçamento, não lista o que passa dele (acima_do_orcamento: "
        "diga isso e use recomendar_aparelho). "
        "Cores: envie o texto_pronto como está (todas as cores, em lista, e a pergunta; se a cor "
        "pedida não existe, ele já diz isso). Capacidades e opções: apresente até 3 opções, as "
        "listadas; se vier `outras` (frase pronta) ou `outras_capacidades` (quantas ficaram de "
        "fora), termine dizendo que há mais, sem listar. "
        "NUNCA devolve valores: para falar de dinheiro use calcular_proposta. Se a consulta "
        "não funcionar, diga ao cliente que você já confirma (sem falar de erro ou sistema) "
        "e tente de novo depois."
    ),
    esquema_json=_objeto(
        {
            "modelo": _txt("Marca e modelo, ex.: 'iPhone 15' ou 'Galaxy A07'.", nulo=False),
            "capacidade": _txt(
                "Capacidade que o cliente escolheu, ex.: '256GB'; null para listar todas as "
                "capacidades do modelo."
            ),
            "cor": _txt("Cor que o cliente escolheu; null para listar as cores."),
            "cores": {
                "type": ["array", "null"],
                "items": {"type": "string"},
                "description": (
                    "Todas as cores que o cliente pediu quando são várias, ex.: ['rosa', "
                    "'azul'] para 'tem rosa ou azul?'; null se ele não pediu cor ou pediu uma só "
                    "(use cor). Não passe a cor que ele recusou."
                ),
            },
            "todas_as_cores": _bool(
                "Sem efeito: a consulta já devolve todas as cores da capacidade. Não precisa "
                "passar."
            ),
            "condicao": _condicao_esquema(),
            "sem_preferencia": sem_preferencia_esquema(),
            "bateria_minima": {
                "type": ["integer", "null"],
                "description": (
                    "Saúde mínima da bateria em % (0 a 100) que o cliente pediu para "
                    "seminovo; null se ele não pediu."
                ),
            },
        }
    ),
    estrita=False,
)

_DEF_CONFIRMAR_ITEM = DefinicaoFerramenta(
    nome="confirmar_item",
    descricao=(
        "Confirma na ficha o item que o cliente escolheu entre as opções devolvidas por "
        "consultar_estoque. Só aceita um sku que exista no estoque e esteja disponível; "
        "nunca invente um sku."
    ),
    esquema_json=_objeto({"sku": _txt("sku exatamente como veio do estoque.", nulo=False)}),
)


FERRAMENTAS: list[Ferramenta] = [
    Ferramenta(_DEF_CONSULTAR_ESTOQUE, _consultar_estoque),
    Ferramenta(_DEF_CONFIRMAR_ITEM, _confirmar_item),
]
