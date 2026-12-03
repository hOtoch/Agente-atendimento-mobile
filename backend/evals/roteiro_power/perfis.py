"""Os 3 perfis de atendimento que o CI roda no roteiro (modo fake) e que servem de exemplo.

Cobrem os extremos do que uma loja pode pedir: formal sem emoji, descontraido com bastante emoji
e expressoes, e neutro consultivo com diferenciais. O perfil so muda a voz: os 14 casos e as
regras de negocio continuam os mesmos (PRD 005).
"""

from __future__ import annotations

from app.domain.perfil_atendimento import (
    Diferencial,
    PerfilAtendimento,
    RespostasAtendimento,
    Ritmo,
    TomPartida,
    UsoEmoji,
    VozExtraida,
)

PERFIL_FORMAL = PerfilAtendimento(
    respostas=RespostasAtendimento(
        tom=TomPartida.FORMAL,
        emoji=UsoEmoji.NENHUM,
        ritmo=Ritmo.DIRETO,
        diferenciais=frozenset({Diferencial.GARANTIA_PROPRIA}),
    ),
    voz=VozExtraida(
        cumprimento="Boa tarde! Em que posso ajudá-lo hoje?",
        despedida="Permanecemos à disposição para o que precisar.",
        frases_exemplo=(
            "Será um prazer atendê-lo. Qual aparelho o senhor procura?",
            "Perfeito. Vou verificar a disponibilidade para o senhor.",
        ),
    ),
)

PERFIL_DESCONTRAIDO = PerfilAtendimento(
    respostas=RespostasAtendimento(
        tom=TomPartida.DESCONTRAIDO,
        emoji=UsoEmoji.BASTANTE,
        ritmo=Ritmo.DIRETO,
        diferenciais=frozenset({Diferencial.ENTREGA_MESMO_DIA}),
        expressoes=("bora", "show de bola"),
    ),
    voz=VozExtraida(
        cumprimento="Fala! Tudo certo por aí? 😄",
        despedida="Qualquer coisa é só chamar! 🤙",
        frases_exemplo=(
            "Boa escolha! 🔥 Esse aqui é um dos queridinhos da galera.",
            "Bora ver qual combina mais com você? 😉",
        ),
    ),
)

PERFIL_NEUTRO_CONSULTIVO = PerfilAtendimento(
    respostas=RespostasAtendimento(
        tom=TomPartida.NEUTRO,
        emoji=UsoEmoji.POUCOS,
        ritmo=Ritmo.CONSULTIVO,
        diferenciais=frozenset(
            {
                Diferencial.GARANTIA_PROPRIA,
                Diferencial.ASSISTENCIA_PROPRIA,
                Diferencial.APARELHOS_REVISADOS,
            }
        ),
        diferenciais_extras=("Atendimento com hora marcada",),
    ),
    voz=VozExtraida(
        cumprimento="Olá! Como posso te ajudar?",
        despedida="Foi um prazer ajudar. Até breve!",
        frases_exemplo=(
            "Antes de indicar um modelo, me conta: como você costuma usar o celular?",
            "Entendi. Posso te explicar as diferenças entre os dois?",
        ),
    ),
)

PERFIS: dict[str, PerfilAtendimento] = {
    "formal_sem_emoji": PERFIL_FORMAL,
    "descontraido_com_emoji": PERFIL_DESCONTRAIDO,
    "neutro_consultivo": PERFIL_NEUTRO_CONSULTIVO,
}
"""Nome (vai para o relatorio) -> perfil, na ordem em que o CI roda."""
