"""Executa UM turno: semeia o historico e o estado do caso e roda um `ProcessarConversa`."""

from __future__ import annotations

from dataclasses import dataclass, field, replace

from app.adapters.outbound.llm.fake import FakeLLM
from app.application.agente.estado import EstadoAtendimento
from app.application.agente.transcricao import desserializar_mensagem
from app.application.canal import CanalPort
from app.application.llm import (
    BlocoTexto,
    ChamadaFerramenta,
    LLMPort,
    MensagemLLM,
    ResultadoFerramenta,
    UsoTokens,
)
from app.domain.metricas import EVENTO_SEM_RESPOSTA
from app.domain.perfil_atendimento import PerfilAtendimento
from app.infra.seed_data.pagamento import PAGAMENTO
from app.infra.seed_data.preco import PRECO
from evals.ambiente import Ambiente, montar_ambiente
from evals.conversa import CanalColetor, Sessao, eventos_de_ferramenta, uso_do_agente
from evals.juiz import Veredito
from evals.modelos import (
    Checagem,
    Evento,
    MarcaTurno,
    MensagemAgente,
    MensagemCliente,
    Transcricao,
)
from evals.passo.caso import (
    CasoPasso,
    entrada_estoque,
    perfil_de_dict,
    roteiro_do_caso,
    sobrepor,
)
from evals.passo.checagens_turno import REGISTRO


@dataclass(slots=True)
class ResultadoTurno:
    caso_id: str
    transcricao: Transcricao
    """O historico ja formatado mais o turno (cliente, ferramentas e resposta da IA)."""
    turno: Transcricao
    """So os eventos do turno: o que as checagens de turno leem."""
    checagens: list[Checagem] = field(default_factory=list)
    uso_agente: UsoTokens = field(default_factory=UsoTokens.vazio)
    tentativa: int = 1
    veredito: Veredito | None = None
    erro: str | None = None

    @property
    def aprovado(self) -> bool:
        return self.erro is None and all(c.passou for c in self.checagens if c.aplicavel)


def eventos_do_historico(historico: list[MensagemLLM]) -> tuple[Evento, ...]:
    """O historico do LLM como eventos do eval: falas do cliente, ferramentas e a resposta final
    da IA de cada rodada (a mensagem do assistente sem chamada de ferramenta, a que o cliente viu).
    As mensagens de estado do sistema ficam de fora."""
    execucoes = iter(eventos_de_ferramenta(historico))
    eventos: list[Evento] = []
    for m in historico:
        if m.papel == "system":
            continue
        for b in m.blocos:
            if m.papel == "user" and isinstance(b, BlocoTexto):
                eventos.append(MensagemCliente(b.texto))
            elif isinstance(b, ResultadoFerramenta):
                eventos.append(next(execucoes))
        if m.papel == "assistant" and not any(isinstance(b, ChamadaFerramenta) for b in m.blocos):
            texto = " ".join(b.texto for b in m.blocos if isinstance(b, BlocoTexto)).strip()
            if texto:
                eventos.append(MensagemAgente(texto))
                eventos.append(MarcaTurno())
    return tuple(eventos)


async def montar_ambiente_do_caso(
    caso: CasoPasso, llm: LLMPort, canal: CanalPort, perfil: PerfilAtendimento | None = None
) -> Ambiente:
    """A loja demo com as sobreposicoes do `AmbientePasso` (config, estoque, hora, voz)."""
    a = caso.ambiente
    voz = perfil
    if voz is None and a.perfil_atendimento:
        voz = perfil_de_dict(a.perfil_atendimento, "ambiente.perfil_atendimento")
    amb = await montar_ambiente(
        llm,
        canal,
        a.hoje,
        canal_origem=a.canal,
        perfil_loja=a.perfil_loja,
        perfil_atendimento=voz,
        hora=a.hora,
    )
    casos = amb.casos
    config = a.config or {}
    if "preco" in config:
        await casos.atualizar_preco(amb.loja_id, sobrepor(PRECO, config["preco"], "config.preco"))
    if "pagamento" in config:
        await casos.atualizar_pagamento(
            amb.loja_id, sobrepor(PAGAMENTO, config["pagamento"], "config.pagamento")
        )
    if "troca" in config:
        tabela = await casos.obter_troca(amb.loja_id)
        await casos.config.salvar_tabela_troca(amb.loja_id, replace(tabela, **config["troca"]))
    if a.estoque is not None:
        linhas = [entrada_estoque(m, f"estoque[{i}]") for i, m in enumerate(a.estoque)]
        await casos.atualizar_estoque(amb.loja_id, linhas)
    return amb


def _ultima_fala_da_ia(historico: list[MensagemLLM]) -> str | None:
    """O texto da ultima resposta da IA no historico semeado (None se a IA ainda nao falou)."""
    for m in reversed(historico):
        if m.papel != "assistant":
            continue
        texto = " ".join(b.texto for b in m.blocos if isinstance(b, BlocoTexto)).strip()
        if texto:
            return texto
    return None


async def executar_passo(
    caso: CasoPasso, llm: LLMPort, *, perfil: PerfilAtendimento | None = None
) -> ResultadoTurno:
    """Semeia historico e estado, poe a(s) fala(s) da `entrada` e roda UM `ProcessarConversa`."""
    coletor = CanalColetor()
    historico = [desserializar_mensagem(dict(d)) for d in caso.historico]
    eventos_anteriores = eventos_do_historico(historico)
    amb = await montar_ambiente_do_caso(caso, llm, coletor, perfil)
    estado = EstadoAtendimento.de_dict(dict(caso.estado))
    if not (estado.ultima_resposta_ia or "").strip():
        # a IA ja falou no historico: o estado de producao guarda a ultima resposta, e sem ela o
        # turno abriria a conversa de novo (abertura fixa, spec 056)
        estado = replace(estado, ultima_resposta_ia=_ultima_fala_da_ia(historico))
    await amb.transcricao.acrescentar(amb.conversa_id, historico)
    await amb.atendimento.salvar(amb.loja_id, amb.lead_id, estado)
    sessao = Sessao(
        amb, coletor, estado, vistas=len(historico)
    )  # o historico semeado nao e do turno
    erro: str | None = None
    try:
        for fala in caso.entrada:
            sessao.cliente_escreve(fala)
        await sessao.processar()
    except Exception as exc:  # o relatorio mostra a falha do caso em vez de abortar a rodada
        erro = f"{type(exc).__name__}: {exc}"
    if erro is None:
        # a rodada que falha por dentro nao levanta: a garantia responde e grava `sem_resposta`
        falhas = [
            e.payload["erro"]
            for e in amb.eventos.registrados
            if e.tipo == EVENTO_SEM_RESPOSTA and e.payload.get("erro")
        ]
        erro = falhas[0] if falhas else None
    final = await sessao.estado()
    etapa = amb.conversas.etapa(amb.lead_id).value
    turno = Transcricao(
        tuple(sessao.eventos), etapa, final.handoff_solicitado, final.motivo_handoff
    )
    completa = Transcricao(
        eventos_anteriores + turno.eventos, etapa, final.handoff_solicitado, final.motivo_handoff
    )
    checagens = [REGISTRO[c.nome](completa, turno, c.params) for c in caso.checagens]
    return ResultadoTurno(
        caso_id=caso.id,
        transcricao=completa,
        turno=turno,
        checagens=checagens,
        uso_agente=uso_do_agente(amb),
        erro=erro,
    )


def llm_falso(caso: CasoPasso) -> FakeLLM:
    """O `FakeLLM` do modo falso, com as respostas gravadas no caso."""
    return FakeLLM(roteiro_do_caso(caso))
