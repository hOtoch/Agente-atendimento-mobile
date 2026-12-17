"""Regressao do caso real de 2026-12-17 (WhatsApp, loja demo; spec 052, EQ-395), anonimizada.

O cliente, sem nome no perfil do WhatsApp, abriu a conversa com "ola, boa noite quanto ta o iphone
18 pro max branco?". A loja nao tem o 18 Pro Max, so o 17 Pro. A busca no estoque mandou "ofereca
o equivalente numa frase, terminando com uma pergunta" e o gancho do nome mandou perguntar o nome:
duas ordens de pergunta no mesmo turno, sem prioridade. A IA juntou as duas numa frase so ("Boa
noite! Nao temos o iPhone 18 Pro Max na loja, mas posso te mostrar o iPhone 17 Pro, que e o
equivalente mais proximo. Como posso te chamar e quer conferir esse modelo?"), e o codigo nao
percebeu duas perguntas na mesma frase (a contagem so olhava as interrogacoes).

Agora um objetivo so decide a pergunta do turno (`domain/proximo_passo.decidir`): na 1a resposta
sem nome, ritmo direto, responde com fatos e a unica pergunta e o nome; no ritmo consultivo so
cumprimenta e pede o nome. A ferramenta devolve o equivalente como fato, sem ordem de pergunta, e
o verificador conta a pergunta emendada por "e" como duas.

Turno inteiro com `FakeLLM` e as ferramentas reais: nenhuma chamada paga.
"""

from __future__ import annotations

import re
from typing import Any
from uuid import UUID

from app.adapters.outbound.llm.fake import RespostaRoteirizada
from app.application.llm import BlocoTexto, MensagemLLM
from app.domain.perfil_atendimento import (
    PerfilAtendimento,
    RespostasAtendimento,
    Ritmo,
    TomPartida,
    UsoEmoji,
)
from tests.unit.application.agente.apoio_ferramentas import item
from tests.unit.application.agente.apoio_processar import (
    Cenario,
    chamada,
    criar_cenario,
    ganchos_sem_troca_presumida,
    resultados_json,
    texto,
)

FALA = "ola, boa noite quanto ta o iphone 18 pro max branco?"
# a resposta real da IA, palavra por palavra (sem dados do cliente)
RESPOSTA_REAL = (
    "Boa noite! Não temos o iPhone 18 Pro Max na loja, mas posso te mostrar o iPhone 17 Pro, "
    "que é o equivalente mais próximo. Como posso te chamar e quer conferir esse modelo?"
)
SO_FATOS = (
    "Boa noite! Não temos o iPhone 18 Pro Max na loja, mas temos o iPhone 17 Pro, o equivalente "
    "mais próximo. Como posso te chamar?"
)
CONSULTA = {"modelo": "iPhone 18 Pro Max", "capacidade": None, "cor": "Branco"}

# ordem de pergunta ou de tamanho: nada disso pode voltar da ferramenta nem do estado do turno
ORDEM = re.compile(
    r"pergunte|termine com|terminando com|numa frase|em uma frase|meia frase|duas frases|"
    r"uma pergunta só|proxima_pergunta",
    re.IGNORECASE,
)


class _LeitorDePerfil:
    def __init__(self, perfil: PerfilAtendimento) -> None:
        self.perfil = perfil

    async def perfil_ativo(self, loja_id: UUID) -> PerfilAtendimento:
        return self.perfil


def _perfil(ritmo: Ritmo) -> PerfilAtendimento:
    return PerfilAtendimento(
        respostas=RespostasAtendimento(
            tom=TomPartida.NEUTRO,
            emoji=UsoEmoji.NENHUM,
            ritmo=ritmo,
            diferenciais=frozenset(),
            expressoes=(),
            cumprimentos=(),
            rapport=False,
        )
    )


def _texto(mensagem: MensagemLLM) -> str:
    return "\n".join(b.texto for b in mensagem.blocos if isinstance(b, BlocoTexto))


def _sem_o_objetivo(conteudo: str) -> str:
    """O texto sem o bloco do objetivo (ele e o unico que manda perguntar, e com as palavras do
    decisor: "pergunte o nome" no ritmo consultivo)."""
    return re.sub(r"OBJETIVO DO TURNO:.*\nPergunta \(modelo.*", "", conteudo)


def _estado_do_turno(c: Cenario, n: int = 0) -> str:
    estados = [
        _texto(m)
        for m in c.llm.chamadas[n].mensagens
        if m.papel == "system" and "ESTADO DO ATENDIMENTO" in _texto(m)
    ]
    return estados[-1]  # o do turno (o historico pode ter os dos turnos anteriores)


def _eventos(c: Cenario) -> list[tuple[str, dict[str, Any]]]:
    return [(e.tipo, e.payload) for e in c.eventos.registrados]


async def _cenario(
    roteiro: list[Any], *, ritmo: Ritmo | None = None, reescrita: bool = False
) -> Cenario:
    """Loja com o 17 Pro (e sem o 18 Pro Max); a cliente nao tem nome no WhatsApp."""
    c = await criar_cenario(roteiro, ganchos=ganchos_sem_troca_presumida(reescrita=reescrita))
    fonte = c.amb.ctx.estoque._fonte  # type: ignore[attr-defined]
    fonte._itens[c.loja_id] = [
        item("IP17P-256-BRANCO", "iPhone 17 Pro", 256, "Branco", 9000, qtd=2),
        item("IP17P-256-AZUL", "iPhone 17 Pro", 256, "Azul", 9000, qtd=1),
        item("IP16-128-PRETO", "iPhone 16", 128, "Preto", 4830),
    ]
    if ritmo is not None:
        c.caso._perfis = _LeitorDePerfil(_perfil(ritmo))
    return c


def _busca() -> RespostaRoteirizada:
    return RespostaRoteirizada(chamadas=[chamada("t1", "consultar_estoque", CONSULTA)])


# --- ritmo direto (o padrao: sem perfil) ---------------------------------------------------------


async def test_ritmo_direto_o_objetivo_e_o_nome_com_os_fatos() -> None:
    c = await _cenario([_busca(), texto(SO_FATOS)])
    await c.turno(FALA)

    estado = _estado_do_turno(c)
    assert "OBJETIVO DO TURNO" in estado
    assert "a única pergunta é o nome" in estado
    assert '"Como posso te chamar?"' in estado
    assert ORDEM.search(_sem_o_objetivo(estado)) is None, estado
    assert "PRÓXIMA PERGUNTA" not in estado  # o bloco antigo saiu: so o objetivo manda

    # o equivalente chega como fato, sem nenhuma ordem de pergunta ou de tamanho
    (resultado,) = resultados_json(c.llm.chamadas[1].mensagens[-1])
    assert resultado["nao_tem"] is True
    assert resultado["equivalentes"][0]["modelo"] == "iPhone 17 Pro"
    assert ORDEM.search(str({k: v for k, v in resultado.items() if k != "objetivo"})) is None, (
        resultado
    )
    # e o objetivo continua um so: o nome (nao ha segundo pedido de pergunta no retorno)
    assert "a única pergunta é o nome" in resultado["objetivo"]
    assert "Quer conferir" not in resultado["objetivo"]

    assert c.canal.textos == [SO_FATOS]
    assert "objetivo_nao_cumprido" not in [t for t, _ in _eventos(c)]


async def test_a_resposta_real_da_ia_pede_reescrita_e_nao_e_cortada() -> None:
    """A pergunta emendada ("Como posso te chamar e quer conferir esse modelo?") conta como duas:
    reescrita pedida; se a IA repetir, sai inteira (nada e cortado) e o evento mostra a falta."""
    c = await _cenario([_busca(), texto(RESPOSTA_REAL), texto(RESPOSTA_REAL)], reescrita=True)
    await c.turno(FALA)

    assert len(c.llm.chamadas) == 3  # busca, resposta, reescrita
    nota = _texto(c.llm.chamadas[2].mensagens[-1])
    assert "uma pergunta" in nota
    assert ("reescrita_pedida", {"faltas": ["uma_pergunta"]}) in _eventos(c)
    assert c.canal.textos == [RESPOSTA_REAL]  # inteira, sem corte
    assert ("objetivo_nao_cumprido", {"falta": "duas_perguntas"}) in _eventos(c)
    assert "saida_corrigida" not in [t for t, _ in _eventos(c)]


async def test_a_reescrita_com_uma_pergunta_so_sai_sem_evento() -> None:
    c = await _cenario([_busca(), texto(RESPOSTA_REAL), texto(SO_FATOS)], reescrita=True)
    await c.turno(FALA)

    assert c.canal.textos == [SO_FATOS]
    assert "objetivo_nao_cumprido" not in [t for t, _ in _eventos(c)]


async def test_o_nome_perguntado_nao_volta_no_turno_seguinte() -> None:
    c = await _cenario([_busca(), texto(SO_FATOS), texto("Qual capacidade prefere?")])
    await c.turno(FALA)
    await c.turno("Marina")

    estado = await c.atendimento.obter(c.loja_id, c.lead_id)
    assert estado.nome_perguntado is True
    assert "a única pergunta é o nome" not in _estado_do_turno(c, 2)


# --- ritmo consultivo ----------------------------------------------------------------------------


async def test_ritmo_consultivo_so_cumprimenta_e_pede_o_nome() -> None:
    cumprimento = "Boa noite! Que bom ter você aqui. Como posso te chamar?"
    c = await _cenario([texto(cumprimento)], ritmo=Ritmo.CONSULTIVO)
    await c.turno(FALA)

    estado = _estado_do_turno(c)
    assert "só cumprimente e pergunte o nome" in estado
    assert "não trate do aparelho ainda" in estado
    assert ORDEM.search(_sem_o_objetivo(estado)) is None, estado
    assert c.canal.textos == [cumprimento]


async def test_ritmo_consultivo_com_a_busca_o_objetivo_continua_o_cumprimento() -> None:
    c = await _cenario(
        [_busca(), texto("Boa noite! Como posso te chamar?")], ritmo=Ritmo.CONSULTIVO
    )
    await c.turno(FALA)

    (resultado,) = resultados_json(c.llm.chamadas[1].mensagens[-1])
    assert "só cumprimente e pergunte o nome" in resultado["objetivo"]
    assert ORDEM.search(str({k: v for k, v in resultado.items() if k != "objetivo"})) is None, (
        resultado
    )


# --- o passo que perdeu para o nome volta no turno seguinte (EQ-389, eval real da spec 052) -----


async def test_o_nome_respondido_volta_ao_atendimento_oferecendo_o_equivalente() -> None:
    """PRD: "Loja direto, cliente responde Carlos -> o objetivo volta ao atendimento: oferecer o
    17 Pro". No eval real (`real_2026_12_17_t2`) o candidato sumia com o turno do nome e a IA caia
    na pendencia da ficha ("Qual aparelho voce esta procurando?")."""
    c = await _cenario(
        [_busca(), texto(SO_FATOS), texto("Prazer, Rafael! Quer conferir o iPhone 17 Pro?")]
    )
    await c.turno(FALA)
    estado = await c.atendimento.obter(c.loja_id, c.lead_id)
    assert estado.passo_adiado is not None  # o equivalente ficou guardado

    await c.turno("Rafael")

    objetivo = _estado_do_turno(c, 2)
    assert "oferecer o modelo equivalente que a loja tem" in objetivo
    assert "iPhone 17 Pro" in objetivo
    assert '"Quer conferir o iPhone 17 Pro?"' in objetivo
    assert "Qual aparelho" not in objetivo
    depois = await c.atendimento.obter(c.loja_id, c.lead_id)
    assert depois.passo_adiado is None  # cumprido: nao volta de novo


async def test_primeiro_turno_diz_o_mais_proximo_e_so_pergunta_o_nome() -> None:
    c = await _cenario([_busca(), texto(SO_FATOS)])
    await c.turno(FALA)

    (resultado,) = resultados_json(c.llm.chamadas[1].mensagens[-1])
    objetivo = resultado["objetivo"]
    assert "o mais próximo que a loja tem é o iPhone 17 Pro" in objetivo
    assert "sem perguntar sobre ele agora" in objetivo
    assert "a única pergunta é o nome" in objetivo
    assert '"Como posso te chamar?"' in objetivo
    assert "Quer conferir" not in objetivo


# --- o passo adiado ja resolvido pela ficha nao vira o objetivo (revisao do PR #490) ------------


async def test_cor_adiada_ja_escolhida_nao_volta_como_objetivo() -> None:
    """Revisao do PR #490, 2026-12-17: turno 1 "quero o iphone 17 pro 256" (a etapa das cores deu o
    candidato COR, que perdeu para o nome e ficou em `passo_adiado`); turno 2 "Ana, o azul": o
    item unico saiu confirmado (`sku_confirmado`, cor Azul) e, mesmo assim, o objetivo que voltou
    ao LLM era "saber qual cor o cliente prefere". Pela ficha o que falta e a data."""
    c = await _cenario(
        [
            RespostaRoteirizada(
                chamadas=[
                    chamada(
                        "t1",
                        "consultar_estoque",
                        {"modelo": "iPhone 17 Pro", "capacidade": "256GB", "cor": None},
                    )
                ]
            ),
            texto("Boa noite! O 17 Pro 256 GB tem nas cores Branco e Azul. Como posso te chamar?"),
            RespostaRoteirizada(
                chamadas=[
                    chamada(
                        "t2",
                        "consultar_estoque",
                        {"modelo": "iPhone 17 Pro", "capacidade": "256GB", "cor": "Azul"},
                    )
                ]
            ),
            texto("Perfeito, Ana! O azul ficou separado. Para quando pensa em comprar?"),
        ]
    )
    await c.turno("boa noite, quero o iphone 17 pro 256")
    e1 = await c.atendimento.obter(c.loja_id, c.lead_id)
    assert e1.passo_adiado is not None
    assert e1.passo_adiado["passo"] == "cor"  # a cor ficou guardada atras do nome

    await c.turno("Ana, o azul")

    (resultado,) = resultados_json(c.llm.chamadas[3].mensagens[-1])
    assert resultado["confirmado"] is True
    objetivo = resultado["objetivo"]
    assert "qual cor" not in objetivo, objetivo
    assert "saber para quando o cliente pensa em comprar" in objetivo, objetivo
    e2 = await c.atendimento.obter(c.loja_id, c.lead_id)
    assert e2.ficha.interesse.sku_estoque_confirmado == "IP17P-256-AZUL"
    assert e2.passo_adiado is None  # nada resolvido fica guardado
