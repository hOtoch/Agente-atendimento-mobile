# Tech-spec 026 — Preço pedido não se perde e elogio uma vez só

- **PRD:** [prd.md](prd.md) · **Formato:** issue única · **Branch:** `task/026-preco-pendente-elogio`

## Solução
- **Estado** (`application/agente/estado.py`): dois campos novos, com padrão e com leitura e escrita em `para_dict`/`de_dict`; estado antigo lê igual.
  - `preco_pendente: bool = False`
  - `elogiado: str | None = None`, a chave do aparelho elogiado, `modelo|capacidade`.
- **`turno/pedidos_preco.py`** (entrada):
  - Com pedido no turno, grava `preco_pendente=True` e manda a nota de hoje.
  - Sem pedido mas com `preco_pendente`, manda a mesma nota com o prefixo "O cliente pediu o preço antes e ainda não recebeu:". O contador `pedidos_de_preco` não muda.
- **`turno/preco_pedido.py`** (saída e verificador `falta`):
  - A condição "o cliente pediu" passa a ser `any(pede_preco(t) for t in ctx.textos) or estado.preco_pendente`.
  - No `processar`, quando o valor sai (já no texto da IA ou colado), grava `preco_pendente=False`. Isso vale para a última `consultar_preco` do turno com status `preco` ou `dois_precos`.
  - Se o turno teve preço pendente e nenhuma `consultar_preco`, o verificador `falta` pede a reescrita com a instrução de chamar `consultar_preco` com o que o cliente já disse e enviar o `texto_pronto`. O texto da nota tem que deixar claro que a IA chama a ferramenta.
  - Confirmar que a reescrita da spec 017 permite chamar ferramenta. Se não permitir, registre como desvio e deixe só a nota de entrada.
  - Se a reescrita perder um valor da conversa, a pendência fica (o valor não saiu).
- **Elogio:**
  - Quando `confirmar_item` sai sem erro, o estado grava `elogiado` com a chave do item. Pode ser feito num gancho de saída ou, de preferência, na própria ferramenta, em `ferramentas/estoque.py`, onde ela devolve o estado novo.
  - Na mensagem de estado (`prompt.py`), quando `elogiado` está gravado e o item confirmado é o mesmo, e a confirmação não aconteceu neste turno, entra a linha: "Você já elogiou a escolha deste aparelho: não elogie de novo (nem cor nem capacidade)."
  - Para não depender do turno, gravar `elogiado` só no turno seguinte. Por exemplo, a ferramenta grava `elogio_pendente` e a entrada do turno seguinte o promove a `elogiado`. Outra opção é comparar com o `estado_antes`. O operário escolhe o caminho mais simples com teste.
- **Prompt** (`templates/sistema_base.md`), com as nossas palavras:
  - Em "Estilo da conversa", acrescentar: a primeira frase reage ao que o cliente acabou de dizer (respondeu a data → reconheça a data).
  - No elogio: só na resposta em que o item é confirmado, nunca antes (lista de opções, cores).
  - No "Item confirmado", acrescentar: com preço pedido e ainda não passado, o valor vem antes da pergunta da troca.
  - Atualizar os testes de prompt que fixam trechos.

## Testes (critério → teste)
1. **Regressão do caso de 2026-12-11** (docstring com a data e o caso, anonimizado):
   - turno A: "Ai, rosa é minha cor! Quanto fica cada um?" com `consultar_preco` → `bloqueado` (falta data), o que dá `preco_pendente=True`;
   - turno B: "Queria ainda essa semana se possível", com a resposta real da IA ("A cor rosa e os 256GB são uma ótima combinação para guardar muitas fotos e vídeos. Você vai dar um aparelho usado na troca?") e:
     - com `consultar_preco` → `dois_precos` no turno, o gancho cola o `texto_pronto` e apaga a pendência;
     - sem `consultar_preco` no turno, o `falta` devolve a nota que manda chamar a ferramenta.
   - Ficam em `tests/unit/agente/turno/` (`test_preco_pedido.py` e `test_pedidos_preco.py`).
2. Pendência apagada → sem nota no turno seguinte.
3. `pedir_cor`/`bloqueado` mantêm a pendência.
4. Linha do elogio na mensagem de estado: aparece no turno seguinte ao da confirmação, não aparece no mesmo turno e volta a valer com outro aparelho.
5. Teste de prompt com os trechos novos.
- Estado: ida e volta em `para_dict`/`de_dict` com os campos novos e com o dict antigo.

## Arquivos (posse)
`backend/app/application/agente/estado.py`, `turno/pedidos_preco.py`, `turno/preco_pedido.py`, `ferramentas/estoque.py` (só a gravação no `confirmar_item`), `prompt.py`, `templates/sistema_base.md`, os testes correspondentes e, se o roteiro fake quebrar, `backend/evals/**`.

## Tarefas
| Tarefa | Issue | Onda |
|---|---|---|
| T1 Preço pendente, elogio uma vez e prompt | #432 | 1 |

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-11 | Criada a partir do caso real reportado pelo dono |
| 2026-12-11 | Implementada (#432). Desvios: a cobrança de `consultar_preco` no `falta` vale só para pendência herdada (sem `pede_preco` no turno) e sem nenhuma `consultar_preco` no turno; `elogiado` é gravado direto no `confirmar_item` (a mensagem de estado é montada antes das ferramentas, então a linha só aparece nos turnos seguintes); chave `modelo|capacidade` (`iPhone 15|256GB`); `processar_conversa` restaura `preco_pendente` quando o texto é descartado |
| 2026-12-11 | Revisão do PR #433: a pendência passa a ser ligada na saída (`preco_pedido._pendencia`) só quando a `consultar_preco` bloqueia ou pede a cor com o preço pedido; apaga com `preco`/`dois_precos` ou com a ficha; no descarte vale `antes or depois` |
| 2026-12-11 | Revisão do PR #433, rodada 2: no descarte, a pendência continua também quando o cliente pediu o preço no turno e a `consultar_preco` já tinha o valor (`pendencia_no_descarte`) |
