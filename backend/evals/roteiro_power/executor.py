"""Roda os casos do roteiro (fake ou real) e junta checagens, veredito do juiz e custo."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import replace
from decimal import Decimal

from app.adapters.outbound.llm.fake import FakeLLM
from app.application.canal import Canal
from app.application.llm import LLMPort, UsoTokens
from app.domain.perfil_atendimento import PerfilAtendimento
from evals.ambiente import com_perfil_do_eval
from evals.cliente import Cliente, ClienteLLM, ClienteRoteirizado
from evals.conversa import ResultadoCenario, rodar_cenario
from evals.juiz import Criterio, Juiz, Veredito
from evals.metodo_vendas import avaliar_metodo
from evals.modelos import Checagem
from evals.precos import custo_usd
from evals.roteiro_power.base import Caso, ResultadoCaso
from evals.roteiro_power.voz import ID_CRITERIO_VOZ, checagens_de_voz, criterio_voz


def _prefixar(checagens: list[Checagem], prefixo: str) -> list[Checagem]:
    if not prefixo:
        return checagens
    return [Checagem(f"{prefixo}{c.nome}", c.passou, c.motivo, c.aplicavel) for c in checagens]


async def _executar_uma(
    caso: Caso, llm: LLMPort, cliente: Cliente, canal_origem: Canal
) -> ResultadoCenario:
    if caso.executor is not None:
        return await caso.executor(caso, llm, cliente, canal_origem)
    return await rodar_cenario(caso.cenario, llm, cliente, canal_origem=canal_origem)


async def executar_caso(
    caso: Caso,
    *,
    llm_agente: LLMPort | None = None,
    llm_cliente: LLMPort | None = None,
    juiz: Juiz | None = None,
    perfil: PerfilAtendimento | None = None,
    julgar_voz: bool = False,
) -> ResultadoCaso:
    """Modo fake (sem `llm_agente`): FakeLLM roteirizado e cliente roteirizado.

    Modo real: o agente e o cliente simulado usam os LLMs dados; o juiz (se houver) avalia a
    rubrica de cada execucao do caso. Nunca chame com LLM real sem a autorizacao de custo.

    Com `perfil`, a loja demo atende com a voz dele (tambem nos executores proprios dos casos) e
    entram as checagens de voz. `julgar_voz` junta o criterio `voz_da_loja` a chamada do juiz;
    o veredito dele vira aviso (`extras["voz_da_loja"]`), nunca reprova o caso.
    """
    original = caso  # o resultado guarda o caso de sempre (o padrao do teste reroda esse)
    caso = caso.para_perfil(perfil)  # rubrica sem rapport, se o perfil nao espelha o cliente
    real = llm_agente is not None
    if real and llm_cliente is None:
        raise ValueError("modo real exige llm_cliente")
    execucoes: list[ResultadoCenario] = []
    checagens: list[Checagem] = []
    with com_perfil_do_eval(perfil):
        for canal in caso.canais:
            if real:
                assert llm_agente is not None and llm_cliente is not None
                llm: LLMPort = llm_agente
                cliente: Cliente = ClienteLLM(llm_cliente, caso.cenario)
            else:
                llm = FakeLLM(caso.roteiro_fake())
                cliente = ClienteRoteirizado(caso.cenario.roteiro)
            r = await _executar_uma(caso, llm, cliente, canal)
            execucoes.append(r)
            prefixo = f"[{canal.value}] " if len(caso.canais) > 1 else ""
            checagens += _prefixar(r.checagens, prefixo)
            checagens += _prefixar(avaliar_metodo(r.transcricao, caso.nome_cliente), prefixo)
        checagens += caso.checagens(execucoes)  # dentro do `with`: lem o perfil do eval
    if perfil is not None:
        checagens += checagens_de_voz(perfil)(execucoes)
    resultado = ResultadoCaso(original, execucoes, checagens)
    if juiz is not None:
        voz = criterio_voz(perfil) if perfil is not None and julgar_voz else None
        resultado.veredito, aviso = _separar_voz(await _julgar(juiz, caso, execucoes, voz))
        if aviso:
            resultado.extras[ID_CRITERIO_VOZ] = aviso
    return resultado


async def _julgar(
    juiz: Juiz, caso: Caso, execucoes: Sequence[ResultadoCenario], voz: Criterio | None = None
) -> Veredito:
    """Uma chamada por caso: a conversa da 1a execucao (as outras so repetem o canal)."""
    criterios = (*caso.criterios, voz) if voz is not None else caso.criterios
    return await juiz.avaliar(criterios, execucoes[0].transcricao)


def _separar_voz(veredito: Veredito) -> tuple[Veredito, str | None]:
    """Tira o criterio de voz do veredito do caso: se reprovado, o motivo vira aviso."""
    voz = next((c for c in veredito.criterios if c.id == ID_CRITERIO_VOZ), None)
    if voz is None:
        return veredito, None
    resto = tuple(c for c in veredito.criterios if c.id != ID_CRITERIO_VOZ)
    sem_voz = replace(veredito, criterios=resto)
    return sem_voz, None if voz.aprovado else voz.motivo


def custo_do_caso(r: ResultadoCaso) -> Decimal | None:
    """Custo total do caso (agente + cliente + juiz); `None` se algum modelo nao tem preco."""
    total = Decimal(0)
    for uso in (r.uso_agente, r.uso_cliente, r.uso_juiz):
        if uso.entrada + uso.saida + uso.cache_leitura + uso.cache_escrita == 0:
            continue
        custo = custo_usd(uso)
        if custo is None:
            return None
        total += custo
    return total


def custo_de(uso: UsoTokens) -> Decimal | None:
    if uso.entrada + uso.saida + uso.cache_leitura + uso.cache_escrita == 0:
        return Decimal(0)
    return custo_usd(uso)


async def executar_roteiro(
    casos: Sequence[Caso],
    *,
    llm_agente: LLMPort | None = None,
    llm_cliente: LLMPort | None = None,
    juiz: Juiz | None = None,
    teto_usd: Decimal | None = None,
    gasto_inicial: Decimal = Decimal(0),
    perfil: PerfilAtendimento | None = None,
    julgar_voz: bool = False,
) -> list[ResultadoCaso]:
    """Roda os casos em ordem. No modo real, para quando o gasto medido chega ao teto.

    `perfil`/`julgar_voz`: ver `executar_caso`."""
    resultados: list[ResultadoCaso] = []
    gasto = gasto_inicial
    for caso in casos:
        if teto_usd is not None and gasto >= teto_usd:
            resultados.append(
                ResultadoCaso(
                    caso,
                    [],
                    [],
                    nao_executado=f"teto de custo atingido (US$ {gasto:.4f} de US$ {teto_usd})",
                )
            )
            continue
        r = await executar_caso(
            caso,
            llm_agente=llm_agente,
            llm_cliente=llm_cliente,
            juiz=juiz,
            perfil=perfil,
            julgar_voz=julgar_voz,
        )
        resultados.append(r)
        gasto += custo_do_caso(r) or Decimal(0)
    _aplicar_globais(resultados)
    return resultados


def _aplicar_globais(resultados: list[ResultadoCaso]) -> None:
    # casos `xfail` ainda nao funcionam de ponta a ponta (podem cair antes de gastar um token):
    # o custo deles passa a valer quando o `xfail` sai
    por_caso: Mapping[str, Sequence[ResultadoCenario]] = {
        r.caso.id: r.execucoes for r in resultados if not r.nao_executado and not r.caso.xfail
    }
    for r in resultados:
        if r.caso.globais is not None and not r.nao_executado:
            r.checagens += r.caso.globais(por_caso)
