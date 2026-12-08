"""Invariante da rodada: toda mensagem do cliente gera resposta ou aviso de transferencia."""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, date, datetime
from typing import Any
from uuid import uuid4

from app.adapters.outbound.llm.fake import FakeLLM, RespostaRoteirizada
from app.application.agente.estado import EstadoAtendimento
from app.application.agente.ferramentas import CatalogoFerramentas
from app.application.agente.turno.invariante import (
    MENSAGEM_PADRAO,
    aviso_de_handoff,
    garantir,
    motivo_sem_resposta,
)
from app.application.agente.turno.pedido_atendente import processar as pedido_atendente
from app.application.agente.turno.tipos import ContextoTurno, ResumoRodada
from app.application.config.modelos import PerfilLoja
from app.application.llm import MensagemLLM, RespostaLLM
from tests.unit.application.agente.apoio_processar import (
    Cenario,
    chamada,
    criar_cenario,
    texto,
)

RESUMO_DO_HANDOFF = texto("Cliente pediu para falar com uma pessoa.")


def _eventos(c: Cenario, tipo: str) -> list[dict[str, Any]]:
    return [e.payload for e in c.eventos.registrados if e.tipo == tipo]


def _chamar_vendedor(motivo: str) -> RespostaRoteirizada:
    return RespostaRoteirizada(chamadas=[chamada("t1", "chamar_vendedor", {"motivo": motivo})])


def _brinde() -> RespostaRoteirizada:
    return RespostaRoteirizada(
        chamadas=[
            chamada(
                "t1",
                "liberar_desconto",
                {"pedido": "brinde_ou_beneficio", "motivo": "quer uma capinha"},
            )
        ]
    )


# --- transferencia sempre avisada -----------------------------------------------------------


async def test_texto_vazio_depois_de_chamar_vendedor_manda_o_aviso_fixo() -> None:
    c = await criar_cenario([_chamar_vendedor("pedido_do_cliente"), texto(""), RESUMO_DO_HANDOFF])
    await c.turno("preciso de um atendente")

    assert c.canal.textos == [aviso_de_handoff("pedido_do_cliente")]
    assert "vendedor" in c.canal.textos[0].lower()
    assert c.painel_repo.leads[c.lead_id].dono == "vendedor"
    (evento,) = _eventos(c, "sem_resposta")
    assert evento["motivo"] == "handoff_sem_texto"
    assert evento["handoff"] == "pedido_do_cliente"


async def test_brinde_nao_transfere_e_a_ia_responde() -> None:
    c = await criar_cenario(
        [_brinde(), texto("O brinde o vendedor vê na hora de fechar 🙂 Algo mais?")]
    )
    await c.turno("e se você me der uma capinha de brinde?")

    assert c.canal.textos == ["O brinde o vendedor vê na hora de fechar 🙂 Algo mais?"]
    estado = await c.atendimento.obter(c.loja_id, c.lead_id)
    assert not estado.handoff_solicitado and estado.brindes_pedidos == ("quer uma capinha",)
    assert c.painel_repo.leads[c.lead_id].dono == "ia"


async def test_texto_do_modelo_que_ja_avisa_nao_ganha_um_segundo_aviso() -> None:
    c = await criar_cenario(
        [
            _chamar_vendedor("pedido_do_cliente"),
            texto("Vou chamar um vendedor da loja para continuar com você 🙂"),
            RESUMO_DO_HANDOFF,
        ]
    )
    await c.turno("quero falar com o gerente")

    assert c.canal.textos == ["Vou chamar um vendedor da loja para continuar com você 🙂"]
    assert _eventos(c, "sem_resposta") == []


async def test_texto_do_modelo_que_nao_avisa_ganha_o_aviso_fixo_depois() -> None:
    c = await criar_cenario(
        [
            _chamar_vendedor("pedido_do_cliente"),
            texto("O iPhone 15 custa R$ 4.299."),
            RESUMO_DO_HANDOFF,
        ]
    )
    await c.turno("quero falar com um atendente")

    assert c.canal.textos == ["O iPhone 15 custa R$ 4.299.", aviso_de_handoff("pedido_do_cliente")]
    assert _eventos(c, "sem_resposta")[0]["motivo"] == "handoff_sem_aviso"


async def test_falha_do_llm_ja_avisa_e_nao_duplica() -> None:
    c = await criar_cenario([])  # roteiro vazio: o FakeLLM levanta ErroLLM
    await c.turno("oi")

    assert len(c.canal.textos) == 1
    assert "especialista" in c.canal.textos[0]
    assert _eventos(c, "sem_resposta") == []


# --- mensagem padrao ------------------------------------------------------------------------


async def test_texto_vazio_sem_transferencia_manda_a_mensagem_padrao() -> None:
    c = await criar_cenario([texto("")])
    await c.turno("oi")

    assert c.canal.textos == [MENSAGEM_PADRAO]
    (evento,) = _eventos(c, "sem_resposta")
    assert evento["motivo"] == "texto_vazio"
    historico = await c.transcricao.listar(c.conversa_id)
    assert historico[-1].papel == "assistant"


class _LLMQueQuebra(FakeLLM):
    async def responder(self, *args: Any, **kwargs: Any) -> RespostaLLM:
        raise RuntimeError("explodiu no meio da rodada")


async def test_excecao_inesperada_na_rodada_manda_a_mensagem_padrao_sem_derrubar_o_worker() -> None:
    c = await criar_cenario([], llm_cls=_LLMQueQuebra)
    await c.turno("oi")  # nao propaga

    assert c.canal.textos == [MENSAGEM_PADRAO]
    (evento,) = _eventos(c, "sem_resposta")
    assert evento["motivo"] == "excecao"
    assert "explodiu no meio da rodada" in evento["erro"]


class _CatalogoQueQuebra(CatalogoFerramentas):
    async def executar(self, *args: Any, **kwargs: Any) -> Any:
        raise RuntimeError("ferramenta explodiu")


async def test_excecao_numa_ferramenta_sem_texto_do_modelo_manda_a_mensagem_padrao() -> None:
    ferramenta = RespostaRoteirizada(chamadas=[chamada("t1", "consultar_estoque", {})])
    c = await criar_cenario([ferramenta, texto("")], catalogo=_CatalogoQueQuebra())
    await c.turno("tem iphone 16?")

    assert c.canal.textos == [MENSAGEM_PADRAO]
    assert _eventos(c, "sem_resposta")[0]["motivo"] == "texto_vazio"
    assert "ferramenta_erro" in c.tipos_de_evento()


async def test_rodada_normal_nao_gera_segunda_mensagem_nem_evento() -> None:
    c = await criar_cenario([texto("Oi! Qual iPhone você procura?")])
    await c.turno("oi")

    assert c.canal.textos == ["Oi! Qual iPhone você procura?"]
    assert _eventos(c, "sem_resposta") == []


async def test_resposta_descartada_continua_sem_garantia() -> None:
    def chega_mensagem(_: list[MensagemLLM]) -> RespostaRoteirizada:
        c.cliente_diz("e outra coisa")
        return texto("resposta velha")

    c = await criar_cenario([chega_mensagem, texto("Resposta nova?")])
    await c.turno("oi")

    assert c.canal.textos == []  # descartada: a proxima rodada responde
    assert _eventos(c, "sem_resposta") == []
    await c.caso(c.conversa_id)
    assert c.canal.textos == ["Resposta nova?"]


# --- a funcao pura da garantia ---------------------------------------------------------------

_CTX = ContextoTurno(
    loja_id=uuid4(),
    lead_id=uuid4(),
    conversa_id=uuid4(),
    perfil=PerfilLoja("Loja", "simpático", "", {}, ""),
    textos=("oi",),
    hoje=date(2026, 11, 30),
    agora=datetime(2026, 11, 30, 12, 0, tzinfo=UTC),
)


def _resumo(**campos: Any) -> ResumoRodada:
    base: dict[str, Any] = {
        "entradas": ("oi",),
        "estado_antes": EstadoAtendimento(),
        "estado_depois": EstadoAtendimento(),
        "ferramentas": (),
        "chamadas_llm": (),
        "texto_final": None,
        "saidas_enviadas": 0,
        "handoff_solicitado": False,
        "motivo_handoff": None,
        "eventos": (),
        "erro": None,
    }
    base.update(campos)
    return ResumoRodada(**base)


async def test_garantia_nao_age_quando_a_rodada_respondeu() -> None:
    resumo = _resumo(texto_final="Oi!", saidas_enviadas=1)
    assert await garantir(_CTX, resumo) is None


async def test_garantia_responde_quando_nada_saiu() -> None:
    assert await garantir(_CTX, _resumo()) == MENSAGEM_PADRAO


async def test_garantia_avisa_a_transferencia_pelo_motivo() -> None:
    resumo = _resumo(handoff_solicitado=True, motivo_handoff="negociacao")
    assert await garantir(_CTX, resumo) == aviso_de_handoff("negociacao")


def test_motivo_sem_resposta_por_caso() -> None:
    assert motivo_sem_resposta(_resumo(erro="RuntimeError: x")) == "excecao"
    assert motivo_sem_resposta(_resumo()) == "texto_vazio"
    sem_texto = _resumo(handoff_solicitado=True, motivo_handoff="x")
    assert motivo_sem_resposta(sem_texto) == "handoff_sem_texto"
    sem_aviso = _resumo(handoff_solicitado=True, motivo_handoff="x", texto_final="Custa R$ 10.")
    assert motivo_sem_resposta(sem_aviso) == "handoff_sem_aviso"


def test_aviso_fixo_por_motivo_de_handoff() -> None:
    motivos = ("pedido_do_cliente", "acordo_fechado", "falha_llm", "negociacao", "outra coisa")
    avisos = {aviso_de_handoff(m) for m in motivos}
    assert len(avisos) == 5  # um texto para cada categoria de motivo
    assert all("vendedor" in a.lower() for a in avisos)
    assert "desconto" not in aviso_de_handoff("negociacao").lower()


# --- pedido de pessoa detectado pelo codigo ---------------------------------------------------


async def test_pedido_de_pessoa_detectado_forca_o_handoff_com_aviso() -> None:
    c = await criar_cenario(
        [
            texto("Claro! Vou chamar um vendedor da loja para falar com você 🙂"),
            RESUMO_DO_HANDOFF,
        ]
    )
    await c.turno("prefiro falar com uma pessoa")

    assert c.canal.textos == ["Claro! Vou chamar um vendedor da loja para falar com você 🙂"]
    estado = await c.atendimento.obter(c.loja_id, c.lead_id)
    assert estado.handoff_solicitado and estado.motivo_handoff == "pedido_do_cliente"
    assert c.painel_repo.leads[c.lead_id].dono == "vendedor"
    assert _eventos(c, "handoff")[0]["motivo"] == "pedido_do_cliente"
    resumo = await c.handoff.resumo_do_lead(c.loja_id, c.lead_id)
    assert resumo is not None and resumo.motivo == "O cliente pediu para falar com uma pessoa."


async def test_pedido_de_pessoa_com_modelo_ignorando_manda_o_aviso_fixo() -> None:
    c = await criar_cenario([texto("O iPhone 15 custa R$ 4.299."), RESUMO_DO_HANDOFF])
    await c.turno("quero falar com atendente")

    assert c.canal.textos == [
        "O iPhone 15 custa R$ 4.299.",
        aviso_de_handoff("pedido_do_cliente"),
    ]


async def test_pedido_de_pessoa_quando_o_modelo_ja_chamou_o_vendedor_nao_duplica() -> None:
    c = await criar_cenario(
        [
            _chamar_vendedor("cliente pediu atendente"),
            texto("Vou chamar um vendedor da loja agora mesmo."),
            RESUMO_DO_HANDOFF,
        ]
    )
    await c.turno("quero falar com atendente")

    assert c.canal.textos == ["Vou chamar um vendedor da loja agora mesmo."]
    assert len(_eventos(c, "handoff")) == 1


async def test_mensagem_comum_nao_forca_handoff() -> None:
    c = await criar_cenario([texto("Qual iPhone você procura?")])
    await c.turno("sou pessoa jurídica, tem nota?")

    estado = await c.atendimento.obter(c.loja_id, c.lead_id)
    assert not estado.handoff_solicitado
    assert c.canal.textos == ["Qual iPhone você procura?"]


async def test_processador_de_pedido_so_olha_as_mensagens_do_turno() -> None:
    quieto = await pedido_atendente(_CTX, EstadoAtendimento())
    assert quieto.forcar_handoff is None

    pedido = await pedido_atendente(
        replace(_CTX, textos=("oi", "tem alguém aí?")), EstadoAtendimento()
    )
    assert pedido.forcar_handoff == "pedido_do_cliente"

    ja = await pedido_atendente(
        replace(_CTX, textos=("humano",)), EstadoAtendimento(handoff_solicitado=True)
    )
    assert ja.forcar_handoff is None  # ja chamou o vendedor nesta conversa
