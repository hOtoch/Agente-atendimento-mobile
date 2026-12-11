# Tech-spec 028 — Nome do WhatsApp, valor da troca opcional e negociação sem repetir a ficha

- **PRD:** [prd.md](prd.md) · **Formato:** milestone M38, 3 ondas · **Branch:** `milestone/m38-negociacao-troca-nome`
- **Começa só depois do merge da M37** (Cloudflare), sem empilhar. A migration nova vem depois da última da `main` no momento da execução.

## Solução por tarefa
- **T1 — Opção "mostrar valor da troca" (contrato).**
  - Coluna `mostrar_valor_troca boolean not null default false` na tabela de config de troca da loja, com migration nova.
  - Domínio e config com o campo, repositório, `TrocaSchema` (GET/PUT), leitor da planilha (opcional).
  - Regenerar `openapi.json` e o cliente TS.
  - Testes de config, de integração e da migration.
- **T2 — Nome do WhatsApp.**
  - Domínio novo `domain/nome_cliente.py::primeiro_nome_do_perfil(texto) -> str | None`. Tira emoji e símbolos, pega a primeira palavra com letras e devolve `None` quando:
    - o perfil tem palavra de empresa (loja, store, assistência, celulares, ltda, oficial, cell, imports, acessórios…);
    - tem dígitos;
    - sobra menos de 2 letras.
  - O nome do perfil (`EventoMensagemWhatsApp.nome`, já gravado no contato em `application/whatsapp.py`) chega ao turno. O operário acha o caminho: o lead/contato já tem o nome.
  - O estado guarda `nome_cliente` quando ainda está vazio. O `registrar_cliente(nome)` dito pelo cliente continua tendo prioridade.
  - Sem nome válido, a mensagem de estado diz uma vez "Pergunte como pode chamar o cliente", com a flag `nome_perguntado` no estado.
  - A mensagem de estado passa o nome para a IA usar.
  - A T2 também cria no estado o campo `ficha_desatualizada: bool = False`, usado pela T5 e pela T7, e o campo `nome_perguntado`.
  - Arquivos: `domain/nome_cliente.py`, `application/agente/prompt.py` (só a mensagem de estado), `estado.py`, o caminho do nome até o turno e os testes.
- **T3 — Guardas da negociação no turno (prompt e ganchos).**
  - Gancho novo `turno/desconto_pedido.py`:
    - entrada: com `preco_mostrado` e fala de pedido de desconto (`domain/desconto` ou `negociacao_fala`, com uma função nova `pede_desconto`), manda a nota "chame `liberar_desconto`";
    - verificador: se a ferramenta não foi chamada no turno, pede a reescrita com a chamada.
  - `cita_concorrente` sem valor: nota "pergunte quanto estava". Com valor (`valor_citado`), nota para chamar `comparar_concorrente`.
  - `domain/desinteresse.py`: "puxado", "salgado", "pesado" e "caro demais" contam como desinteresse.
  - Prompt (`templates/sistema_base.md`):
    - cor alternativa só se for mais barata;
    - valores na mesma base;
    - contraproposta com valor vai para `comparar_concorrente`;
    - nome: chamar pelo nome que o estado traz e, sem ele, perguntar uma vez;
    - desconto: frase curta com o valor novo, sem a ficha.
  - Arquivos: `turno/desconto_pedido.py` (novo), `turno/__init__.py` (registro), `domain/negociacao_fala.py`, `domain/desinteresse.py`, `templates/sistema_base.md`, os testes de prompt e os snapshots.
- **T4 — Troca: preço com troca só com a data e valor do usado opcional** (onda 2, depende de T1).
  - `ferramentas/usado.py`: a estimativa fechada sem `data_prevista_compra` não traz `diferenca` nem o preço com a troca.
  - Com a opção desmarcada, o `texto_pronto` da estimativa não traz o valor do usado: "Avaliação anotada: a troca do seu iPhone 12 entra como desconto no valor final." Se o cliente perguntar quanto vale (`pergunta_valor_troca`), o valor sai.
  - `consultar_preco` com a troca: sem o valor do usado quando a opção está desmarcada. Valores alternativos (outra cor) na mesma base.
  - Ficha (`proposta.py`/texto da ficha) e mensagem final (`fechamento.py`):
    - linha da troca sem valor quando a opção está desmarcada;
    - a mensagem final ganha a linha do desconto.
  - Arquivos: `ferramentas/usado.py`, `ferramentas/preco.py`, `proposta.py`, `ferramentas/fechamento.py` e os textos da ficha, com os testes.
- **T5 — Desconto sem repetir a ficha e contraproposta** (onda 2).
  - `ferramentas/negociacao.py::liberar_desconto`: com a ficha no ar, não refaz a ficha. Devolve `texto_pronto` "Consegui R$ X de desconto: fica R$ Y no Pix. Fechamos assim?", grava o desconto e marca `ficha_desatualizada=True` (ou equivalente).
  - A confirmação do cliente com a ficha desatualizada faz a IA chamar `calcular_proposta` e sair a ficha final uma vez. A confirmação dessa ficha segue para o fechamento.
  - O aceite antes da ficha nova nunca fecha o pedido. A trava fica no código de `confirmar_pedido`: recusa com a ficha desatualizada.
  - `ferramentas/concorrente.py`: entrada `origem` (`concorrente` ou `contraproposta`), com texto próprio para a contraproposta ("Consigo chegar a R$ Y; R$ 3.300 o vendedor vê com você").
  - A trava de `confirmar_pedido` (que fica em `ferramentas/fechamento.py`, da T4) vira a **T7, na onda 3**: `confirmar_pedido` recusa enquanto a ficha estiver desatualizada pelo desconto (`ficha_desatualizada` gravado pela T5) e devolve a instrução de chamar `calcular_proposta`.
  - Arquivos: `ferramentas/negociacao.py`, `ferramentas/concorrente.py` e testes. `estado.py` não é da T5: o campo `ficha_desatualizada` entra pela T2 (onda 1), que é a dona do estado.
- **T6 — Painel: caixa "Mostrar ao cliente quanto vale o aparelho da troca"** no passo Troca (onda 3, frontend, depende de T1).

## Ondas e posse
| Tarefa | Issue | Onda | Arquivos (posse) |
|---|---|---|---|
| T1 Opção mostrar valor da troca | #442 | 1 | config da troca (domínio, repositório, migration, schemas, planilha), `openapi.json`, cliente TS |
| T2 Nome do WhatsApp | #443 | 1 | `domain/nome_cliente.py`, `prompt.py`, `estado.py`, caminho do nome do contato até o turno |
| T3 Guardas da negociação | #444 | 1 | `turno/desconto_pedido.py`, `turno/__init__.py`, `domain/negociacao_fala.py`, `domain/desinteresse.py`, `templates/sistema_base.md`, testes de prompt |
| T4 Troca: data e valor opcional | #445 | 2 | `ferramentas/usado.py`, `ferramentas/preco.py`, `proposta.py`, `ferramentas/fechamento.py` |
| T5 Desconto sem repetir a ficha e contraproposta | #446 | 2 | `ferramentas/negociacao.py`, `ferramentas/concorrente.py` |
| T6 Painel: caixa da troca | #447 | 3 | `frontend/src/features/onboarding/` (passo Troca) |
| T7 Trava do `confirmar_pedido` com a ficha desatualizada | #448 | 3 | `ferramentas/fechamento.py` (só `confirmar_pedido`) e testes |

## Testes (critério → teste)
- 1 → `test_usado` (regressão de 2026-12-11).
- 2 → `test_desconto_pedido` e teste de prompt.
- 3 → `test_desconto_pedido` (concorrente) e `test_concorrente` (contraproposta).
- 4 → `test_desinteresse`.
- 5 → `test_fechamento`.
- 6 → `test_nome_cliente` e o turno inteiro com o nome.
- 7 → config, integração, migration, `test_usado`, `test_proposta` e `test_fechamento`.
- 8 → `test_negociacao` (sem ficha), `test_fechamento` (T7: confirmar recusado com a ficha desatualizada) e o turno inteiro (aceite → ficha).

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-11 | Criada; aguardando o merge da M37 para executar |
| 2026-12-11 | Executada antes do merge da M37, por decisão do dono |
| 2026-12-11 | T1: a opção fica na tabela nova `troca_loja` (uma linha por loja, sem linha = desmarcada), porque `tabela_troca` tem uma linha por modelo; no PUT, campo ausente mantém o valor gravado (a grade do painel salva só as linhas); a planilha não lê nem zera a opção |
| 2026-12-11 | T4: a loja do eval e do roteiro liga a opção (as checagens do valor da troca continuam valendo); o caminho padrão (desmarcada) fica coberto pelos testes de unidade |
| 2026-12-11 | T5: `comparar_concorrente` ganhou `origem` (`concorrente`/`contraproposta`); a ficha nova sai em `calcular_proposta` no aceite |
| 2026-12-11 | T2: o nome do cliente vai como nota do gancho `turno/registro.py` (não na mensagem de estado de `prompt.py`); o nome chega por `ContextoTurno.nome_perfil`, lido de `leads.nome` |
| 2026-12-11 | Implementada (M38) |
