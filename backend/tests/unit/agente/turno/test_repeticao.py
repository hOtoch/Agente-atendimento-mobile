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
    assert nomes.index("repeticao") > nomes.index("troca_presumida")
    assert nomes.index("repeticao") < nomes.index("validacao_saida")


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


async def test_saida_tira_a_pergunta_repetida() -> None:
    texto = "O iPhone 13 sai a partir de R$ 2.499 no Pix. Qual capacidade você prefere?"

    saida = await repeticao.depois(_ctx("passa a visão"), _estado(CAP), texto, [])

    assert saida.texto == "O iPhone 13 sai a partir de R$ 2.499 no Pix."
    assert saida.eventos == (("saida_corrigida", {"tipo": "pergunta_repetida"}),)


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
    # nada foi corrigido: so o evento de aviso, sem `saida_corrigida`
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


async def test_caso_real_2026_12_07_resposta_16_perde_as_frases_repetidas_da_14() -> None:
    """Caso de 2026-12-07: a resposta 16 repetia a estimativa da 14 (valor e aviso de pré-análise,
    com redação diferente). O gancho tira as frases e deixa a confirmação e a pergunta."""
    saida = await repeticao.depois(_ctx("Nao"), _depois_da(RESPOSTA_14), RESPOSTA_16, [])

    assert saida.texto == "Beleza, a tela tá sem danos. O vidro traseiro tá trincado ou danificado?"
    assert ("frase_repetida", {"frases": 2}) in saida.eventos
    assert ("saida_corrigida", {"tipo": "frase_repetida"}) in saida.eventos


async def test_grava_a_resposta_enviada_para_a_proxima_comparacao() -> None:
    saida = await repeticao.depois(_ctx("Nao"), _depois_da(RESPOSTA_14), RESPOSTA_16, [])
    assert saida.estado is not None
    assert saida.estado.ultima_resposta_ia == saida.texto


async def test_sem_resposta_anterior_nada_e_retirado_mas_a_resposta_fica_gravada() -> None:
    saida = await repeticao.depois(_ctx("Nao"), _depois_da(None), RESPOSTA_14, [])
    assert saida.texto == RESPOSTA_14
    assert saida.estado is not None and saida.estado.ultima_resposta_ia == RESPOSTA_14


async def test_cliente_que_pediu_o_preco_ouve_o_valor_de_novo() -> None:
    saida = await repeticao.depois(
        _ctx("quanto fica no pix?"), _depois_da(RESPOSTA_14), RESPOSTA_16, []
    )
    assert saida.texto == RESPOSTA_16


async def test_cliente_que_perguntou_quanto_vale_o_dele_ouve_o_valor_de_novo() -> None:
    saida = await repeticao.depois(
        _ctx("mas quanto vale o meu mesmo?"), _depois_da(RESPOSTA_14), RESPOSTA_16, []
    )
    assert saida.texto == RESPOSTA_16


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
    saida = await repeticao.depois(_ctx("sim"), _depois_da(RESPOSTA_14), ficha, [pronta])
    assert saida.texto == ficha


async def test_estimativa_final_do_turno_nao_e_cortada_mesmo_com_o_maximo_dito_antes() -> None:
    """O máximo sem avarias dito a pedido (R$ 1.050) e o valor estimado do fim da avaliação podem
    ser o mesmo número: a estimativa final sai uma vez e nunca é retirada pelo gancho."""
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
    saida = await repeticao.depois(_ctx("92%"), _depois_da(anterior), final, [usado])
    assert saida.texto == final


async def test_resposta_que_ficaria_so_com_a_repeticao_fica_inteira() -> None:
    anterior = "Pela tabela, seu iPhone vale até R$ 1.050,00."
    saida = await repeticao.depois(_ctx("ok"), _depois_da(anterior), anterior, [])
    assert saida.texto == anterior


async def test_pergunta_ignorada_e_frase_repetida_nunca_deixam_a_resposta_vazia() -> None:
    texto = "Pela tabela, seu iPhone 11 vale até R$ 1.050,00. Qual capacidade você prefere?"
    estado = replace(_estado(CAP), ultima_resposta_ia="Seu iPhone 11 vale até R$ 1.050,00.")
    saida = await repeticao.depois(_ctx("e aí"), estado, texto, [])
    # a pergunta ignorada sai; a frase repetida seria tudo o que sobra, entao fica (nunca vazio)
    assert saida.texto == "Pela tabela, seu iPhone 11 vale até R$ 1.050,00."


_SIMULACAO_10X = (
    "O iPhone 16 Pro Max 256GB novo, com a troca, sai por R$ 3.950,00 à vista no Pix, e "
    "parcelamos em 10x de R$ 412,00 no cartão. A troca de R$ 1.050,00 já está descontada. "
    "Quando você pretende fazer a compra?"
)
_ANTERIOR_COM_ESTIMATIVA = (
    "Fechou a avaliação: seu iPhone 11 256GB fica em R$ 1.050,00 na pré-análise. Com a troca, "
    "o iPhone 16 Pro Max 256GB sai por R$ 3.950,00 no Pix ou 18x de R$ 255,96 no cartão."
)


async def test_simulacao_pedida_depois_da_estimativa_mantem_os_valores() -> None:
    """Revisao do PR #302 (rodada 1, bloqueante): "simula em 10x" nao e reconhecido como pedido
    de valor; com o corte por frase, a simulacao saia sem o preco e sem a troca descontada."""
    consulta = [{"nome": "consultar_preco", "saida": {"preco": "5000.00"}}]
    saida = await repeticao.depois(
        _ctx("simula em 10x"), _depois_da(_ANTERIOR_COM_ESTIMATIVA), _SIMULACAO_10X, consulta
    )
    assert saida.texto == _SIMULACAO_10X


async def test_consulta_de_preco_no_turno_nao_corta_frase_repetida() -> None:
    for nome in ("consultar_preco", "calcular_proposta", "liberar_desconto"):
        resultados = [{"nome": nome, "saida": {"ok": True}}]
        saida = await repeticao.depois(
            _ctx("e no débito?"), _depois_da(RESPOSTA_14), RESPOSTA_16, resultados
        )
        assert saida.texto == RESPOSTA_16, nome


async def test_consulta_de_preco_com_erro_nao_libera_a_repeticao() -> None:
    resultados = [{"nome": "consultar_preco", "erro": "sem estoque"}]
    saida = await repeticao.depois(_ctx("Nao"), _depois_da(RESPOSTA_14), RESPOSTA_16, resultados)
    assert saida.texto != RESPOSTA_16


async def test_insistencia_da_cor_do_pedir_cor_nao_e_cortada() -> None:
    """Spec 023 (2026-12-10): com cores de precos diferentes, `consultar_preco` devolve `pedir_cor`
    e a IA insiste na cor (decisao do dono). O gancho nao pode tirar essa pergunta."""
    texto = "O valor muda conforme a cor. Temos:\n- Preto\n- Rosa\nQual cor você prefere?"
    resultados = [{"nome": "consultar_preco", "saida": {"status": "pedir_cor"}}]

    saida = await repeticao.depois(_ctx("só me fala o preço"), _estado(COR), texto, resultados)

    assert saida.texto == texto


async def test_pergunta_da_data_sai_de_novo_quando_o_cliente_pede_o_preco() -> None:
    """Spec 023 (2026-12-10): sem a data o preco nao sai; cortar a pergunta da data deixava o
    cliente sem preco e sem saber o que falta."""
    texto = (
        "Preciso saber para quando é a compra para passar o valor. Para quando pensa em comprar?"
    )
    data = AssuntoPergunta.DATA

    saida = await repeticao.depois(_ctx("só me fala o preço"), _estado(data), texto, [])

    assert saida.texto == texto
