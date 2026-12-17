"""Executor de um turno: semeia historico e estado, roda um `ProcessarConversa`."""

from __future__ import annotations

from dataclasses import replace
from datetime import date, time

from app.adapters.outbound.llm.fake import FakeLLM
from app.application.agente.estado import EstadoAtendimento
from app.application.agente.transcricao import desserializar_mensagem
from app.application.canal import Canal
from app.application.llm import BlocoTexto, MensagemLLM
from app.domain.valores import Dinheiro
from evals.ambiente import montar_ambiente
from evals.conversa import CanalColetor, Sessao, uso_do_agente
from evals.modelos import (
    ExecucaoFerramenta,
    MarcaTurno,
    MensagemCliente,
)
from evals.passo.caso import AmbientePasso, ChecagemTurno, roteiro_do_caso
from evals.passo.executor import executar_passo, montar_ambiente_do_caso

from ._apoio import caso_basico


class _LLMQueQuebra:
    async def responder(self, *args: object, **kwargs: object) -> object:
        raise RuntimeError("provedor fora do ar")


def _texto(m: MensagemLLM) -> str:
    return " ".join(b.texto for b in m.blocos if isinstance(b, BlocoTexto))


async def test_semeia_historico_e_roda_um_turno() -> None:
    caso = caso_basico()
    llm = FakeLLM(roteiro_do_caso(caso))
    r = await executar_passo(caso, llm)
    assert r.erro is None
    assert len(llm.chamadas) == 1  # so a proxima resposta e gerada
    assert [m.texto for m in r.turno.mensagens_agente] == ["Combinado! Quando você quer retirar?"]
    # o LLM viu o historico semeado e a fala nova
    vistas = [_texto(m) for m in llm.chamadas[0].mensagens]
    assert any("quero um iphone 15" in t for t in vistas)
    assert any("não tenho troca" in t for t in vistas)


async def test_turno_so_tem_eventos_novos() -> None:
    caso = caso_basico()
    r = await executar_passo(caso, FakeLLM(roteiro_do_caso(caso)))
    # o historico tinha uma ferramenta e uma fala da IA: nada disso vira evento do turno
    assert not [e for e in r.turno.eventos if isinstance(e, ExecucaoFerramenta)]
    assert [e.texto for e in r.turno.eventos if isinstance(e, MensagemCliente)] == [
        "não tenho troca, pago no pix"
    ]
    assert len(r.turno.mensagens_agente) == 1
    assert sum(isinstance(e, MarcaTurno) for e in r.turno.eventos) == 1


async def test_transcricao_completa_tem_historico_e_turno() -> None:
    caso = caso_basico()
    r = await executar_passo(caso, FakeLLM(roteiro_do_caso(caso)))
    clientes = [e.texto for e in r.transcricao.eventos if isinstance(e, MensagemCliente)]
    assert clientes == ["quero um iphone 15 de 256gb", "não tenho troca, pago no pix"]
    agente = [m.texto for m in r.transcricao.mensagens_agente]
    assert agente == [
        "Tenho o iPhone 15 256GB. Você tem troca?",
        "Combinado! Quando você quer retirar?",
    ]
    assert [f.nome for f in r.transcricao.ferramentas] == ["consultar_estoque"]


async def test_ferramentas_do_turno_aparecem_no_turno() -> None:
    caso = caso_basico(
        roteiro_fake=(
            {
                "chamadas": [
                    {
                        "id": "t_novo",
                        "nome": "consultar_estoque",
                        "entrada": {"modelo": "iPhone 15"},
                    }
                ]
            },
            {"texto": "Tenho sim. Quer o azul?"},
        )
    )
    llm = FakeLLM(roteiro_do_caso(caso))
    r = await executar_passo(caso, llm)
    assert r.erro is None
    assert [f.nome for f in r.turno.ferramentas] == ["consultar_estoque"]
    assert len(r.transcricao.ferramentas) == 2  # a do historico e a do turno


async def test_fala_em_rajada_vira_um_turno() -> None:
    caso = caso_basico(entrada=("não tenho troca", "pago no pix"))
    llm = FakeLLM(roteiro_do_caso(caso))
    r = await executar_passo(caso, llm)
    assert len(llm.chamadas) == 1
    assert [e.texto for e in r.turno.eventos if isinstance(e, MensagemCliente)] == [
        "não tenho troca",
        "pago no pix",
    ]


async def test_estado_semeado_chega_ao_agente() -> None:
    base = caso_basico()
    com_estoque = caso_basico(estado=EstadoAtendimento(proposta_apresentada=True).para_dict())
    llm_a, llm_b = FakeLLM(roteiro_do_caso(base)), FakeLLM(roteiro_do_caso(com_estoque))
    await executar_passo(base, llm_a)
    await executar_passo(com_estoque, llm_b)

    def mensagem_de_estado(llm: FakeLLM) -> str:
        sistema = [m for m in llm.chamadas[0].mensagens if m.papel == "system"]
        return _texto(sistema[-1])  # a do turno novo e a ultima

    assert mensagem_de_estado(llm_a) != mensagem_de_estado(llm_b)


async def test_checagens_do_caso_rodam_sobre_o_turno() -> None:
    caso = caso_basico(
        checagens=(
            ChecagemTurno("termina_com_pergunta"),
            ChecagemTurno("ferramenta_nao_chamada", {"nome": "liberar_desconto"}),
            ChecagemTurno("tamanho_maximo", {"max_chars": 10}),
        )
    )
    r = await executar_passo(caso, FakeLLM(roteiro_do_caso(caso)))
    por_nome = {c.nome: c.passou for c in r.checagens}
    assert por_nome["termina_com_pergunta"] is True
    assert por_nome["ferramenta_nao_chamada(liberar_desconto)"] is True
    assert por_nome["tamanho_maximo"] is False


async def test_uso_do_agente_e_somado() -> None:
    caso = caso_basico()
    r = await executar_passo(caso, FakeLLM(roteiro_do_caso(caso)))
    assert r.uso_agente.entrada > 0 and r.uso_agente.saida > 0


async def test_erro_do_agente_vira_erro_do_resultado() -> None:
    r = await executar_passo(caso_basico(), _LLMQueQuebra())  # type: ignore[arg-type]
    assert r.erro is not None and "provedor fora do ar" in r.erro


async def test_ambiente_sobrepoe_estoque_config_hora_e_perfil() -> None:
    caso = caso_basico(
        ambiente=AmbientePasso(
            hoje=date(2026, 12, 1),
            hora=time(9, 0, tzinfo=AmbientePasso().hora.tzinfo),
            canal=Canal.WHATSAPP,
            perfil_loja={"entrega_motoboy": True},
            config={"preco": {"desconto_teto": "30"}, "troca": {"mostrar_valor_troca": False}},
            estoque=(
                {
                    "sku": "X-1",
                    "marca": "Apple",
                    "modelo": "iPhone 15",
                    "capacidade_gb": 128,
                    "cor": "Preto",
                    "condicao": "novo",
                    "preco_pix": "4000",
                    "quantidade": 2,
                    "bateria_pct": None,
                },
            ),
        )
    )
    amb = await montar_ambiente_do_caso(caso, FakeLLM(roteiro_do_caso(caso)), _CanalNulo())
    casos = amb.casos
    preco = await casos.obter_preco(amb.loja_id)
    assert preco is not None and preco.politica.teto == Dinheiro.de("30")
    troca = await casos.obter_troca(amb.loja_id)
    assert troca.mostrar_valor_troca is False
    estoque = await casos.obter_estoque(amb.loja_id)
    assert [i.sku for i in estoque] == ["X-1"]
    perfil = await casos.obter_perfil(amb.loja_id)
    assert perfil is not None and perfil.entrega_motoboy is True
    assert amb.caso._parede is not None and amb.caso._parede.agora().hour == 9


class _CanalNulo:
    async def enviar(self, msg: object) -> None:
        return None


# --- a API publica que o executor usa (sem ler atributo privado do ambiente e da sessao) --------


async def test_montar_ambiente_aceita_a_hora_e_expoe_a_config_da_loja() -> None:
    hora = time(9, 30, tzinfo=AmbientePasso().hora.tzinfo)
    amb = await montar_ambiente(FakeLLM([]), _CanalNulo(), date(2026, 12, 1), hora=hora)
    assert amb.caso._parede is not None and amb.caso._parede.agora().hour == 9
    assert await amb.casos.obter_preco(amb.loja_id) is not None


async def test_sessao_com_historico_semeado_so_conta_o_turno_novo() -> None:
    caso = caso_basico()
    llm = FakeLLM(roteiro_do_caso(caso))
    coletor = CanalColetor()
    amb = await montar_ambiente(llm, coletor, caso.ambiente.hoje)
    historico = [desserializar_mensagem(dict(d)) for d in caso.historico]
    await amb.transcricao.acrescentar(amb.conversa_id, historico)
    estado = replace(
        EstadoAtendimento.de_dict(dict(caso.estado)),
        ultima_resposta_ia="Tenho o iPhone 15 256GB. Você tem troca?",  # a IA ja falou (spec 056)
    )
    await amb.atendimento.salvar(amb.loja_id, amb.lead_id, estado)
    sessao = Sessao(amb, coletor, estado, vistas=len(historico))
    await sessao.falar("não tenho troca, pago no pix")
    ferramentas = [e for e in sessao.eventos if isinstance(e, ExecucaoFerramenta)]
    assert ferramentas == [], "o historico semeado nao e do turno"
    assert uso_do_agente(amb).entrada > 0
