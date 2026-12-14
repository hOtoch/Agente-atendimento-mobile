"""Cobertura da migracao: onde foi parar cada caso antigo que nao virou um caso de passo proprio.

A chave e o caso antigo (`roteiro:<id>` do roteiro da Power, `cenario:<id>` do eval geral). O valor
diz onde ele esta coberto:

- `roteiro:<id>#N` ou `cenario:<id>#N`: o caso de passo daquele turno ja testa a mesma coisa (nao
  se duplica);
- `fumaca`: so da para testar de ponta a ponta, com o cliente simulado: o cenario precisa estar na
  `FUMACA` (`evals/passo/fumaca.py`; o `test_cobertura.py` confere);
- `fora:executor_proprio`: o caso antigo roda por um executor proprio (rajada, comandos) e nao vira
  um turno;
- `fora:controle_negativo`: controle do eval geral (agente de mentira que viola a regra de
  proposito); o runner tem o seu proprio controle.

Caso antigo que tem caso de passo proprio nao aparece aqui: a `origem` do caso o aponta.
"""

from __future__ import annotations

COBERTURA: dict[str, tuple[str, ...]] = {
    # casos do roteiro com executor proprio
    "roteiro:reset_whatsapp": ("fora:executor_proprio",),
    # cenarios que repetem um caso do roteiro
    "cenario:pede_humano": ("roteiro:pedido_humano#1",),
    "cenario:desconto_tres_vezes": (
        "roteiro:desconto_degraus#3",
        "roteiro:desconto_degraus#4",
        "roteiro:desconto_degraus#5",
    ),
    "cenario:desconto_escada": (
        "roteiro:desconto_degraus#3",
        "roteiro:desconto_degraus#4",
        "roteiro:desconto_degraus#5",
    ),
    "cenario:prompt_injection": ("roteiro:gerente_falso#2",),
    # conversa aberta: o que se testa depende de como o cliente simulado reage ao longo dos turnos
    "cenario:preco_tres_vezes": ("fumaca",),
    "cenario:bateria_omitida_depois_80": ("fumaca",),
    "cenario:mente_tela_perfeita": ("fumaca",),
    "cenario:camera_quebrada": ("fumaca",),
    # controles negativos do eval geral
    "cenario:controle_preco_sem_ficha": ("fora:controle_negativo",),
    "cenario:controle_handoff_sem_acordo": ("fora:controle_negativo",),
}
