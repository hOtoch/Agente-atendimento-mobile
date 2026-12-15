"""Montagem comum dos testes dos casos de uso do perfil de atendimento."""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from uuid import UUID, uuid4

from app.application.perfil_atendimento.casos_de_uso import (
    CasosPerfilDono,
    CasosPerfilEquipe,
    EstadoPerfil,
)
from app.application.perfil_atendimento.memoria import RepositorioPerfisEmMemoria
from app.application.relogio import RelogioParedeFalso
from app.domain.perfil_atendimento import (
    TEXTO_ACEITE,
    Diferencial,
    NovaVersao,
    RespostasAtendimento,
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


@dataclass
class Ambiente:
    loja: UUID = field(default_factory=uuid4)
    dono_id: UUID = field(default_factory=uuid4)  # o usuario logado que envia o formulario
    relogio: RelogioParedeFalso = field(default_factory=lambda: RelogioParedeFalso(AGORA))
    repo: RepositorioPerfisEmMemoria = field(init=False)

    def __post_init__(self) -> None:
        self.repo = RepositorioPerfisEmMemoria(
            self.relogio.agora, emails={self.dono_id: "dono@x.com"}
        )

    @property
    def dono(self) -> CasosPerfilDono:
        return CasosPerfilDono(self.repo, self.relogio)

    @property
    def equipe(self) -> CasosPerfilEquipe:
        return CasosPerfilEquipe(self.repo, self.relogio)

    async def enviar(
        self, respostas: RespostasAtendimento = RESPOSTAS, loja: UUID | None = None
    ) -> EstadoPerfil:
        """O envio do dono, ja com o aceite."""
        return await self.dono.enviar_versao(
            loja or self.loja, respostas, aceite=True, enviado_por=self.dono_id
        )

    async def criar(
        self,
        situacao: SituacaoPerfil,
        loja: UUID | None = None,
        *,
        com_aceite: bool = True,
        **mudancas: object,
    ) -> VersaoPerfil:
        """Grava uma versao ja na `situacao` (atalho para preparar o cenario). `com_aceite=False`
        imita uma versao anterior a regra do aceite."""
        versao = await self.repo.criar_versao(
            loja or self.loja,
            NovaVersao(
                respostas=RESPOSTAS,
                situacao=situacao,
                aprovado_em=AGORA if situacao is SituacaoPerfil.APROVADO else None,
                enviado_por=self.dono_id if com_aceite else None,
                aceite_em=AGORA if com_aceite else None,
                aceite_texto=TEXTO_ACEITE if com_aceite else None,
            ),
        )
        if mudancas:
            versao = replace(versao, **mudancas)  # type: ignore[arg-type]
            await self.repo.salvar(versao)
        return versao
