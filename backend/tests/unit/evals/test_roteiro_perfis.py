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
    Ritmo,
    TomPartida,
    UsoEmoji,
    frase_aceitavel,
    validar_respostas,
)
from evals import roteiro
from evals.ambiente import PERFIL_DO_EVAL, montar_ambiente
from evals.conversa import CanalColetor, ResultadoCenario, Sessao
from evals.juiz import Juiz
from evals.modelos import MensagemAgente
from evals.roteiro_power import caso_por_id
from evals.roteiro_power.base import Caso
from evals.roteiro_power.executor import executar_caso
from evals.roteiro_power.perfis import (
    PERFIL_DESCONTRAIDO,
    PERFIL_FORMAL,
    PERFIL_NEUTRO_CONSULTIVO,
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


def test_tres_perfis_representativos_validos_pelo_dominio() -> None:
    assert set(PERFIS) == {"formal_sem_emoji", "descontraido_com_emoji", "neutro_consultivo"}
    for perfil in PERFIS.values():
        assert validar_respostas(perfil.respostas) == []
        v = perfil.voz
        for frase in (v.cumprimento, v.despedida, *v.frases_exemplo, *v.expressoes):
            assert frase is None or frase_aceitavel(frase)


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
    assert "# Voz da loja" in sistema and (PERFIL_DESCONTRAIDO.voz.cumprimento or "") in sistema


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
    assert c.id == ID_CRITERIO_VOZ == "voz_da_loja"
    assert perfil.voz.cumprimento and perfil.voz.cumprimento in c.descricao
    assert all(e in c.descricao for e in perfil.respostas.expressoes)
    assert all(f in c.descricao for f in perfil.voz.frases_exemplo)
    assert "bastante" in c.descricao.lower() or "emoji" in c.descricao.lower()
    # o cliente puxa o tom: o juiz nao reprova por espelhar o cliente
    assert "cliente" in c.descricao.lower()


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


def test_fake_roda_o_padrao_e_os_3_perfis_e_agrupa_o_relatorio(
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
    assert "3 perfis" in out.out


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
        # as rodadas do fake vao em ordem: padrao, formal, descontraido, neutro
        chamadas.append(1)
        return [] if len(chamadas) == 2 else base.roteiro_fake()

    quebradico = replace(base, roteiro_fake=roteiro_que_quebra_a_cada_2a_rodada)
    codigo = roteiro.main(
        ["--modo", "fake", "--saida", str(tmp_path), "--data", "d"], casos=[quebradico]
    )
    assert codigo == 1
    assert "[perfil formal_sem_emoji]" in capsys.readouterr().err
