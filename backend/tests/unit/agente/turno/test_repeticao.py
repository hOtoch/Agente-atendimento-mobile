"""Gancho `repeticao` (spec 010): a mesma pergunta nao sai em duas respostas seguidas.

Caso real de 2026-12-05 (PRD 010): "Qual capacidade voce prefere?" 6 vezes seguidas, "Qual cor?"
7 vezes: o cliente nao respondeu e a IA perguntou de novo. O codigo avisa o modelo na entrada e,
na saida (spec 054), confere com `falta` e pede a reescrita: o `depois` nao corta mais.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, date, datetime
from typing import Any
from uuid import uuid4

from app.application.agente.estado import EstadoAtendimento
from app.application.agente.turno import ContextoTurno, ganchos_padrao, repeticao
from app.application.config.modelos import PerfilLoja
from app.domain.ficha import Ficha
from app.domain.preferencia import CampoPreferencia
from app.domain.repeticao import AssuntoPergunta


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
    assert ganchos.antes[-2] is repeticao.antes
    nomes = [g.__module__.rsplit(".", 1)[-1] for g in ganchos.depois]
    assert nomes.index("repeticao") < nomes.index("validacao_saida")
    assert repeticao.falta in ganchos.verificadores  # spec 054: a conferencia entrou na cadeia


async def test_nota_diz_o_que_a_loja_assumiu() -> None:
    """Spec 052: a nota e um fato ("nao respondeu; a loja assumiu"); o assunto ignorado entra em
    `pular` pela situacao do turno, sem ordem de pergunta aqui."""
    r = await repeticao.antes(_ctx("passa a visão"), _estado(CAP))

    assert len(r.notas) == 1
    assert "não respondeu à pergunta da capacidade" in r.notas[0]
    assert "a loja assumiu a capacidade mais cara" in r.notas[0]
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


async def test_ignorada_vira_sem_preferencia() -> None:
    """Spec 037 (caso de 2026-12-14): a capacidade, a condicao e a cor ignoradas nao travam;
    o codigo as marca em `sem_preferencia` (vale a opcao mais cara). A data continua travando."""
    estado = replace(
        _estado(CAP, AssuntoPergunta.CONDICAO, COR),
        ficha=Ficha().com_interesse(modelo="iPhone 15"),
    )

    r = await repeticao.antes(_ctx("e as parcelas?"), estado)

    assert r.estado.ficha.interesse.sem_preferencia == frozenset(
        {CampoPreferencia.CAPACIDADE, CampoPreferencia.CONDICAO, CampoPreferencia.COR}
    )
    assert "mais cara" in r.notas[1]  # a nota da condicao traz o que a loja assumiu


async def test_data_ignorada_nao_vira_sem_preferencia() -> None:
    estado = replace(_estado(AssuntoPergunta.DATA), ficha=Ficha().com_interesse(modelo="iPhone 15"))

    r = await repeticao.antes(_ctx("quanto custa o frete?"), estado)

    assert r.estado.ficha.interesse.sem_preferencia == frozenset()
    assert len(r.notas) == 1


async def test_ignorada_com_o_campo_ja_na_ficha_nao_marca() -> None:
    ficha = Ficha().com_interesse(modelo="iPhone 15", capacidade=256, cor="Pink")
    estado = replace(_estado(CAP, COR), ficha=ficha)

    r = await repeticao.antes(_ctx("e as parcelas?"), estado)

    assert r.estado.ficha.interesse.sem_preferencia == frozenset()


async def test_condicao_respondida_nao_marca() -> None:
    estado = replace(
        _estado(AssuntoPergunta.CONDICAO), ficha=Ficha().com_interesse(modelo="iPhone 15")
    )

    r = await repeticao.antes(_ctx("seminovo"), estado)

    assert r.estado.ficha.interesse.sem_preferencia == frozenset()


async def _falta(
    ctx: ContextoTurno,
    estado: EstadoAtendimento,
    texto: str,
    resultados: list[dict[str, Any]] | None = None,
) -> str | None:
    return await repeticao.falta(ctx, estado, texto, resultados or [])


async def test_pergunta_repetida_pede_reescrita_e_o_depois_nao_corta() -> None:
    texto = "O iPhone 13 sai a partir de R$ 2.499 no Pix. Qual capacidade você prefere?"

    nota = await _falta(_ctx("passa a visão"), _estado(CAP), texto)
    saida = await repeticao.depois(_ctx("passa a visão"), _estado(CAP), texto, [])

    assert nota is not None
    assert "capacidade" in nota
    assert "Qual capacidade" not in nota  # a nota nao dita a frase
    assert saida.texto == texto
    assert saida.eventos == ()


async def test_pergunta_de_outro_assunto_nao_pede_reescrita() -> None:
    texto = "Anotado. E você vai dar um usado na troca?"
    assert await _falta(_ctx("passa a visão"), _estado(CAP), texto) is None


async def test_pergunta_repetida_junto_de_outra_pede_reescrita_e_nada_e_cortado() -> None:
    texto = "Anotado. Qual capacidade você prefere? E você vai dar um usado na troca?"

    assert await _falta(_ctx("passa a visão"), _estado(CAP), texto) is not None
    saida = await repeticao.depois(_ctx("passa a visão"), _estado(CAP), texto, [])
    assert saida.texto == texto


async def test_respondida_depois_nao_conta() -> None:
    texto = "Ótimo, 256GB. Qual cor você prefere?"

    assert await _falta(_ctx("256"), _estado(CAP), texto) is None
    saida = await repeticao.depois(_ctx("256"), _estado(CAP), texto, [])
    assert saida.texto == texto


async def test_sem_pergunta_anterior_nada_a_conferir() -> None:
    texto = "Qual capacidade você prefere?"
    assert await _falta(_ctx("oi"), EstadoAtendimento(), texto) is None
    saida = await repeticao.depois(_ctx("oi"), EstadoAtendimento(), texto, [])
    assert saida.texto == texto


async def test_texto_so_com_a_pergunta_repetida_tambem_pede_reescrita() -> None:
    texto = "Qual capacidade você prefere?"

    assert await _falta(_ctx("passa a visão"), _estado(CAP), texto) is not None
    saida = await repeticao.depois(_ctx("passa a visão"), _estado(CAP), texto, [])
    assert saida.texto == texto
    assert saida.eventos == ()  # o evento da conferencia que nao resolveu e do turno (T6)


async def test_paragrafos_ficam_como_a_ia_escreveu() -> None:
    texto = "Primeiro parágrafo. Qual cor você prefere?\n\nSegundo parágrafo."

    # "tanto faz" responde os dois assuntos: nada a conferir
    assert await _falta(_ctx("tanto faz o resto"), _estado(COR, CAP), texto) is None

    assert await _falta(_ctx("e aí"), _estado(COR), texto) is not None
    saida = await repeticao.depois(_ctx("e aí"), _estado(COR), texto, [])
    assert saida.texto == texto


async def test_sim_a_pergunta_da_tela_nao_conta_a_da_traseira_como_repetida() -> None:
    """Revisao do PR #241 (rodada 1): o "sim" respondeu a tela; a pergunta seguinte do usado
    (traseira) e outra pergunta, sem nota de "nao respondeu"."""
    usado = AssuntoPergunta.ESTADO_USADO
    texto = "Anotado! O vidro traseiro está trincado ou danificado?"
    assert await _falta(_ctx("sim"), _estado(usado), texto) is None
    entrada = await repeticao.antes(_ctx("sim"), _estado(usado))
    assert entrada.notas == ()


async def test_numero_da_bateria_responde() -> None:
    usado = AssuntoPergunta.ESTADO_USADO
    texto = "Show! E tem algum risco na carcaça?"
    assert await _falta(_ctx("87"), _estado(usado), texto) is None


async def test_pergunta_nova_com_tem_no_comeco_nao_salva_a_repeticao() -> None:
    """Revisao do PR #241 (rodada 2): "tem desconto no pix?" e outra pergunta, nao a resposta."""
    texto = "No Pix sai por R$ 4.500. Qual cor você prefere?"
    assert await _falta(_ctx("tem desconto no pix?"), _estado(COR), texto) is not None
    entrada = await repeticao.antes(_ctx("tem desconto no pix?"), _estado(COR))
    assert len(entrada.notas) == 1


async def test_pode_me_passar_o_preco_nao_responde_a_capacidade() -> None:
    entrada = await repeticao.antes(_ctx("pode me passar o preço?"), _estado(CAP))
    assert len(entrada.notas) == 1


# --- frase com valor ou aviso repetida (spec 015) -----------------------------------------------

# respostas reais da IA no caso de 2026-12-07 (simulador, loja demo): a 14 e a 16
RESPOSTA_14 = (
    "Pela tabela, seu iPhone 11 256GB vale até R$ 1.050,00 se estiver sem detalhes. É só uma "
    "pré-análise, a loja confirma o valor com o aparelho em mãos. Com a troca, o iPhone 16 Pro "
    "Max 256GB novo fica a partir de R$ 3.950,00 no Pix ou 18x a partir de R$ 255,96 no cartão. "
    "A tela dele está trincada ou com algum dano?"
)
RESPOSTA_16 = (
    "Beleza, a tela tá sem danos. Pela tabela, seu iPhone 11 256GB vale até R$ 1.050,00 se "
    "estiver sem detalhes, como pré-análise, e a loja confirma com o aparelho em mãos. Com a "
    "troca, o iPhone 16 Pro Max 256GB novo fica a partir de R$ 3.950,00 no Pix ou 18x a partir "
    "de R$ 255,96 no cartão. O vidro traseiro tá trincado ou danificado?"
)


def _depois_da(anterior: str | None) -> EstadoAtendimento:
    return EstadoAtendimento(ultima_resposta_ia=anterior)


async def test_caso_real_2026_12_07_resposta_16_pede_reescrita_sem_cortar() -> None:
    """Caso de 2026-12-07: a resposta 16 repetia a estimativa da 14 (valor e aviso de pré-análise,
    com redação diferente). O verificador pede a reescrita; o gancho nao corta mais."""
    nota = await _falta(_ctx("Nao"), _depois_da(RESPOSTA_14), RESPOSTA_16)
    saida = await repeticao.depois(_ctx("Nao"), _depois_da(RESPOSTA_14), RESPOSTA_16, [])

    assert nota is not None
    assert "R$" not in nota  # a nota nao copia o valor nem dita a frase
    assert saida.texto == RESPOSTA_16
    assert saida.eventos == ()


async def test_valor_repetido_sem_o_cliente_pedir_pede_reescrita() -> None:
    anterior = "Pela tabela, seu iPhone 11 vale até R$ 1.050. Qual a saúde da bateria?"
    texto = "Pela tabela, seu iPhone 11 vale até R$ 1.050. A tela está trincada?"

    assert await _falta(_ctx("sim"), _depois_da(anterior), texto) is not None
    # com o pedido do valor, o valor pode se repetir
    assert await _falta(_ctx("quanto vale o meu?"), _depois_da(anterior), texto) is None


async def test_grava_a_resposta_enviada_para_a_proxima_comparacao() -> None:
    saida = await repeticao.depois(_ctx("Nao"), _depois_da(RESPOSTA_14), RESPOSTA_16, [])
    assert saida.estado is not None
    assert saida.estado.ultima_resposta_ia == saida.texto == RESPOSTA_16


async def test_sem_resposta_anterior_nada_a_conferir_mas_a_resposta_fica_gravada() -> None:
    assert await _falta(_ctx("Nao"), _depois_da(None), RESPOSTA_14) is None
    saida = await repeticao.depois(_ctx("Nao"), _depois_da(None), RESPOSTA_14, [])
    assert saida.texto == RESPOSTA_14
    assert saida.estado is not None and saida.estado.ultima_resposta_ia == RESPOSTA_14


async def test_cliente_que_pediu_o_preco_ouve_o_valor_de_novo() -> None:
    estado = _depois_da(RESPOSTA_14)
    assert await _falta(_ctx("quanto fica no pix?"), estado, RESPOSTA_16) is None


async def test_cliente_que_perguntou_quanto_vale_o_dele_ouve_o_valor_de_novo() -> None:
    estado = _depois_da(RESPOSTA_14)
    assert await _falta(_ctx("mas quanto vale o meu mesmo?"), estado, RESPOSTA_16) is None


async def test_resumo_do_pedido_repete_de_proposito() -> None:
    """O "Obs.: pré-avaliação ... aparelho em mãos" da ficha se repete de propósito."""
    ficha = (
        "Confere seu pedido:\n\nSeu iPhone 11 256GB na troca: R$ 1.050,00\n\nObs.: esta é uma "
        "pré-avaliação. O valor final é confirmado na loja com o aparelho em mãos.\n\n"
        "Está tudo certo para eu confirmar seu pedido?"
    )
    pronta = {
        "nome": "calcular_proposta",
        "entrada": {},
        "saida": {"mensagem_ao_cliente": ficha},
        "erro": False,
    }
    assert await _falta(_ctx("sim"), _depois_da(RESPOSTA_14), ficha, [pronta]) is None


async def test_estimativa_final_do_turno_nao_e_repeticao_mesmo_com_o_maximo_dito_antes() -> None:
    """O máximo sem avarias dito a pedido (R$ 1.050) e o valor estimado do fim da avaliação podem
    ser o mesmo número: a estimativa final sai uma vez e nunca é apontada como repetição."""
    anterior = "Sem nenhuma avaria ele vale até R$ 1.050,00. Qual a saúde da bateria dele?"
    final = (
        "Pela tabela, seu iPhone 11 256GB sai por cerca de R$ 1.050,00. Quando você pretende "
        "comprar?"
    )
    usado = {
        "nome": "registrar_usado",
        "entrada": {},
        "saida": {"estimativa_troca": {"texto_pronto": final}},
        "erro": False,
    }
    assert await _falta(_ctx("92%"), _depois_da(anterior), final, [usado]) is None


async def test_resposta_so_com_a_repeticao_pede_reescrita_e_fica_inteira() -> None:
    anterior = "Pela tabela, seu iPhone vale até R$ 1.050,00."
    assert await _falta(_ctx("ok"), _depois_da(anterior), anterior) is not None
    saida = await repeticao.depois(_ctx("ok"), _depois_da(anterior), anterior, [])
    assert saida.texto == anterior


async def test_pergunta_ignorada_e_frase_repetida_viram_uma_nota_e_o_texto_fica() -> None:
    texto = "Pela tabela, seu iPhone 11 vale até R$ 1.050,00. Qual capacidade você prefere?"
    estado = replace(_estado(CAP), ultima_resposta_ia="Seu iPhone 11 vale até R$ 1.050,00.")

    nota = await _falta(_ctx("e aí"), estado, texto)
    saida = await repeticao.depois(_ctx("e aí"), estado, texto, [])

    assert nota is not None
    assert "capacidade" in nota and "valor" in nota
    assert saida.texto == texto


_SIMULACAO_10X = (
    "O iPhone 16 Pro Max 256GB novo, com a troca, sai por R$ 3.950,00 à vista no Pix, e "
    "parcelamos em 10x de R$ 412,00 no cartão. A troca de R$ 1.050,00 já está descontada. "
    "Quando você pretende fazer a compra?"
)
_ANTERIOR_COM_ESTIMATIVA = (
    "Fechou a avaliação: seu iPhone 11 256GB fica em R$ 1.050,00 na pré-análise. Com a troca, "
    "o iPhone 16 Pro Max 256GB sai por R$ 3.950,00 no Pix ou 18x de R$ 255,96 no cartão."
)


async def test_simulacao_pedida_depois_da_estimativa_nao_pede_reescrita() -> None:
    """Revisao do PR #302 (rodada 1, bloqueante): "simula em 10x" nao e reconhecido como pedido
    de valor; a simulacao tem de sair com o preco e a troca descontada."""
    consulta = [{"nome": "consultar_preco", "saida": {"preco": "5000.00"}}]
    estado = _depois_da(_ANTERIOR_COM_ESTIMATIVA)
    assert await _falta(_ctx("simula em 10x"), estado, _SIMULACAO_10X, consulta) is None


async def test_consulta_de_preco_no_turno_nao_pede_reescrita_de_frase_repetida() -> None:
    for nome in ("consultar_preco", "calcular_proposta", "liberar_desconto"):
        resultados = [{"nome": nome, "saida": {"ok": True}}]
        nota = await _falta(_ctx("e no débito?"), _depois_da(RESPOSTA_14), RESPOSTA_16, resultados)
        assert nota is None, nome


async def test_consulta_de_preco_com_erro_nao_libera_a_repeticao() -> None:
    resultados = [{"nome": "consultar_preco", "erro": "sem estoque"}]
    nota = await _falta(_ctx("Nao"), _depois_da(RESPOSTA_14), RESPOSTA_16, resultados)
    assert nota is not None


async def test_insistencia_da_cor_do_pedir_cor_nao_e_repeticao() -> None:
    """Spec 023 (2026-12-10): com cores de precos diferentes, `consultar_preco` devolve `pedir_cor`
    e a IA insiste na cor (decisao do dono). A conferencia nao pode pedir para tirar a pergunta."""
    texto = "O valor muda conforme a cor. Temos:\n- Preto\n- Rosa\nQual cor você prefere?"
    resultados = [{"nome": "consultar_preco", "saida": {"status": "pedir_cor"}}]

    assert await _falta(_ctx("só me fala o preço"), _estado(COR), texto, resultados) is None


async def test_pergunta_da_data_nao_e_repeticao_quando_o_cliente_pede_o_preco() -> None:
    """Spec 023 (2026-12-10): sem a data o preco nao sai; pedir para tirar a pergunta da data
    deixava o cliente sem preco e sem saber o que falta."""
    texto = (
        "Preciso saber para quando é a compra para passar o valor. Para quando pensa em comprar?"
    )
    data = AssuntoPergunta.DATA

    assert await _falta(_ctx("só me fala o preço"), _estado(data), texto) is None
