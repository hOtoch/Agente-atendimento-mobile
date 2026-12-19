# Tech-spec 063 — Conversas modelo no prompt da IA

- **Status:** aprovado em 2026-12-18
- **PRD:** [prd.md](prd.md)
- **Formato:** tarefa com subtarefas (EQ-479)
- **Branch:** `task/063-conversas-modelo`

## Resumo da solução
Três partes independentes, na mesma onda:
- **T1 (prompt):** cola as 5 conversas modelo de [exemplos.md](exemplos.md) no fim do `sistema_base.md` e ajusta duas regras de estilo ("lacrado" na fala da IA; com duas opções, frase). Na saída, a validação final passa a barrar lacuna entre colchetes.
- **T2 (cores):** com exatamente duas cores e sem a bateria pedida, o `texto_pronto` das cores vira frase ("Tem nas cores Preto e Branco."). Com três ou mais, lista como hoje.
- **T3 (decisor):** cliente sem modelo na ficha cujo passo seria o orçamento ou a marca recebe antes a pergunta do uso, em qualquer ritmo. O passo original fica adiado para o turno seguinte.

Nenhuma regra de negócio muda: preço, troca, desconto e fechamento continuam nas ferramentas.

## Arquitetura
| Camada | O que entra | Arquivos |
|---|---|---|
| domain | `juntar_em_frase` (T2); regra do cliente sem modelo no `decidir` (T3) | `backend/app/domain/cores.py`, `backend/app/domain/proximo_passo.py` |
| application | lacuna na `validar_saida` (T1); cores em frase no `consultar_estoque` e no `consultar_preco` (T2) | `backend/app/application/agente/texto_resposta.py`, `backend/app/application/agente/ferramentas/{estoque,preco}.py` |
| agente / prompt | conversas modelo e as duas regras de estilo (T1) | `backend/app/application/agente/templates/sistema_base.md` |

## Contratos
Nenhum contrato é compartilhado entre as três partes. Os que cada uma cria:

```python
# T2 — backend/app/domain/cores.py
def juntar_em_frase(opcoes: Sequence[str]) -> str:
    """'Preto e Branco'; 'Preto, Azul e Rosa'; uma opção sai como está; vazio = ''."""

# T3 — backend/app/domain/proximo_passo.py (privada)
def _uso_antes(s: SituacaoTurno, candidato: Candidato) -> bool:
    """O cliente ainda não sabe o aparelho: candidato ORCAMENTO ou MARCA de origem diferente de
    'estoque', ficha sem modelo (`s.ficha.interesse.modelo is None`), uso não dito
    (`s.ficha.uso` vazio) e não perguntado (`not s.uso_perguntado`)."""

# T1 — backend/app/application/agente/texto_resposta.py
# validar_saida ganha a correção "lacuna": frase com `[...]` (1 a 40 caracteres, sem quebra de linha)
# é apagada como as outras (`_apagar_frases`); evento `saida_corrigida` com tipo "lacuna".
```

**Regra nova do `decidir` (T3).** Entra depois das regras 1 (parada) e 2 (valor do concorrente) e antes da regra 3 (último candidato):

```
ultimo = s.candidatos[-1] (se houver)
se _uso_antes(s, ultimo): Objetivo(Passo.USO, adiado=ultimo)
```

O `_fechar_objetivo` já marca `uso_perguntado` quando o objetivo final é `USO`. No turno seguinte, o adiado (orçamento ou marca) volta pela regra 6 ou vem de novo da ferramenta pela regra 3. O uso dito pelo cliente vai para a ficha pelo `recomendar_aparelho(uso=...)` (`com_orcamento_e_uso`).

| Situação | Hoje | Com a T3 |
|---|---|---|
| "um iPhone", sem modelo (`so_marca`, ORCAMENTO) | orçamento | uso; orçamento adiado |
| `recomendar_aparelho` sem orçamento (ORCAMENTO, origem `recomendacao`) | orçamento | uso; orçamento adiado |
| `recomendar_aparelho` com marca ambígua ou sem estoque da marca (MARCA) | marca | uso; marca adiada |
| modelo fora do estoque sem equivalente (ORCAMENTO, origem `estoque`) | orçamento | orçamento (o cliente sabia o modelo) |
| modelo na ficha | etapas do aparelho | etapas do aparelho |
| uso na ficha ou já perguntado | orçamento ou marca | orçamento ou marca |
| ritmo consultivo, modelo escolhido | uso antes do preço (`deve_perguntar_uso`) | igual |

**Cores em frase (T2).** Só no `texto_pronto` de cores, sem a bateria pedida:

| Caso | Duas cores | Três ou mais |
|---|---|---|
| `_etapa_cores` normal | `Tem nas cores Titânio preto e Titânio branco.` | lista de hoje (`formatar_lista_cores`) |
| `_etapa_cores` com `nao_tem` | `Não temos Rosa nessa versão, mas temos nas cores Preto e Branco.` | `Não temos Rosa nessa versão, mas temos:` + lista |
| `_etapa_cores` só seminovo | `Dessa capacidade tenho só o seminovo.` + a frase acima | o prefixo + lista |
| `_etapa_cores` com a bateria pedida | lista com a bateria por cor (como hoje) | igual |
| `preco._pedir_cor` com cor inexistente | `Não temos Rosa nessa versão, mas temos nas cores Preto e Branco.` + a frase do valor | lista de hoje |
| `preco._pedir_cor` sem cor inexistente | `Tem nas cores Preto e Branco.` + a frase do valor | lista de hoje |
| `preco._pedir_cor` no 2º pedido do valor | a frase de hoje ("Entendo que você quer o valor, ...") + `Tem nas cores Preto e Branco.` | a frase de hoje + "São essas:" + lista |
| `_etapa_cores` com a bateria pedida e nenhuma cor com o dado | lista + "A bateria dos seminovos é confirmada pelo vendedor na loja." | igual |

**Prompt (T1).** No `sistema_base.md`:
- fim do arquivo: o bloco de [exemplos.md](exemplos.md), como está;
- "Como conversar", regra das opções: com duas opções, a IA fala numa frase; com três ou mais, lista em tópicos (no máximo 3 para capacidades e modelos; as cores saem todas, no `texto_pronto`);
- "Como conversar", nova linha: na fala dela, aparelho novo é "lacrado" ("o 15 Pro Max lacrado"); os textos do sistema seguem como vieram;
- regra da voz de vendedora: o exemplo vira "Vou deixar anotado o iPhone 17 preto, lacrado".

Nada disso entra na mensagem de estado nem no bloco da loja: o prefixo continua igual para todas as lojas e cacheável.

## Dados e migrations
Nenhuma migration nem coluna. O tipo `lacuna` do evento `saida_corrigida` é só um valor novo do campo `tipo`. A correção da avaliação local (2026-12-19) criou a chave de estado `oferta_unica` (`{sku, rodada}`, com padrão: o estado antigo é lido igual): o `consultar_estoque` grava a opção única oferecida e, numa rodada seguinte, com a mesma opção e uma fala de aceite curta (`parece_aceite`, que passou a contar "serve"), confirma o sku em vez de oferecer de novo.

## Critério de aceite → teste
| Critério (PRD) | Teste | Tipo |
|---|---|---|
| Prompt com as 5 conversas, jeito de conduzir, lacunas e objetivo em cada fala | `tests/unit/agente/test_prompt_conversas_modelo.py` (o bloco de `exemplos.md` está no prefixo; nenhum `R$` com dígito; toda fala "Você:" vem depois de uma linha com "objetivo") | unit |
| Prompt orienta "lacrado" e duas opções numa frase | `tests/unit/agente/test_prompt_conversas_modelo.py`, `tests/unit/agente/test_prompt_voz_de_vendedora.py` | unit |
| Só a marca, sem uso → passo uso, orçamento adiado | `tests/unit/domain/test_proximo_passo_uso_antes.py` | unit |
| Indicação sem marca → uso antes da marca | `tests/unit/domain/test_proximo_passo_uso_antes.py` | unit |
| Modelo dito → sem uso (ritmo direto); modelo fora do estoque → orçamento | `tests/unit/domain/test_proximo_passo_uso_antes.py` | unit |
| Uso dito ou perguntado → não repete | `tests/unit/domain/test_proximo_passo_uso_antes.py`; laço em `tests/unit/application/agente/test_processar_objetivo.py` | unit |
| Duas cores em frase; três ou mais em lista; bateria pedida em lista | `tests/unit/domain/test_cores.py`; `tests/unit/agente/ferramentas/test_cores_em_frase.py` | unit |
| Lacuna barrada na saída | `tests/unit/agente/test_texto_resposta_lacuna.py` (e a ficha e o fechamento da loja demo passam intactos) | unit |
| Eval de passo fake verde | `uv run python -m evals.passo --modo fake`; caso novo `so_marca_pergunta_uso` (T3) | eval fake |
| Dono refaz as 5 conversas no simulador | avaliação local antes do merge | manual |

## Plano de tarefas
| T | Título | Onda | Depende de | Arquivos (posse) | Jira |
|---|---|---|---|---|---|
| T1 | Conversas modelo no prompt e lacuna barrada na saída | 1 | — | `backend/app/application/agente/templates/sistema_base.md`, `backend/app/application/agente/texto_resposta.py`, `backend/tests/unit/agente/test_prompt_conversas_modelo.py`, `backend/tests/unit/agente/test_prompt_metodo.py`, `backend/tests/unit/agente/test_prompt_voz_de_vendedora.py`, `backend/tests/unit/agente/test_texto_resposta_lacuna.py`, `backend/tests/unit/agente/snapshots/sistema_loja_demo*.txt` | EQ-488 |
| T2 | Duas cores numa frase | 1 | — | `backend/app/domain/cores.py`, `backend/app/application/agente/ferramentas/estoque.py`, `backend/app/application/agente/ferramentas/preco.py`, `backend/tests/unit/domain/test_cores.py`, `backend/tests/unit/agente/ferramentas/test_cores_em_frase.py`, os testes de estoque e preço que esperam a lista de duas cores | EQ-489 |
| T3 | Uso antes do orçamento para quem não sabe o aparelho | 1 | — | `backend/app/domain/proximo_passo.py`, `backend/tests/unit/domain/test_proximo_passo_uso_antes.py`, `backend/tests/unit/application/agente/test_processar_objetivo.py`, `backend/evals/passo/casos/` (o caso novo e os de só a marca que mudarem) | EQ-490 |

**Arquivos compartilhados e dono por onda:** `pyproject.toml`/`uv.lock`: nenhum · migrations: nenhuma · `openapi.json` + cliente TS: nenhum · snapshots do prompt: T1 · casos do eval de passo: T3.

## Riscos e decisões
- **A IA copia frases dos exemplos.** → exemplos variados, marcados como "não copie as frases"; o eval de passo real roda no deploy (CD, a conversa muda) e só avisa se reprovar.
- **A IA aprende um nome de atendente.** → a abertura nos exemplos é `[abertura do sistema]`, sem o nome "Bia" do documento de revisão.
- **O exemplo manda um passo e o objetivo outro.** → cada fala traz o objetivo que a IA seguia, e o texto diz que vale o objetivo da mensagem de estado.
- **A IA escreve a lacuna literal.** → a validação final apaga a frase com `[...]` e registra `saida_corrigida` tipo `lacuna`. Antes de ligar, a T1 confere que a ficha de confirmação e a mensagem de fechamento não usam colchetes.
- **Teto de tamanho do prompt.** O `test_prompt_metodo.py` tem hoje 228 caracteres de folga (21.462 de 21.690). A T1 soma `EXTRA_063_EXEMPLOS_CARACTERES = 6300` e `EXTRA_063_EXEMPLOS_PALAVRAS = 1050`, como as specs anteriores. Custo: ~1,3 mil tokens no prefixo cacheado, US$ 0,005 a 0,01 a mais por conversa no Sonnet 5.5 (leitura de cache US$ 0,10/M, ~30 chamadas por conversa, mais a escrita do cache).
- **Frase proibida no prompt.** `test_prompt_sem_ordem_de_tamanho.py` busca por substring: "uma pergunta só" pega também "numa pergunta só". O texto da T1 não usa essa expressão (o bloco de exemplos já foi conferido).
- **Casos do eval de só a marca mudam de passo.** O passo esperado passa de orçamento para uso. A T3 ajusta esses casos e acrescenta `so_marca_pergunta_uso` (crítico, origem `apontamento:2026-12-18`, revisão do dono). Na implementação só o `real_2026_12_18_lista_de_modelos_t3` mudava: o histórico dele já perguntava o uso, então ganhou `uso_perguntado: true` no estado e segue esperando o orçamento.
- **Decisão: "lacrado" só na fala da IA.** Motivo: os textos do código saem na EQ-480; mexer neles agora trocaria a ficha e o fechamento duas vezes.
- **Decisão: frase só nas cores.** Motivo: as condições já saem em frase, as capacidades são escritas pela IA (orientada pelo prompt) e a recomendação, com motivo e preço por item, segue em lista.

## Fora do escopo técnico
- Cortar regras do `sistema_base.md`.
- "Lacrado" no `rotulo` das opções, na ficha e no fechamento.
- Mudar o objetivo do turno para intenção (EQ-481), fora o caso do cliente sem modelo.
- Mudar o campo "expressões" do perfil de atendimento.

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-18 | Rascunho inicial |
| 2026-12-18 | T2 (EQ-489): duas linhas na tabela das cores, decididas na implementação (2º pedido do valor em frase; bateria pedida sem dado segue em lista, como a regra da bateria) |
| 2026-12-19 | Avaliação local do dono: o "pode ser" à opção única repetia a oferta. Chave de estado `oferta_unica` e aceite curto confirmando a opção no `consultar_estoque` (teste `test_estoque_opcao_unica_aceite.py`) |
