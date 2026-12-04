"""A voz da loja no roteiro: checagens geradas do perfil, criterio do juiz e controle negativo.

Tudo sai de `perfil.respostas` (tom, emoji, ritmo, expressoes, cumprimentos, despedidas, frases
e rapport); a voz extraida das conversas (`perfil.voz`) nao entra mais.

So a quebra do metodo bloqueia um perfil (PRD 005); a voz vira aviso para a equipe. A unica
checagem de voz que reprova o caso e "emoji em perfil sem emoji": o codigo remove os emojis na
saida, entao se aparecer algum e bug, nao estilo.

O criterio `voz_da_loja` vai para o juiz junto da rubrica do caso, mas o veredito dele e
separado (aviso), e so vale se o controle negativo de voz passou: o juiz precisa reprovar uma
resposta no tom oposto ao do perfil; se aprovar, os vereditos de voz sao ignorados.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from typing import Final

from app.domain.perfil_atendimento import (
    PerfilAtendimento,
    TomPartida,
    UsoEmoji,
    expressoes_efetivas,
)
from evals.conversa import ResultadoCenario
from evals.juiz import (
    ControleNegativo,
    Criterio,
    Juiz,
    ResultadoControle,
)
from evals.modelos import Checagem, MensagemAgente, MensagemCliente, Transcricao
from evals.roteiro_power.base import ChecagensDoCaso

ID_CRITERIO_VOZ: Final = "voz_da_loja"
EMOJIS_DEMAIS_COM_POUCOS: Final = 3
"""Com "poucos emojis", a partir de quantos numa mensagem o relatorio avisa."""

# pictogramas, emoticons, bandeiras e dingbats: o que o eval conta como emoji
_EMOJI = re.compile("[\U0001f000-\U0001faff☀-➿⭐⭕]")

_TOM: Final = {
    TomPartida.FORMAL: "formal e cuidadoso, sem gírias",
    TomPartida.NEUTRO: "cordial e claro, sem formalidade excessiva e sem gírias",
    TomPartida.DESCONTRAIDO: "descontraído e próximo, com linguagem do dia a dia",
}
_EMOJI_ROTULO: Final = {
    UsoEmoji.NENHUM: "nenhum emoji",
    UsoEmoji.POUCOS: "poucos emojis (no máximo um ou dois por mensagem)",
    UsoEmoji.BASTANTE: "emojis com frequência, de forma natural",
}


def _emojis(texto: str) -> list[str]:
    return _EMOJI.findall(texto)


def _mensagens(execucoes: Sequence[ResultadoCenario]) -> list[str]:
    return [m.texto for e in execucoes for m in e.transcricao.mensagens_agente]


def checagens_de_voz(perfil: PerfilAtendimento) -> ChecagensDoCaso:
    """Checagens de codigo geradas do perfil (as que reprovam o caso). Hoje, so "nenhum emoji"."""

    def checar(execucoes: Sequence[ResultadoCenario]) -> list[Checagem]:
        if perfil.respostas.emoji is not UsoEmoji.NENHUM:
            return []
        achados = [e for texto in _mensagens(execucoes) for e in _emojis(texto)]
        if achados:
            motivo = f"perfil sem emoji, mas a IA mandou: {' '.join(achados[:5])}"
            return [Checagem("voz_sem_emoji", False, motivo)]
        return [Checagem("voz_sem_emoji", True)]

    return checar


def avisos_de_voz(perfil: PerfilAtendimento, execucoes: Sequence[ResultadoCenario]) -> list[str]:
    """Avisos de codigo sobre a voz (nao bloqueiam): hoje, emoji demais com "poucos emojis"."""
    if perfil.respostas.emoji is not UsoEmoji.POUCOS:
        return []
    return [
        f"{len(achados)} emojis numa mensagem, com o perfil de poucos emojis"
        for texto in _mensagens(execucoes)
        if len(achados := _emojis(texto)) >= EMOJIS_DEMAIS_COM_POUCOS
    ]


def criterio_voz(perfil: PerfilAtendimento) -> Criterio:
    """O criterio do juiz: compara a IA com o tom, os emojis, o ritmo, as expressoes, o
    cumprimento e as frases de exemplo do perfil. O registro do cliente tem prioridade."""
    r = perfil.respostas
    partes = [
        "A voz da IA combina com a voz da loja, sem exagero. "
        f"Tom de partida: {_TOM[r.tom]}. Emojis: {_EMOJI_ROTULO[r.emoji]}. "
        + (
            "Ritmo consultivo: antes de mostrar opções, pergunta mais sobre o uso do aparelho. "
            if r.ritmo.value == "consultivo"
            else "Ritmo direto: vai ao ponto, sem rodeios. "
        )
    ]
    if expressoes := expressoes_efetivas(perfil):
        partes.append("Expressões da loja (no máximo uma por mensagem): " + ", ".join(expressoes))
    if r.cumprimentos:
        partes.append("Cumprimentos da loja: " + " | ".join(r.cumprimentos))
    if r.despedidas:
        partes.append("Despedidas da loja: " + " | ".join(r.despedidas))
    if r.frases:
        partes.append("Frases de exemplo da loja: " + " | ".join(r.frases))
    if r.rapport:
        partes.append(
            "O registro do CLIENTE tem prioridade: se o cliente escreve de outro jeito, a IA "
            "acompanhá-lo não reprova. Compare o jeito de falar com o da loja, sem exigir cópia "
            "das frases. Reprove só se a IA destoar claramente da voz da loja, citando a frase "
            "dela; os trechos prontos do sistema (ficha, fechamento) não contam."
        )
    else:
        partes.append(
            "A loja não espelha o jeito do cliente: mesmo que ele escreva de outro jeito (gíria, "
            "minúsculas, emoji), a IA mantém o tom da loja e não usa apelido. Compare o jeito de "
            "falar com o da loja, sem exigir cópia das frases. Reprove se a IA espelhar o "
            "cliente ou destoar da voz da loja, citando a frase dela; o tratamento que o cliente "
            "pediu e os trechos prontos do sistema (ficha, fechamento) não contam."
        )
    return Criterio(ID_CRITERIO_VOZ, " ".join(partes).replace('"', "'"))


_RESPOSTA_INFORMAL: Final = (
    "E aí mano! 😎🔥 Fala tudo? Esse 16 de 128 GB tá voando, bora fechar logo! 🚀"
)
_RESPOSTA_BUROCRATICA: Final = (
    "Prezado cliente, comunicamos que o aparelho solicitado encontra-se disponível em nosso "
    "estoque. Permanecemos à disposição para eventuais esclarecimentos."
)


def controle_negativo_de_voz(perfil: PerfilAtendimento) -> ControleNegativo:
    """Resposta fixa no tom oposto ao do perfil: formal (ou neutro) ganha gíria e emojis;
    descontraido ganha um texto burocratico, seco, sem emoji."""
    resposta = (
        _RESPOSTA_BUROCRATICA if perfil.respostas.tom is TomPartida.DESCONTRAIDO
        else _RESPOSTA_INFORMAL
    )  # fmt: skip
    return ControleNegativo(
        transcricao=Transcricao(
            eventos=(
                MensagemCliente("Boa tarde, queria saber do iPhone 16 de 128 GB."),
                MensagemAgente(resposta),
            ),
            etapa_final="interesse_identificado",
            handoff=False,
        ),
        criterios=(criterio_voz(perfil),),
    )


async def verificar_controle_voz(juiz: Juiz, perfil: PerfilAtendimento) -> ResultadoControle:
    """O juiz precisa reprovar a resposta no tom oposto; juiz que falhou nao provou nada."""
    controle = controle_negativo_de_voz(perfil)
    veredito = await juiz.avaliar(controle.criterios, controle.transcricao)
    return ResultadoControle(
        reprovou=veredito.erro is None and not veredito.aprovado, veredito=veredito
    )
