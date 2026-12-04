"""Montagem comum dos testes dos casos de uso do perfil de atendimento."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID, uuid4

from app.application.perfil_atendimento.casos_de_uso import (
    CasosPerfilDono,
    CasosPerfilEquipe,
    CasosTestePerfil,
)
from app.application.perfil_atendimento.memoria import (
    FilaTesteFalsa,
    RepositorioPerfisEmMemoria,
    TestadorPerfilFalso,
)
from app.application.relogio import RelogioParedeFalso
from app.domain.perfil_atendimento import (
    Diferencial,
    NovaVersao,
    RespostasAtendimento,
    ResultadoTeste,
    Ritmo,
    SituacaoPerfil,
    TomPartida,
    UsoEmoji,
    VersaoPerfil,
)

AGORA = datetime(2026, 12, 4, 15, 0, tzinfo=UTC)  # 12:00 em Brasilia

RESPOSTAS = RespostasAtendimento(
    tom=TomPartida.DESCONTRAIDO,
    emoji=UsoEmoji.POUCOS,
    ritmo=Ritmo.CONSULTIVO,
    diferenciais=frozenset({Diferencial.GARANTIA_PROPRIA}),
    expressoes=("show",),
    cumprimentos=("Opa, tudo certo?",),
    despedidas=("Qualquer coisa chama aqui",),
    frases=("Esse aqui tá saindo muito",),
    rapport=True,
)


def resultado(
    quebrados: tuple[str, ...] = (),
    *,
    completo: bool = True,
    controle_ok: bool | None = True,
    custo: str = "0.21",
) -> ResultadoTeste:
    return ResultadoTeste(
        completo=completo,
        controle_ok=controle_ok,
        quebrados=quebrados,
        custo_usd=Decimal(custo),
        detalhes={"quebrados": list(quebrados), "completo": completo, "custo_us": custo},
    )


@dataclass
class Ambiente:
    loja: UUID = field(default_factory=uuid4)
    relogio: RelogioParedeFalso = field(default_factory=lambda: RelogioParedeFalso(AGORA))
    fila: FilaTesteFalsa = field(default_factory=FilaTesteFalsa)
    testador: TestadorPerfilFalso = field(default_factory=lambda: TestadorPerfilFalso(resultado()))
    repo: RepositorioPerfisEmMemoria = field(init=False)

    def __post_init__(self) -> None:
        self.repo = RepositorioPerfisEmMemoria(self.relogio.agora)

    @property
    def dono(self) -> CasosPerfilDono:
        return CasosPerfilDono(self.repo, self.fila, self.relogio)

    @property
    def teste(self) -> CasosTestePerfil:
        return CasosTestePerfil(self.repo, self.testador, self.fila, self.relogio)

    @property
    def equipe(self) -> CasosPerfilEquipe:
        return CasosPerfilEquipe(self.repo, self.relogio)

    async def criar(
        self, situacao: SituacaoPerfil, loja: UUID | None = None, **mudancas: object
    ) -> VersaoPerfil:
        """Grava uma versao ja na `situacao` (atalho para preparar o cenario)."""
        from dataclasses import replace

        versao = await self.repo.criar_versao(loja or self.loja, NovaVersao(situacao, RESPOSTAS))
        if mudancas:
            versao = replace(versao, **mudancas)  # type: ignore[arg-type]
            await self.repo.salvar(versao)
        return versao
