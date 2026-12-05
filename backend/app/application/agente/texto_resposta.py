"""Limpeza deterministica do texto do modelo antes de ir ao cliente.

O modelo as vezes devolve a mesma frase duas vezes na mesma resposta (visto com gpt-4.1-mini).
Aqui o codigo tira a repeticao: o texto inteiro dobrado e linhas iguais seguidas.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass

from app.domain.abertura import e_pergunta_de_cumprimento


def _metade_repetida(texto: str) -> str | None:
    """`X X` (separado por espaco/quebra) -> `X`; None se o texto nao e uma repeticao."""
    for n in range(2, 4):
        partes = re.split(r"\s+", texto)
        if len(partes) % n:
            continue
        tamanho = len(partes) // n
        blocos = [" ".join(partes[i * tamanho : (i + 1) * tamanho]) for i in range(n)]
        if len(set(blocos)) == 1:
            return blocos[0]
    return None


def sem_repeticao(texto: str) -> str:
    """Remove o texto dobrado e linhas iguais seguidas (mesmo com linha em branco no meio)."""
    linhas: list[str] = []
    ultima: str | None = None
    for linha in texto.split("\n"):
        conteudo = linha.strip()
        if conteudo and conteudo == ultima:
            while linhas and not linhas[-1].strip():
                linhas.pop()
            continue
        linhas.append(linha)
        if conteudo:
            ultima = conteudo
    limpo = "\n".join(linhas).strip()
    unica = _metade_repetida(limpo)
    return limpo if unica is None else unica


_PERGUNTA_DE_VERDADE = re.compile(r"\?(?=\s|$)")  # o "?" de uma URL (a?id=3) nao e pergunta
_ITEM_DE_LISTA = re.compile(r"^\s*(?:[•\-–]\s|\*\s|\d+[.)]\s)")
_TEM_PALAVRA = re.compile(r"\w")


def _frases_da_linha(linha: str) -> list[str]:
    """As frases da linha; o que nao tem letra nem numero (emoji) cola na frase anterior."""
    frases: list[str] = []
    for frase in re.split(r"(?<=[.!?])\s+", linha):
        if frases:
            soltos: list[str] = []
            palavras = frase.split()
            while palavras and not _TEM_PALAVRA.search(palavras[0]):
                soltos.append(palavras.pop(0))
            if soltos:
                frases[-1] = " ".join([frases[-1], *soltos])
            frase = " ".join(palavras)
            if not frase:
                continue
        frases.append(frase)
    return frases


def _sem_perguntas(linha: str) -> str | None:
    """A linha sem as frases com pergunta; None se nada saiu (a linha fica como esta)."""
    frases = _frases_da_linha(linha)
    mantidas = [f for f in frases if not _PERGUNTA_DE_VERDADE.search(f)]
    if len(mantidas) == len(frases):
        return None
    indentacao = linha[: len(linha) - len(linha.lstrip())]
    return indentacao + " ".join(mantidas) if mantidas else ""


def uma_pergunta(texto: str) -> str:
    """Uma pergunta por mensagem, por frase: fica a primeira frase com pergunta de verdade.

    As frases com pergunta depois dela saem, na mesma linha ou nas seguintes (o modelo reescreve
    a pergunta ou emenda outra: "...retirar hoje? Que horario fica melhor?"). Cumprimento curto
    antes dela ("tudo bem?") nao conta e fica. Frases e linhas sem pergunta ficam onde estao;
    com uma pergunta (ou nenhuma) o texto sai igual.
    """
    linhas = texto.split("\n")
    achada: tuple[int, int] | None = None
    for i, linha in enumerate(linhas):
        for k, frase in enumerate(_frases_da_linha(linha)):
            if _PERGUNTA_DE_VERDADE.search(frase) and not e_pergunta_de_cumprimento(frase):
                achada = (i, k)
                break
        if achada is not None:
            break
    if achada is None:
        return texto
    i, k = achada
    frases = _frases_da_linha(linhas[i])
    depois = _sem_perguntas(" ".join(frases[k + 1 :]))
    novas: list[str] = []
    mudou = depois is not None
    if depois is not None:
        indentacao = linhas[i][: len(linhas[i]) - len(linhas[i].lstrip())]
        novas.append(" ".join([indentacao + " ".join(frases[: k + 1]), depois.strip()]).rstrip())
    else:
        novas.append(linhas[i])
    for linha in linhas[i + 1 :]:
        limpa = _sem_perguntas(linha)
        if limpa is None:
            novas.append(linha)
            continue
        mudou = True
        if limpa.strip():
            novas.append(limpa)
    if not mudou:
        return texto
    limpo = "\n".join([*linhas[:i], *novas])
    return re.sub(r"\n{3,}", "\n\n", limpo).strip()


def pergunta_no_fim(texto: str) -> str:
    """Com UMA pergunta na mensagem e algo escrito depois dela, a pergunta vai para o fim.

    "Qual a saude da bateria? Voce ve em Ajustes." vira "Voce ve em Ajustes. Qual a saude da
    bateria?": a mensagem termina no que o cliente deve responder. Nao mexe com duas ou mais
    perguntas, com a pergunta ja no fim, nem quando uma lista vem depois dela (a lista e dela).
    """
    if len(_PERGUNTA_DE_VERDADE.findall(texto)) != 1:
        return texto
    linhas = texto.split("\n")
    i = next(n for n, linha in enumerate(linhas) if _PERGUNTA_DE_VERDADE.search(linha))
    depois = linhas[i + 1 :]
    if any(_ITEM_DE_LISTA.match(linha) for linha in depois):
        return texto
    frases = _frases_da_linha(linhas[i])
    k = next(n for n, frase in enumerate(frases) if _PERGUNTA_DE_VERDADE.search(frase))
    if k == len(frases) - 1 and not any(linha.strip() for linha in depois):
        return texto  # ja e a ultima coisa da mensagem
    pergunta = frases[k]
    linhas[i] = " ".join(frases[:k] + frases[k + 1 :])
    corpo = re.sub(r"\n{3,}", "\n\n", "\n".join(linhas)).strip()
    if not corpo:
        return texto
    separador = " " if "\n" not in texto.strip() else "\n\n"
    return f"{corpo}{separador}{pergunta}"


# --- validacao da saida (#102) ------------------------------------------------------------
#
# Ultima barreira antes do cliente: o codigo nao deixa sair campo vazio virado texto, erro
# interno, nome de ferramenta, escolha sem as opcoes na tela nem a chave Pix fora do fechamento.
# Tudo deterministico e sem IO; o gancho `turno/validacao_saida.py` monta o contexto.

TERMO_PROIBIDO = "termo_proibido"
ESCOLHA_SEM_OPCOES = "escolha_sem_opcoes"
CHAVE_PIX = "chave_pix"
PERGUNTA_NO_FIM = "pergunta_no_fim"
SEM_PONTO_E_VIRGULA = "sem_ponto_e_virgula"
SEM_EMOJI = "sem_emoji"
FALHA_TECNICA = "falha_tecnica"

FRASE_NEUTRA = "O vendedor confirma esse detalhe na loja."
FRASE_FALHA = "Não consegui ver isso agora, já te confirmo."
FRASE_PIX_NEUTRA = "O vendedor passa os dados do Pix na loja."
MAX_OPCOES_ACRESCENTADAS = 3

_FIM_DE_FRASE = re.compile(r"(?<=[.!?])\s+")

# campo vazio que virou texto (o dado nao veio e o modelo repassou a falta ao cliente)
_CAMPO_VAZIO = re.compile(
    r"n[ãa]o\s+(?:\w+\s+){0,3}cadastrad[oa]s?"
    r"|n[ãa]o\s+cadastrou"
    r"|sem\s+(?:\w+\s+){0,2}cadastrad[oa]s?"
    r"|sem\s+percentual"
    r"|\b(?:null|none|undefined|nan)\b",
    re.IGNORECASE,
)
# erro interno, JSON, o sistema falando de si mesmo
_VAZAMENTO_TECNICO = re.compile(
    r"erro\s+interno|erro\s+no\s+sistema|falha\s+interna|internal\s+server"
    r"|(?:ocorreu|houve|deu)\s+(?:um\s+)?erro|mensagem\s+de\s+erro"
    r"|traceback|\bexception\b|\bstack\s*trace\b"
    r"|\bstatus\s*(?:code\s*)?[45]\d\d\b"
    r"|\bjson\b"
    r"|o\s+sistema\s+(?:informou|disse|retornou|devolveu|respondeu)"
    r"|a\s+ferramenta\s+(?:informou|disse|retornou|devolveu|respondeu)",
    re.IGNORECASE,
)
# nome de classe de erro (ValueError): so com maiuscula, por isso fora do IGNORECASE
_CLASSE_DE_ERRO = re.compile(r"\b[A-Z]\w*(?:Error|Exception)\b")
# snake_case solto (calcular_proposta, chamar_vendedor): nunca e texto de cliente
_NOME_DE_FERRAMENTA = re.compile(r"(?<![\w@./:-])[a-z]{2,}(?:_[a-z0-9]+)+(?![\w@])")


# falha tecnica contada ao cliente ("a consulta ao estoque apresentou um erro", "o sistema caiu"):
# so a combinacao de erro/falha/problema com consulta/sistema/estoque/busca/ferramenta, ou o
# sistema/ferramenta dito fora do ar. "Sistema iOS", "sem erro" e "sistema de camera" ficam.
_ALVO = (
    r"(?:consulta|sistema(?!\s+(?:ios|android|operacional|de\b))|estoque|busca|pesquisa|ferramenta)"
)
_PROBLEMA = r"(?:erro|falha|problema|instabilidade)s?"
# o assunto do estoque que "ficou indisponivel" (nosso estoque, a consulta, a busca); o produto
# indisponivel ("esse modelo esta indisponivel no estoque") e fala de venda e fica
_FORA = (
    r"(?:indispon[ií]ve(?:l|is)|indisponibilidade|fora\s+do\s+ar|inst[aá]ve(?:l|is)"
    r"|(?:com|em)\s+(?:uma\s+)?instabilidade)"
)
_PALAVRA_DE_PRODUTO = (
    r"(?!(?:modelo|modelos|aparelho|aparelhos|produto|produtos|item|itens|cor|cores|capacidade"
    r"|iphone|galaxy|samsung|xiaomi|motorola)\b)"
)
_FALHA_TECNICA = re.compile(
    rf"\b{_PROBLEMA}\s+(?:\w+\s+){{0,2}}?(?:na|no|em|de|do|da|com|ao|à)\s+(?:\w+\s+){{0,2}}?{_ALVO}\b"
    rf"|\b{_ALVO}\s+(?:\w+\s+){{0,3}}?(?:apresentou|deu|teve|retornou|gerou|acusou|mostrou)"
    rf"\s+(?:um\s+|uma\s+)?{_PROBLEMA}\b"
    rf"|\b{_ALVO}\s+(?:{_PALAVRA_DE_PRODUTO}\w+\s+){{0,3}}?{_FORA}"
    r"|\bsistema\s+(?:\w+\s+)?(?:caiu|travou|falhou|ca[ií]do|inst[aá]vel|offline|indispon[ií]vel"
    r"|fora\b)"
    r"|\b(?:ferramenta|consulta|busca)\s+(?:\w+\s+){0,2}?(?:falhou|travou|caiu)\b"
    r"|\bfora\s+do\s+ar\b"
    r"|\b(?:problemas?|dificuldades?)\s+t[eé]cnic[oa]s?\b",
    re.IGNORECASE,
)
_NEGACAO_ANTES = re.compile(r"\b(?:sem|n[ãa]o|nenhum|nunca)\b(?:\s+\w+)?\s*$", re.IGNORECASE)


def tem_falha_tecnica(frase: str) -> bool:
    """A frase conta ao cliente uma falha tecnica ("a consulta apresentou um erro")."""
    for m in _FALHA_TECNICA.finditer(frase):
        if re.search(r"\b(?:sem|n[ãa]o|nunca)\b", m.group(0), re.IGNORECASE):
            continue
        if _NEGACAO_ANTES.search(frase[: m.start()]):
            continue
        return True
    return False


def tem_campo_vazio_no_texto(frase: str) -> bool:
    """A frase repassa a falta de um dado ("sem percentual cadastrado", "None")."""
    return _CAMPO_VAZIO.search(frase) is not None


def tem_termo_proibido(frase: str) -> bool:
    """Campo vazio, erro interno, JSON, o sistema informou, falha tecnica ou nome de ferramenta."""
    return (
        tem_falha_tecnica(frase)
        or _CAMPO_VAZIO.search(frase) is not None
        or _VAZAMENTO_TECNICO.search(frase) is not None
        or _CLASSE_DE_ERRO.search(frase) is not None
        or _NOME_DE_FERRAMENTA.search(frase) is not None
    )


@dataclass(frozen=True, slots=True)
class Opcao:
    """Uma opcao devolvida pela ferramenta: o rotulo que vai ao cliente e o que a identifica."""

    rotulo: str
    pistas: tuple[str, ...] = ()
    """Pedacos que, todos presentes no texto, mostram que a opcao ja foi listada."""


@dataclass(frozen=True, slots=True)
class ContextoSaida:
    """O que o codigo sabe da rodada e a validacao precisa."""

    opcoes: tuple[Opcao, ...] = ()
    """Opcoes da ultima ferramenta da rodada que devolveu alguma (estoque)."""
    chaves_pix: tuple[str, ...] = ()
    """Chaves Pix da loja ja conhecidas pela rodada ou pelo acordo."""
    fechamento: str | None = None
    """A mensagem pronta do `fechar_acordo` desta rodada: so nela a chave Pix pode sair."""
    sem_emoji: bool = False
    """O perfil da loja diz "emojis: nenhum": o codigo tira todo emoji, ate da mensagem pronta."""


@dataclass(frozen=True, slots=True)
class SaidaValidada:
    texto: str
    correcoes: tuple[str, ...] = ()
    """Tipos das correcoes, na ordem (`falha_tecnica`, `termo_proibido`, `chave_pix`,
    `sem_ponto_e_virgula`, `pergunta_no_fim`, `escolha_sem_opcoes`, `sem_emoji`)."""


def _termo_proibido_sem_falha(frase: str) -> bool:
    return (
        _CAMPO_VAZIO.search(frase) is not None
        or _VAZAMENTO_TECNICO.search(frase) is not None
        or _CLASSE_DE_ERRO.search(frase) is not None
        or _NOME_DE_FERRAMENTA.search(frase) is not None
    )


def _trocar_frases(texto: str, ruim: Callable[[str], bool], neutra: str) -> tuple[str, bool]:
    """Troca cada frase que `ruim` aponta pela frase neutra (sem repeti-la em sequencia)."""
    linhas: list[str] = []
    mudou = False
    for linha in texto.split("\n"):
        if not linha.strip():
            linhas.append(linha)
            continue
        frases: list[str] = []
        for frase in _FIM_DE_FRASE.split(linha):
            if ruim(frase):
                mudou = True
                if frases and frases[-1] == neutra:
                    continue
                frases.append(neutra)
            else:
                frases.append(frase)
        linhas.append(" ".join(frases))
    if not mudou:
        return texto, False
    limpas: list[str] = []
    for linha in linhas:
        if linha == neutra:
            while limpas and not limpas[-1].strip():
                limpas.pop()
            if limpas and limpas[-1] == neutra:
                continue
        limpas.append(linha)
    return re.sub(r"\n{3,}", "\n\n", "\n".join(limpas)).strip(), True


# Emoji: o que o codigo trata como emoji (ver `tests/unit/agente/test_texto_resposta.py`).
# Faixas de pictogramas, bandeiras, simbolos/dingbats e os emojis soltos de outros blocos, mais o
# ZWJ, o seletor de emoji, a marca de teclado e as tags de bandeira regional. Letras, digitos,
# acentos, "*", "•", travessao, setas comuns, "®", "©" e "™" ficam.
_EMOJI = (
    "[\U0001f000-\U0001faff"  # pictogramas, emoticons, bandeiras, cartas, extensoes
    "\u2600-\u27bf"  # simbolos diversos e dingbats
    "\u2b05-\u2b07\u2b1b\u2b1c\u2b50\u2b55\u2934\u2935"
    "\u231a\u231b\u2328\u23cf\u23e9-\u23fa\u24c2\u25aa\u25ab\u25b6\u25c0\u25fb-\u25fe"
    "\u203c\u2049\u3030\u303d\u3297\u3299"
    "\u200d\ufe0f\u20e3\U000e0020-\U000e007f]"
)
_EMOJI_ISOLADO = re.compile(rf"[0-9#*](?=[\uFE0F]?\u20E3)|{_EMOJI}")
_EMOJI_EM_SEQUENCIA = re.compile(
    rf"(?P<antes>[ \t]*)(?:{_EMOJI_ISOLADO.pattern})(?:[ \t]*(?:{_EMOJI_ISOLADO.pattern}))*"
    r"(?P<depois>[ \t]*)"
)
_FECHA_FRASE = ".,!?;:)]}"


def _trocar_emoji(m: re.Match[str]) -> str:
    texto, i, j = m.string, m.start(), m.end()
    antes = texto[i - 1] if i > 0 else "\n"
    depois = texto[j] if j < len(texto) else "\n"
    if antes == "\n" or depois == "\n":
        return ""
    if m.group("antes") or m.group("depois"):
        return "" if depois in _FECHA_FRASE else " "
    return " " if antes.isalnum() and depois.isalnum() else ""


def sem_emoji(texto: str) -> str:
    """Tira os emojis, sem deixar espaco sobrando nem linha em branco no lugar.

    "Oi 😍!" vira "Oi!". O negrito do WhatsApp (`*texto*`), o marcador "• ", os acentos e as
    quebras de linha ficam como estao.
    """
    if _EMOJI_ISOLADO.search(texto) is None:
        return texto
    limpo = _EMOJI_EM_SEQUENCIA.sub(_trocar_emoji, texto)
    limpo = "\n".join(linha.rstrip() for linha in limpo.split("\n"))
    return re.sub(r"\n{3,}", "\n\n", limpo).strip()


def _so_alfanumerico(texto: str) -> str:
    return re.sub(r"\W+", "", texto.lower())


_ROTULO_PIX = re.compile(r"^\W*(?:chave(?:\s+pix)?|favorecido)\s*[:\-]", re.IGNORECASE)
_PARECE_CHAVE = re.compile(
    r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+"  # e-mail
    r"|\b[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}\b"  # chave aleatoria
    r"|\b\d{3}\.\d{3}\.\d{3}-\d{2}\b"  # CPF formatado
    r"|\b\d{2}\.\d{3}\.\d{3}/\d{4}-\d{2}\b",  # CNPJ formatado
    re.IGNORECASE,
)
_FALA_DE_PIX = re.compile(r"\bpix\b|\bchave\b", re.IGNORECASE)


def _frase_com_chave_pix(chaves: tuple[str, ...]) -> Callable[[str], bool]:
    conhecidas = tuple(n for n in (_so_alfanumerico(c) for c in chaves) if len(n) >= 6)

    def ruim(frase: str) -> bool:
        if _ROTULO_PIX.search(frase):
            return True
        corpo = _so_alfanumerico(frase)
        if any(chave in corpo for chave in conhecidas):
            return True
        return _FALA_DE_PIX.search(frase) is not None and _PARECE_CHAVE.search(frase) is not None

    return ruim


_PERGUNTA_DE_ESCOLHA = re.compile(
    r"\bqual\s+(?:delas|deles|dessas|desses|destas|destes|op[çc][ãa]o"
    r"|(?:voc[êe]\s+)?(?:prefere|quer|escolhe|gostaria)"
    r"|(?:a\s+|o\s+)?(?:cor|capacidade|unidade|vers[ãa]o|condi[çc][ãa]o)\b)"
    r"|\bqual\s+dessas\b",
    re.IGNORECASE,
)


def _opcoes_no_texto(texto: str, opcoes: tuple[Opcao, ...]) -> int:
    corpo = _so_alfanumerico(texto)
    return sum(
        1
        for o in opcoes
        if o.pistas and all(_so_alfanumerico(p) in corpo for p in o.pistas if p.strip())
    )


def _com_opcoes(texto: str, opcoes: tuple[Opcao, ...]) -> str | None:
    """A lista de ate 3 opcoes antes da pergunta de escolha; None se nada a corrigir."""
    if len(opcoes) < 2:
        return None
    linhas = texto.split("\n")
    pergunta = next(
        (
            i
            for i, linha in enumerate(linhas)
            if "?" in linha and _PERGUNTA_DE_ESCOLHA.search(linha)
        ),
        None,
    )
    if pergunta is None or _opcoes_no_texto(texto, opcoes) >= 2:
        return None
    lista = [f"• {o.rotulo}" for o in opcoes[:MAX_OPCOES_ACRESCENTADAS]]
    antes = linhas[:pergunta]
    if antes and antes[-1].strip():
        antes.append("")
    return "\n".join([*antes, *lista, "", *linhas[pergunta:]])


_PONTO_E_VIRGULA = re.compile(r"\s*;(\s*)(\S?)")


def sem_ponto_e_virgula(texto: str) -> str:
    """Cada ";" vira ponto final, e a palavra seguinte comeca com maiuscula (pedido do dono)."""

    def trocar(m: re.Match[str]) -> str:
        espaco = m.group(1) or " "
        return f".{espaco}{m.group(2).upper()}"

    return _PONTO_E_VIRGULA.sub(trocar, texto)


def validar_saida(texto: str, contexto: ContextoSaida | None = None) -> SaidaValidada:
    """Barra o que nao pode chegar ao cliente e devolve o texto corrigido e o que foi feito.

    0. falha tecnica contada ao cliente ("a consulta ao estoque apresentou um erro", "o sistema
       caiu"): a frase inteira vira `FRASE_FALHA` (correcao `falha_tecnica`);
    1. termos proibidos (campo vazio, erro interno, JSON, nome de ferramenta): a frase inteira
       vira `FRASE_NEUTRA`;
    2. chave Pix: so sai na mensagem pronta do `fechar_acordo`; em qualquer outra saida a frase
       (ou a linha "Chave:"/"Favorecido:") vira `FRASE_PIX_NEUTRA`;
    3. pergunta de escolha sem as opcoes que a ferramenta devolveu: o codigo acrescenta a lista
       (ate 3) antes da pergunta.
    Antes do passo 3, todo ponto e virgula vira ponto final (`sem_ponto_e_virgula`) e a unica
    pergunta da mensagem vai para o fim (`pergunta_no_fim`).
    Com `contexto.sem_emoji` (perfil "emojis: nenhum"), o ultimo passo tira os emojis (`sem_emoji`),
    tambem das mensagens prontas do codigo. O negrito do WhatsApp (`*texto*`) nao e tocado.
    """
    contexto = contexto or ContextoSaida()
    correcoes: list[str] = []

    texto, mudou = _trocar_frases(texto, tem_falha_tecnica, FRASE_FALHA)
    if mudou:
        correcoes.append(FALHA_TECNICA)

    texto, mudou = _trocar_frases(texto, _termo_proibido_sem_falha, FRASE_NEUTRA)
    if mudou:
        correcoes.append(TERMO_PROIBIDO)

    e_fechamento = contexto.fechamento is not None and contexto.fechamento.strip() in texto
    if not e_fechamento:
        texto, mudou = _trocar_frases(
            texto, _frase_com_chave_pix(contexto.chaves_pix), FRASE_PIX_NEUTRA
        )
        if mudou:
            correcoes.append(CHAVE_PIX)

    sem_pv = sem_ponto_e_virgula(texto)
    if sem_pv != texto:
        texto = sem_pv
        correcoes.append(SEM_PONTO_E_VIRGULA)

    movido = pergunta_no_fim(texto)
    if movido != texto:
        texto = movido
        correcoes.append(PERGUNTA_NO_FIM)

    com_lista = _com_opcoes(texto, contexto.opcoes)
    if com_lista is not None:
        texto = com_lista
        correcoes.append(ESCOLHA_SEM_OPCOES)

    if contexto.sem_emoji:
        # por ultimo: a mensagem pronta do fechamento ainda e reconhecida nos passos de cima
        sem = sem_emoji(texto)
        if sem != texto:
            texto = sem
            correcoes.append(SEM_EMOJI)

    return SaidaValidada(texto=texto, correcoes=tuple(correcoes))
