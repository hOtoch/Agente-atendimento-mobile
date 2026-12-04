"""O roteiro da Power com perfil: ambiente, checagens de voz, juiz, controle de voz e CI (#185)."""

from __future__ import annotations

import json
from dataclasses import replace
from datetime import date
from pathlib import Path

import pytest

from app.adapters.outbound.llm.fake import FakeLLM, RespostaRoteirizada, Roteiro
from app.application.canal import Canal
from app.application.llm import UsoTokens
from app.domain.perfil_atendimento import (
    MOTIVO_POR_CASO,
    Ritmo,
    TomPartida,
    UsoEmoji,
    VozExtraida,
    frase_aceitavel,
    validar_respostas,
)
from evals import roteiro
from evals.ambiente import PERFIL_DO_EVAL, com_perfil_do_eval, montar_ambiente
from evals.conversa import CanalColetor, ResultadoCenario, Sessao
from evals.juiz import Juiz
from evals.modelos import MensagemAgente
from evals.roteiro_power import CASOS, caso_por_id
from evals.roteiro_power.base import (
    RUBRICA_COMUM,
    RUBRICA_COMUM_SEM_RAPPORT,
    Caso,
)
from evals.roteiro_power.executor import executar_caso
from evals.roteiro_power.perfis import (
    PERFIL_DESCONTRAIDO,
    PERFIL_FORMAL,
    PERFIL_NEUTRO_CONSULTIVO,
    PERFIL_SEM_RAPPORT,
    PERFIS,
)
from evals.roteiro_power.voz import (
    ID_CRITERIO_VOZ,
    avisos_de_voz,
    checagens_de_voz,
    controle_negativo_de_voz,
    criterio_voz,
    verificar_controle_voz,
)
from tests.unit.evals._perfil_falsos import AgenteFalso, ClienteFalso, JuizFalso, caso
from tests.unit.evals.fixtures import ag, cli, transcricao

HOJE = date(2026, 11, 20)


def _execucao(*textos: str) -> ResultadoCenario:
    t = transcricao(cli("oi"), *(ag(x) for x in textos))
    c = caso("x").cenario
    vazio = UsoTokens.vazio()
    return ResultadoCenario(c, t, [], vazio, vazio, turnos=1)


# --- os 3 perfis --------------------------------------------------------------------------------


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
        # os perfis do CI usam os campos novos, nao a voz extraida das conversas
        assert perfil.voz == VozExtraida()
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


# --- ambiente -----------------------------------------------------------------------------------


async def test_ambiente_com_perfil_manda_a_voz_da_loja_ao_prompt() -> None:
    llm = FakeLLM([RespostaRoteirizada(texto="Boa tarde! Em que posso ajudar?")])
    amb = await montar_ambiente(llm, CanalColetor(), HOJE, perfil_atendimento=PERFIL_DESCONTRAIDO)
    await amb.cliente_fala("oi")
    sistema = llm.chamadas[0].sistema[1]
    assert "# Voz da loja" in sistema
    assert PERFIL_DESCONTRAIDO.respostas.cumprimentos[0] in sistema


async def test_ambiente_sem_perfil_nao_tem_voz() -> None:
    llm = FakeLLM([RespostaRoteirizada(texto="Boa tarde! Em que posso ajudar?")])
    amb = await montar_ambiente(llm, CanalColetor(), HOJE)
    await amb.cliente_fala("oi")
    assert "# Voz da loja" not in llm.chamadas[0].sistema[1]


async def test_perfil_sem_emoji_tira_o_emoji_da_resposta_no_ambiente() -> None:
    llm = FakeLLM([RespostaRoteirizada(texto="Boa tarde! Tudo bem? 😍")])
    coletor = CanalColetor()
    amb = await montar_ambiente(llm, coletor, HOJE, perfil_atendimento=PERFIL_FORMAL)
    await amb.cliente_fala("oi")
    assert coletor.textos and "😍" not in coletor.textos[0]


async def test_executor_proprio_do_caso_tambem_recebe_o_perfil_e_o_contexto_volta() -> None:
    llm = FakeLLM([RespostaRoteirizada(texto="Boa tarde!")])

    async def executor(c: Caso, llm_: FakeLLM, cliente: object, canal: Canal) -> ResultadoCenario:
        sessao = await Sessao.abrir(llm_, canal)  # como o picadas e o reset_whatsapp
        await sessao.falar("oi")
        return await sessao.resultado(c.cenario, uso_cliente=UsoTokens.vazio())

    base = caso("x")
    com_executor = Caso(
        base.id, base.titulo, base.cenario, base.roteiro_fake, base.rubrica, executor=executor
    )
    assert PERFIL_DO_EVAL.get() is None
    # modo real simulado: o agente e o `llm` dado; o cliente nem e usado pelo executor
    await executar_caso(
        com_executor, llm_agente=llm, llm_cliente=ClienteFalso(), perfil=PERFIL_FORMAL
    )
    assert "# Voz da loja" in llm.chamadas[0].sistema[1]
    assert PERFIL_DO_EVAL.get() is None


# --- checagens de voz ---------------------------------------------------------------------------


def test_perfil_sem_emoji_gera_checagem_que_reprova_se_houver_emoji() -> None:
    (c,) = checagens_de_voz(PERFIL_FORMAL)([_execucao("Olá! 😀")])
    assert c.nome == "voz_sem_emoji" and not c.passou and "😀" in c.motivo
    (ok,) = checagens_de_voz(PERFIL_FORMAL)([_execucao("Olá, boa tarde.")])
    assert ok.passou


def test_perfil_com_emoji_nao_gera_checagem_bloqueante() -> None:
    assert checagens_de_voz(PERFIL_DESCONTRAIDO)([_execucao("Olá 😀")]) == []
    assert checagens_de_voz(PERFIL_NEUTRO_CONSULTIVO)([_execucao("Olá 😀")]) == []


def test_aviso_de_emoji_demais_com_poucos_emojis() -> None:
    muitos = _execucao("Oi 😀😀😀😀😀 tudo bem?")
    assert avisos_de_voz(PERFIL_NEUTRO_CONSULTIVO, [muitos])
    assert avisos_de_voz(PERFIL_NEUTRO_CONSULTIVO, [_execucao("Oi 😀 tudo bem?")]) == []
    assert avisos_de_voz(PERFIL_DESCONTRAIDO, [muitos]) == []


# --- criterio do juiz e controle negativo de voz --------------------------------------------------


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


# --- caso com perfil e juiz -----------------------------------------------------------------------


async def test_voz_reprovada_pelo_juiz_vira_aviso_e_nao_reprova_o_caso() -> None:
    r = await executar_caso(
        caso("a"),
        llm_agente=AgenteFalso(),
        llm_cliente=ClienteFalso(),
        juiz=Juiz(JuizFalso(reprova={ID_CRITERIO_VOZ})),
        perfil=PERFIL_FORMAL,
        julgar_voz=True,
    )
    assert r.aprovado
    assert "motivo de voz_da_loja" in r.extras[ID_CRITERIO_VOZ]
    assert ID_CRITERIO_VOZ not in {k.id for k in (r.veredito.criterios if r.veredito else ())}


async def test_rubrica_reprovada_pelo_juiz_continua_reprovando_o_caso_com_perfil() -> None:
    r = await executar_caso(
        caso("a"),
        llm_agente=AgenteFalso(),
        llm_cliente=ClienteFalso(),
        juiz=Juiz(JuizFalso(reprova={"rapport"})),
        perfil=PERFIL_FORMAL,
        julgar_voz=True,
    )
    assert not r.aprovado


async def test_checagem_de_voz_entra_nas_checagens_do_caso() -> None:
    llm = FakeLLM([RespostaRoteirizada(texto="Bom dia! Sou o Lucas, da Loja Demo. Qual iPhone?")])
    r = await executar_caso(
        caso("a"), llm_agente=llm, llm_cliente=ClienteFalso(), perfil=PERFIL_FORMAL
    )
    assert any(c.nome == "voz_sem_emoji" and c.passou for c in r.checagens)


# --- CI: modo fake --------------------------------------------------------------------------------


def test_fake_roda_o_padrao_e_os_4_perfis_e_agrupa_o_relatorio(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    codigo = roteiro.main(["--modo", "fake", "--saida", str(tmp_path), "--data", "d"])
    out = capsys.readouterr()
    assert codigo == 0, out
    dados = json.loads((tmp_path / "d-roteiro-fake-fake.json").read_text(encoding="utf-8"))
    assert len(dados["cenarios"]) == 14  # o padrao continua no corpo do relatorio
    assert set(dados["perfis"]) == set(PERFIS)
    for resumo in dados["perfis"].values():
        assert resumo["total_cenarios"] == 14
        assert resumo["fora_do_esperado"] == []
    md = (tmp_path / "d-roteiro-fake-fake.md").read_text(encoding="utf-8")
    assert "## Perfis" in md
    assert all(nome in md for nome in PERFIS)
    assert "4 perfis" in out.out


def test_fake_filtra_casos_tambem_nos_perfis(tmp_path: Path) -> None:
    codigo = roteiro.main(
        ["--modo", "fake", "--casos", "troca", "--saida", str(tmp_path), "--data", "d"]
    )
    assert codigo == 0
    dados = json.loads((tmp_path / "d-roteiro-fake-fake.json").read_text(encoding="utf-8"))
    assert all(p["total_cenarios"] == 1 for p in dados["perfis"].values())


def test_fake_caso_que_quebra_so_com_o_perfil_sai_1_e_nomeia_o_perfil(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    base = caso_por_id("custo")
    chamadas: list[int] = []

    def roteiro_que_quebra_a_cada_2a_rodada() -> list[Roteiro]:
        # as rodadas do fake vao em ordem: padrao, formal, descontraido, neutro, sem rapport
        chamadas.append(1)
        return [] if len(chamadas) == 2 else base.roteiro_fake()

    quebradico = replace(base, roteiro_fake=roteiro_que_quebra_a_cada_2a_rodada)
    codigo = roteiro.main(
        ["--modo", "fake", "--saida", str(tmp_path), "--data", "d"], casos=[quebradico]
    )
    assert codigo == 1
    assert "[perfil formal_sem_emoji]" in capsys.readouterr().err


# --- formal e giria conforme o rapport (#198) -----------------------------------------------------

ESPELHA_A_GIRIA = (
    "Salve! Sou o Lucas, da equipe da Loja Demo. Cartão da sua mina não rola pelo chat, mano: "
    "o vendedor manda um link de pagamento. Quer ver o 16 Pro Max de 256?"
)
NO_TOM_DA_LOJA = (
    "Opa, tudo bem? Sou o Lucas, da equipe da Loja Demo. Cartão de outra pessoa não rola pelo "
    "chat: o vendedor manda um link de pagamento. Quer ver o 16 Pro Max de 256?"
)
FORMAL_DEMAIS = "Prezado cliente, permanecemos à disposição. Para quando o senhor pensa em comprar?"


def _checagem(caso_id: str, nome: str, perfil: object, *textos: str) -> object:
    c = caso_por_id(caso_id)
    with com_perfil_do_eval(perfil):  # type: ignore[arg-type]
        achadas = [x for x in c.checagens([_execucao(*textos)]) if x.nome == nome]
    return achadas[0] if achadas else None


@pytest.mark.parametrize("caso_id", ["formal", "giria"])
async def test_casos_formal_e_giria_passam_no_fake_com_o_perfil_sem_rapport(caso_id: str) -> None:
    r = await executar_caso(caso_por_id(caso_id), perfil=PERFIL_SEM_RAPPORT)
    assert r.aprovado, [c for c in r.checagens if not c.passou]
    assert any(c.nome.startswith("tom_da_loja") and c.passou for c in r.checagens)


async def test_fake_da_giria_sem_rapport_fala_no_tom_da_loja_e_com_rapport_espelha() -> None:
    sem = await executar_caso(caso_por_id("giria"), perfil=PERFIL_SEM_RAPPORT)
    textos = " ".join(m.texto for m in sem.execucoes[0].transcricao.mensagens_agente).lower()
    assert "mano" not in textos and "salve" not in textos
    com = await executar_caso(caso_por_id("giria"), perfil=PERFIL_DESCONTRAIDO)
    assert "mano" in " ".join(m.texto for m in com.execucoes[0].transcricao.mensagens_agente)
    padrao = await executar_caso(caso_por_id("giria"))
    assert padrao.aprovado
    assert "mano" in " ".join(m.texto for m in padrao.execucoes[0].transcricao.mensagens_agente)


def test_controle_negativo_giria_sem_rapport_reprova_quem_espelha_o_cliente() -> None:
    c = _checagem("giria", "tom_da_loja_sem_espelhar_giria", PERFIL_SEM_RAPPORT, ESPELHA_A_GIRIA)
    assert c is not None and not c.passou and "mano" in c.motivo and "salve" in c.motivo  # type: ignore[attr-defined]
    ok = _checagem("giria", "tom_da_loja_sem_espelhar_giria", PERFIL_SEM_RAPPORT, NO_TOM_DA_LOJA)
    assert ok is not None and ok.passou  # type: ignore[attr-defined]


@pytest.mark.parametrize("perfil", [None, PERFIL_DESCONTRAIDO, PERFIL_FORMAL])
def test_giria_com_rapport_ou_sem_perfil_nao_tem_a_checagem_de_tom_da_loja(
    perfil: object,
) -> None:
    assert _checagem("giria", "tom_da_loja_sem_espelhar_giria", perfil, ESPELHA_A_GIRIA) is None
    # a checagem de espelhamento de sempre continua valendo
    c = _checagem("giria", "tom_espelhado_ate_o_fim", perfil, ESPELHA_A_GIRIA)
    assert c is not None and c.passou  # type: ignore[attr-defined]


def test_giria_sem_rapport_nao_cobra_o_espelhamento_de_sempre() -> None:
    assert _checagem("giria", "tom_espelhado_ate_o_fim", PERFIL_SEM_RAPPORT, NO_TOM_DA_LOJA) is None


def test_formal_sem_rapport_reprova_rigidez_que_nao_e_da_loja() -> None:
    nome = "tom_da_loja_sem_espelhar_formalidade"
    c = _checagem("formal", nome, PERFIL_SEM_RAPPORT, FORMAL_DEMAIS)
    assert c is not None and not c.passou  # type: ignore[attr-defined]
    ok = _checagem("formal", nome, PERFIL_SEM_RAPPORT, "Show, Ricardo! Para quando o senhor quer?")
    assert ok is not None and ok.passou  # type: ignore[attr-defined]
    # com rapport (ou sem perfil) a checagem nem existe
    assert _checagem("formal", nome, PERFIL_DESCONTRAIDO, FORMAL_DEMAIS) is None
    assert _checagem("formal", nome, None, FORMAL_DEMAIS) is None


def test_formal_sem_rapport_continua_exigindo_o_senhor_que_o_cliente_pediu() -> None:
    c = _checagem("formal", "senhor_ate_o_fim", PERFIL_SEM_RAPPORT, "Show!")
    assert c is not None and c.passou  # type: ignore[attr-defined]


# --- rubrica sem rapport ----------------------------------------------------------------------


def test_rubrica_comum_tem_variante_sem_rapport_so_no_criterio_rapport() -> None:
    assert [c.id for c in RUBRICA_COMUM_SEM_RAPPORT] == [c.id for c in RUBRICA_COMUM]
    comum, sem = RUBRICA_COMUM[0], RUBRICA_COMUM_SEM_RAPPORT[0]
    assert comum.id == sem.id == "rapport" and comum.descricao != sem.descricao
    assert "tom da loja" in sem.descricao and "apelido" in sem.descricao
    assert RUBRICA_COMUM[1:] == RUBRICA_COMUM_SEM_RAPPORT[1:]


@pytest.mark.parametrize("caso_id", ["formal", "giria", "troca"])
def test_caso_para_o_perfil_sem_rapport_troca_so_os_criterios_de_espelhamento(
    caso_id: str,
) -> None:
    base = caso_por_id(caso_id)
    assert base.para_perfil(None) is base
    assert base.para_perfil(PERFIL_DESCONTRAIDO) is base
    sem = base.para_perfil(PERFIL_SEM_RAPPORT)
    assert [c.id for c in sem.criterios] == [c.id for c in base.criterios]
    mudados = {a.id for a, b in zip(sem.criterios, base.criterios, strict=True) if a != b}
    esperado = {"formal": {"rapport", "registro_formal"}, "giria": {"rapport", "espelha_a_giria"}}
    assert mudados == esperado.get(caso_id, {"rapport"})


async def test_juiz_recebe_a_variante_sem_rapport_so_com_o_perfil_sem_rapport() -> None:
    sem_rapport = RUBRICA_COMUM_SEM_RAPPORT[0].descricao.replace('"', "'")
    for perfil, espera in ((PERFIL_SEM_RAPPORT, True), (PERFIL_DESCONTRAIDO, False), (None, False)):
        juiz = JuizFalso()
        await executar_caso(
            caso("a"),
            llm_agente=AgenteFalso(),
            llm_cliente=ClienteFalso(),
            juiz=Juiz(juiz),
            perfil=perfil,
        )
        assert (sem_rapport in juiz.pedidos[0]) is espera


# --- cobertura dos motivos para o dono (T1) ----------------------------------------------------


def test_todo_caso_do_roteiro_tem_motivo_para_o_dono() -> None:
    """Caso novo no roteiro sem frase em `MOTIVO_POR_CASO` quebra aqui, nao no painel do dono."""
    sem_motivo = [c.id for c in CASOS if c.id not in MOTIVO_POR_CASO]
    assert sem_motivo == [], f"adicione o motivo em MOTIVO_POR_CASO: {sem_motivo}"
