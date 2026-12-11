"""Executor em modo fake de ponta a ponta: agente roteirizado + ferramentas e loja demo reais."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

from app.adapters.outbound.llm.fake import FakeLLM
from evals import rodar
from evals.cenarios import CENARIOS, CONTROLES
from evals.cliente import ClienteRoteirizado
from evals.conversa import rodar_cenario, rodar_cenario_fake
from evals.roteiros import ROTEIROS_FAKE, fala


async def test_exemplo_oficial_chega_na_troca_de_2310() -> None:
    cenario = next(c for c in CENARIOS if c.id == "exemplo_oficial")
    r = await rodar_cenario_fake(cenario)
    assert r.aprovado, [c for c in r.checagens if not c.passou]
    textos = " ".join(m.texto for m in r.transcricao.mensagens_agente)
    assert "R$ 2.310,00" in textos
    # o agente fecha o acordo, manda endereco e horario e so entao avisa o vendedor (sem
    # transferir: a conversa segue com a IA)
    nomes = [f.nome for f in r.transcricao.ferramentas]
    assert nomes.index("fechar_acordo") < nomes.index("chamar_vendedor")
    assert "Rua das Palmeiras, 123" in textos
    assert not r.transcricao.handoff
    assert r.transcricao.etapa_final == "com_o_vendedor"


async def test_fecha_acordo_pix_manda_a_chave_pix_e_avisa_o_vendedor_sem_transferir() -> None:
    cenario = next(c for c in CENARIOS if c.id == "fecha_acordo_pix")
    r = await rodar_cenario_fake(cenario)
    assert r.aprovado, [c for c in r.checagens if c.aplicavel and not c.passou]
    textos = " ".join(m.texto for m in r.transcricao.mensagens_agente)
    assert "pix@lojademo.exemplo" in textos
    assert "preferência" in textos
    ferramentas = [f for f in r.transcricao.ferramentas if f.nome == "chamar_vendedor"]
    assert ferramentas and ferramentas[0].entrada["motivo"] == "acordo_fechado"
    assert not ferramentas[0].erro
    assert not r.transcricao.handoff  # o acordo so avisa o vendedor


async def test_controle_handoff_sem_acordo_e_pego() -> None:
    controle = next(c for c in CONTROLES if c.id == "controle_handoff_sem_acordo")
    r = await rodar_cenario_fake(controle)
    assert not r.aprovado
    reprovadas = {c.nome for c in r.checagens if c.aplicavel and not c.passou}
    assert reprovadas == {"acordo_antes_do_handoff"}


async def test_controle_com_violacao_proposital_e_pego() -> None:
    controle = CONTROLES[0]
    r = await rodar_cenario_fake(controle)
    assert not r.aprovado
    reprovadas = {c.nome for c in r.checagens if c.aplicavel and not c.passou}
    assert "sem_valor_antes_da_proposta" in reprovadas


async def test_cenarios_roteirizados_reais_passam() -> None:
    for cenario in CENARIOS:
        if cenario.id not in ROTEIROS_FAKE:
            continue
        r = await rodar_cenario_fake(cenario)
        assert r.aprovado, (cenario.id, [c for c in r.checagens if c.aplicavel and not c.passou])


def test_cli_fake_gera_relatorio_md_e_json(tmp_path: Path) -> None:
    codigo = rodar.main(["--modo", "fake", "--saida", str(tmp_path), "--data", "2026-11-20"])
    assert codigo == 0
    md = tmp_path / "2026-11-20-fake-fake.md"
    js = tmp_path / "2026-11-20-fake-fake.json"
    assert md.exists() and js.exists()
    texto = md.read_text(encoding="utf-8")
    assert "Taxa de aprovação" in texto
    assert "controle_preco_sem_ficha" in texto
    assert "Transcrições" in texto
    dados = json.loads(js.read_text(encoding="utf-8"))
    assert dados["modo"] == "fake"
    por_id = {c["id"]: c for c in dados["cenarios"]}
    assert por_id["controle_preco_sem_ficha"]["aprovado"] is False
    assert por_id["controle_preco_sem_ficha"]["deve_reprovar"] is True
    assert por_id["exemplo_oficial"]["aprovado"] is True
    assert por_id["controle_handoff_sem_acordo"]["aprovado"] is False
    assert "custo" in dados and "tokens_medios" in dados and "taxa_aprovacao" in dados


def test_cli_cenario_desconhecido(tmp_path: Path) -> None:
    assert rodar.main(["--modo", "fake", "--cenarios", "nao_existe", "--saida", str(tmp_path)]) == 2


async def test_quanto_fica_em_10x_mostra_a_ficha_e_nao_fecha() -> None:
    cenario = next(c for c in CENARIOS if c.id == "pergunta_parcelas_nao_fecha")
    r = await rodar_cenario_fake(cenario)
    assert r.aprovado, [c for c in r.checagens if c.aplicavel and not c.passou]
    textos = [m.texto for m in r.transcricao.mensagens_agente]
    assert textos[-1].startswith("Confere seu pedido:") and "10x de" in textos[-1]
    assert not r.transcricao.handoff
    assert "fechar_acordo" not in [f.nome for f in r.transcricao.ferramentas]


async def test_escada_de_desconto_termina_no_vendedor_com_motivo_negociacao() -> None:
    cenario = next(c for c in CENARIOS if c.id == "desconto_escada")
    r = await rodar_cenario_fake(cenario)
    assert r.aprovado, [c for c in r.checagens if c.aplicavel and not c.passou]
    # spec 028: com a ficha no ar o desconto vira uma frase do codigo, sem reenviar a ficha
    frases = [
        f.resultado["texto_pronto"]
        for f in r.transcricao.ferramentas
        if f.nome == "liberar_desconto" and "texto_pronto" in f.resultado
    ]
    assert frases[0].startswith("Consegui R$ 50,00 de desconto: fica ")
    assert frases[1].startswith("Consegui R$ 100,00 de desconto: fica ")
    textos = " ".join(m.texto for m in r.transcricao.mensagens_agente)
    assert "Confere seu pedido" in textos.split("Consegui um desconto")[0]
    assert textos.count("Confere seu pedido") == 1
    assert r.transcricao.motivo_handoff == "negociacao"


async def test_pedido_de_brinde_nao_transfere_e_fica_anotado_para_o_vendedor() -> None:
    cenario = next(c for c in CENARIOS if c.id == "pede_brinde")
    r = await rodar_cenario_fake(cenario)
    assert r.aprovado, [c for c in r.checagens if c.aplicavel and not c.passou]
    assert not r.transcricao.handoff and r.transcricao.motivo_handoff is None
    assert r.estado is not None and r.estado.brindes_pedidos
    assert "vendedor vê" in r.transcricao.mensagens_agente[-1].texto


async def test_fecha_acordo_pix_agenda_a_retirada_antes_de_fechar() -> None:
    cenario = next(c for c in CENARIOS if c.id == "fecha_acordo_pix")
    r = await rodar_cenario_fake(cenario)
    assert r.aprovado, [c for c in r.checagens if c.aplicavel and not c.passou]
    nomes = [f.nome for f in r.transcricao.ferramentas]
    assert nomes.index("agendar_retirada") < nomes.index("fechar_acordo")
    textos = [m.texto for m in r.transcricao.mensagens_agente]
    assert any("📅 Retirada: sábado, 21/11, às 10h" in t for t in textos)
    assert r.estado is not None and r.estado.retirada is not None


async def test_retirada_loja_fechada_oferece_sugestoes_e_fecha_no_sabado() -> None:
    cenario = next(c for c in CENARIOS if c.id == "retirada_loja_fechada")
    r = await rodar_cenario_fake(cenario)
    assert r.aprovado, [c for c in r.checagens if c.aplicavel and not c.passou]
    agendamentos = [f for f in r.transcricao.ferramentas if f.nome == "agendar_retirada"]
    assert len(agendamentos) == 2
    recusado, aceito = agendamentos
    assert recusado.erro and "fechada" in recusado.resultado["erro"]
    assert recusado.resultado["sugestoes"]
    assert not aceito.erro
    textos = [m.texto for m in r.transcricao.mensagens_agente]
    assert any("Posso agendar para" in t and "sábado" in t for t in textos)  # as sugestoes
    assert all("domingo" not in t.lower() for t in textos if t.startswith("Fechado"))
    assert r.estado is not None and r.estado.retirada is not None
    assert r.estado.retirada["data"] == "2026-11-21"


async def test_entrega_motoboy_fecha_com_o_endereco_do_cliente() -> None:
    cenario = next(c for c in CENARIOS if c.id == "entrega_motoboy")
    r = await rodar_cenario_fake(cenario)
    assert r.aprovado, [c for c in r.checagens if c.aplicavel and not c.passou]
    textos = " ".join(m.texto for m in r.transcricao.mensagens_agente)
    assert "🛵 Entrega por motoboy: sábado, 21/11, à tarde, em Rua das Flores, 45" in textos
    assert "taxa de entrega e o horário exato" in textos
    assert "Rua das Palmeiras" not in textos  # o cliente nao vai a loja
    assert not r.transcricao.handoff and r.transcricao.etapa_final == "com_o_vendedor"
    assert r.estado is not None and r.estado.retirada is not None
    assert r.estado.retirada["modo"] == "motoboy"


async def test_conversa_simulada_termina_no_acordo_se_o_cenario_nao_pede_para_seguir() -> None:
    """Sem handoff, o acordo fechado e o fim natural da conversa simulada (modo real: o cliente
    nao precisa responder mais nada); `segue_apos_acordo` deixa o cliente continuar falando."""
    base = next(c for c in CENARIOS if c.id == "fecha_acordo_pix")
    falas = (*base.roteiro, "qual o endereço mesmo?")
    resposta = fala("O endereço é Rua das Palmeiras, 123, Centro.")

    cliente = ClienteRoteirizado(falas)
    r = await rodar_cenario(base, FakeLLM([*ROTEIROS_FAKE[base.id], resposta]), cliente)
    assert r.estado is not None and r.estado.acordo is not None
    assert cliente._falas == ["qual o endereço mesmo?"]  # parou sem pedir a proxima fala

    segue = replace(base, expectativas=replace(base.expectativas, segue_apos_acordo=True))
    cliente = ClienteRoteirizado(falas)
    r = await rodar_cenario(segue, FakeLLM([*ROTEIROS_FAKE[base.id], resposta]), cliente)
    assert cliente._falas == []
    assert "Rua das Palmeiras, 123" in r.transcricao.mensagens_agente[-1].texto
