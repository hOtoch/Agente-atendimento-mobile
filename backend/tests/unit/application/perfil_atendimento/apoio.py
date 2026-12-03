"""Montagem comum dos testes dos casos de uso do perfil de atendimento."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from uuid import UUID, uuid4

from app.application.perfil_atendimento.casos_de_uso import (
    ArquivoConversa,
    CasosLeituraPerfil,
    CasosPerfilDono,
    CasosPerfilEquipe,
)
from app.application.perfil_atendimento.memoria import (
    ExtratorVozFalso,
    FilaLeituraFalsa,
    RepositorioPerfisEmMemoria,
)
from app.application.relogio import RelogioParedeFalso
from app.domain.perfil_atendimento import (
    Diferencial,
    RespostasAtendimento,
    Ritmo,
    TomPartida,
    UsoEmoji,
    VozExtraida,
)

AGORA = datetime(2026, 12, 3, 12, 0, tzinfo=UTC)

RESPOSTAS = RespostasAtendimento(
    tom=TomPartida.DESCONTRAIDO,
    emoji=UsoEmoji.POUCOS,
    ritmo=Ritmo.CONSULTIVO,
    diferenciais=frozenset({Diferencial.GARANTIA_PROPRIA}),
    expressoes=("show",),
)

VOZ = VozExtraida(
    cumprimento="Fala, tudo bem?",
    despedida="Qualquer coisa é só chamar",
    expressoes=("bora",),
    frases_exemplo=("Já separo pra você",),
    tom_observado=TomPartida.DESCONTRAIDO,
    emoji_observado=UsoEmoji.POUCOS,
)


def exportacao(mensagens_loja: int = 25, cliente: str = "Maria Souza") -> str:
    """Conversa no formato Android: `mensagens_loja` mensagens da loja, uma do cliente."""
    linhas = [
        f"03/12/2026 10:00 - {cliente}: Oi, aqui é a {cliente}, tem iPhone de 128 por R$ 3500?"
    ]
    for i in range(mensagens_loja):
        linhas.append(
            f"03/12/2026 10:{i % 50:02d} - Loja Ana: Tem sim, {cliente.split()[0]}! Msg {i}"
        )
    return "\n".join(linhas)


def arquivo(mensagens_loja: int = 25, cliente: str = "Maria Souza") -> ArquivoConversa:
    return ArquivoConversa(texto=exportacao(mensagens_loja, cliente), participante="Loja Ana")


@dataclass
class Ambiente:
    loja: UUID = field(default_factory=uuid4)
    repo: RepositorioPerfisEmMemoria = field(default_factory=RepositorioPerfisEmMemoria)
    fila: FilaLeituraFalsa = field(default_factory=FilaLeituraFalsa)
    extrator: ExtratorVozFalso = field(default_factory=lambda: ExtratorVozFalso(VOZ))
    relogio: RelogioParedeFalso = field(default_factory=lambda: RelogioParedeFalso(AGORA))

    @property
    def dono(self) -> CasosPerfilDono:
        return CasosPerfilDono(self.repo, self.fila)

    @property
    def leitura(self) -> CasosLeituraPerfil:
        return CasosLeituraPerfil(self.repo, self.extrator)

    @property
    def equipe(self) -> CasosPerfilEquipe:
        return CasosPerfilEquipe(self.repo, self.relogio)
