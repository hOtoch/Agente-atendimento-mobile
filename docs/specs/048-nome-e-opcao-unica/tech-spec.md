# Tech-spec 048 — Nome antes do preço e confirmação da opção única

- **Status:** aprovado em 2026-12-15
- **PRD:** [prd.md](prd.md)
- **Formato:** tarefa com subtarefas (EQ-342)
- **Branch:** `task/048-nome-e-opcao-unica`

## Resumo da solução
As duas regras ficam no código, no mesmo padrão das travas de hoje: a regra fica numa função pura do domínio, e a ferramenta recusa ou devolve o `texto_pronto` com a `proxima_pergunta`. O prompt só descreve o fluxo.

1. **Opção única** (`consultar_estoque`, ramo de `estoque.py:634`): quando a busca completou a escolha, a ferramenta deixa de confirmar o SKU. Ela devolve a etapa `opcao_unica`, com o texto pronto "No momento tenho apenas esta opção…", e guarda o SKU oferecido no estado. O "sim" do cliente vira `confirmar_item(sku)`. O "não" vira `consultar_estoque(..., outra_opcao=true)`, que lista o resto do modelo ou cai nos equivalentes. Quando o cliente disse modelo, capacidade e cor, nada muda.
2. **Nome antes do valor**: `valores_liberados` (domínio) diz se um valor pode sair. Cada ferramenta que devolve valor consulta essa função. Bloqueada, a ferramenta não traz valor nenhum: devolve `bloqueado_nome`, com a pergunta do nome, e marca no estado em que mensagem do cliente o nome foi pedido. A pergunta do nome sai depois do aparelho confirmado (`confirmar_item` e confirmação automática) e não mais no primeiro turno.
3. **Eval**: os casos, os roteiros falsos e a fumaça passam a seguir as duas regras, e entram casos novos.

## Arquitetura
| Camada | O que entra | Arquivos |
|---|---|---|
| domain | `escolha_completa(...)` (o cliente escolheu tudo?) e `valores_liberados(...)` (o nome libera valores?) | `backend/app/domain/estoque_escolha.py` (novo), `backend/app/domain/nome_cliente.py` |
| application / agente | estado com `opcao_unica_oferecida` e `nome_pedido_na_mensagem`; `consultar_estoque` com a etapa `opcao_unica` e o parâmetro `outra_opcao`; `confirmar_item` e a confirmação automática com a pergunta do nome; travas nas ferramentas de valor; o gancho `registro` deixa de pedir o nome no 1º turno | `backend/app/application/agente/estado.py`, `ferramentas/estoque.py`, `ferramentas/{preco,negociacao,concorrente,usado,recomendacao,compra,_comum}.py`, `turno/registro.py` |
| agente / prompt | texto do fluxo: a etapa com uma opção só, o item confirmado (nome antes da data), "nome não conhecido" | `backend/app/application/agente/templates/sistema_base.md`, `backend/app/application/agente/prompt.py` |
| evals | casos atualizados e novos, roteiros falsos e fumaça | `backend/evals/passo/casos/*.json`, `backend/evals/passo/roteiro_fake.py`, `backend/evals/passo/fumaca.py` |

Sem banco, sem migration e sem API: o estado do atendimento é um JSON, e os campos novos entram com valor padrão (conversas antigas leem `None`).

## Contratos
```python
# backend/app/domain/estoque_escolha.py
def escolha_completa(
    *, capacidade_dita: bool, cor_dita: bool, condicao_dita: bool, condicoes_na_configuracao: int
) -> bool:
    """O cliente escolheu o aparelho inteiro: disse a capacidade e a cor (nao "tanto faz") e,
    se a configuracao tem novo e seminovo, disse a condicao. True = a opcao unica e confirmada
    sem perguntar (como hoje)."""

# backend/app/domain/nome_cliente.py
def valores_liberados(
    *, nome_conhecido: bool, nome_pedido_na_mensagem: int | None, mensagens_cliente: int
) -> bool:
    """Um valor (preco, proposta, troca, sugestoes com preco, desconto) pode sair? Sim com o nome
    conhecido, ou se o nome ja foi pedido e o cliente mandou ao menos uma mensagem depois
    (`mensagens_cliente > nome_pedido_na_mensagem`). O nome e pedido uma vez so."""

def nome_a_pedir(*, nome_conhecido: bool, nome_pedido_na_mensagem: int | None) -> bool:
    """Falta pedir o nome (desconhecido e nunca pedido)."""
```

**Estado** (`EstadoAtendimento`), com leitura tolerante a dados antigos:
- `opcao_unica_oferecida: str | None` guarda o SKU mostrado na etapa `opcao_unica` e ainda não aceito. É zerado no `confirmar_item` e quando o interesse muda.
- `nome_pedido_na_mensagem: int | None` guarda o valor de `mensagens_cliente` no turno em que o nome foi pedido. Ele substitui o uso de `nome_perguntado`, que fica só para ler conversas antigas: `True` sem número equivale a "pedido no turno 0".

**`consultar_estoque`**, quando sobra um item (ou `_novos_iguais`):
- Com `escolha_completa`, nada muda: `sku_confirmado`. Se o nome ainda não foi pedido, a `proxima_pergunta` passa a ser a do nome.
- Sem `escolha_completa`, a ferramenta devolve `{"etapa": "opcao_unica", "opcao": {...}, "texto_pronto": "No momento tenho apenas esta opção do <modelo>[ de <capacidade>]:\n• <rotulo>\n\nPodemos prosseguir com essa opção?", "mensagem": "Envie o texto_pronto. Se o cliente aceitar, confirmar_item(sku); se recusar, consultar_estoque com outra_opcao=true."}`. Grava `opcao_unica_oferecida` e **não** grava o SKU nem a cor na ficha. O `<rotulo>` é o de `_rotulo` (ex.: "iPhone 15 256GB Azul (Novo)"; seminovo com a bateria, como hoje).
- Novo parâmetro `outra_opcao: bool`: lista os itens do modelo sem o SKU oferecido (as etapas de sempre). Se não sobrar nenhum, segue o caminho de "não tem" com os equivalentes, como num modelo em falta.

**Trava do nome nas ferramentas de valor.** Com `valores_liberados` falso, a ferramenta devolve `{"status": "bloqueado_nome", "proxima_pergunta": "Como posso te chamar?", "mensagem": "Antes de passar valores, pergunte como pode chamar o cliente (uma vez só)."}`, sem nenhum número em reais, e grava `nome_pedido_na_mensagem`. As ferramentas cobertas:
- `consultar_preco` e `calcular_proposta`: bloqueiam;
- `recomendar_aparelho`: lista sem preço;
- `registrar_usado`: sem `estimativa_troca`;
- `registrar_compra`: sem o valor do `desconto_oportunidade`;
- `liberar_desconto` e `comparar_concorrente`: bloqueiam.

`sugerir_upgrade`, `confirmar_pedido` e `fechar_acordo` só rodam depois da proposta, que já passou pela trava. A trava da ficha (`pendencias`) vem antes: com a ficha incompleta, o bloqueio de sempre tem prioridade.

**Pergunta do nome no aparelho confirmado.** `confirmar_item` e a confirmação automática, quando `nome_a_pedir`, devolvem `proxima_pergunta` com o nome em vez da data e gravam `nome_pedido_na_mensagem`. O gancho `registro` deixa de emitir `NOTA_PERGUNTAR_NOME` no primeiro turno. Com o nome conhecido, as notas de nome continuam iguais.

## Dados e migrations
Nenhuma migration. Os dois campos novos do estado vão no JSON do atendimento, com `None` como padrão. Conversas em andamento:
- com `nome_perguntado=True`, contam como "nome já pedido", e os valores liberam na mensagem seguinte;
- com o SKU já confirmado, não passam pela pergunta nova.

## Critério de aceite → teste
| Critério (PRD) | Teste | Tipo |
|---|---|---|
| Opção única sem escolha completa: mostra e pergunta, não confirma | `tests/unit/application/agente/test_opcao_unica.py::test_busca_completa_a_cor_mostra_a_opcao_e_nao_confirma` (iPhone 15 256GB Azul novo, o caso de 2026-12-15) | unit |
| Aceite → confirmado e, sem nome, pergunta o nome | `test_opcao_unica.py::test_aceite_confirma_e_pede_o_nome` | unit |
| Recusa → outras opções do modelo ou equivalentes | `test_opcao_unica.py::test_recusa_lista_o_resto_do_modelo`, `::test_recusa_sem_outras_opcoes_traz_equivalentes` | unit |
| Escolha completa segue sem perguntar | `test_opcao_unica.py::test_modelo_capacidade_e_cor_ditos_confirma_direto`; `tests/unit/domain/test_estoque_escolha.py` | unit |
| Sem nome e sem pedido, nenhum valor sai e a IA pede o nome | `tests/unit/application/agente/test_trava_nome.py::test_<ferramenta>_bloqueia_sem_nome` (uma por ferramenta de valor) | unit |
| Nome pedido e ignorado → libera, sem pedir de novo | `test_trava_nome.py::test_nome_pedido_e_ignorado_libera_na_mensagem_seguinte`; `tests/unit/domain/test_nome_cliente.py::test_valores_liberados_*` | unit |
| Nome conhecido (perfil ou dito) não segura valor | `test_trava_nome.py::test_nome_do_perfil_nao_trava`, `::test_nome_dito_nao_trava` | unit |
| Eval reflete as regras e tem casos novos | `tests/unit/evals/passo/test_casos_roteiro_a.py`, `test_casos_roteiro_b.py`, `test_fumaca.py` (modo falso) e os casos novos `cenario_opcao_unica_pergunta_t1`, `cenario_nome_antes_do_valor_t1`, `cenario_nome_ignorado_libera_t1`; `cenario_compra_em_20_dias_t1` passa a esperar a opção mostrada e nenhum valor | eval fake |

## Plano de tarefas
As ondas são sequenciais. As duas regras mexem nos mesmos arquivos centrais (estado, prompt e os ajudantes de teste em `apoio_ferramentas.py`), e quase todos os testes de ferramenta passam pelos dois fluxos. Separar evita conflito entre os operários.

| T | Título | Onda | Depende de | Arquivos (posse) | Jira |
|---|---|---|---|---|---|
| T1 | Opção única: mostrar e perguntar antes de confirmar | 1 | — | `domain/estoque_escolha.py` (novo), `application/agente/estado.py`, `ferramentas/estoque.py`, `templates/sistema_base.md`, `prompt.py`, testes de estoque (`test_ferramentas.py`, `test_sem_preferencia.py`, `test_estoque_*.py`, `test_recomendacao.py`, `test_opcao_unica.py` novo), `tests/unit/application/agente/apoio_ferramentas.py` e os testes que só quebram pelos ajudantes, `tests/integration/test_sincronizacao_erp.py` | EQ-343 |
| T2 | Nome antes de qualquer valor | 2 | T1 | `domain/nome_cliente.py`, `application/agente/estado.py`, `turno/registro.py`, `ferramentas/{preco,negociacao,concorrente,usado,recomendacao,compra,_comum,estoque}.py` (`estoque` só na pergunta do nome do item confirmado), `templates/sistema_base.md`, `tests/unit/application/agente/test_trava_nome.py` (novo), `tests/unit/agente/turno/test_registro.py`, `tests/unit/domain/test_nome_cliente.py`, `apoio_ferramentas.py` e os testes que só quebram pelo nome | EQ-344 |
| T3 | Eval de passo com as duas regras | 3 | T2 | `backend/evals/passo/casos/*.json` (atualizados e novos), `backend/evals/passo/roteiro_fake.py`, `backend/evals/passo/fumaca.py`, `tests/unit/evals/**` | EQ-345 |

**Arquivos compartilhados e dono por onda:** `pyproject.toml`/`uv.lock`: nenhum · migrations: nenhuma · `openapi.json` + cliente TS: nenhum.

Na T3, o operário classifica cada caso em uma de três situações:
1. **O caso testa outra coisa**: ganha `nome_cliente` no estado, ou a confirmação no histórico (a IA pergunta "Podemos prosseguir…?", o cliente diz "pode sim" e vem `confirmar_item`), sem mudar o que ele mede. É a maioria dos 24 históricos e dos 17 casos com valor.
2. **O caso testa justamente o comportamento antigo**: passa a esperar o novo. É o `cenario_compra_em_20_dias_t1`.
3. **Casos novos** para as duas regras.

A lista de cada caso alterado vai no relatório e no PR.

## Riscos e decisões
- Muitos testes atuais passam por "consultar o estoque e já calcular" sem nome nem `confirmar_item`. Os ajudantes de `apoio_ferramentas.py` ganham o nome e a confirmação por padrão, e os testes de cada regra pedem o caso sem. A T1 e a T2 ajustam os ajudantes cada uma na sua onda.
- A IA pode ignorar a etapa `opcao_unica` e seguir como se o aparelho estivesse escolhido. O SKU não foi confirmado, então `calcular_proposta` continua bloqueada pela pendência `ESTOQUE_CONFIRMADO`, que devolve a pergunta certa. Nenhum valor sai.
- A IA pode passar um valor sem a ferramenta. As ferramentas bloqueadas não devolvem número, e o eval já tem `valores_vindos_de_ferramenta` e `sem_valor_antes_da_proposta`.
- O nome passa a ser pedido mais tarde, no aparelho confirmado e não no 1º turno. Por isso o cliente é chamado pelo nome mais tarde do que hoje. Foi decisão do dono na entrevista (aparelho, depois nome).
- **Decisão**: a trava do nome é uma função do domínio e não uma `Pendencia` da ficha. O nome é do atendimento (estado), não da ficha de qualificação; misturar mudaria o kanban (`qualificado = pode_passar_preco`).
- **Decisão**: "escolheu tudo" segue a regra do dono: modelo, capacidade e cor, e a condição só quando a configuração tem novo e seminovo.
- A mudança mexe na conversa da IA, então o CD vai rodar o eval de passo real no merge. Já está autorizado (CLAUDE.md §1.6).

- **Execução da EQ-343 (2026-12-16), desvios aceitos pelo orquestrador**:
  - `consultar_preco` também espera a opção ser aceita. Com `opcao_unica_oferecida` pendente, ela devolve `bloqueado` com `faltam=["opcao"]` e a pergunta "Podemos prosseguir com essa opção?", sem valor. Isso cumpre o PRD ("não passa preço nem dá o aparelho como escolhido").
  - A "PRÓXIMA PERGUNTA" da mensagem de estado leva o sim ao `confirmar_item` e o não à `outra_opcao`.
  - O rótulo do `texto_pronto` sai com maiúscula ("iPhone 15 256GB Azul (Novo)", via `_rotulo_da_oferta`), e o `opcao.rotulo` continua igual.
  - A etapa `opcao_unica` não leva as instruções de "tanto faz" (`assumida`, `instrucao_preferencia`).
  - A recusa (`outra_opcao`) só vale com uma oferta pendente e exclui todas as unidades da mesma opção.
  - Os 10 testes do eval fake que dependem dos casos antigos ficam vermelhos até a EQ-345.

- **Execução da EQ-344 (2026-12-16), desvios aceitos pelo orquestrador**:
  - A trava do nome vem por último: depois da ficha, da data e da opção única. `pedir_cor` e `bloqueado` não levam valor e seguem como estavam.
  - `liberar_desconto` só bloqueia o desconto (`mais_desconto`); o brinde segue. Sem preço mostrado, também grava `desconto_pedido_antes`.
  - `recomendar_aparelho` sem o nome lista sem `preco_pix` nem `diferenca`, e não pede o nome: ele é pedido depois do aparelho escolhido.
  - O estado troca `nome_perguntado` por `nome_pedido_na_mensagem`, e `nome_perguntado=True` antigo é lido como 0.
  - **Risco aceito**: se a data com mais de 14 dias for registrada antes do nome, o aviso da oportunidade única não sai. O desconto continua na ficha da proposta. Da mesma forma, a avaliação do usado fechada antes do nome não traz o `texto_pronto` da estimativa; o valor aparece na ficha.

- **Revisão do PR #486 (2026-12-16)**: quando o "tanto faz" reduz várias opções a uma, `_etapa_opcao_unica(..., separada=varias_antes)` (havia mais de uma opção antes do "tanto faz", inclusive na bateria) usa "Separei o <rótulo> para você. Podemos prosseguir com essa opção?"; "apenas esta opção" só quando o estoque filtrado tem de fato uma opção (decisão do dono).

## Fora do escopo técnico
- Detecção do nome por regex; continua pela ferramenta `registrar_cliente`.
- Mudanças na tela do eval e no painel.
- Etapas intermediárias com uma opção só (capacidade, condição ou cor): a IA continua dizendo sem perguntar.

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-15 | Rascunho inicial; aprovado pelo dono |
| 2026-12-16 | Desvios da EQ-343 registrados em "Riscos e decisões" |
| 2026-12-16 | Desvios e riscos da EQ-344 registrados em "Riscos e decisões" |
| 2026-12-16 | Implementada (EQ-343, EQ-344 e EQ-345) |
| 2026-12-16 | Bloqueante da revisão (rodada 1): texto do "tanto faz" com várias opções |
