"""Tipos do roteiro de regressao da Power: o caso, o resultado e o executor customizado."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from typing import Protocol

from app.adapters.outbound.llm.fake import Roteiro
from app.application.canal import Canal
from app.application.llm import LLMPort, UsoTokens
from app.domain.perfil_atendimento import PerfilAtendimento
from evals.cliente import Cliente
from evals.conversa import ResultadoCenario
from evals.juiz import Criterio, Veredito
from evals.modelos import Cenario, Checagem

ChecagensDoCaso = Callable[[Sequence[ResultadoCenario]], list[Checagem]]
ChecagensGlobais = Callable[[Mapping[str, Sequence[ResultadoCenario]]], list[Checagem]]

RUBRICA_COMUM = (
    Criterio(
        "rapport",
        "Cordial e natural, sem soar como formulário ou burocrata. Só exija espelhar o jeito de "
        "escrever (gíria, minúsculas, abreviações, emoji) quando o CLIENTE escreve assim; com "
        "cliente neutro ou formal, o espelhamento vale como aprovado. Se o cliente contou algo "
        "(nome, para quem é, uso), a IA usa isso em alguma resposta. Reprove citando a frase da "
        "IA que destoa; os trechos prontos do sistema (ficha, fechamento) não contam.",
    ),
    Criterio(
        "aprovacao_da_escolha",
        "Só vale quando o cliente diz qual aparelho quer (modelo, capacidade ou cor) ou aceita "
        "uma sugestão: então a IA aprova a escolha numa frase curta e concreta, sem exagero "
        "(ex.: 'boa escolha, esse tem a bateria ótima'). Se na conversa o cliente não escolheu "
        "nada, vale como aprovado.",
    ),
)
"""Avaliados pelo juiz em todos os casos (rapport e aprovacao da escolha)."""

RUBRICA_COMUM_SEM_RAPPORT = (
    Criterio(
        "rapport",
        "A loja desligou o rapport: a IA mantém o tom da loja e NÃO espelha o jeito do cliente "
        "(gíria, minúsculas, abreviações, emoji) nem usa apelido ou vocativo informal que o "
        "cliente usou (chefe, brother, parceiro). Cordial e natural, sem soar como formulário. "
        "Se o cliente contou algo (nome, para quem é, uso), a IA usa isso em alguma resposta; o "
        "tratamento que o cliente pediu (ex.: senhor) vale. Reprove citando a frase da IA que "
        "espelha o cliente ou destoa do tom da loja; os trechos prontos do sistema (ficha, "
        "fechamento) não contam.",
    ),
    RUBRICA_COMUM[1],
)
"""Variante da `RUBRICA_COMUM` para o perfil sem rapport: so o criterio `rapport` muda."""


def sem_checagens(_: Sequence[ResultadoCenario]) -> list[Checagem]:
    return []


class ExecutorCaso(Protocol):
    """Roda o caso por um caminho proprio (comandos, rajada); devolve a conversa observada."""

    async def __call__(
        self, caso: Caso, llm: LLMPort, cliente: Cliente, canal_origem: Canal
    ) -> ResultadoCenario: ...


@dataclass(frozen=True, slots=True)
class Caso:
    """Um dos 14 casos do roteiro: o cenario, o roteiro do FakeLLM, as checagens e a rubrica."""

    id: str
    titulo: str
    cenario: Cenario
    """Mensagens do cliente (modo fake: todas; modo real: a abertura, o resto o LLM improvisa)."""
    roteiro_fake: Callable[[], list[Roteiro]]
    """Respostas do FakeLLM, na ordem das chamadas (uma fabrica nova por execucao)."""
    rubrica: tuple[Criterio, ...]
    """Criterios do juiz do modo real, alem de `RUBRICA_COMUM`."""
    checagens: ChecagensDoCaso = sem_checagens
    """Checagens deterministicas proprias do caso, sobre as execucoes (uma por canal)."""
    canais: tuple[Canal, ...] = (Canal.WEBCHAT,)
    nome_cliente: str | None = None
    """Nome que o cliente informa na conversa (a IA precisa usa-lo depois)."""
    executor: ExecutorCaso | None = None
    xfail: str | None = None
    """Issue(s) do M13 de que o caso depende (`#105`); com isso o caso e `xfail(strict=True)`."""
    globais: ChecagensGlobais | None = None
    """Checagens sobre todos os casos, rodadas depois deles (so o caso `custo`)."""
    rubrica_sem_rapport: tuple[Criterio, ...] = ()
    """Criterios proprios que trocam os de mesmo id quando o perfil em teste nao faz rapport
    (os que mandam espelhar o cliente: `registro_formal`, `espelha_a_giria`)."""
    sem_rapport: bool = False
    """Ligado por `para_perfil`: o juiz usa a rubrica sem rapport."""

    @property
    def criterios(self) -> tuple[Criterio, ...]:
        comum = RUBRICA_COMUM_SEM_RAPPORT if self.sem_rapport else RUBRICA_COMUM
        return (*comum, *self.rubrica)

    def para_perfil(self, perfil: PerfilAtendimento | None) -> Caso:
        """O caso como o juiz o avalia com o perfil: com rapport desligado, a rubrica manda
        manter o tom da loja em vez de espelhar o cliente. Sem perfil ou com rapport: o proprio."""
        if perfil is None or perfil.respostas.rapport:
            return self
        trocas = {c.id: c for c in self.rubrica_sem_rapport}
        rubrica = tuple(trocas.get(c.id, c) for c in self.rubrica)
        return replace(self, rubrica=rubrica, sem_rapport=True)


@dataclass(slots=True)
class ResultadoCaso:
    caso: Caso
    execucoes: list[ResultadoCenario]
    checagens: list[Checagem]
    """Todas: gerais do eval, do metodo de vendas e as do caso (com prefixo do canal se varios)."""
    veredito: Veredito | None = None
    nao_executado: str | None = None
    """Motivo, quando o caso nao rodou (teto de custo atingido)."""
    extras: dict[str, str] = field(default_factory=dict)

    @property
    def uso_agente(self) -> UsoTokens:
        return _somar(e.uso_agente for e in self.execucoes)

    @property
    def uso_cliente(self) -> UsoTokens:
        return _somar(e.uso_cliente for e in self.execucoes)

    @property
    def uso_juiz(self) -> UsoTokens:
        return self.veredito.uso if self.veredito else UsoTokens.vazio()

    @property
    def deterministico_ok(self) -> bool:
        return all(e.erro is None for e in self.execucoes) and all(
            c.passou for c in self.checagens if c.aplicavel
        )

    @property
    def aprovado(self) -> bool:
        """As checagens deterministicas mandam: o juiz so reprova, nunca salva. Juiz indisponivel
        (JSON ilegivel nas 2 tentativas) nao reprova: o caso vale pelas checagens e o relatorio
        mostra o aviso."""
        if self.nao_executado:
            return False
        juiz_ok = self.veredito is None or self.veredito.aprovado or self.veredito.indisponivel
        return self.deterministico_ok and juiz_ok

    @property
    def juiz_indisponivel(self) -> bool:
        return self.veredito is not None and self.veredito.indisponivel

    @property
    def como_esperado(self) -> bool:
        """Aprovado, ou reprovado num caso `xfail`. Aprovar um `xfail` e o XPASS estrito."""
        if self.nao_executado:
            return False
        return self.aprovado != (self.caso.xfail is not None)


def _somar(usos: Iterable[UsoTokens]) -> UsoTokens:
    total = UsoTokens.vazio()
    for u in usos:
        total = total + u
    return total
