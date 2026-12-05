"""`CasosTestePerfil`: o que o job do worker executa (teste automatico, decisao e varredura).

`TestadorPerfil` falso: nenhuma chamada paga.
"""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal
from uuid import UUID, uuid4

from app.application.perfil_atendimento.casos_de_uso import ATRASO_REPETICAO_S
from app.application.perfil_atendimento.memoria import (
    TestadorPerfilFalso,
)
from app.application.perfil_atendimento.portas import ErroTeste
from app.domain.perfil_atendimento import (
    MOTIVO_POR_CASO,
    TETO_TESTE_US,
    PerfilAtendimento,
    SituacaoPerfil,
    motivo_para_o_dono,
)
from tests.unit.application.perfil_atendimento.apoio import AGORA, RESPOSTAS, Ambiente, resultado


async def _enviada(amb: Ambiente) -> UUID:
    return (await amb.dono.enviar_versao(amb.loja, RESPOSTAS)).id


async def _situacao(amb: Ambiente, versao_id: UUID) -> SituacaoPerfil:
    v = await amb.repo.obter(versao_id)
    assert v is not None
    return v.situacao


async def test_aprovado_substitui_o_anterior() -> None:
    amb = Ambiente()
    anterior = await amb.criar(SituacaoPerfil.APROVADO, aprovado_em=AGORA - timedelta(days=1))
    versao_id = await _enviada(amb)
    aplicada = await amb.teste.testar(versao_id)
    assert aplicada is not None
    assert aplicada.situacao is SituacaoPerfil.APROVADO
    assert aplicada.aprovado_em == AGORA and aplicada.decidido_em == AGORA
    assert await _situacao(amb, anterior.id) is SituacaoPerfil.SUBSTITUIDO
    estado = await amb.dono.estado(amb.loja)
    assert estado.vigente is not None and estado.vigente.id == versao_id
    assert estado.em_andamento is None


async def test_chama_o_testador_com_o_perfil_e_o_teto() -> None:
    amb = Ambiente()
    await amb.teste.testar(await _enviada(amb))
    ((perfil, teto),) = amb.testador.chamadas
    assert perfil == PerfilAtendimento(respostas=RESPOSTAS)
    assert teto == TETO_TESTE_US == Decimal("0.70")


async def test_grava_detalhes_do_teste() -> None:
    amb = Ambiente()
    r = resultado(custo="0.37")
    amb.testador = TestadorPerfilFalso(r)
    versao_id = await _enviada(amb)
    await amb.teste.testar(versao_id)
    v = await amb.repo.obter(versao_id)
    assert v is not None and v.teste == r.detalhes
    assert v.teste is not None and v.teste["custo_us"] == "0.37"


async def test_quebrado_recusa_com_motivo() -> None:
    amb = Ambiente()
    anterior = await amb.criar(SituacaoPerfil.APROVADO, aprovado_em=AGORA - timedelta(days=1))
    amb.testador = TestadorPerfilFalso(resultado(("desconto_degraus",)))
    versao_id = await _enviada(amb)
    aplicada = await amb.teste.testar(versao_id)
    assert aplicada is not None
    assert aplicada.situacao is SituacaoPerfil.RECUSADO
    assert aplicada.motivo_recusa == motivo_para_o_dono(["desconto_degraus"])
    assert aplicada.motivo_recusa == MOTIVO_POR_CASO["desconto_degraus"]
    assert aplicada.conta_no_limite is True
    # a aprovada anterior continua valendo
    assert await _situacao(amb, anterior.id) is SituacaoPerfil.APROVADO
    estado = await amb.dono.estado(amb.loja)
    assert estado.vigente is not None and estado.vigente.id == anterior.id
    assert estado.em_andamento is not None and estado.em_andamento.id == versao_id


async def test_erro_repete_uma_vez_e_vai_para_equipe() -> None:
    amb = Ambiente()
    amb.testador = TestadorPerfilFalso(ErroTeste("LLM fora do ar"))
    versao_id = await _enviada(amb)

    primeira = await amb.teste.testar(versao_id)
    assert primeira is not None
    assert primeira.situacao is SituacaoPerfil.EM_TESTE and primeira.tentativas_teste == 1
    repeticao = amb.fila.enfileirados[-1]
    assert (repeticao.versao_id, repeticao.atraso_s, repeticao.tentativa) == (
        versao_id,
        ATRASO_REPETICAO_S,
        1,
    )
    assert ATRASO_REPETICAO_S == 300

    segunda = await amb.teste.testar(versao_id)
    assert segunda is not None
    assert segunda.situacao is SituacaoPerfil.EM_REVISAO
    assert segunda.conta_no_limite is False
    assert len(amb.fila.enfileirados) == 2  # nada mais foi enfileirado
    assert [(loja, v.id) for loja, v in await amb.equipe.listar_em_revisao()] == [
        (amb.loja, versao_id)
    ]


async def test_incompleto_ou_controle_falho_e_falha_nossa() -> None:
    for r in (resultado(completo=False), resultado(controle_ok=False)):
        amb = Ambiente()
        amb.testador = TestadorPerfilFalso(r)
        versao_id = await _enviada(amb)
        primeira = await amb.teste.testar(versao_id)
        assert primeira is not None and primeira.situacao is SituacaoPerfil.EM_TESTE
        assert primeira.tentativas_teste == 1 and primeira.teste == r.detalhes
        segunda = await amb.teste.testar(versao_id)
        assert segunda is not None and segunda.situacao is SituacaoPerfil.EM_REVISAO


async def test_falha_nossa_nao_conta_no_limite_do_dono() -> None:
    amb = Ambiente()
    amb.testador = TestadorPerfilFalso(ErroTeste("x"))
    versao_id = await _enviada(amb)
    await amb.teste.testar(versao_id)
    await amb.teste.testar(versao_id)
    v = await amb.repo.obter(versao_id)
    assert v is not None and v.conta_no_limite is False
    for _ in range(3):  # o dono ainda pode mandar os 3 do dia
        await amb.dono.enviar_versao(amb.loja, RESPOSTAS)


async def test_reenvio_no_meio_descarta() -> None:
    """O dono reenviou enquanto o teste rodava: o resultado da versao velha e descartado."""
    amb = Ambiente()
    versao_id = await _enviada(amb)

    class _ReenviaNoMeio(TestadorPerfilFalso):
        async def testar(self, perfil: PerfilAtendimento, teto_us: Decimal):  # type: ignore[no-untyped-def]
            await amb.dono.enviar_versao(amb.loja, RESPOSTAS)
            return await super().testar(perfil, teto_us)

    amb.testador = _ReenviaNoMeio(resultado())
    enfileirados = len(amb.fila.enfileirados)
    assert await amb.teste.testar(versao_id) is None
    assert await _situacao(amb, versao_id) is SituacaoPerfil.SUBSTITUIDO
    estado = await amb.dono.estado(amb.loja)
    assert estado.vigente is None  # nada foi aprovado
    assert len(amb.fila.enfileirados) == enfileirados + 1  # so o do reenvio


async def test_versao_que_nao_esta_em_teste_sai_sem_gastar() -> None:
    amb = Ambiente()
    for situacao in (
        SituacaoPerfil.SUBSTITUIDO,
        SituacaoPerfil.APROVADO,
        SituacaoPerfil.RECUSADO,
        SituacaoPerfil.EM_REVISAO,
    ):
        v = await amb.criar(situacao)
        assert await amb.teste.testar(v.id) is None
    assert await amb.teste.testar(uuid4()) is None
    assert amb.testador.chamadas == []


async def test_aplicar_so_com_a_loja_travada() -> None:
    amb = Ambiente()
    chamadas: list[str] = []
    original = amb.repo.travar_loja

    async def travar(loja_id: UUID) -> None:
        chamadas.append("travar_loja")
        await original(loja_id)

    amb.repo.travar_loja = travar  # type: ignore[method-assign]
    versao_id = await _enviada(amb)
    chamadas.clear()
    await amb.teste.testar(versao_id)
    assert chamadas == ["travar_loja"]


# --- varredura ----------------------------------------------------------------------------------


async def test_varredura_de_teste_parado() -> None:
    amb = Ambiente()
    versao_id = await _enviada(amb)

    amb.relogio.avancar(39 * 60)
    assert await amb.teste.varrer(amb.relogio.agora()) == []  # ainda nao passou de 40 min
    assert len(amb.fila.enfileirados) == 1

    amb.relogio.avancar(2 * 60)  # 41 min
    (tratada,) = await amb.teste.varrer(amb.relogio.agora())
    assert tratada.situacao is SituacaoPerfil.EM_TESTE and tratada.tentativas_teste == 1
    repeticao = amb.fila.enfileirados[-1]
    assert (repeticao.versao_id, repeticao.atraso_s, repeticao.tentativa) == (versao_id, 0, 1)
    assert amb.testador.chamadas == []  # a varredura nao gasta

    # a repeticao tambem parou: agora vai para a equipe
    amb.relogio.avancar(41 * 60)
    (segunda,) = await amb.teste.varrer(amb.relogio.agora())
    assert segunda.situacao is SituacaoPerfil.EM_REVISAO and segunda.conta_no_limite is False
    assert len(amb.fila.enfileirados) == 2


async def test_varredura_nao_pega_a_repeticao_que_ainda_espera_na_fila() -> None:
    """A espera de 5 min da repeticao conta a partir da falha, nao da criacao da versao."""
    amb = Ambiente()
    amb.testador = TestadorPerfilFalso(ErroTeste("x"))
    versao_id = await _enviada(amb)
    amb.relogio.avancar(38 * 60)  # o 1o teste demorou e falhou aos 38 min
    await amb.teste.testar(versao_id)
    amb.relogio.avancar(4 * 60)  # 42 min desde a criacao, 4 desde a falha
    assert await amb.teste.varrer(amb.relogio.agora()) == []
    v = await amb.repo.obter(versao_id)
    assert v is not None and v.tentativas_teste == 1 and v.situacao is SituacaoPerfil.EM_TESTE


async def test_varredura_ignora_o_que_nao_esta_em_teste() -> None:
    amb = Ambiente()
    await amb.criar(SituacaoPerfil.EM_REVISAO)
    await amb.criar(SituacaoPerfil.APROVADO)
    amb.relogio.avancar(3600)
    assert await amb.teste.varrer(amb.relogio.agora()) == []


async def test_varredura_trata_varias_lojas() -> None:
    amb = Ambiente()
    outra = uuid4()
    a = await amb.dono.enviar_versao(amb.loja, RESPOSTAS)
    b = await amb.dono.enviar_versao(outra, RESPOSTAS)
    amb.relogio.avancar(41 * 60)
    tratadas = await amb.teste.varrer(amb.relogio.agora())
    assert {v.id for v in tratadas} == {a.id, b.id}


async def test_repeticao_gravada_carimba_a_ultima_tentativa() -> None:
    amb = Ambiente()
    amb.testador = TestadorPerfilFalso(ErroTeste("x"))
    versao_id = await _enviada(amb)
    amb.relogio.avancar(60)
    await amb.teste.testar(versao_id)
    v = await amb.repo.obter(versao_id)
    assert v is not None
    assert v.decidido_em == AGORA + timedelta(seconds=60)
