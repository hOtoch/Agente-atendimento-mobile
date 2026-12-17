# Tech-spec 054 — O código para de reescrever a resposta da IA

- **Status:** aprovado em 2026-12-17
- **PRD:** [prd.md](prd.md)
- **Formato:** tarefa com subtarefas ([EQ-408](https://otochpower.atlassian.net/browse/EQ-408))
- **Branch:** `task/054-codigo-nao-reescreve`

## Resumo da solução
Os ganchos de saída que hoje colam, cortam ou trocam o texto da IA passam a usar o mesmo desenho da 052: um fato para a IA, uma conferência (verificador) que pede **uma** reescrita, e um registro quando a reescrita não resolve.

As exceções são duas, ambas aprovadas no PRD:
- **Valores de dinheiro.** A rede mínima acrescenta só a frase do valor, antes da pergunta da IA.
- **Ameaça sem desconto.** O código passa a conversa ao vendedor, com o aviso fixo de handoff que já existe.

Também entram o alinhamento do prompt fixo (EQ-396) e o ajuste da contagem de perguntas emendadas (EQ-397).

## Arquitetura
| Camada | O que entra | Arquivos |
|---|---|---|
| domain | Contagem de perguntas emendadas mais estreita (EQ-397). Uma função pura que insere uma frase antes da última pergunta do texto, sem mexer no resto. | `domain/perguntas_resposta.py`, `domain/texto_inserir.py` (novo) ou dentro de `perguntas_resposta.py` |
| application (turno) | Os ganchos de saída deixam de mexer no texto: preço e cor mais barata usam a rede mínima; a ameaça faz handoff; troca presumida, repetição e retorno viram verificador (`falta`) mais fato. Um evento genérico para a conferência que não resolveu. | `turno/preco_pedido.py`, `turno/cor_mais_barata.py`, `turno/ameaca.py`, `turno/troca_presumida.py`, `turno/repeticao.py`, `turno/retorno.py`, `turno/__init__.py`, `processar_conversa.py` |
| agente / prompt | `sistema_base.md` alinhado ao código, sem ordens de tamanho (EQ-396). | `templates/sistema_base.md` |
| adapters / infra / frontend | nada | — |

## Contratos
Criados nas tarefas da onda 1 e ligados no turno pela T6 (onda 2). Até lá, as funções `processar`/`depois` existentes continuam com o mesmo nome e assinatura, só deixando de mexer no texto, para o `turno/__init__.py` não quebrar no meio do caminho.

```python
# domain (T1)
def inserir_antes_da_pergunta(texto: str, frase: str) -> str:
    """A frase entra antes da ÚLTIMA frase com pergunta de verdade do texto; sem pergunta, no fim.
    O resto do texto fica igual (mesma ordem, mesmas frases)."""

# verificadores novos (mesma assinatura dos atuais: (ctx, estado, texto, resultados) -> str | None)
troca_presumida.falta   # T3
repeticao.falta         # T3: pergunta repetida (assunto ignorado) e frase com valor repetida
retorno.falta           # T4

# entrada nova (mesma assinatura dos ganchos `antes`)
retorno.antes           # T4: a nota (fato) com a frase de retorno, enquanto estado.frase_retorno existir
```
- **Evento novo (T6):** `conferencia_nao_cumprida`, com `{"faltas": ["troca_presumida" | "pergunta_repetida" | "valor_repetido" | "retorno" | ...]}`. É gravado quando o texto que sai ainda falha algum verificador, seja porque a reescrita foi tentada e não resolveu, seja porque não havia volta para reescrever. O `objetivo_nao_cumprido` da 052 continua como está.
- **Estado:** nenhum campo novo. `frase_retorno` continua no estado. Hoje ela é consumida no gancho de saída; agora é consumida quando a resposta é entregue, depois da checagem de descarte.

## Dados e migrations
Não há migration.

## Critério de aceite → teste
| Critério (PRD) | Teste | Tipo |
|---|---|---|
| Preço sem valor depois da reescrita: só a frase do valor entra, antes da pergunta, e as frases da IA ficam todas | `tests/unit/agente/turno/test_preco_pedido.py` (rede mínima); `tests/unit/application/agente/test_processar_preco_pedido.py` | unit |
| Cor mais barata: só a frase da oferta entra | `tests/unit/agente/turno/test_cor_mais_barata.py` | unit |
| Ameaça sem desconto depois da reescrita: handoff (motivo negociação), aviso fixo, sem contraproposta do código | `tests/unit/agente/turno/test_ameaca.py`; teste de turno inteiro confirmando que o vendedor foi chamado | unit |
| Troca presumida, pergunta repetida e valor repetido: reescrita; se falhar, sem corte e com evento | `tests/unit/agente/turno/test_troca_presumida.py`, `test_repeticao.py`; `tests/unit/application/agente/test_processar_conferencia.py` (novo, T6) | unit |
| Retorno: sem colagem; fato no estado; conferência | `tests/unit/agente/turno/test_retorno.py`; turno inteiro na T6 | unit |
| Prompt sem retornos antigos nem ordens de tamanho; teto de tamanho | `tests/unit/agente/test_prompt_metodo.py` (teto) e uma varredura nova do `sistema_base.md` | unit |
| EQ-397: as frases de exemplo contam 1; a de 2026-12-17 conta 2 | `tests/unit/domain/test_perguntas_resposta.py` | unit |
| Eval real sem piora crítica | rodada na `main` (base) e na branch, pelo orquestrador (OK do dono no PRD) | eval real |
| Bateria rápida e eval fake verdes; nenhum gancho de saída corta ou cola fora da rede mínima e da `validacao_saida` | CI; `tests/unit/agente/test_saida_sem_reescrita.py` (novo, T6: varredura dos ganchos `depois`) | unit / eval fake |

## Plano de tarefas
| T | Título | Onda | Depende de | Arquivos (posse) | Jira |
|---|---|---|---|---|---|
| T1 | Rede mínima dos valores (preço, estimativa, cor mais barata) e contagem de perguntas (EQ-397) | 1 | — | `domain/perguntas_resposta.py` (e o `inserir_antes_da_pergunta`, ali ou num arquivo novo do domínio), `turno/preco_pedido.py`, `turno/cor_mais_barata.py`, e os testes deles | [EQ-409](https://otochpower.atlassian.net/browse/EQ-409) |
| T2 | Ameaça sem desconto passa ao vendedor | 1 | — | `turno/ameaca.py` e os testes dele | [EQ-410](https://otochpower.atlassian.net/browse/EQ-410) |
| T3 | Troca presumida e repetição: conferência no lugar do corte | 1 | — | `turno/troca_presumida.py`, `turno/repeticao.py`, `domain/repeticao.py` (se precisar), e os testes deles | [EQ-411](https://otochpower.atlassian.net/browse/EQ-411) |
| T4 | Frase de retorno como fato, com conferência | 1 | — | `turno/retorno.py`, `application/retorno_ia.py` (só se precisar da frase), e os testes deles | [EQ-412](https://otochpower.atlassian.net/browse/EQ-412) |
| T5 | Prompt fixo alinhado ao código (EQ-396) | 1 | — | `templates/sistema_base.md`, `tests/unit/agente/test_prompt_metodo.py` e uma varredura nova do prompt | [EQ-413](https://otochpower.atlassian.net/browse/EQ-413) |
| T6 | Ligar no turno, evento da conferência, varredura dos ganchos de saída e eval | 2 | T1–T5 | `turno/__init__.py`, `processar_conversa.py`, testes de turno inteiro, `tests/unit/agente/test_saida_sem_reescrita.py`, `backend/evals/passo/casos/` (só `roteiro_fake` que dependia de colagem/corte) | [EQ-414](https://otochpower.atlassian.net/browse/EQ-414) |

Caminhos de `turno/` e `templates/` relativos a `backend/app/application/agente/`; `domain/` é `backend/app/domain/`.

**Arquivos compartilhados e dono por onda:** não há migration, `pyproject.toml`, `openapi.json` nem cliente TS. `turno/__init__.py` e `processar_conversa.py` ficam só com a T6.

**Testes que quebram por mudança de outra tarefa:** na onda 1, os testes de turno inteiro (em `tests/unit/application/agente/`) que dependem de colagem ou corte podem quebrar. Quem mudou o comportamento ajusta os testes que testam o próprio módulo; os de turno inteiro que sobrarem ficam com a T6 e com o orquestrador na integração.

## Riscos e decisões
- **A IA pode deixar de cumprir o que o código garantia** (troca presumida, repetição, retorno). É a troca aprovada no PRD: a conferência pede reescrita, e o evento `conferencia_nao_cumprida` mostra a taxa no Raio-X.
- **Ameaça → handoff.**
  - **Decisão:** o código não escreve mais a contraproposta. Se a IA não chamar a ferramenta nem depois da reescrita, o texto da rodada vira o aviso fixo de passagem (`aviso_de_handoff(MOTIVO_NEGOCIACAO)`), como já acontece hoje quando não há degrau.
  - **Motivo:** isso é uma mensagem fixa de handoff, não texto que se passa pela IA. A T2 confere que o vendedor é chamado de verdade.
- **Rede mínima dos valores.**
  - **Decisão:** a frase do valor entra antes da última pergunta da IA, e nenhuma outra frase sai ou muda de lugar.
  - **Motivo:** o preço pedido é regra de negócio (o preço sai quando pedido). A forma é da IA.
- **Conferência do retorno.**
  - **Decisão:** ela procura o horário da loja ou uma menção de que a IA segue o atendimento. É uma heurística, documentada no teste.
  - **Riscos:** a IA dizer de outro jeito e a conferência não reconhecer, o que gera uma reescrita a mais (custo).
- **Eval.** O orquestrador roda o eval real na `main` (já com a 052) antes da onda 1 e de novo na branch depois da onda 2.

### Desvios aceitos na execução (2026-12-17)
- **T1:** com pergunta da IA, a frase acrescentada é o `texto_pronto` sem a pergunta dele; preço e estimativa entram juntos numa chamada só. O gancho não remove mais um valor em R$ escrito pela IA nem a frase que cita o aparelho.
- **T2:** o estado de handoff vem só de `handoff_solicitado` e `motivo_handoff`; o campo `negociacao` deixa de ser preenchido nesse caminho.
- **T3:** `repeticao.falta` junta as duas faltas numa nota só; o `processar` da troca presumida saiu na T6.
- **T6:**
  - `retorno.antes` entra antes do `repeticao.antes`;
  - os ids do evento `conferencia_nao_cumprida` são os nomes dos módulos dos verificadores (`troca_presumida`, `repeticao`, `retorno`, `desconto_pedido`);
  - o evento ignora `objetivo`/`uma_pergunta`, que já gravam `objetivo_nao_cumprido`, e os verificadores cujo texto o código reparou (`preco_pedido`, `cor_mais_barata`, `ameaca`).
- **Depois do eval real:** com `opcoes` no detalhe, a pergunta-modelo do `HORARIO_RETIRADA` passa a ser "Qual dessas opções fica melhor para você?".

## Fora do escopo técnico
- `validacao_saida`, `invariante`, `midia_nao_suportada`, a resposta direta do cartão e `falha_consulta` (o aviso fixo da consulta que falhou duas vezes).
- EQ-398, EQ-399, EQ-400 e EQ-407.

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-17 | Rascunho inicial |
| 2026-12-17 | Implementada (EQ-409 a EQ-414); desvios aceitos registrados; PR aberto |
