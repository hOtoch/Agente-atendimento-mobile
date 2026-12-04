"""Os 4 perfis de atendimento que o CI roda no roteiro (modo fake) e que servem de exemplo.

Cobrem os extremos do que uma loja pode pedir: formal sem emoji, descontraido com bastante emoji
e expressoes, neutro consultivo com diferenciais e descontraido com poucos emojis e sem rapport
(a loja mantem o tom e nao espelha o cliente). Cumprimentos, despedidas e frases vem dos campos
do formulario (`RespostasAtendimento`). O perfil so muda a voz: os 18 casos e as regras de
negocio continuam os mesmos (PRD 005 e 007).
"""

from __future__ import annotations

from app.domain.perfil_atendimento import (
    Diferencial,
    PerfilAtendimento,
    RespostasAtendimento,
    Ritmo,
    TomPartida,
    UsoEmoji,
)

PERFIL_FORMAL = PerfilAtendimento(
    respostas=RespostasAtendimento(
        tom=TomPartida.FORMAL,
        emoji=UsoEmoji.NENHUM,
        ritmo=Ritmo.DIRETO,
        diferenciais=frozenset({Diferencial.GARANTIA_PROPRIA}),
        cumprimentos=("Boa tarde! Em que posso ajudá-lo hoje?",),
        despedidas=("Permanecemos à disposição para o que precisar.",),
        frases=(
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
        cumprimentos=("Fala! Tudo certo por aí? 😄",),
        despedidas=("Qualquer coisa é só chamar! 🤙",),
        frases=(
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
        cumprimentos=("Olá! Como posso te ajudar?",),
        despedidas=("Foi um prazer ajudar. Até breve!",),
        frases=(
            "Antes de indicar um modelo, me conta: como você costuma usar o celular?",
            "Entendi. Posso te explicar as diferenças entre os dois?",
        ),
    ),
)

PERFIL_SEM_RAPPORT = PerfilAtendimento(
    respostas=RespostasAtendimento(
        tom=TomPartida.DESCONTRAIDO,
        emoji=UsoEmoji.POUCOS,
        ritmo=Ritmo.DIRETO,
        diferenciais=frozenset({Diferencial.GARANTIA_PROPRIA}),
        expressoes=("bora",),
        cumprimentos=("Opa, tudo bem? Como posso te ajudar?",),
        despedidas=("Qualquer coisa é só chamar!",),
        frases=(
            "Boa escolha! Esse aqui sai bastante.",
            "Bora ver qual combina mais com você?",
        ),
        rapport=False,
    ),
)

PERFIS: dict[str, PerfilAtendimento] = {
    "formal_sem_emoji": PERFIL_FORMAL,
    "descontraido_com_emoji": PERFIL_DESCONTRAIDO,
    "neutro_consultivo": PERFIL_NEUTRO_CONSULTIVO,
    "descontraido_sem_rapport": PERFIL_SEM_RAPPORT,
}
"""Nome (vai para o relatorio) -> perfil, na ordem em que o CI roda."""
