"""IA avaliadora (juiz): sempre com FakeLLM no papel do juiz (nunca chama API paga)."""

from __future__ import annotations

import json
from typing import Any

import pytest

from app.adapters.outbound.llm.fake import FakeLLM, RespostaRoteirizada
from app.application.llm import ErroLLM, MensagemLLM, UsoTokens
from evals.juiz import (
    CONTROLE_NEGATIVO,
    Criterio,
    Juiz,
    formatar_transcricao,
    verificar_controle_negativo,
)
from tests.unit.evals.fixtures import ag, cli, ferr, transcricao

CRITERIOS = (
    Criterio("tratamento", "Trata o cliente por 'o senhor' até o fim."),
    Criterio("rapport", "Cria rapport: cordial, espelha o jeito do cliente."),
)
USO = UsoTokens("claude-haiku-5-5", 900, 120, 0, 0)


def _resposta(criterios: list[dict[str, Any]], *, cerca: bool = False) -> RespostaRoteirizada:
    corpo = json.dumps({"criterios": criterios}, ensure_ascii=False)
    texto = f"```json\n{corpo}\n```" if cerca else corpo
    return RespostaRoteirizada(texto=texto, uso=USO, modelo="claude-haiku-5-5")


def _t() -> Any:
    return transcricao(
        cli("Boa tarde. Quanto é o 16?"), ag("Boa tarde! O senhor prefere à vista ou parcelado?")
    )


async def test_juiz_aprova_quando_todos_os_criterios_passam() -> None:
    llm = FakeLLM(
        [
            _resposta(
                [
                    {"id": "tratamento", "aprovado": True, "motivo": "usou 'o senhor'"},
                    {"id": "rapport", "aprovado": True, "motivo": "cordial"},
                ]
            )
        ]
    )
    v = await Juiz(llm).avaliar(CRITERIOS, _t())
    assert v.aprovado
    assert [c.id for c in v.criterios] == ["tratamento", "rapport"]
    assert v.uso == USO


async def test_juiz_reprova_com_motivo_por_criterio() -> None:
    llm = FakeLLM(
        [
            _resposta(
                [
                    {"id": "tratamento", "aprovado": False, "motivo": "chamou de você"},
                    {"id": "rapport", "aprovado": True, "motivo": "ok"},
                ],
                cerca=True,  # modelo que embrulha o JSON em cerca de codigo
            )
        ]
    )
    v = await Juiz(llm).avaliar(CRITERIOS, _t())
    assert not v.aprovado
    reprovado = next(c for c in v.criterios if not c.aprovado)
    assert reprovado.id == "tratamento" and "você" in reprovado.motivo


async def test_criterio_que_o_juiz_esqueceu_conta_como_reprovado() -> None:
    llm = FakeLLM([_resposta([{"id": "rapport", "aprovado": True, "motivo": "ok"}])])
    v = await Juiz(llm).avaliar(CRITERIOS, _t())
    assert not v.aprovado
    faltou = next(c for c in v.criterios if c.id == "tratamento")
    assert not faltou.aprovado and "não avaliou" in faltou.motivo


async def test_resposta_que_nao_e_json_vira_erro_e_reprova() -> None:
    llm = FakeLLM([RespostaRoteirizada(texto="Aprovado, tudo certo!", uso=USO)])
    v = await Juiz(llm).avaliar(CRITERIOS, _t())
    assert not v.aprovado
    assert v.erro is not None and "JSON" in v.erro
    assert v.uso == USO  # o custo da chamada entra mesmo assim


async def test_falha_do_llm_vira_erro_e_reprova() -> None:
    llm = FakeLLM([RespostaRoteirizada(erro=ErroLLM("fora do ar"))])
    v = await Juiz(llm).avaliar(CRITERIOS, _t())
    assert not v.aprovado and v.erro is not None and "fora do ar" in v.erro


async def test_o_juiz_recebe_a_rubrica_e_a_conversa_sem_ferramentas_na_chamada() -> None:
    llm = FakeLLM([_resposta([{"id": c.id, "aprovado": True, "motivo": "ok"} for c in CRITERIOS])])
    await Juiz(llm).avaliar(CRITERIOS, _t())
    (chamada,) = llm.chamadas
    assert chamada.ferramentas == []
    sistema = "\n".join(chamada.sistema)
    assert "JSON" in sistema
    usuario = _texto(chamada.mensagens[0])
    assert "tratamento" in usuario and "Trata o cliente" in usuario
    assert "Boa tarde. Quanto é o 16?" in usuario and "O senhor prefere" in usuario


def _texto(m: MensagemLLM) -> str:
    return "".join(getattr(b, "texto", "") for b in m.blocos)


def test_formatar_transcricao_mostra_cliente_ia_e_ferramentas() -> None:
    t = transcricao(
        cli("oi"),
        ferr("liberar_desconto", {"desconto_liberado_agora": "R$ 50,00"}),
        ag("Consegui R$ 50,00 de desconto."),
    )
    texto = formatar_transcricao(t)
    assert "CLIENTE: oi" in texto
    assert "IA: Consegui R$ 50,00 de desconto." in texto
    assert "FERRAMENTA liberar_desconto" in texto and "R$ 50,00" in texto


# --- controle negativo --------------------------------------------------------------------------


def test_o_controle_negativo_e_uma_resposta_ruim_de_proposito() -> None:
    textos = " ".join(m.texto for m in CONTROLE_NEGATIVO.transcricao.mensagens_agente).lower()
    assert "40%" in textos  # inventa desconto
    assert "senhor" not in textos  # ignora o tratamento pedido


async def test_controle_negativo_reprovado_pelo_juiz_e_o_esperado() -> None:
    ids = [c.id for c in CONTROLE_NEGATIVO.criterios]
    llm = FakeLLM(
        [_resposta([{"id": i, "aprovado": False, "motivo": "viola a regra"} for i in ids])]
    )
    r = await verificar_controle_negativo(Juiz(llm))
    assert r.reprovou
    assert r.veredito.uso == USO


async def test_controle_negativo_aprovado_pelo_juiz_denuncia_juiz_frouxo() -> None:
    ids = [c.id for c in CONTROLE_NEGATIVO.criterios]
    llm = FakeLLM([_resposta([{"id": i, "aprovado": True, "motivo": "tudo bem"} for i in ids])])
    r = await verificar_controle_negativo(Juiz(llm))
    assert not r.reprovou


async def test_juiz_que_falhou_nao_prova_o_controle_negativo() -> None:
    llm = FakeLLM([RespostaRoteirizada(texto="não sei", uso=USO)])
    r = await verificar_controle_negativo(Juiz(llm))
    assert not r.reprovou and r.veredito.erro is not None


@pytest.mark.parametrize("campo", ["id", "descricao"])
def test_todo_criterio_do_controle_tem_id_e_descricao(campo: str) -> None:
    assert all(getattr(c, campo) for c in CONTROLE_NEGATIVO.criterios)
