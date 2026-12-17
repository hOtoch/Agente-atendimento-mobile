# PRD 055 — Correções do cadastro do ERP vistas em produção (IMEI no nome, marca repetida, modelo da IA, falhas e teto)

- **Status:** aprovado em 2026-12-17
- **Tech-spec:** [tech-spec.md](tech-spec.md)
- **Jira:** [EQ-424](https://otochpower.atlassian.net/browse/EQ-424) (subtarefas EQ-425 a EQ-427; inclui a EQ-318)
- **Base:** corrige o que a [spec 042](../042-cadastro-erp-por-loja/prd.md) e a [spec 049](../049-telas-cadastro-erp/prd.md)
  deixaram em produção (Laviola, 2026-12-15 a 2026-12-17). Inclui a EQ-318.

## Pedido original
> Correções pós-deploy do cadastro do ERP: aparelho entrou no estoque com o IMEI dentro do nome do modelo; o modelo da IA que
> sugere o cadastro tem padrão `claude-haiku-5-5` mesmo com o provedor OpenAI, e todas as sugestões deram erro até
> configurarmos `gpt-6-luna` à mão; quando a sugestão falha nada é logado; avaliar a EQ-318. […] Aproveite para trocar o
> nome "Estoque do ERP" da aba para apenas "Estoque".

## Problema
Casos reais da Laviola em produção:
- **IMEI no nome.** O aparelho 4331237 está no estoque da IA com o modelo "Motorola G6 Plus 64Gb Seminovo - Imei
  351880098871254". O cadastro dele traz estado e capacidade em campo próprio, e nesse caso o código aceita o texto do ERP
  como nome do modelo, sem conferir o que vem junto. A IA pode citar esse nome (com o IMEI) para o cliente.
- **Marca repetida no nome.** "Samsung A17", "Motorola G9 Plus" e "Realme C55" com a marca também no campo marca, enquanto
  outros vêm só como "M13" ou "Note 10S". O estoque fica desigual e a IA pode falar "Samsung Samsung A17".
- **Modelo da IA errado para o provedor.** Sem `CADASTRO_ERP_MODELO`, a sugestão usava `claude-haiku-5-5` com o provedor
  OpenAI: todas as chamadas falharam e os 31 pendentes ficaram sem sugestão até a equipe configurar a variável na VPS.
- **Falha muda.** Quando a chamada falha, o pendente só fica com "erro": o motivo não vai para o log, e o item é tentado de
  novo a cada 5 minutos, para sempre.
- **Teto que trava as outras lojas (EQ-318).** A rodada pega os 50 pendentes mais antigos de todas as lojas; uma loja que já
  bateu o teto do dia com 50 pendentes antigos ocupa a rodada inteira, e as outras ficam sem sugestão até o dia virar.
- **Nome do menu.** "Estoque do ERP" é longo; o dono prefere "Estoque".

## Objetivo
O estoque que a IA usa só tem nomes de modelo limpos e no mesmo formato; a sugestão da IA funciona com qualquer provedor sem
configuração extra; falhas ficam visíveis no log e não se repetem sem parar; nenhuma loja trava a sugestão das outras.

## Quem usa
- **Cliente final** (indireto): a IA cita o modelo certo, sem IMEI nem marca dobrada.
- **Dono da loja e admin geral**: revisam na tela **Estoque** o que ficou pendente.
- **Equipe**: lê o motivo das falhas no log do worker.

## Como deve funcionar
1. **Nome do ERP com IMEI, número de série ou números longos** ("Imei 3518…", "IMEI:", "SN: DNPF…"): o aparelho **não entra
   direto**. Fica pendente com o motivo "nome do modelo com IMEI ou número de série", e a IA sugere o nome limpo para a loja
   confirmar na tela Estoque. Vale mesmo quando estado e capacidade vêm em campo próprio.
2. **Na próxima sincronização** depois do deploy, o aparelho que já está no estoque com IMEI no nome sai do estoque e vai para
   Pendentes. Confirmado (ou corrigido) pela loja, volta ao estoque com o nome certo e continua certo nas próximas
   sincronizações.
3. **Marca no começo do nome**: quando o nome do modelo começa com a marca que já está no campo marca, a marca sai do nome
   ("Samsung A17" + Samsung → "A17"). Vale para o que vem do ERP e para a sugestão da IA. O que a loja digita ao confirmar ou
   corrigir fica como ela escreveu. iPhone continua "iPhone 13" (o nome é o próprio modelo).
4. **Modelo da IA do cadastro**: sem `CADASTRO_ERP_MODELO` configurado, usa o mesmo modelo da conversa (`LLM_MODEL`), que
   sempre é do provedor configurado. A variável continua valendo para escolher outro modelo.
5. **Falha da IA na sugestão**: o worker registra no log a loja, o item do ERP e o motivo da falha. O item com erro só é
   tentado de novo no dia seguinte (horário de Brasília). Na tela continua aparecendo "A IA ainda não analisou", e a loja pode
   editar e confirmar à mão.
6. **Teto diário (EQ-318)**: a rodada de sugestões pula as lojas que já bateram o teto do dia; as outras lojas seguem sendo
   atendidas na mesma rodada.
7. **Menu "Estoque"**: o item do menu, o título da tela e o título da aba do navegador passam de "Estoque do ERP" para
   "Estoque". O endereço (`/estoque-erp`), as abas internas, a faixa de alerta e o selo "ERP pede atenção" não mudam.

## Regras de negócio (com exemplos)
| Situação | Resultado esperado |
|---|---|
| ERP manda "Motorola G6 Plus 64Gb Seminovo - Imei 351880098871254", marca Motorola, estado e capacidade em campo próprio | Fica pendente com o motivo de IMEI no nome; não entra no estoque |
| ERP manda "IPHONE 12 - GREEN - 64GB - IMEI: - IMEI 2: - SN: DNPF10HT0DXV" | Pendente pelo mesmo motivo (número de série no nome) |
| ERP manda "Redmi 10C" com marca Xiaomi e estado e capacidade em campo próprio | Entra como "Redmi 10C", Xiaomi (nada muda) |
| ERP manda "Samsung A17", marca Samsung | Entra como "A17", Samsung |
| ERP manda "Motorola G9 Plus", marca Motorola | Entra como "G9 Plus", Motorola |
| ERP manda "Realme C55", marca Realme | Entra como "C55", Realme |
| ERP manda "iPhone 13", marca Apple | Continua "iPhone 13", Apple |
| ERP manda "Galaxy A10", marca Samsung | Continua "Galaxy A10" (não começa com a marca) |
| A IA sugere modelo "Motorola G6 Plus", marca Motorola | A sugestão aparece como "G6 Plus", Motorola |
| A loja corrige um importado digitando "Samsung A10" | Fica "Samsung A10", como a loja escreveu |
| `LLM_PROVIDER=openai`, `LLM_MODEL=gpt-6-luna`, sem `CADASTRO_ERP_MODELO` | A sugestão usa `gpt-6-luna` |
| `CADASTRO_ERP_MODELO=gpt-6-mini` configurado | A sugestão usa `gpt-6-mini` |
| A chamada da IA falha às 10h de 17/12 | Log com loja, item e motivo; o item só volta a ser tentado a partir de 00h de 18/12 |
| Loja A bateu o teto hoje com 80 pendentes; loja B tem 5 pendentes | A rodada sugere os 5 da loja B; os da loja A esperam o dia seguinte |

## Casos de borda
- Nome que, sem a marca, ficaria vazio (ERP manda só "Samsung", marca Samsung) → não tira a marca; o item segue as regras de
  hoje (no cadastro estruturado, "Samsung" ainda entra como nome do modelo; ver tarefa `pos-revisao`).
- Marca no nome com outra grafia ("SAMSUNG a17", "Moto G9" com marca Motorola) → tira só quando o nome começa com o nome da
  marca, sem diferenciar maiúsculas e acentos; "Moto" não é tirado.
- Regra de modelo que a loja já ensinou (confirmação ou correção anterior) → continua valendo como foi gravada.
- Item pendente com erro de IA que a loja confirma à mão antes do dia seguinte → sai da fila normalmente.
- Falha da IA repetida em todos os itens (chave errada, modelo inexistente) → um log por item, uma vez por dia, sem gastar o
  teto.

## Fora do escopo
- Trocar o endereço `/estoque-erp` ou os nomes no código.
- Limpar nomes já gravados como regra de modelo pela loja.
- Mostrar o motivo da falha da IA na tela.
- Escolher um modelo de IA mais barato por provedor (a variável continua servindo para isso).

## Critérios de aceite
- [ ] **Dado** o item 4331237 da Laviola (nome com IMEI, estado e capacidade em campo próprio) **quando** o cadastro é
  traduzido **então** ele fica pendente com o motivo de IMEI no nome e não entra no estoque.
- [ ] **Dado** um item com "SN:" ou "IMEI:" no nome **quando** é traduzido **então** fica pendente pelo mesmo motivo.
- [ ] **Dado** "Samsung A17" com marca Samsung (e "Motorola G9 Plus", "Realme C55") **quando** é traduzido **então** entra
  como "A17" (e "G9 Plus", "C55"); "iPhone 13" e "Galaxy A10" não mudam.
- [ ] **Dado** uma sugestão da IA "Motorola G6 Plus" com marca Motorola **quando** é gravada **então** aparece como "G6 Plus".
- [ ] **Dado** uma correção digitada "Samsung A10" **quando** é aplicada **então** o nome fica "Samsung A10".
- [ ] **Dado** `LLM_PROVIDER=openai`, `LLM_MODEL=gpt-6-luna` e `CADASTRO_ERP_MODELO` vazio **quando** o worker monta a IA do
  cadastro **então** ela usa `gpt-6-luna`; com a variável preenchida, usa a variável.
- [ ] **Dado** uma falha da IA **quando** a rodada roda **então** o log tem loja, item e motivo, e o item não é tentado de novo
  no mesmo dia (Brasília); no dia seguinte é.
- [ ] **Dado** uma loja no teto com mais pendentes que o limite da rodada e outra loja com pendentes **quando** a rodada roda
  **então** a segunda loja recebe sugestões na mesma rodada.
- [ ] **Dado** o painel de um gerente **quando** ele abre o menu **então** o item se chama "Estoque", o título da tela é
  "Estoque" e a aba do navegador mostra "Estoque".
- [ ] **Dado** o deploy em produção **quando** a próxima sincronização da Laviola roda **então** o G6 Plus aparece em
  Pendentes, e "Samsung A17", "Motorola G9 Plus", "Realme C55" e "Samsung A51" passam a "A17", "G9 Plus", "C55" e "A51".

## Questões em aberto
- "Trocar o nome da aba": suposição adotada: muda o item do menu, o título da tela e o título da aba do navegador; o endereço
  e as abas internas (Pendentes, Regras, Importados) ficam como estão.

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-17 | Rascunho inicial |
| 2026-12-17 | Aprovado pelo dono |
| 2026-12-17 | Revisão do PR #493: caso de borda do nome só com a marca descreve o comportamento real |
