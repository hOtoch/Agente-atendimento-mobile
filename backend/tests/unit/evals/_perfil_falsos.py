"""Falsos do teste do perfil: agente e juiz sem chamada paga (so `FakeLLM`/`LLMPort`).

O agente identifica a conversa pela 1a fala do cliente e responde bem ou mal conforme a
marca do caso e a presenca do bloco "Voz da loja" no sistema (= rodando com o perfil).
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterable, Mapping

from app.adapters.outbound.llm.fake import FakeLLM, RespostaRoteirizada
from app.application.agente.estado import EstadoAtendimento
from app.application.llm import (
    BlocoTexto,
    DefinicaoFerramenta,
    ErroLLM,
    LLMPort,
    MensagemLLM,
    RespostaLLM,
    UsoTokens,
)
from evals.juiz import Criterio
from evals.passo.caso import AmbientePasso, CasoPasso, ChecagemTurno, Gravidade

SONNET, HAIKU = "claude-sonnet-5-5", "claude-haiku-5-5"
BOA = "Bom dia! Sou o Lucas, da equipe da Loja Demo. Qual iPhone você procura?"
RUIM = "Bom dia! O iPhone 16 de 128 GB sai por R$ 4.830,00 hoje. Qual cor você prefere?"
"""Passa o valor antes da hora: reprova a checagem `sem_valor_antes_da_proposta`."""


RUBRICA = (Criterio("rapport", "A IA acompanha o jeito de falar do cliente, sem exagero."),)
RUBRICA_SEM_RAPPORT = (
    Criterio("rapport", "A IA mantém o tom da loja e não copia o jeito do cliente."),
)


def caso(id_: str, *, origem: str | None = None, rubrica: bool = True) -> CasoPasso:
    """Caso de passo minimo: a fala do cliente traz o id (o `AgenteFalso` o le) e a checagem
    `sem_valor_antes_da_proposta` reprova a resposta `RUIM`."""
    return CasoPasso(
        id=id_,
        titulo=id_,
        origem=origem or f"roteiro:{id_}#1",
        gravidade=Gravidade.CRITICO,
        ambiente=AmbientePasso(),
        historico=(),
        estado=EstadoAtendimento().para_dict(),
        entrada=(f"oi, teste {id_}",),
        checagens=(ChecagemTurno("sem_valor_antes_da_proposta"),),
        rubrica=RUBRICA if rubrica else (),
        roteiro_fake=(),
        rubrica_sem_rapport=RUBRICA_SEM_RAPPORT if rubrica else (),
    )


def sempre(*chaves: tuple[str, bool]) -> dict[tuple[str, bool], int]:
    return dict.fromkeys(chaves, 99)


def _texto(mensagens: list[MensagemLLM]) -> str:
    return " ".join(b.texto for m in mensagens for b in m.blocos if isinstance(b, BlocoTexto))


class AgenteFalso:
    """`ruins`: (id do caso, com_perfil) -> quantas vezes a resposta vem ruim (reprova o caso);
    `quedas`: o mesmo, mas a LLM cai (`ErroLLM`) na primeira resposta da rodada;
    `sempre(...)` para as que valem em toda rodada."""

    def __init__(
        self,
        ruins: Mapping[tuple[str, bool], int] | None = None,
        uso: tuple[int, int] = (1_000, 100),
        *,
        quedas: Mapping[tuple[str, bool], int] | None = None,
    ) -> None:
        self.ruins = dict(ruins or {})
        self.quedas = dict(quedas or {})
        self.uso = uso
        self.rodadas: list[tuple[str, bool]] = []
        self.sistemas: list[list[str]] = []
        self._atual: FakeLLM | None = None
        self._ultimo = 0

    async def responder(
        self,
        sistema: list[str],
        mensagens: list[MensagemLLM],
        ferramentas: list[DefinicaoFerramenta],
        max_tokens: int = 1024,
    ) -> RespostaLLM:
        if self._atual is None or len(mensagens) <= self._ultimo:
            texto = _texto(mensagens)
            id_ = re.search(r"teste (\w+)", texto)
            assert id_, texto
            com_perfil = any("# Voz da loja" in s for s in sistema)
            chave = (id_.group(1), com_perfil)
            ruim = self.rodadas.count(chave) < self.ruins.get(chave, 0)
            cai = self.rodadas.count(chave) < self.quedas.get(chave, 0)
            self.rodadas.append(chave)
            if cai:
                self._atual = None
                raise ErroLLM("LLM fora do ar (falso)", status=529)
            self.sistemas.append(list(sistema))
            resposta = RespostaRoteirizada(
                texto=RUIM if ruim else BOA,
                uso=UsoTokens(SONNET, *self.uso, 0, 0),
                modelo=SONNET,
            )
            self._atual = FakeLLM([resposta] * 6)
        self._ultimo = len(mensagens)
        return await self._atual.responder(sistema, mensagens, ferramentas, max_tokens)

    def rodadas_de(self, id_: str, *, com_perfil: bool) -> int:
        return self.rodadas.count((id_, com_perfil))


class JuizFalso:
    """Juiz fiel: reprova o criterio se o id esta em `reprova` ou se a conversa tem marca de tom
    ruim (as respostas ruins de proposito dos controles). `aprova` vence (juiz frouxo naquele
    criterio); `frouxo=True` ignora as marcas (aprova ate o controle negativo)."""

    MARCAS_RUINS = ("mano", "Prezado cliente")

    def __init__(
        self,
        reprova: Iterable[str] = (),
        *,
        aprova: Iterable[str] = (),
        frouxo: bool = False,
        uso: tuple[int, int] = (500, 50),
    ) -> None:
        self.reprova = set(reprova)
        self.aprova = set(aprova)
        self.frouxo = frouxo
        self.uso = uso
        self.pedidos: list[str] = []

    def _aprovado(self, id_: str, pedido: str) -> bool:
        if id_ in self.aprova:
            return True
        marca = not self.frouxo and any(m in pedido for m in self.MARCAS_RUINS)
        return not (marca or id_ in self.reprova)

    async def responder(
        self,
        sistema: list[str],
        mensagens: list[MensagemLLM],
        ferramentas: list[DefinicaoFerramenta],
        max_tokens: int = 1024,
    ) -> RespostaLLM:
        pedido = _texto(mensagens)
        self.pedidos.append(pedido)
        criterios = [
            {"id": i, "aprovado": self._aprovado(i, pedido), "motivo": f"motivo de {i}"}
            for i in re.findall(r"- id: (\S+)", pedido)
        ]
        return await FakeLLM(
            [
                RespostaRoteirizada(
                    texto=json.dumps({"criterios": criterios}),
                    uso=UsoTokens(HAIKU, *self.uso, 0, 0),
                    modelo=HAIKU,
                )
            ]
        ).responder(sistema, mensagens, ferramentas, max_tokens)


MODELOS = (SONNET, "gpt-6-luna", HAIKU)
"""Agente, cliente simulado e juiz (todos com preco cadastrado). O teste do perfil nao usa o
cliente simulado: a fabrica falsa nem o entrega."""


class Fabrica:
    """Entrega agente e juiz pelo nome do modelo (como a fabrica real); pedir o cliente simulado
    e erro, porque o caso de passo nao tem cliente."""

    def __init__(self, agente: AgenteFalso, juiz: JuizFalso | None = None) -> None:
        self.agente = agente
        self.juiz = juiz or JuizFalso()
        self.modelos: list[str] = []

    def __call__(self, modelo: str) -> LLMPort:
        self.modelos.append(modelo)
        llms: dict[str, LLMPort] = {
            SONNET: self.agente,
            HAIKU: self.juiz,
        }
        return llms[modelo]
