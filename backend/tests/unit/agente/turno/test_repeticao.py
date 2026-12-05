"""Gancho `repeticao` (spec 010): a mesma pergunta nao sai em duas respostas seguidas.

Caso real de 2026-12-05 (PRD 010): "Qual capacidade voce prefere?" 6 vezes seguidas, "Qual cor?"
7 vezes: o cliente nao respondeu e a IA perguntou de novo. O codigo avisa o modelo na entrada e
tira a frase repetida na saida.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, date, datetime
from uuid import uuid4

from app.application.agente.estado import EstadoAtendimento
from app.application.agente.turno import ContextoTurno, ganchos_padrao, repeticao
from app.application.config.modelos import PerfilLoja
from app.domain.ficha import Ficha
from app.domain.repeticao import AssuntoPergunta, padrao


def _ctx(*textos: str) -> ContextoTurno:
    return ContextoTurno(
        loja_id=uuid4(),
        lead_id=uuid4(),
        conversa_id=uuid4(),
        perfil=PerfilLoja("Loja Demo", "", "Rua A, 1", {}, ""),
        textos=textos,
        hoje=date(2026, 12, 5),
        agora=datetime(2026, 12, 5, 13, 0, tzinfo=UTC),
    )


def _estado(*assuntos: AssuntoPergunta) -> EstadoAtendimento:
    return EstadoAtendimento(perguntas_anteriores=tuple(a.value for a in assuntos))


CAP = AssuntoPergunta.CAPACIDADE
COR = AssuntoPergunta.COR


def test_entra_no_fim_da_entrada_e_antes_da_validacao_da_saida() -> None:
    ganchos = ganchos_padrao()
    assert ganchos.antes[-1] is repeticao.antes
    nomes = [g.__module__.rsplit(".", 1)[-1] for g in ganchos.depois]
    assert nomes.index("repeticao") > nomes.index("apresentacao")
    assert nomes.index("repeticao") < nomes.index("validacao_saida")


async def test_nota_proibe_repetir_e_da_o_padrao() -> None:
    r = await repeticao.antes(_ctx("passa a visão"), _estado(CAP))

    assert len(r.notas) == 1
    assert "não pergunte a capacidade" in r.notas[0]
    assert padrao(CAP) in r.notas[0]
    assert r.estado.capacidade_ignorada is True


async def test_cliente_que_respondeu_nao_proibe_nada() -> None:
    r = await repeticao.antes(_ctx("256"), _estado(CAP))

    assert r.notas == ()
    assert r.estado.capacidade_ignorada is False


async def test_sem_pergunta_anterior_nao_proibe_nada() -> None:
    r = await repeticao.antes(_ctx("oi"), EstadoAtendimento())
    assert r.notas == ()


async def test_dois_assuntos_ignorados_geram_duas_notas_e_so_a_capacidade_marca_o_estado() -> None:
    r = await repeticao.antes(_ctx("e aí?"), _estado(CAP, COR))

    assert len(r.notas) == 2
    assert r.estado.capacidade_ignorada is True
    r2 = await repeticao.antes(_ctx("e aí?"), _estado(COR))
    assert r2.estado.capacidade_ignorada is False


async def test_assunto_desconhecido_de_estado_antigo_e_ignorado() -> None:
    estado = EstadoAtendimento(perguntas_anteriores=("assunto_que_nao_existe",))
    r = await repeticao.antes(_ctx("oi"), estado)
    assert r.notas == ()


async def test_capacidade_na_ficha_desliga_a_marca() -> None:
    estado = replace(
        _estado(),
        capacidade_ignorada=True,
        ficha=Ficha().com_interesse(modelo="iPhone 13", capacidade=128),
    )
    r = await repeticao.antes(_ctx("quanto sai?"), estado)
    assert r.estado.capacidade_ignorada is False


async def test_capacidade_ainda_fora_da_ficha_mantem_a_marca() -> None:
    estado = replace(_estado(), capacidade_ignorada=True)
    r = await repeticao.antes(_ctx("quanto sai?"), estado)
    assert r.estado.capacidade_ignorada is True


async def test_saida_tira_a_pergunta_repetida() -> None:
    texto = "O iPhone 13 sai a partir de R$ 2.499 no Pix. Qual capacidade você prefere?"

    saida = await repeticao.depois(_ctx("passa a visão"), _estado(CAP), texto, [])

    assert saida.texto == "O iPhone 13 sai a partir de R$ 2.499 no Pix."
    assert saida.eventos == ()


async def test_saida_mantem_a_pergunta_de_outro_assunto() -> None:
    texto = "Anotado. Qual capacidade você prefere? E você vai dar um usado na troca?"

    saida = await repeticao.depois(_ctx("passa a visão"), _estado(CAP), texto, [])

    assert saida.texto == "Anotado. E você vai dar um usado na troca?"


async def test_respondida_depois_nao_conta() -> None:
    texto = "Ótimo, 256GB. Qual cor você prefere?"

    saida = await repeticao.depois(_ctx("256"), _estado(CAP), texto, [])

    assert saida.texto == texto


async def test_sem_pergunta_anterior_a_saida_nao_muda() -> None:
    texto = "Qual capacidade você prefere?"
    saida = await repeticao.depois(_ctx("oi"), EstadoAtendimento(), texto, [])
    assert saida.texto == texto


async def test_texto_que_ficaria_vazio_mantem_o_original_e_registra_o_evento() -> None:
    texto = "Qual capacidade você prefere?"

    saida = await repeticao.depois(_ctx("passa a visão"), _estado(CAP), texto, [])

    assert saida.texto == texto
    assert saida.eventos == (("pergunta_repetida", {"assuntos": ["capacidade"]}),)


async def test_paragrafos_ficam_separados_depois_de_tirar_a_frase() -> None:
    texto = "Primeiro parágrafo. Qual cor você prefere?\n\nSegundo parágrafo."

    saida = await repeticao.depois(_ctx("tanto faz o resto"), _estado(COR, CAP), texto, [])

    # "tanto faz" responde os dois assuntos: nada muda
    assert saida.texto == texto

    saida = await repeticao.depois(_ctx("e aí"), _estado(COR), texto, [])
    assert saida.texto == "Primeiro parágrafo.\n\nSegundo parágrafo."


async def test_sim_a_pergunta_da_tela_nao_corta_a_da_traseira() -> None:
    """Revisao do PR #241 (rodada 1): o "sim" respondeu a tela; a pergunta seguinte do usado
    (traseira) e outra pergunta e tem de sair inteira, sem nota de "nao respondeu"."""
    usado = AssuntoPergunta.ESTADO_USADO
    texto = "Anotado! O vidro traseiro está trincado ou danificado?"
    saida = await repeticao.depois(_ctx("sim"), _estado(usado), texto, [])
    assert saida.texto == texto
    entrada = await repeticao.antes(_ctx("sim"), _estado(usado))
    assert entrada.notas == ()


async def test_numero_da_bateria_responde() -> None:
    usado = AssuntoPergunta.ESTADO_USADO
    texto = "Show! E tem algum risco na carcaça?"
    saida = await repeticao.depois(_ctx("87"), _estado(usado), texto, [])
    assert saida.texto == texto


async def test_pergunta_nova_com_tem_no_comeco_nao_salva_a_repeticao() -> None:
    """Revisao do PR #241 (rodada 2): "tem desconto no pix?" e outra pergunta, nao a resposta."""
    texto = "No Pix sai por R$ 4.500. Qual cor você prefere?"
    saida = await repeticao.depois(_ctx("tem desconto no pix?"), _estado(COR), texto, [])
    assert saida.texto == "No Pix sai por R$ 4.500."
    entrada = await repeticao.antes(_ctx("tem desconto no pix?"), _estado(COR))
    assert len(entrada.notas) == 1


async def test_pode_me_passar_o_preco_nao_responde_a_capacidade() -> None:
    entrada = await repeticao.antes(_ctx("pode me passar o preço?"), _estado(CAP))
    assert len(entrada.notas) == 1
