"""Gancho `retorno` (spec 054, EQ-412): a frase de retorno da IA e um FATO, nao um texto colado.

- `antes`: com `frase_retorno` no estado, poe na mensagem de estado do turno a nota com o fato (o
  vendedor nao respondeu e a IA reassumiu) e a frase, para a IA dizer com as palavras dela. Sem
  ordem de tamanho nem de pergunta.
- `falta` (verificador): a heuristica e a mesma do que a frase de retorno promete ao cliente. O
  texto cumpre se traz o horario que a frase cita (ex.: "9h", "9h30", "9:00", "9 horas") OU uma
  mencao de que a IA segue o atendimento (sigo, continuo, seguimos, assumi, voltei, "por aqui"...).
  Falha se nao traz nenhum dos dois. Sem `frase_retorno` no estado, nao ha o que cobrar.
- `processar`: nao cola nada. Enquanto a T6 (EQ-414) nao liga o consumo depois da entrega, limpa a
  `frase_retorno` do estado, sem mexer no texto e sem evento.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, date, datetime
from uuid import uuid4

from app.application.agente.estado import EstadoAtendimento
from app.application.agente.turno import ContextoTurno, ganchos_padrao, retorno
from app.application.config.modelos import PerfilLoja

FRASE = "O vendedor está ocupado agora; enquanto isso eu sigo com você."


def _ctx() -> ContextoTurno:
    return ContextoTurno(
        loja_id=uuid4(),
        lead_id=uuid4(),
        conversa_id=uuid4(),
        perfil=PerfilLoja(
            nome_exibicao="Loja", tom_de_voz="", endereco="Rua A", horarios={}, whatsapp_contato=""
        ),
        textos=("oi",),
        hoje=date(2026, 12, 3),
        agora=datetime(2026, 12, 3, 15, 0, tzinfo=UTC),
    )


FRASE_ABERTURA = (
    "O vendedor te responde quando a loja abrir, amanhã às 9h; enquanto isso eu sigo com você."
)
FRASE_SEM_HORARIO = "O vendedor te responde assim que puder; enquanto isso eu sigo com você."


def test_roda_antes_da_validacao_da_saida() -> None:
    nomes = [g.__module__.rsplit(".", 1)[-1] for g in ganchos_padrao().depois]
    assert nomes[-2:] == ["retorno", "validacao_saida"]


# --- antes: a nota com o fato ---


async def test_antes_com_frase_devolve_a_nota_com_o_fato() -> None:
    estado = EstadoAtendimento(ia_retornou=True, frase_retorno=FRASE)

    entrada = await retorno.antes(_ctx(), estado)

    assert len(entrada.notas) == 1
    nota = entrada.notas[0]
    assert "vendedor não respondeu" in nota
    assert "reassumiu" in nota
    assert FRASE in nota
    assert entrada.estado == estado  # so le: quem consome e o depois
    assert entrada.resposta_direta is None and entrada.forcar_handoff is None


async def test_antes_sem_frase_nao_devolve_nota() -> None:
    estado = EstadoAtendimento(ia_retornou=True)

    entrada = await retorno.antes(_ctx(), estado)

    assert entrada.notas == ()
    assert entrada.estado == estado


async def test_a_nota_nao_manda_o_tamanho_nem_a_pergunta() -> None:
    entrada = await retorno.antes(_ctx(), EstadoAtendimento(frase_retorno=FRASE))
    nota = entrada.notas[0].casefold()
    for proibido in ("pergunte", "termine com", "numa frase", "uma pergunta", "curta"):
        assert proibido not in nota


# --- processar: nao cola nada ---


async def test_processar_nao_cola_a_frase() -> None:
    estado = EstadoAtendimento(ia_retornou=True, frase_retorno=FRASE)

    saida = await retorno.processar(_ctx(), estado, "Claro! Qual modelo você quer?", [])

    assert saida.texto == "Claro! Qual modelo você quer?"
    assert saida.eventos == ()


async def test_processar_consome_a_frase_ate_a_t6_ligar_o_consumo_na_entrega() -> None:
    estado = EstadoAtendimento(ia_retornou=True, frase_retorno=FRASE)

    saida = await retorno.processar(_ctx(), estado, "Claro! Qual modelo você quer?", [])

    assert saida.estado is not None
    assert saida.estado.frase_retorno is None
    assert saida.estado.ia_retornou is True  # so o campo da frase e limpo


async def test_processar_resposta_vazia_continua_vazia() -> None:
    saida = await retorno.processar(_ctx(), EstadoAtendimento(frase_retorno=FRASE), "", [])
    assert saida.texto == ""


async def test_processar_sem_frase_no_estado_nao_mexe_em_nada() -> None:
    estado = EstadoAtendimento(ia_retornou=True)

    saida = await retorno.processar(_ctx(), estado, "Qual modelo?", [])

    assert saida.texto == "Qual modelo?"
    assert saida.estado is None
    assert saida.eventos == ()


# --- falta: a conferencia ---


async def _falta(texto: str, frase: str | None = FRASE) -> str | None:
    estado = replace(EstadoAtendimento(ia_retornou=True), frase_retorno=frase)
    return await retorno.falta(_ctx(), estado, texto, [])


async def test_falta_sem_horario_nem_mencao_devolve_a_nota() -> None:
    nota = await _falta("Claro! Qual modelo você quer?", FRASE_ABERTURA)
    assert nota is not None
    assert FRASE_ABERTURA in nota


async def test_falta_com_o_horario_da_frase_nao_cobra() -> None:
    assert await _falta("Oi! O vendedor volta amanhã às 9h. Qual modelo?", FRASE_ABERTURA) is None


async def test_falta_reconhece_o_horario_em_outras_grafias() -> None:
    assert await _falta("A loja abre às 9 horas. Qual modelo?", FRASE_ABERTURA) is None
    assert await _falta("A loja abre 9:00. Qual modelo?", FRASE_ABERTURA) is None
    assert await _falta("A loja abre às 09h. Qual modelo?", FRASE_ABERTURA) is None


async def test_falta_horario_com_minutos_exige_os_minutos() -> None:
    frase = (
        "O vendedor te responde quando a loja abrir, hoje às 9h30; enquanto isso eu sigo com você."
    )
    assert await _falta("Ele volta às 9h30. Qual modelo?", frase) is None
    assert await _falta("Ele volta às 9:30. Qual modelo?", frase) is None
    assert await _falta("Ele volta às 9h. Qual modelo?", frase) is not None


async def test_falta_outro_horario_nao_vale() -> None:
    assert await _falta("A loja fecha às 18h. Qual modelo?", FRASE_ABERTURA) is not None


async def test_falta_com_mencao_de_que_segue_o_atendimento_nao_cobra() -> None:
    for texto in (
        "O vendedor demorou, mas eu sigo com você. Qual modelo?",
        "Enquanto ele não volta, continuo te atendendo. Qual modelo?",
        "Reassumi o atendimento! Qual modelo?",
        "Seguimos por aqui, então. Qual modelo?",
        "Voltei para te ajudar. Qual modelo?",
    ):
        assert await _falta(texto) is None, texto


async def test_falta_frase_sem_horario_so_a_mencao_vale() -> None:
    assert await _falta("Claro! Qual modelo você quer?", FRASE_SEM_HORARIO) is not None
    assert await _falta("Sigo com você. Qual modelo?", FRASE_SEM_HORARIO) is None


async def test_falta_frase_do_vendedor_ocupado_pede_a_mencao() -> None:
    assert await _falta("Claro! Qual modelo você quer?", FRASE) is not None
    assert await _falta("O vendedor está ocupado, eu sigo com você. Qual modelo?", FRASE) is None


async def test_falta_sem_frase_no_estado_nao_cobra() -> None:
    assert await _falta("Claro! Qual modelo você quer?", None) is None


async def test_a_nota_da_falta_nao_manda_tamanho() -> None:
    nota = await _falta("Claro! Qual modelo você quer?")
    assert nota is not None
    for proibido in ("pergunte", "termine com", "numa frase", "uma pergunta"):
        assert proibido not in nota.casefold()
