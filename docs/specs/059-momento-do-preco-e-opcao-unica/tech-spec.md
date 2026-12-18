# Tech-spec 059 — Momento do preço sem colagem e oferta da opção única

- **Status:** aprovado em 2026-12-18
- **PRD:** [prd.md](prd.md)
- **Formato:** tarefa com subtarefas (EQ-449), uma onda com três partes em paralelo
- **Branch:** `task/059-momento-do-preco-e-opcao-unica`

## Resumo da solução
Três partes independentes, ligadas por contratos fixados aqui:
1. **Preço no 2º pedido** (T1). O domínio ganha a decisão do "a partir de" (menor preço entre as opções que batem) e o `decidir_preco` passa a aceitar o 2º pedido, que vence a falta de capacidade, de condição, de cor e da data. `consultar_preco` devolve o status novo `a_partir_de`. O estado conta os pedidos de preço sem valor, por aparelho.
2. **Opção única oferecida** (T2). `consultar_estoque` não confirma mais sozinho a única opção compatível quando o cliente não disse tudo: devolve a etapa `opcao_unica`, e o decisor ganha o passo `ACEITA_OPCAO_UNICA` ("serve pra você?"). A confirmação passa a ser só por `confirmar_item`, que já é quem grava o elogio.
3. **Sem colagem do valor** (T3). O gancho de saída `preco_pedido.processar` deixa de colar o preço e a estimativa da troca. Só atualiza o estado. Quem cobra o valor é o verificador `falta`, com uma reescrita. A falta que sobra vira `conferencia_nao_cumprida` e uma checagem nova na Qualidade da IA.

## Arquitetura
| Camada | O que entra | Arquivos |
|---|---|---|
| domain | `APartirDe`, `menor_preco`, `libera_no_segundo_pedido` e o parâmetro `segundo_pedido` de `decidir_preco` (T1); `Passo.ACEITA_OPCAO_UNICA` e a pergunta-modelo (T2); checagem `valor_liberado_nao_dito` e `preco_demorou` contando do 2º pedido (T3) | `backend/app/domain/preco_aparelho.py`, `backend/app/domain/proximo_passo.py`, `backend/app/domain/qualidade/checagens.py` |
| application / agente | `consultar_preco` com `a_partir_de`; contador por aparelho em `pedidos_preco`; campos novos no estado (T1). Etapa `opcao_unica` no `consultar_estoque` (T2). `preco_pedido` sem colagem; `preco_pedido` sai de `_REPARADAS_PELO_CODIGO` (T3) | `ferramentas/preco.py`, `turno/pedidos_preco.py`, `estado.py`, `ferramentas/estoque.py`, `turno/preco_pedido.py`, `processar_conversa.py` |
| agente / prompt | Regra do preço no 2º pedido (T1); a instrução da opção única vai no resultado da ferramenta (T2), sem tocar no prompt | `templates/sistema_base.md` |
| adapters / infra / frontend | nada | — |

## Contratos
```python
# backend/app/domain/preco_aparelho.py (T1)
@dataclass(frozen=True)
class APartirDe:
    item: ItemEstoque          # a opção mais barata entre as que batem com o que o cliente disse
    falta: Literal["capacidade", "condicao", "cor"]  # o primeiro dado do aparelho que ainda falta

def libera_no_segundo_pedido(pedidos_sem_valor: int) -> bool: ...   # pedidos_sem_valor >= 2

def decidir_preco(..., segundo_pedido: bool = False) -> DecisaoPreco:
    # DecisaoPreco = FaltaDado | PedirCor | PrecoExato | APartirDe
    # segundo_pedido=True: o que hoje é FaltaDado(capacidade|condicao) ou PedirCor vira APartirDe;
    # a data não segura (PrecoExato sai mesmo sem data_respondida). FaltaDado("uso") continua.
```
- **`consultar_preco` (T1 produz, T3 consome):** status novo `"a_partir_de"` com
  `{"status": "a_partir_de", "a_partir_de": {"sku", "preco_pix", "capacidade", "condicao", "cor"}, "faltam": [<dado>], "texto_pronto": "O iPhone 16 sai a partir de *R$ 4.299,00* no Pix (128GB)."}`.
  O `texto_pronto` não traz pergunta: a pergunta vem do decisor, pelo `Candidato(<passo do que falta>, "preco")`. Não grava `preco_mostrado`.
  No 2º pedido com o produto definido e sem a data: status `"preco"` como hoje, com `"data_pendente": true`, e o passo do turno é `Passo.DATA`.
- **Estado (T1), JSON de `fichas.dados`, padrão na leitura, sem migration:**
  - `pedidos_sem_valor: int = 0`: soma 1 por mensagem do cliente que pede preço (`pede_preco`), enquanto o valor daquele aparelho não saiu;
  - `pedido_valor_modelo: str | None = None`: o modelo a que a contagem se refere. Se `consultar_preco` for chamada com outro modelo, a contagem recomeça em 1.
  - Zera quando sai `PrecoExato`. Depois de um `APartirDe` a contagem fica: o pedido seguinte do mesmo aparelho continua liberando.
  - Com o valor exato de um aparelho já mostrado sem a data (`preco_mostrado` com o sku entre os candidatos da consulta), a data não segura mais aquele aparelho: parcelas, débito e o próprio valor seguem liberados, com `data_pendente` e o passo `DATA`, até a data chegar (revisão do PR #497, rodada 1).
- **Decisor (T2):** `Passo.ACEITA_OPCAO_UNICA = "aceita_opcao_unica"`.
  - `detalhe = {"opcao": "iPhone 17 Pro Max de 256GB na cor Azul intenso", "sku": ...}`.
  - Pergunta-modelo: `"Serve pra você?"`.
  - `ja_resolvido` quando a ficha tem `sku_estoque_confirmado` ou quando o modelo muda.
- **`consultar_estoque` (T2):** com a única opção compatível (ou `_novos_iguais`) e o cliente sem ter dito capacidade, condição e cor (quando o item tem cor) iguais às do item, a resposta é:
  - `{"status": "ok", "total_opcoes": 1, "confirmado": false, "etapa": "opcao_unica", "opcao": {...}, "mensagem": "..."}`.
  - A `mensagem` diz em linguagem de loja: ofereça esta opção e pergunte se serve; ele ainda não escolheu (sem elogio); aceitando, chame `confirmar_item(sku)`; recusando, pergunte o que ele queria diferente ou ofereça um modelo parecido.
  - A ficha não grava `sku_estoque_confirmado` nem capacidade ou cor do item.
  - Com tudo dito e batendo, confirma como hoje.
- **Eventos:**
  - T3 remove `saida_corrigida/preco_acrescentado` e `estimativa_troca_acrescentada` (não são mais gravados; a leitura de eventos antigos não muda).
  - `conferencia_nao_cumprida` passa a listar `preco_pedido`.

## Dados e migrations
Nenhuma. Os campos novos do estado vivem no JSON `fichas.dados`, com padrão na leitura (estado antigo lê `0`/`None`).

## Critério de aceite → teste
| Critério (PRD) | Teste | Tipo |
|---|---|---|
| 1º pedido sem produto definido: nenhum valor, pedido guardado | `tests/unit/agente/ferramentas/test_consultar_preco_segundo_pedido.py::test_primeiro_pedido_sem_capacidade_bloqueia` e `tests/unit/agente/turno/test_pedidos_preco.py::test_conta_pedidos_sem_valor_por_aparelho` | unit |
| 2º pedido sem capacidade: "a partir de" com o menor preço e a pergunta da capacidade | `tests/unit/domain/test_preco_aparelho_a_partir_de.py` (menor preço, cor recusada fora, empate) e `test_consultar_preco_segundo_pedido.py::test_segundo_pedido_a_partir_de_com_passo_capacidade` | unit |
| 2º pedido, produto definido, sem data: valor exato e a pergunta da data | `test_consultar_preco_segundo_pedido.py::test_segundo_pedido_vence_a_data` | unit |
| Produto definido, data respondida, pedido guardado: valor exato sem esperar a troca | `test_consultar_preco_segundo_pedido.py::test_produto_definido_com_data_sai_o_valor` (regressão do que já existe) | unit |
| Valor ou estimativa esquecidos depois da reescrita: nada colado, falta registrada | `tests/unit/agente/turno/test_preco_pedido.py::test_processar_nao_cola_preco` / `::test_processar_nao_cola_estimativa`, `tests/unit/application/agente/test_processar_preco_pedido.py::test_falta_depois_da_reescrita_vira_conferencia_nao_cumprida`, `tests/unit/domain/qualidade/test_valor_liberado_nao_dito.py` | unit |
| Opção única sem tudo dito: oferece, não confirma, sem elogio | `tests/unit/agente/ferramentas/test_estoque_opcao_unica.py::test_caso_real_2026_12_17_oferece_sem_confirmar` (resultado real do estoque, regra 8) | unit |
| Aceite: vira a escolha e segue para a data | `test_estoque_opcao_unica.py::test_aceite_por_confirmar_item_grava_elogio` e `tests/unit/domain/test_proximo_passo.py::test_aceita_opcao_unica_resolvida_com_sku` | unit |
| Recusa: não confirma; pergunta o que mudaria | `test_estoque_opcao_unica.py::test_mensagem_da_recusa` e caso de eval `real_2026_12_17_opcao_unica_t2` | unit / eval fake |
| Tudo dito e batendo: confirma direto | `test_estoque_opcao_unica.py::test_tudo_dito_confirma_direto` | unit |
| Conversa de 2026-12-17 vira regressão (regra 8) | `test_estoque_opcao_unica.py::test_caso_real_2026_12_17_oferece_sem_confirmar` e `backend/evals/passo/casos/real_2026_12_17_opcao_unica_t2.json` | unit / eval fake |
| 2º pedido no eval | `backend/evals/passo/casos/preco_segundo_pedido_t3.json` | eval fake |

## Plano de tarefas
| T | Título | Onda | Depende de | Arquivos (posse) | Jira |
|---|---|---|---|---|---|
| T1 | Preço no 2º pedido e "a partir de" | 1 | — | `backend/app/domain/preco_aparelho.py`, `backend/app/application/agente/ferramentas/preco.py`, `backend/app/application/agente/turno/pedidos_preco.py`, `backend/app/application/agente/estado.py`, `backend/app/application/agente/templates/sistema_base.md`, `backend/tests/unit/domain/test_preco_aparelho_a_partir_de.py`, `backend/tests/unit/agente/ferramentas/test_consultar_preco_segundo_pedido.py`, `backend/tests/unit/agente/ferramentas/test_consultar_preco_trava.py`, `backend/tests/unit/agente/turno/test_pedidos_preco.py`, `backend/tests/unit/application/agente/test_estado.py`, `backend/evals/passo/casos/preco_segundo_pedido_t3.json` | [EQ-459](https://otochpower.atlassian.net/browse/EQ-459) |
| T2 | Opção única oferecida | 1 | — | `backend/app/application/agente/ferramentas/estoque.py`, `backend/app/domain/proximo_passo.py`, `backend/tests/unit/agente/ferramentas/test_estoque_opcao_unica.py`, `backend/tests/unit/domain/test_proximo_passo.py`, testes de estoque que hoje esperam a confirmação sozinha, `backend/evals/passo/casos/real_2026_12_17_opcao_unica_t2.json` (e casos existentes que dependem da confirmação automática) | [EQ-460](https://otochpower.atlassian.net/browse/EQ-460) |
| T3 | Sem colagem do valor e a falta na Qualidade | 1 | — | `backend/app/application/agente/turno/preco_pedido.py`, `backend/app/application/agente/processar_conversa.py`, `backend/app/domain/qualidade/checagens.py`, `backend/tests/unit/agente/turno/test_preco_pedido.py`, `backend/tests/unit/application/agente/test_processar_preco_pedido.py`, `backend/tests/unit/application/agente/test_processar_troca_sem_repeticao.py`, `backend/tests/unit/application/agente/test_processar_reescrita.py`, `backend/tests/unit/domain/qualidade/test_valor_liberado_nao_dito.py` e `backend/tests/unit/domain/qualidade/test_checagens.py` (o teste de `preco_demorou`) | [EQ-461](https://otochpower.atlassian.net/browse/EQ-461) |

**Arquivos compartilhados e dono por onda:** `pyproject.toml`/`uv.lock`: ninguém · migrations: ninguém · `openapi.json` + cliente TS: ninguém. O texto de `sistema_base.md` é só da T1. A T2 põe a instrução da opção única no resultado da ferramenta. Teste existente fora da posse que quebrar vai para o relatório do operário, e o orquestrador ajusta na integração.

**Detalhes por tarefa:**
- **T1:**
  - `menor_preco` respeita as cores recusadas (`sem_cores_recusadas`) e o filtro do orçamento já aplicado aos itens. No empate, fica a opção de menor capacidade.
  - `APartirDe.falta` segue a ordem capacidade → condição → cor.
  - `consultar_preco` lê `libera_no_segundo_pedido(estado.pedidos_sem_valor)` (com a regra do modelo) e passa `segundo_pedido` ao domínio.
  - `pedidos_preco.antes` incrementa `pedidos_sem_valor`. Com o contador em 2 ou mais, a nota diz "o cliente pediu de novo: chame `consultar_preco`, o valor sai agora". No 1º pedido, a nota manda reconhecer o pedido com as suas palavras e seguir o objetivo do turno.
  - No prompt (`sistema_base.md`, item 5, "Preço do aparelho"): o valor sai com a data respondida ou no 2º pedido. `a_partir_de` é enviado como está, com a pergunta do objetivo.
- **T2:**
  - O critério "disse tudo" usa só a entrada da ferramenta (capacidade, condição e cor informadas e iguais às do item; cor só quando o item tem cor informada).
  - O ritmo consultivo (pergunta do uso) continua antes de tudo.
  - Procure no `prompt.py` e no `sistema_base.md` frases que dependam de `confirmado: true` vindo da opção única. Se precisar mudar o prompt, peça ao orquestrador, porque o arquivo é da T1.
- **T3:**
  - `processar` continua gravando `preco_pendente` (ver `_pendencia`; o status `a_partir_de` mantém a pendência, porque o valor exato ainda não saiu) e `estimativa_troca_dita`, mas devolve o texto da IA intacto, sem eventos de colagem.
  - `_ultimo_preco` e o verificador `falta` passam a aceitar `status in {"preco", "a_partir_de"}`.
  - Tirar `"preco_pedido"` de `_REPARADAS_PELO_CODIGO`.
  - Checagem `valor_liberado_nao_dito`, métrica `REGRAS`: o turno teve `consultar_preco` com `preco`/`a_partir_de` e `texto_pronto` com R$, o cliente pediu o preço (no turno ou antes, sem valor dito desde então), e nenhuma resposta do turno traz R$.
  - `preco_demorou` passa a contar a partir do 2º pedido (o 1º pedido pode esperar o produto definido e a data).

## Riscos e decisões
- **A IA esquece o valor e ele não sai.** Sem a colagem, uma falta da IA depois da reescrita deixa o cliente sem o valor naquele turno. → O pedido continua pendente (o próximo turno cobra de novo), a Qualidade mostra a taxa, e o eval de passo tem casos de preço. Decisão do dono: preferir a voz natural à rede de segurança.
- **A LLM preenche na `consultar_estoque` campos que o cliente não disse** (ex.: a cor da única opção). Isso faria a confirmação direta passar. → A descrição da ferramenta reforça "só o que o cliente disse", e o caso real entra no eval.
- **Alta do `preco_demorou` e do `valor_antes_da_proposta` depois do deploy.** A regra mudou: `preco_demorou` passa a contar do 2º pedido. Para `valor_antes_da_proposta`, o status `a_partir_de` conta como preço liberado (`_preco_liberado` só olha `bloqueado`), então o "a partir de" não vira violação.
- **Casos atuais do eval que esperam a confirmação automática da opção única** passam a falhar. → A T2 ajusta os casos afetados e explica cada um no relatório.
- Decisão: o "a partir de" é uma frase pronta do código (`texto_pronto`), como o preço exato. O valor nunca sai do modelo.
- Decisão: a contagem do 2º pedido é por aparelho (modelo). O `pedidos_de_preco` antigo continua como métrica.

## Desvios aceitos na implementação
- **EQ-459, cor e "tanto faz":** com a cor em "tanto faz", ou depois da insistência da cor (`vezes_cor_pedida >= 2`), o 2º pedido segue o fluxo antigo (a mais cara), sem "a partir de". Vale o mesmo para capacidade ou condição em "tanto faz". Motivo: o cliente já disse que tanto faz, então a opção assumida é a exata.
- **EQ-459, texto:** a opção entre parênteses leva a capacidade, mais " seminovo" quando é seminova e ", na cor X" quando falta a cor. O valor sai à vista, já com o desconto dado (`_a_vista`), como no preço exato. O `a_partir_de` traz também a `mensagem` (instrução ao LLM).
- **EQ-459, contagem:** só mexe no estado de quem já pediu preço. Sem modelo gravado, a contagem feita passa a valer para o modelo consultado. Com outro modelo, a contagem vira `min(contagem, 1)`.
- **EQ-460, condição:** a confirmação direta aceita a condição dita, o "tanto faz", ou a condição não dita com a opção nova. A única opção seminova, sem a condição dita, é oferecida. Motivo: o cliente quase nunca diz "novo"; pela regra literal, quase toda conversa ganharia um "serve pra você?" a mais. A ficha que já tem o sku confirmado não volta a oferecer.
- **EQ-460, decisor:** o `detalhe` do passo leva também `pedido` (o modelo oferecido), e `ja_resolvido` compara com ele.
- **EQ-461, pendência:** sem a colagem, o status `preco` com o valor não dito pela IA mantém o `preco_pendente`, para o turno seguinte cobrar. A pendência só cai quando a resposta traz o R$, com `calcular_proposta` ou com mensagem pronta.
- **EQ-461, Qualidade:** `valor_liberado_nao_dito` não acusa turno sem resposta enviada nem turno com handoff.

## Fora do escopo técnico
- Cor mais barata colada (`cor_mais_barata.processar`), validação da saída e o resto do decisor.
- Encomenda sem estoque (EQ-147).
- Qualquer mudança no painel ou na API.

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-18 | Rascunho inicial |
| 2026-12-18 | Implementada (EQ-459, EQ-460, EQ-461); seção "Desvios aceitos na implementação" |
| 2026-12-18 | Revisão do PR #497, rodada 1: o aparelho com o valor já mostrado sem a data segue liberado nas consultas seguintes |
