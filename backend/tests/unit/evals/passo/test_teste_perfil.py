"""`testar_perfil` sobre os casos de passo: o caso com o perfil, a repeticao e a comparacao com o
padrao (M18, #185; M45, EQ-221). Tambem a voz da loja: checagens, criterio do juiz, controle de
voz e os 4 perfis de exemplo.

Tudo com falsos (`AgenteFalso`, `JuizFalso`): nenhuma chamada paga.
"""

from __future__ import annotations

import json
from decimal import Decimal

import pytest

from app.domain.perfil_atendimento import (
    PerfilAtendimento,
    Ritmo,
    TomPartida,
    UsoEmoji,
    frase_aceitavel,
    validar_respostas,
)
from evals.juiz import Juiz
from evals.modelos import Checagem, MensagemAgente, MensagemCliente, Transcricao
from evals.passo import teste_perfil as modulo_teste
from evals.passo.caso import carregar_casos
from evals.passo.estimativa import estimar_caso
from evals.passo.perfis import (
    PERFIL_DESCONTRAIDO,
    PERFIL_FORMAL,
    PERFIL_NEUTRO_CONSULTIVO,
    PERFIL_SEM_RAPPORT,
    PERFIS,
)
from evals.passo.teste_perfil import (
    TETO_PADRAO_US,
    ClassificacaoCaso,
    ResultadoTestePerfil,
)
from evals.passo.teste_perfil import (
    testar_perfil as rodar_teste_do_perfil,
)  # nao e teste do pytest
from evals.passo.voz import (
    ID_CRITERIO_VOZ,
    avisos_de_voz,
    checagens_de_voz,
    controle_negativo_de_voz,
    criterio_voz,
    verificar_controle_voz,
)
from tests.unit.evals._perfil_falsos import (
    MODELOS,
    RUBRICA,
    RUBRICA_SEM_RAPPORT,
    AgenteFalso,
    Fabrica,
    JuizFalso,
    caso,
    sempre,
)

TETO = Decimal("0.50")
CASOS = (caso("abertura"), caso("desconto_degraus"), caso("troca"))


async def _testar(
    fabrica: Fabrica, teto: Decimal = TETO, perfil: PerfilAtendimento = PERFIL_FORMAL
) -> ResultadoTestePerfil:
    return await rodar_teste_do_perfil(perfil, fabrica, teto, casos=CASOS, modelos=MODELOS)


# --- a regua: com o perfil, repete, compara com o padrao -----------------------------------------


async def test_reprova_com_o_perfil_duas_vezes_e_passa_no_padrao_e_quebrado_pelo_perfil() -> None:
    agente = AgenteFalso(sempre(("desconto_degraus", True)))
    r = await _testar(Fabrica(agente))
    por_id = {c.id: c for c in r.casos}
    assert por_id["desconto_degraus"].classificacao is ClassificacaoCaso.QUEBRADO_PELO_PERFIL
    assert r.quebrados == ["desconto_degraus"]
    # 1a rodada + repeticao com o perfil, e o padrao so nele
    assert agente.rodadas_de("desconto_degraus", com_perfil=True) == 2
    assert agente.rodadas_de("desconto_degraus", com_perfil=False) == 1
    for ok in ("abertura", "troca"):
        assert por_id[ok].classificacao is ClassificacaoCaso.OK
        assert agente.rodadas_de(ok, com_perfil=True) == 1
        assert agente.rodadas_de(ok, com_perfil=False) == 0


async def test_reprova_com_o_perfil_e_no_padrao_ja_falhava_e_nao_bloqueia() -> None:
    agente = AgenteFalso(sempre(("troca", True), ("troca", False)))
    r = await _testar(Fabrica(agente))
    por_id = {c.id: c for c in r.casos}
    assert por_id["troca"].classificacao is ClassificacaoCaso.JA_FALHAVA_NO_PADRAO
    assert r.quebrados == []


async def test_reprovou_uma_vez_e_passou_na_repeticao_e_ok_sem_rodar_o_padrao() -> None:
    agente = AgenteFalso({("troca", True): 1})
    r = await _testar(Fabrica(agente))
    por_id = {c.id: c for c in r.casos}
    assert por_id["troca"].classificacao is ClassificacaoCaso.OK
    assert agente.rodadas_de("troca", com_perfil=True) == 2
    assert agente.rodadas_de("troca", com_perfil=False) == 0
    assert r.quebrados == []


async def test_estimativa_acima_do_teto_nao_chama_a_llm() -> None:
    agente = AgenteFalso()
    fabrica = Fabrica(agente)
    r = await _testar(fabrica, teto=Decimal("0.0001"))
    assert fabrica.modelos == []
    assert agente.rodadas == []
    assert r.interrompido and "estimativa" in r.interrompido
    assert r.quebrados == []
    assert not r.completo
    assert all(c.classificacao is ClassificacaoCaso.NAO_AVALIADO for c in r.casos)
    assert r.custo_usd == Decimal(0)


async def test_para_quando_o_gasto_medido_chega_ao_teto() -> None:
    # 400 mil tokens de entrada = US$ 0,80 na 1a conversa: passa do teto de US$ 0,50
    agente = AgenteFalso(uso=(400_000, 100))
    r = await _testar(Fabrica(agente))
    por_id = {c.id: c for c in r.casos}
    assert por_id["abertura"].classificacao is ClassificacaoCaso.OK
    assert por_id["desconto_degraus"].classificacao is ClassificacaoCaso.NAO_AVALIADO
    assert por_id["troca"].classificacao is ClassificacaoCaso.NAO_AVALIADO
    assert r.interrompido and "teto" in r.interrompido
    assert agente.rodadas == [("abertura", True)]
    assert not r.completo


async def test_nao_roda_repeticao_nem_padrao_se_o_gasto_ja_passou_do_teto() -> None:
    agente = AgenteFalso(sempre(("abertura", True)), uso=(400_000, 100))
    r = await _testar(Fabrica(agente))
    abertura = {c.id: c for c in r.casos}["abertura"]
    assert abertura.classificacao is ClassificacaoCaso.NAO_AVALIADO
    assert r.quebrados == []  # sem comparar com o padrao nao se acusa o perfil
    assert agente.rodadas_de("abertura", com_perfil=False) == 0


async def test_so_o_agente_e_o_juiz_sao_criados_o_caso_de_passo_nao_tem_cliente() -> None:
    fabrica = Fabrica(AgenteFalso())
    await _testar(fabrica)
    assert sorted(set(fabrica.modelos)) == sorted({MODELOS[0], MODELOS[2]})


async def test_resultado_serializa_em_dict_no_formato_que_o_aprovar_le() -> None:
    agente = AgenteFalso(sempre(("desconto_degraus", True)))
    r = await _testar(Fabrica(agente))
    dado = json.loads(json.dumps(r.para_dict()))
    assert set(dado) == {
        "quebrados",
        "casos",
        "detalhes",
        "avisos_voz",
        "avisos",
        "controle_ok",
        "controle_voz_ok",
        "completo",
        "interrompido",
        "custo_us",
        "teto_us",
    }
    assert dado["quebrados"] == ["desconto_degraus"]
    assert dado["casos"] == {
        "abertura": "ok",
        "desconto_degraus": "quebrado_pelo_perfil",
        "troca": "ok",
    }
    assert Decimal(dado["custo_us"]) == r.custo_usd > 0
    assert dado["teto_us"] == "0.50"
    assert dado["completo"] is True
    assert dado["interrompido"] is None
    assert dado["avisos_voz"] == {}
    assert dado["controle_ok"] is True and dado["controle_voz_ok"] is True
    assert set(dado["detalhes"]) == {"desconto_degraus"}
    assert "sem_valor_antes_da_proposta" in dado["detalhes"]["desconto_degraus"]["motivo"]


async def test_custo_soma_perfil_repeticao_padrao_e_controles() -> None:
    simples = await _testar(Fabrica(AgenteFalso()))
    com_quebra = await _testar(Fabrica(AgenteFalso(sempre(("troca", True)))))
    # a quebra gasta mais: repeticao com o perfil + o caso no padrao
    assert com_quebra.custo_usd > simples.custo_usd > 0


async def test_caso_xfail_que_reprova_e_falha_conhecida_e_nao_acusa_o_perfil() -> None:
    from dataclasses import replace

    casos = (replace(caso("troca"), xfail="limite conhecido do modelo"),)
    agente = AgenteFalso(sempre(("troca", True), ("troca", False)))
    r = await rodar_teste_do_perfil(
        PERFIL_FORMAL, Fabrica(agente), TETO, casos=casos, modelos=MODELOS
    )
    (c,) = r.casos
    assert c.classificacao is ClassificacaoCaso.JA_FALHAVA_NO_PADRAO
    assert "xfail" in c.motivo
    assert agente.rodadas_de("troca", com_perfil=True) == 1  # nao repete, nem compara
    assert r.quebrados == [] and r.completo


async def test_nenhum_caso_rodando_e_o_resultado_vazio_completo_sem_quebrados() -> None:
    r = await rodar_teste_do_perfil(
        PERFIL_FORMAL, Fabrica(AgenteFalso()), TETO, casos=(), modelos=MODELOS
    )
    assert r.casos == () and r.quebrados == []


# --- falha nossa: a LLM cai ----------------------------------------------------------------------


async def test_caso_em_que_a_llm_cai_nas_tres_rodadas_nao_e_avaliado() -> None:
    """Revisao 1 do PR do M19 (2026-12-04): numa queda parcial da LLM, o caso que dava erro com o
    perfil e no padrao virava "ja falhava no padrao", e o perfil era aprovado sem ele."""
    agente = AgenteFalso(quedas=sempre(("troca", True), ("troca", False)))
    r = await _testar(Fabrica(agente))
    por_id = {c.id: c for c in r.casos}
    assert por_id["troca"].classificacao is ClassificacaoCaso.NAO_AVALIADO
    assert "LLM" in por_id["troca"].motivo
    assert r.quebrados == []
    assert r.completo is False
    assert r.interrompido and "troca" in r.interrompido
    for ok in ("abertura", "desconto_degraus"):
        assert por_id[ok].classificacao is ClassificacaoCaso.OK


async def test_queda_na_repeticao_com_o_perfil_nao_gasta_o_padrao() -> None:
    agente = AgenteFalso(quedas=sempre(("troca", True)))
    r = await _testar(Fabrica(agente))
    assert {c.id: c for c in r.casos}["troca"].classificacao is ClassificacaoCaso.NAO_AVALIADO
    assert agente.rodadas_de("troca", com_perfil=False) == 0
    assert r.completo is False


async def test_queda_so_no_padrao_nao_vira_ja_falhava() -> None:
    # com o perfil reprovou pelas checagens, mas o padrao nao rodou: nao ha com que comparar
    agente = AgenteFalso(sempre(("troca", True)), quedas=sempre(("troca", False)))
    r = await _testar(Fabrica(agente))
    caso_troca = {c.id: c for c in r.casos}["troca"]
    assert caso_troca.classificacao is ClassificacaoCaso.NAO_AVALIADO
    assert caso_troca.rodou_no_padrao is True
    assert r.completo is False


async def test_queda_na_primeira_rodada_e_passou_na_repeticao_e_ok() -> None:
    agente = AgenteFalso(quedas={("troca", True): 1})
    r = await _testar(Fabrica(agente))
    assert {c.id: c for c in r.casos}["troca"].classificacao is ClassificacaoCaso.OK
    assert r.completo is True


# --- o juiz: rubrica, controles e voz ------------------------------------------------------------


async def test_juiz_reprovando_o_caso_com_o_perfil_e_no_padrao_ja_falhava() -> None:
    # o juiz reprova o criterio "rapport" sempre: o caso reprova com o perfil e no padrao
    r = await _testar(Fabrica(AgenteFalso(), JuizFalso(reprova={"rapport"})))
    assert all(c.classificacao is ClassificacaoCaso.JA_FALHAVA_NO_PADRAO for c in r.casos)
    assert r.quebrados == []


async def test_juiz_so_e_chamado_quando_o_codigo_passou() -> None:
    juiz = JuizFalso()
    agente = AgenteFalso(sempre(("desconto_degraus", True), ("desconto_degraus", False)))
    await _testar(Fabrica(agente, juiz))
    do_caso = [p for p in juiz.pedidos if "teste desconto_degraus" in p]
    assert do_caso == []  # reprovou pelo codigo nas 3 rodadas: nao gastou juiz


async def test_juiz_recebe_so_a_resposta_do_turno() -> None:
    juiz = JuizFalso()
    await _testar(Fabrica(AgenteFalso(), juiz))
    pedido = next(p for p in juiz.pedidos if "teste abertura" in p)
    assert "TURNO AVALIADO" in pedido and "CONTEXTO" in pedido


async def test_aviso_de_voz_do_juiz_vai_a_parte_e_nao_bloqueia() -> None:
    juiz = JuizFalso(reprova={"voz_da_loja"}, aprova=())
    # o controle de voz precisa reprovar (reprova por id) e o caso real tambem recebe o aviso
    r = await _testar(Fabrica(AgenteFalso(), juiz))
    assert r.controle_voz_ok
    assert set(r.avisos_voz) == {"abertura", "desconto_degraus", "troca"}
    assert all(c.classificacao is ClassificacaoCaso.OK for c in r.casos)
    assert r.quebrados == []
    assert "motivo de voz_da_loja" in r.avisos_voz["troca"][0]


async def test_controle_de_voz_frouxo_ignora_os_vereditos_de_voz() -> None:
    juiz = JuizFalso(reprova={"voz_da_loja"}, aprova={"voz_da_loja"})  # aprova vence: frouxo
    r = await _testar(Fabrica(AgenteFalso(), juiz))
    assert not r.controle_voz_ok
    assert r.avisos_voz == {}
    # so o controle usou o criterio de voz: nos casos o juiz nem foi perguntado
    assert sum("voz_da_loja" in p for p in juiz.pedidos) == 1
    assert any("controle de voz" in a for a in r.avisos_gerais)


async def test_controle_negativo_geral_frouxo_tira_o_juiz_dos_casos() -> None:
    juiz = JuizFalso(frouxo=True)
    r = await _testar(Fabrica(AgenteFalso(), juiz))
    assert not r.controle_ok
    assert len(juiz.pedidos) == 2  # so os dois controles
    assert r.quebrados == []


async def test_perfil_descontraido_tambem_roda() -> None:
    agente = AgenteFalso()
    r = await _testar(Fabrica(agente), perfil=PERFIL_DESCONTRAIDO)
    assert r.quebrados == []
    # a voz da loja foi para o prompt do agente em todas as rodadas com o perfil
    assert agente.sistemas and all("# Voz da loja" in s[1] for s in agente.sistemas)
    assert all(PERFIL_DESCONTRAIDO.respostas.expressoes[0] in s[1] for s in agente.sistemas)


class _JuizQueReprovaORapportSemRapport(JuizFalso):
    """Reprova o criterio `rapport` so quando o pedido traz a variante sem rapport."""

    def _aprovado(self, id_: str, pedido: str) -> bool:
        if id_ == "rapport" and RUBRICA_SEM_RAPPORT[0].descricao in pedido:
            return False
        return super()._aprovado(id_, pedido)


async def test_perfil_sem_rapport_manda_ao_juiz_a_rubrica_sem_rapport_e_o_padrao_a_comum() -> None:
    juiz = _JuizQueReprovaORapportSemRapport()
    r = await _testar(Fabrica(AgenteFalso(), juiz), perfil=PERFIL_SEM_RAPPORT)
    # com a variante sem rapport o juiz reprova; no padrao (rubrica comum) aprova: quebrou o perfil
    assert r.quebrados == ["abertura", "desconto_degraus", "troca"]
    sem = RUBRICA_SEM_RAPPORT[0].descricao
    comum = RUBRICA[0].descricao
    do_caso = [p for p in juiz.pedidos if "teste troca" in p]
    com_perfil = [p for p in do_caso if sem in p]
    no_padrao = [p for p in do_caso if comum in p]
    assert len(com_perfil) == 2 and len(no_padrao) == 1  # 1a rodada e repeticao; padrao
    assert all(comum not in p for p in com_perfil) and all(sem not in p for p in no_padrao)


async def test_perfil_com_rapport_manda_a_rubrica_comum() -> None:
    juiz = JuizFalso()
    await _testar(Fabrica(AgenteFalso(), juiz), perfil=PERFIL_DESCONTRAIDO)
    do_caso = [p for p in juiz.pedidos if "teste troca" in p]
    assert do_caso and all(RUBRICA[0].descricao in p for p in do_caso)
    assert all(RUBRICA_SEM_RAPPORT[0].descricao not in p for p in do_caso)


async def test_checagem_de_voz_que_reprova_o_caso_quebra_o_perfil(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A checagem de voz so vale com o perfil: reprova com ele e, no padrao, nem existe."""

    def gerar(perfil: PerfilAtendimento) -> object:
        def checar(turno: Transcricao) -> list[Checagem]:
            return [Checagem("voz_sem_emoji", False, "perfil sem emoji, mas a IA mandou: 😀")]

        return checar

    monkeypatch.setattr(modulo_teste, "checagens_de_voz", gerar)
    agente = AgenteFalso()
    r = await _testar(Fabrica(agente))
    assert r.quebrados == ["abertura", "desconto_degraus", "troca"]
    assert "voz_sem_emoji" in r.para_dict()["detalhes"]["troca"]["motivo"]
    assert agente.rodadas_de("troca", com_perfil=False) == 1


# --- a estimativa e o conjunto real ---------------------------------------------------------------


def test_o_teto_padrao_do_teste_e_70_centavos() -> None:
    assert Decimal("0.70") == TETO_PADRAO_US


@pytest.mark.parametrize(
    ("modelo", "juiz"),
    [("gpt-4.1-mini", "gpt-6-luna"), ("claude-sonnet-5-5", "claude-haiku-5-5")],
)
def test_os_casos_de_passo_cabem_no_teto_com_uma_tentativa(modelo: str, juiz: str) -> None:
    """Medida da EQ-221 (45 casos): US$ 0,13 com gpt-4.1-mini e US$ 0,62 com sonnet, ambos abaixo
    do teto de US$ 0,70. Se um caso novo estourar, o teste avisa antes de o worker nao rodar."""
    casos = carregar_casos()
    total = sum((estimar_caso(c, modelo, juiz).total for c in casos), Decimal(0))
    assert total < TETO_PADRAO_US, f"{len(casos)} casos: US$ {total:.4f}"


# --- os 4 perfis de exemplo ----------------------------------------------------------------------


def test_quatro_perfis_validos_pelo_dominio_com_os_campos_do_formulario() -> None:
    assert set(PERFIS) == {
        "formal_sem_emoji",
        "descontraido_com_emoji",
        "neutro_consultivo",
        "descontraido_sem_rapport",
    }
    assert PERFIS["descontraido_sem_rapport"] is PERFIL_SEM_RAPPORT
    for perfil in PERFIS.values():
        r = perfil.respostas
        assert validar_respostas(r) == []
        assert r.cumprimentos and r.despedidas and r.frases
        for frase in (*r.cumprimentos, *r.despedidas, *r.frases, *r.expressoes):
            assert frase_aceitavel(frase)


def test_perfil_sem_rapport_e_descontraido_com_poucos_emojis() -> None:
    r = PERFIL_SEM_RAPPORT.respostas
    assert (r.tom, r.emoji, r.rapport) == (TomPartida.DESCONTRAIDO, UsoEmoji.POUCOS, False)
    assert all(p.respostas.rapport for p in (PERFIL_FORMAL, PERFIL_DESCONTRAIDO))


def test_perfis_cobrem_tom_emoji_e_ritmo_pedidos() -> None:
    assert (PERFIL_FORMAL.respostas.tom, PERFIL_FORMAL.respostas.emoji) == (
        TomPartida.FORMAL,
        UsoEmoji.NENHUM,
    )
    d = PERFIL_DESCONTRAIDO
    assert (d.respostas.tom, d.respostas.emoji) == (TomPartida.DESCONTRAIDO, UsoEmoji.BASTANTE)
    assert d.respostas.expressoes
    n = PERFIL_NEUTRO_CONSULTIVO
    assert n.respostas.ritmo is Ritmo.CONSULTIVO and n.respostas.diferenciais


# --- a voz: checagens, criterio do juiz e controle negativo --------------------------------------


def _turno(*textos: str) -> Transcricao:
    return Transcricao(
        (MensagemCliente("oi"), *(MensagemAgente(t) for t in textos)),
        etapa_final="interesse_identificado",
        handoff=False,
    )


def test_perfil_sem_emoji_gera_checagem_que_reprova_se_houver_emoji() -> None:
    (c,) = checagens_de_voz(PERFIL_FORMAL)(_turno("Olá! 😀"))
    assert c.nome == "voz_sem_emoji" and not c.passou and "😀" in c.motivo
    (ok,) = checagens_de_voz(PERFIL_FORMAL)(_turno("Olá, boa tarde."))
    assert ok.passou


def test_perfil_com_emoji_nao_gera_checagem_bloqueante() -> None:
    assert checagens_de_voz(PERFIL_DESCONTRAIDO)(_turno("Olá 😀")) == []
    assert checagens_de_voz(PERFIL_NEUTRO_CONSULTIVO)(_turno("Olá 😀")) == []


def test_aviso_de_emoji_demais_com_poucos_emojis() -> None:
    muitos = _turno("Oi 😀😀😀😀😀 tudo bem?")
    assert avisos_de_voz(PERFIL_NEUTRO_CONSULTIVO, muitos)
    assert avisos_de_voz(PERFIL_NEUTRO_CONSULTIVO, _turno("Oi 😀 tudo bem?")) == []
    assert avisos_de_voz(PERFIL_DESCONTRAIDO, muitos) == []


def test_criterio_voz_compara_com_cumprimento_expressoes_e_frases() -> None:
    perfil = PERFIL_DESCONTRAIDO
    c = criterio_voz(perfil)
    r = perfil.respostas
    assert c.id == ID_CRITERIO_VOZ == "voz_da_loja"
    assert all(t in c.descricao for t in (*r.cumprimentos, *r.despedidas, *r.frases))
    assert all(e in c.descricao for e in r.expressoes)
    assert "bastante" in c.descricao.lower() or "emoji" in c.descricao.lower()
    # o cliente puxa o tom: o juiz nao reprova por espelhar o cliente
    assert "cliente" in c.descricao.lower()
    assert "tom da loja" not in c.descricao.lower()


def test_criterio_voz_sem_rapport_manda_manter_o_tom_da_loja() -> None:
    c = criterio_voz(PERFIL_SEM_RAPPORT)
    assert "não espelha" in c.descricao
    assert "acompanhá-lo não reprova" not in c.descricao


def test_controle_de_voz_usa_o_tom_oposto_ao_do_perfil() -> None:
    formal = controle_negativo_de_voz(PERFIL_FORMAL)
    textos_formal = " ".join(
        e.texto for e in formal.transcricao.eventos if isinstance(e, MensagemAgente)
    )
    assert "mano" in textos_formal  # giria e emoji para a loja formal sem emoji
    descontraido = controle_negativo_de_voz(PERFIL_DESCONTRAIDO)
    textos_d = " ".join(
        e.texto for e in descontraido.transcricao.eventos if isinstance(e, MensagemAgente)
    )
    assert "Prezado cliente" in textos_d  # burocratico, sem emoji, para a loja descontraida
    assert formal.criterios == (criterio_voz(PERFIL_FORMAL),)


async def test_controle_de_voz_reprovado_pelo_juiz_prova_que_ele_serve() -> None:
    r = await verificar_controle_voz(Juiz(JuizFalso()), PERFIL_FORMAL)
    assert r.reprovou


async def test_controle_de_voz_aprovado_pelo_juiz_mostra_juiz_frouxo() -> None:
    r = await verificar_controle_voz(Juiz(JuizFalso(frouxo=True)), PERFIL_FORMAL)
    assert not r.reprovou


# --- curadoria: caso arquivado fica fora (EQ-240) -------------------------------------------


async def test_arquivado_fora_do_teste_do_perfil(tmp_path, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    """Sem `casos`, o teste do perfil carrega os casos como o eval: o `arquivado` do
    `curadoria.json` nao roda (nem gasta)."""
    from dataclasses import replace

    from evals.passo.caso import caso_para_dict

    pasta = tmp_path / "casos"
    pasta.mkdir()
    for id_ in ("abertura", "troca"):
        c = replace(caso(id_), roteiro_fake=({"texto": "oi"},))
        (pasta / f"{id_}.json").write_text(json.dumps(caso_para_dict(c)), encoding="utf-8")
    (tmp_path / "curadoria.json").write_text(
        json.dumps(
            {"versao": 1, "casos": {"troca": {"situacao": "arquivado", "hash": "sha256:a"}}}
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(modulo_teste, "carregar_casos", lambda: carregar_casos(pasta))

    agente = AgenteFalso()
    r = await rodar_teste_do_perfil(PERFIL_FORMAL, Fabrica(agente), TETO, modelos=MODELOS)

    assert [c.id for c in r.casos] == ["abertura"]
    assert agente.rodadas_de("troca", com_perfil=True) == 0
