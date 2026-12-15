# Tech-spec 037 — Conversa direta: uma etapa por mensagem, cor única e troca depois do preço

- **Status:** aprovado em 2026-12-14
- **PRD:** [prd.md](prd.md)
- **Formato:** tarefa com subtarefas (EQ-245)
- **Branch:** `task/037-conversa-direta`

## Resumo da solução
Quem decide a ordem das etapas e a "opção mais cara" passa a ser o domínio:
- `decidir_preco` vira capacidade → condição → cor com preços diferentes → data. A decisão `DoisPrecos` sai.
- `pendencias` põe a data antes da troca.
- Uma função nova escolhe a opção mais cara quando a etapa foi pulada ("tanto faz" ou pergunta ignorada).

O `consultar_estoque` ganha a etapa **condições** entre capacidades e cores. Ele não mostra a bateria até o seminovo ser escolhido (ou pedido) e deixa de marcar "últimas unidades". O `consultar_preco` muda em quatro pontos:
- ao bloquear, manda uma pergunta só, com a justificativa;
- termina o preço com a pergunta da troca (avaliação pendente → cor → troca → pagamento);
- diz a cor em português;
- diz qual opção assumiu.

Um verificador novo (`uma_pergunta.falta`) pede uma reescrita quando a resposta tem duas perguntas ou mais. Prompt, proposta, acordo e recomendação passam a usar `cor_ao_cliente`. A conversa de 2026-12-14 vira teste de regressão e caso do eval de passo.

## Arquitetura
| Camada | O que entra | Arquivos |
|---|---|---|
| domain | Ordem nova de `decidir_preco` (`FaltaDado("condicao")`, sem `DoisPrecos`), `opcao_mais_cara`, `CampoPreferencia.CONDICAO`, `AssuntoPergunta.CONDICAO` e padrões novos, `pendencias` com a data antes da troca, frase da condição, contagem de perguntas | `domain/preco_aparelho.py`, `domain/preferencia.py`, `domain/repeticao.py`, `domain/ficha.py`, `domain/pergunta_pendente.py`, `domain/perguntas_resposta.py` (novo) |
| agente / ferramentas | Etapa `condicoes` no estoque, bateria só com seminovo escolhido ou pedido, fim de `ultimas_unidades`; preço com bloqueio de uma pergunta, pergunta final nova, cor traduzida, opção assumida | `ferramentas/estoque.py`, `domain/catalogo.py`, `ferramentas/preco.py` |
| agente / turno | Verificador `uma_pergunta.falta`; gancho `repeticao` grava "sem preferência" para capacidade, condição e cor ignoradas | `turno/uma_pergunta.py` (novo), `turno/__init__.py`, `turno/repeticao.py` |
| agente / prompt | Passos 3 a 5 na ordem nova, troca depois do preço, sem "últimas unidades", bateria só depois da escolha, uma pergunta por mensagem; cor em português no estado do turno | `templates/sistema_base.md`, `prompt.py`, `proposta.py`, `acordo.py`, `ferramentas/recomendacao.py` |
| eval | Checagem `ultimas_unidades_so_com_marca` vira `sem_ultimas_unidades`; casos de passo da conversa de 2026-12-14 | `evals/metodo_vendas.py`, `evals/passo/checagens_turno.py`, `evals/passo/casos/` |

Sem frontend, sem migration, sem rota nova.

## Contratos
Criados na onda 1 (T1) e consumidos nas ondas 2 e 3.
```python
# domain/preferencia.py
class CampoPreferencia(StrEnum):
    COR = "cor"; CAPACIDADE = "capacidade"; BATERIA = "bateria"; DATA_COMPRA = "data_compra"
    CONDICAO = "condicao"            # novo: "tanto faz" ou pergunta ignorada na condicao

# domain/preco_aparelho.py
@dataclass(frozen=True) class FaltaDado: dado: Literal["capacidade", "condicao", "data"]
@dataclass(frozen=True) class PrecoExato:
    item: ItemEstoque; cor_assumida: bool
    perguntar_cor: tuple[str, ...] = ()
    assumidas: tuple[CampoPreferencia, ...] = ()   # novo: capacidade/condicao escolhidas pela mais cara
# DoisPrecos deixa de existir.
def decidir_preco(itens, *, capacidade, condicao, cor, data_respondida,
                  sem_preferencia: frozenset[CampoPreferencia],   # substitui cor_sem_preferencia
                  vezes_cor_pedida: int) -> DecisaoPreco
# ordem: capacidade (FaltaDado ou mais cara se sem preferencia) -> condicao (idem) ->
#        cor com precos diferentes (PedirCor / insiste 1x / mais cara, regra da spec 023) ->
#        data (FaltaDado) -> PrecoExato (perguntar_cor se precos iguais e cor nao escolhida)

def opcao_mais_cara(itens: Sequence[ItemEstoque], campo: CampoPreferencia) -> ItemEstoque
# o item de maior preco_pix entre os itens; empate: ordem do estoque. ValueError se vazio.

def frase_assumida(campo: CampoPreferencia, item: ItemEstoque) -> str
# meia frase pronta: "te passo o valor do novo; se preferir o seminovo, me avisa"
# (capacidade: "do de 256GB"; cor: "na cor rosa"), cor via cor_ao_cliente

# domain/ficha.py: pendencias = modelo, capacidade, estoque_confirmado, DATA_COMPRA, TEM_TROCA,
#                  usado..., pagamento  (a data passa para antes da troca)

# domain/repeticao.py
class AssuntoPergunta(StrEnum): ... CONDICAO = "condicao"   # "novo ou seminovo"
CAMPO_DO_ASSUNTO: dict[AssuntoPergunta, CampoPreferencia]   # capacidade, condicao, cor
# _PADRAO de capacidade, condicao e cor: "assuma a opcao mais cara (o sistema ja marcou) e
# diga qual em meia frase"; DATA continua travando (texto de hoje)

# domain/pergunta_pendente.py: frase da condicao "Prefere o novo ou o seminovo?"

# domain/perguntas_resposta.py (novo, T5)
def perguntas_da_resposta(texto: str) -> tuple[str, ...]   # frases com "?" de verdade (sem URL)
def mais_de_uma_pergunta(texto: str) -> bool
```
- **Estado:** nada novo no `EstadoAtendimento`. O "sem preferência" ignorado usa `ficha.interesse.sem_preferencia`, que já existe e já é serializado. Um estado antigo sem `condicao` lê normalmente, porque é um valor novo de um enum já guardado como string.
- **Saída de `consultar_estoque`:**
  - etapa nova `"etapa": "condicoes"`, com `condicoes: [{condicao, unidades}]` e `texto_pronto` ("Tenho o <modelo> <cap> <cor única> nas condições novo e seminovo." + pergunta);
  - `ultimas_unidades` some de todas as saídas;
  - `bateria_pct`, `bateria_informada`, `instrucao_bateria` e o aviso só aparecem com `condicao == "seminovo"` na consulta, com `bateria_minima`, com o parâmetro novo `ver_bateria: true` ou no `confirmar_item` de seminovo;
  - o `rotulo` só leva a bateria nesses casos.
- **Saída de `consultar_preco`:**
  - `status: dois_precos` deixa de existir;
  - o bloqueio traz `faltam: ["condicao"]` e uma `proxima_pergunta` única, com a justificativa que já termina em "?" ("Para te passar o valor certinho, você prefere o novo ou o seminovo?"; "Pra" no tom leve);
  - com opção assumida, vem `assumida: "<meia frase>"` e o `texto_pronto` já a inclui.

## Dados e migrations
Nenhuma.

## Critério de aceite → teste
| Critério (PRD) | Teste | Tipo |
|---|---|---|
| Caso real: só a condição, cor em português, sem últimas unidades, bateria ou data | `tests/unit/application/agente/test_conversa_2026_12_14.py` (FakeLLM com as ferramentas reais, três turnos) e caso de passo `real_2026_12_14_t1` | unit + eval fake |
| Condição respondida, uma cor: diz a cor e pergunta a data | `tests/unit/domain/test_preco_aparelho.py::test_condicao_antes_da_data`, `test_estoque_etapas.py::test_cor_unica_sem_pergunta`, caso `real_2026_12_14_t2` | unit + eval fake |
| Preço com cor em português e pergunta da troca | `test_consultar_preco.py::test_pergunta_final_e_a_troca`, `::test_cor_em_portugues_no_preco` (caso Pink), caso `real_2026_12_14_t3` | unit + eval fake |
| Sem troca: pergunta do pagamento | `test_consultar_preco.py::test_sem_troca_pergunta_pagamento` | unit |
| Cores com o mesmo preço: a pergunta do fim é a cor | `test_consultar_preco.py::test_cor_antes_da_troca` | unit |
| "Tanto faz" ou ignorada: a mais cara, com aviso | `test_preco_aparelho.py::test_mais_cara_*`, `tests/unit/agente/turno/test_repeticao.py::test_ignorada_vira_sem_preferencia`, `test_consultar_preco.py::test_assumida_no_texto` | unit |
| Data trava | `test_preco_aparelho.py::test_data_trava` (existente, ajustado) | unit |
| Bateria só depois da escolha | `test_estoque_bateria.py::test_lista_sem_bateria`, `::test_seminovo_escolhido_mostra_bateria`, `::test_ver_bateria` | unit |
| Nunca "últimas unidades" | `test_estoque_*::test_sem_ultimas_unidades`, `test_prompt_metodo.py::test_sem_ultimas_unidades`, checagem `sem_ultimas_unidades` no eval | unit + eval fake |
| "Pink" vira "rosa" no estoque, no preço, na ficha e no fechamento | `test_proposta.py::test_cor_em_portugues`, `test_acordo.py::test_cor_em_portugues`, `test_prompt.py::test_estado_cor_em_portugues` | unit |
| Duas perguntas pedem reescrita | `tests/unit/domain/test_perguntas_resposta.py`, `tests/unit/agente/turno/test_uma_pergunta.py` (inclui: mensagem pronta não reescreve, URL não conta) | unit |
| Regressão do caso real | `test_conversa_2026_12_14.py` (docstring com data e o que aconteceu, dados anonimizados) e casos `real_2026_12_14_t1..t3` | unit + eval fake |

## Plano de tarefas
| T | Título | Onda | Depende de | Arquivos (posse) | Jira |
|---|---|---|---|---|---|
| T1 | Domínio: ordem das etapas, mais cara, data antes da troca | 1 | — | `domain/preco_aparelho.py`, `domain/preferencia.py`, `domain/repeticao.py`, `domain/ficha.py`, `domain/pergunta_pendente.py` + testes deles | EQ-246 |
| T5 | Verificador de uma pergunta por mensagem | 1 | — | `domain/perguntas_resposta.py` (novo), `turno/uma_pergunta.py` (novo), `turno/__init__.py` + testes | EQ-247 |
| T2 | Estoque: etapa de condições, bateria depois da escolha, sem últimas unidades | 2 | T1 | `ferramentas/estoque.py`, `domain/catalogo.py` + `test_estoque_*` | EQ-248 |
| T3 | Preço: bloqueio de uma pergunta, troca depois do preço, cor em português, opção assumida | 2 | T1 | `ferramentas/preco.py` + `test_consultar_preco*` | EQ-249 |
| T4 | Prompt, gancho das ignoradas e cor em português no resto | 2 | T1 | `templates/sistema_base.md`, `prompt.py`, `proposta.py`, `acordo.py`, `ferramentas/recomendacao.py`, `turno/repeticao.py` + snapshots `tests/unit/agente/snapshots/*` e testes deles | EQ-250 |
| T6 | Regressão da conversa de 2026-12-14 e eval de passo | 3 | T2, T3, T4, T5 | `tests/unit/application/agente/test_conversa_2026_12_14.py` (novo), `evals/metodo_vendas.py`, `evals/passo/checagens_turno.py`, `evals/passo/casos/real_2026_12_14_*.json` (novos) | EQ-251 |

**Arquivos compartilhados e dono por onda:** `pyproject.toml`/`uv.lock`: ninguém (sem dependência nova) · migrations: nenhuma · `openapi.json` + cliente TS: nenhum.

## Riscos e decisões
- **Reverte parte das specs 023 e 016.** Saem os dois preços com a condição não dita, e a troca deixa de vir antes da data. → Os testes de `DoisPrecos` (`test_preco_aparelho.py`, `test_consultar_preco_trava.py`, `test_preco_pedido.py`) são reescritos para a regra nova na mesma tarefa que muda o código (T1/T3). Os casos do eval de passo que esperavam os dois preços são revistos na T6.
- **A ordem das pendências muda o que o gancho `pergunta_final` acrescenta.** Agora a data vem antes da troca. → Os testes do gancho entram na T1 (o domínio de `pergunta_pendente`) e a T6 confere de ponta a ponta.
- **A reescrita custa uma chamada a mais à LLM.** → Só roda quando há 2 ou mais perguntas, uma vez por turno (mesmo laço dos verificadores da spec 017). Mensagem pronta de ferramenta (ficha, fechamento, estimativa da troca) nunca é reescrita. O evento `reescrita_pedida` mostra quantas vezes acontece no Raio-X.
- **A estimativa da troca termina com a própria pergunta, e a frase de onde conferir a bateria vem depois da pergunta.** → `perguntas_da_resposta` conta só frases que terminam em "?". A dica "Você confere em Ajustes..." não é pergunta.
- **Decisão: "mais cara" é decidida pelo código (`opcao_mais_cara`), não pelo prompt** (regra 1). O gancho `repeticao` marca a etapa ignorada como "sem preferência". A ferramenta escolhe e devolve a meia frase pronta.
- **Decisão: `ver_bateria` é um parâmetro opcional novo de `consultar_estoque`.** A pergunta "e a bateria do seminovo?" chega como intenção do cliente que só a IA interpreta. O código decide o que mostrar a partir do parâmetro.
- **3 casos de passo novos (45 → 48) aumentam o custo do eval real e do teste automático de perfil em cerca de 7%.** A estimativa do CD passa de ~US$ 0,75 para ~US$ 0,80, abaixo do teto de US$ 1,00. O teste de perfil tem teto de US$ 0,70. → A T6 roda a estimativa (`--modo real` sem `--confirmo-custo`, não gasta) e registra o valor no PR. Se passar do teto de perfil, junta os 3 turnos num caso só.
- O teto de tamanho do prefixo do prompt (`test_prompt_metodo.py`) pode mudar. → A T4 ajusta o teto se o texto crescer, como nas specs anteriores.

## Fora do escopo técnico
- Corte de tamanho da mensagem por código.
- Mudança no perfil de atendimento ou no teste automático de perfil (os casos de passo novos entram no conjunto, mas o limite de custo segue o mesmo).
- Eval real (pago): só no CD, como hoje.

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-14 | Rascunho inicial |
| 2026-12-15 | Implementada (EQ-246 a EQ-251). Os nomes de teste do mapa acima são indicativos; os testes reais estão nos arquivos citados. A nota do pedido de preço (`turno/pedidos_preco.py`) também perdeu os dois preços (achado da EQ-251) |
| 2026-12-14 | Execução: `_limpar` devolve também o texto antes do corte e os verificadores o recebem; o corte `uma_pergunta` vira rede depois da reescrita (EQ-247). `PERGUNTA_CONDICAO` é constante do domínio, não `Pendencia` (EQ-246). A justificativa do bloqueio é uma pergunta (EQ-249). `registrar_interesse` expõe "condicao" em `sem_preferencia` (EQ-250) |
