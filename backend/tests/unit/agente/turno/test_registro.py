"""Gancho `turno/registro`: registro e emoji do cliente a cada turno, perfil e a linha de estado."""

from __future__ import annotations

from dataclasses import replace
from datetime import date, datetime

from app.adapters.outbound.llm.fake import FakeLLM, RespostaRoteirizada
from app.application.agente.estado import EstadoAtendimento
from app.application.agente.turno import ContextoTurno, GanchosTurno, ganchos_padrao
from app.application.agente.turno import registro as gancho_registro
from app.application.config.modelos import PerfilLoja
from app.application.llm import BlocoTexto
from tests.unit.application.agente.apoio_processar import chamada, criar_cenario, texto

_PERFIL = PerfilLoja("nossa loja", "simpático", "", {}, "")


def _ctx(*textos: str) -> ContextoTurno:
    from uuid import uuid4

    return ContextoTurno(
        loja_id=uuid4(),
        lead_id=uuid4(),
        conversa_id=uuid4(),
        perfil=_PERFIL,
        textos=textos,
        hoje=date(2026, 11, 20),
        agora=datetime(2026, 11, 20, 10, 0),
    )


def _mensagem_de_estado(llm: FakeLLM, n: int = 0) -> str:
    sistema = [m for m in llm.chamadas[n].mensagens if m.papel == "system"]
    return "\n".join(b.texto for b in sistema[-1].blocos if isinstance(b, BlocoTexto))


# --- unidade do processador ----------------------------------------------------------------------


async def test_giria_grava_o_registro_e_gera_a_linha() -> None:
    r = await gancho_registro.processar(
        _ctx("salve mano, qnt ta o 16 pro max, parcela no cartão da mina mulher?"),
        EstadoAtendimento(),
    )
    assert r.estado.registro_cliente == "giria"
    assert r.estado.mensagens_cliente == 1
    assert any("gíria" in n and "espelhe" in n for n in r.notas)


async def test_formal_com_tratamento_mantem_o_senhor_na_nota() -> None:
    estado = replace(EstadoAtendimento(), tratamento="o senhor", nome_cliente="Ricardo")
    r = await gancho_registro.processar(
        _ctx("Pagarei no Pix, hoje."), replace(estado, registro_cliente="formal")
    )
    assert r.estado.registro_cliente == "formal"  # histerese
    junto = "\n".join(r.notas)
    assert "o senhor" in junto
    assert "Ricardo" in junto


async def test_emoji_fica_gravado_e_libera_so_para_quem_usa() -> None:
    r1 = await gancho_registro.processar(_ctx("opa 👍 quanto fica o 15"), EstadoAtendimento())
    assert r1.estado.cliente_usa_emoji is True
    assert "emoji pontual" in "\n".join(r1.notas)
    # sem emoji nesta mensagem, mas ele usou antes: continua liberado
    r2 = await gancho_registro.processar(_ctx("e o 16 mano"), r1.estado)
    assert r2.estado.cliente_usa_emoji is True

    r3 = await gancho_registro.processar(_ctx("quanto fica o 15 mano"), EstadoAtendimento())
    assert r3.estado.cliente_usa_emoji is False
    assert "Não use emoji" in "\n".join(r3.notas)


async def test_formal_nunca_libera_emoji() -> None:
    r = await gancho_registro.processar(
        _ctx("Boa tarde 😀. Gostaria de informações sobre o iPhone 15."), EstadoAtendimento()
    )
    assert r.estado.registro_cliente == "formal"
    assert "Não use emoji" in "\n".join(r.notas)


async def test_conta_as_mensagens_do_cliente() -> None:
    r = await gancho_registro.processar(_ctx("oi", "tem o 15?"), EstadoAtendimento())
    assert r.estado.mensagens_cliente == 2
    r = await gancho_registro.processar(_ctx("ok"), r.estado)
    assert r.estado.mensagens_cliente == 3


async def test_perfil_gravado_gera_a_instrucao() -> None:
    estado = replace(EstadoAtendimento(), perfil_cliente="cauteloso", mensagens_cliente=4)
    r = await gancho_registro.processar(_ctx("ok"), estado)
    junto = "\n".join(r.notas)
    assert "cauteloso" in junto
    assert "garantia" in junto


async def test_sem_perfil_nao_ha_linha_de_perfil() -> None:
    r = await gancho_registro.processar(_ctx("oi"), EstadoAtendimento())
    assert "Perfil do cliente" not in "\n".join(r.notas)


async def test_sem_texto_mantem_o_registro() -> None:
    estado = replace(EstadoAtendimento(), registro_cliente="giria")
    r = await gancho_registro.processar(_ctx(), estado)
    assert r.estado.registro_cliente == "giria"
    assert r.estado.mensagens_cliente == 0


async def test_audio_transcrito_nao_conta_o_prefixo() -> None:
    r = await gancho_registro.processar(
        _ctx("[áudio do cliente, transcrito] salve mano, tem o 15?"), EstadoAtendimento()
    )
    assert r.estado.registro_cliente == "giria"


# --- no turno completo (FakeLLM) -----------------------------------------------------------------


async def test_registro_e_tratamento_chegam_na_mensagem_de_estado() -> None:
    c = await criar_cenario(
        [
            RespostaRoteirizada(
                chamadas=[
                    chamada(
                        "c1", "registrar_cliente", {"nome": "Ricardo", "tratamento": "o senhor"}
                    )
                ]
            ),
            texto("Salve! Qual iPhone?"),
        ],
        ganchos=ganchos_padrao(),
    )
    await c.turno("salve mano, tem iphone 15?")
    msg = _mensagem_de_estado(c.llm)
    assert "gíria" in msg
    salvo = await c.atendimento.obter(c.loja_id, c.lead_id)
    assert salvo.registro_cliente == "giria"


async def test_tratamento_o_senhor_mantido_em_varios_turnos() -> None:
    roteiro = [
        RespostaRoteirizada(
            chamadas=[
                chamada("t1", "registrar_cliente", {"nome": "Ricardo", "tratamento": "o senhor"})
            ]
        ),
        texto("Perfeito, Ricardo. Qual iPhone o senhor procura?"),
        texto("Certo. O senhor prefere seminovo ou novo?"),
        texto("Ótimo. O senhor pretende comprar para quando?"),
    ]
    c = await criar_cenario(roteiro, ganchos=ganchos_padrao())
    await c.turno("Boa tarde. Gostaria de informações. Prefiro que me trate por senhor. Ricardo.")
    await c.turno("128")
    await c.turno("ok")

    # chamadas 0 e 1 sao do turno 1 (a mensagem de estado e montada antes da ferramenta)
    msgs = [_mensagem_de_estado(c.llm, i) for i in (2, 3)]
    for m in msgs:
        assert "trate por 'o senhor'" in m  # o tratamento gravado volta em todos os turnos
        assert "Ricardo" in m
    salvo = await c.atendimento.obter(c.loja_id, c.lead_id)
    assert salvo.tratamento == "o senhor"
    assert salvo.registro_cliente == "formal"  # "128" e "ok" nao rebaixam
    assert salvo.mensagens_cliente == 3


async def test_prefixo_identico_entre_registros_diferentes() -> None:
    giria = await criar_cenario([texto("e ai")], ganchos=ganchos_padrao())
    await giria.turno("salve mano, qnt ta o 16 😎")
    formal = await criar_cenario([texto("Boa tarde")], ganchos=ganchos_padrao())
    await formal.turno("Boa tarde. Gostaria de informações, senhor.")

    assert "escreve em gíria" in _mensagem_de_estado(giria.llm)
    assert "escreve em gíria" not in _mensagem_de_estado(formal.llm)
    # o prefixo estavel (sistema e ferramentas) nao muda com o registro
    assert giria.llm.chamadas[0].sistema == formal.llm.chamadas[0].sistema
    assert giria.llm.chamadas[0].ferramentas == formal.llm.chamadas[0].ferramentas


async def test_ganchos_padrao_so_com_o_registro_nao_quebra() -> None:
    g = GanchosTurno(antes=(gancho_registro.processar,))
    c = await criar_cenario([texto("oi")], ganchos=g)
    await c.turno("oi")
    assert c.canal.textos == ["oi"]


async def test_vocativo_do_cliente_fica_no_estado_e_vai_para_a_nota() -> None:
    """Teste manual (2026-12-01): o cliente chamou a IA de "irmão" e ela não espelhou."""
    r1 = await gancho_registro.processar(
        _ctx("salve irmaozinho, to querendo comprar um celular para minha mina kkk"),
        EstadoAtendimento(),
    )
    assert r1.estado.vocativo_cliente == "irmão"
    assert any("'irmão'" in n and "Nesta resposta" in n for n in r1.notas)  # 1a resposta: vez
    # a mensagem seguinte sem vocativo nao apaga o que ja foi visto
    r2 = await gancho_registro.processar(_ctx("acho que uns 3 mil no maximo"), r1.estado)
    assert r2.estado.vocativo_cliente == "irmão"


def _notas_de_registro(r: object) -> str:
    return "\n".join(r.notas)  # type: ignore[attr-defined]


async def test_vocativo_aparece_em_1_de_cada_3_respostas_e_alterna() -> None:
    estado = EstadoAtendimento()
    palavras: list[str | None] = []
    for i in range(7):
        texto_cliente = (
            "bom dia irmao, bora fechar um iphone 15 tmj" if i == 0 else "e o 16 pro, quanto fica"
        )
        r = await gancho_registro.processar(_ctx(texto_cliente), estado)
        estado = r.estado
        notas = _notas_de_registro(r)
        assert estado.respostas_com_vocativo == i + 1
        assert estado.registro_cliente == "giria"
        assert "Varie o começo" in notas
        if "chame-o de" in notas:
            palavras.append(next(p for p in ("irmão", "mano", "parceiro") if f"'{p}'" in notas))
        else:
            palavras.append(None)
            assert "nenhum apelido" in notas
            assert "chame-o de" not in notas
    assert palavras == ["irmão", None, None, "mano", None, None, "parceiro"]


async def test_trocar_de_vocativo_reinicia_o_contador() -> None:
    estado = EstadoAtendimento()
    for texto_cliente in ("salve irmao", "e o 15?", "e o 16?"):
        estado = (await gancho_registro.processar(_ctx(texto_cliente), estado)).estado
    assert estado.vocativo_cliente == "irmão"
    assert estado.respostas_com_vocativo == 3
    r = await gancho_registro.processar(_ctx("valeu parceiro"), estado)
    assert r.estado.vocativo_cliente == "parceiro"
    assert r.estado.respostas_com_vocativo == 1  # voltou a 0 e esta resposta contou
    assert "'parceiro'" in _notas_de_registro(r) and "Nesta resposta" in _notas_de_registro(r)


async def test_repetir_o_mesmo_vocativo_nao_reinicia_o_contador() -> None:
    estado = EstadoAtendimento()
    for texto_cliente in ("salve irmao", "e o 15 irmao?"):
        estado = (await gancho_registro.processar(_ctx(texto_cliente), estado)).estado
    assert estado.respostas_com_vocativo == 2


async def test_turno_sem_texto_nao_conta_a_resposta() -> None:
    estado = replace(
        EstadoAtendimento(),
        registro_cliente="giria",
        vocativo_cliente="irmão",
        respostas_com_vocativo=2,
    )
    r = await gancho_registro.processar(_ctx(), estado)
    assert r.estado.respostas_com_vocativo == 2


async def test_sem_vocativo_o_contador_nao_anda() -> None:
    r = await gancho_registro.processar(_ctx("salve mano, tem o 15?"), EstadoAtendimento())
    # "mano" no meio da frase, depois da saudacao, e vocativo; sem ele o contador ficaria em 0
    assert r.estado.vocativo_cliente == "mano"
    r2 = await gancho_registro.processar(_ctx("quanto fica"), EstadoAtendimento())
    assert r2.estado.vocativo_cliente is None
    assert r2.estado.respostas_com_vocativo == 0


def test_estado_antigo_sem_o_campo_le_zero() -> None:
    estado = EstadoAtendimento.de_dict({"vocativo_cliente": "irmão"})
    assert estado.respostas_com_vocativo == 0
    assert (
        EstadoAtendimento.de_dict(
            EstadoAtendimento(respostas_com_vocativo=4).para_dict()
        ).respostas_com_vocativo
        == 4
    )


# --- cores recusadas (spec 017) -------------------------------------------------------------------


async def test_recusa_de_cor_e_gravada_no_estado() -> None:
    """Caso de 2026-12-08: "queria um colorido, nada de preto" -> o preto sai das buscas."""
    r = await gancho_registro.processar(
        _ctx("minha amiga tem o 15 e ama, mas queria um colorido, nada de preto"),
        EstadoAtendimento(),
    )
    assert r.estado.cores_recusadas == ("preto",)


async def test_recusa_continua_nas_mensagens_seguintes() -> None:
    estado = EstadoAtendimento(cores_recusadas=("preto",))
    r = await gancho_registro.processar(
        _ctx("hmm uns 3 mil, talvez um pouquinho mais. tem rosa ou azul?"), estado
    )
    assert r.estado.cores_recusadas == ("preto",)


async def test_recusa_sai_quando_pede_de_novo() -> None:
    estado = EstadoAtendimento(cores_recusadas=("preto",))
    r = await gancho_registro.processar(_ctx("pensando bem, pode ser preto"), estado)
    assert r.estado.cores_recusadas == ()


async def test_recusas_se_acumulam_e_nao_repetem() -> None:
    estado = EstadoAtendimento(cores_recusadas=("preto",))
    r = await gancho_registro.processar(_ctx("sem preto nem branco"), estado)
    assert r.estado.cores_recusadas == ("preto", "branco")


async def test_pergunta_com_nao_tem_nao_recusa_a_cor() -> None:
    """Caso de 2026-12-08: "e azul nao tem? ou o 15 normal rosa" e pergunta, nao recusa."""
    r = await gancho_registro.processar(
        _ctx("e azul nao tem? ou o 15 normal rosa"), EstadoAtendimento()
    )
    assert r.estado.cores_recusadas == ()


async def test_sem_mensagem_do_cliente_o_estado_das_cores_fica() -> None:
    estado = EstadoAtendimento(cores_recusadas=("preto",))
    r = await gancho_registro.processar(_ctx(), estado)
    assert r.estado.cores_recusadas == ("preto",)


# --- nome do perfil do WhatsApp (spec 028, criterio 6) --------------------------------------------


def _ctx_com_perfil(nome_perfil: str | None, *textos: str) -> ContextoTurno:
    return replace(_ctx(*textos), nome_perfil=nome_perfil)


async def test_nome_do_perfil_vira_o_primeiro_nome_no_estado_e_na_nota() -> None:
    r = await gancho_registro.processar(_ctx_com_perfil("Murillo Pinna", "oi"), EstadoAtendimento())
    assert r.estado.nome_cliente == "Murillo"
    assert r.estado.nome_pedido_na_mensagem is None
    junto = "\n".join(r.notas)
    assert "Murillo" in junto
    assert "Pinna" not in junto
    assert "Pergunte" not in junto


async def test_nome_do_perfil_sem_emoji() -> None:
    r = await gancho_registro.processar(_ctx_com_perfil("🔥Mari🔥", "oi"), EstadoAtendimento())
    assert r.estado.nome_cliente == "Mari"


async def test_perfil_de_loja_nao_vira_nome_e_o_gancho_nao_pede_o_nome_no_1o_turno() -> None:
    """Spec 048: o nome e pedido depois do aparelho confirmado (`confirmar_item`), nao mais no
    1o turno; o gancho so deixa o estado sem nome e sem pedido gravado."""
    r1 = await gancho_registro.processar(_ctx_com_perfil("Loja do Zé", "oi"), EstadoAtendimento())
    assert r1.estado.nome_cliente is None
    assert r1.estado.nome_pedido_na_mensagem is None
    assert "Pergunte como pode chamar" not in "\n".join(r1.notas)
    r2 = await gancho_registro.processar(_ctx_com_perfil("Loja do Zé", "tem o 15?"), r1.estado)
    assert r2.estado.nome_cliente is None
    assert "Pergunte como pode chamar" not in "\n".join(r2.notas)


async def test_sem_perfil_nenhum_o_1o_turno_nao_manda_pedir_o_nome() -> None:
    r = await gancho_registro.processar(_ctx("oi"), EstadoAtendimento())
    assert r.estado.nome_pedido_na_mensagem is None
    assert "nome" not in "\n".join(r.notas).lower()


async def test_nome_dito_pelo_cliente_tem_prioridade_sobre_o_perfil() -> None:
    estado = replace(EstadoAtendimento(), nome_cliente="Ricardo")
    r = await gancho_registro.processar(_ctx_com_perfil("Murillo Pinna", "oi"), estado)
    assert r.estado.nome_cliente == "Ricardo"
    assert "Ricardo" in "\n".join(r.notas)


async def test_cliente_diz_o_nome_e_o_estado_passa_a_usar_o_dele() -> None:
    """Turno inteiro: o perfil traz "Murillo"; o cliente diz "meu nome é Ricardo"."""
    c = await criar_cenario(
        [
            texto("Oi, Murillo! Qual iPhone você procura?"),
            RespostaRoteirizada(chamadas=[chamada("c1", "registrar_cliente", {"nome": "Ricardo"})]),
            texto("Prazer, Ricardo! Qual iPhone?"),
        ],
        ganchos=ganchos_padrao(),
        nome_contato="Murillo Pinna",
        nome_cliente=None,
    )
    await c.turno("oi")
    assert "Nome do cliente: Murillo." in _mensagem_de_estado(c.llm, 0)
    assert (await c.atendimento.obter(c.loja_id, c.lead_id)).nome_cliente == "Murillo"
    await c.turno("meu nome é Ricardo")
    assert (await c.atendimento.obter(c.loja_id, c.lead_id)).nome_cliente == "Ricardo"


async def test_turno_inteiro_com_perfil_de_loja_nao_pede_o_nome_de_cara() -> None:
    c = await criar_cenario(
        [texto("Oi! Qual iPhone você procura?"), texto("Qual iPhone?")],
        ganchos=ganchos_padrao(),
        nome_contato="Assistência 24h",
    )
    await c.turno("oi")
    assert "Pergunte como pode chamar" not in _mensagem_de_estado(c.llm, 0)
    await c.turno("quero um 15")
    assert "Pergunte como pode chamar" not in _mensagem_de_estado(c.llm, 1)


def test_estado_antigo_sem_os_campos_novos_le_o_padrao() -> None:
    estado = EstadoAtendimento.de_dict({})
    assert estado.nome_pedido_na_mensagem is None
    assert estado.ficha_desatualizada is False
    de_volta = EstadoAtendimento.de_dict(
        replace(estado, nome_pedido_na_mensagem=3, ficha_desatualizada=True).para_dict()
    )
    assert de_volta.nome_pedido_na_mensagem == 3
    assert de_volta.ficha_desatualizada is True


def test_estado_antigo_com_nome_perguntado_le_como_pedido_no_turno_0() -> None:
    assert EstadoAtendimento.de_dict({"nome_perguntado": True}).nome_pedido_na_mensagem == 0
    assert EstadoAtendimento.de_dict({"nome_perguntado": False}).nome_pedido_na_mensagem is None
    novo = EstadoAtendimento.de_dict({"nome_perguntado": True, "nome_pedido_na_mensagem": 4})
    assert novo.nome_pedido_na_mensagem == 4
