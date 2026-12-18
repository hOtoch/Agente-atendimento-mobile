# PRD 061 — Taxas do ERP com botão de puxar e o fim do "Vou ver na reunião"

- **Status:** aprovado em 2026-12-18
- **Tech-spec:** [tech-spec.md](tech-spec.md)
- **Jira:** tarefa [EQ-465](https://otochpower.atlassian.net/browse/EQ-465) (subtarefas EQ-466 a EQ-468)

## Pedido original
> Agora sobre a aba de taxas em ajustes, não fica muito claro quando está sendo puxado do ERP, tinha que ter um botão lá para puxar. Além disso, podemos remover essas opções de 'Vou ver na reunião'.

Contexto (2026-12-18): a aba Taxas é a etapa "Taxas" de Ajustes > Minha loja (a mesma tela do Onboarding). As taxas do ERP chegam sozinhas desde a spec 038, junto com cada sincronização do estoque.

## Problema
1. **Não dá para saber de onde vêm as taxas.** Quando as taxas vêm do ERP, a grade mostra um selo pequeno "Do ERP" e a data. Quando o ERP não tem taxa, falhou ou a opção "Usar as taxas do cartão do ERP" está desligada, a grade fica editável sem dizer nada: o dono não sabe se está vendo as taxas digitadas por ele ou as do ERP, nem se o ERP foi lido.
2. **Não há como puxar na hora.** As taxas só são lidas quando o estoque sincroniza (cron ou "Sincronizar agora", em Ajustes > Conexão com o ERP). Na aba Taxas não há botão.
3. **"Vou ver isso na reunião" não ajuda mais.** Nas etapas Taxas, Troca, Estoque e WhatsApp o dono pode deixar a etapa para a reunião, e ela conta como completa vazia. O dono quer que cada etapa seja feita de verdade.

## Objetivo
Na aba Taxas o dono vê, logo de cara, se as taxas são do ERP (e de quando) ou digitadas pela loja, e pode puxar as do ERP com um botão. A opção "Vou ver isso na reunião" deixa de existir.

## Quem usa
Dono e gerente da loja, em Ajustes > Minha loja (e no Onboarding, que é a mesma tela).

## Como deve funcionar
1. **Origem no topo da aba Taxas.** Um quadro diz uma de duas coisas:
   - "Taxas do ERP, atualizadas em 18/12/2026 às 14:32": a grade fica só leitura (como hoje);
   - "Taxas digitadas pela loja": a grade fica editável.
   Abaixo, os avisos da última leitura do ERP, se houver ("O ERP não tem taxa de débito", "Não foi possível ler as taxas do ERP: …").
2. **Botão "Puxar taxas do ERP agora"**, só para loja com o ERP conectado (conexão salva e chave colada). Ao clicar:
   - lê agora as formas de pagamento do ERP (só as taxas; o estoque não sincroniza);
   - se a opção "Usar as taxas do cartão do ERP" estava desligada, ela é religada: apertar o botão é dizer "quero as do ERP";
   - se as taxas atuais são as digitadas pela loja, o painel pede confirmação antes: "As taxas da grade serão trocadas pelas do ERP".
3. **Retorno do botão**, numa mensagem na própria aba e a grade recarregada:
   - deu certo: "Taxas atualizadas do ERP" e o quadro vira "Taxas do ERP, atualizadas agora";
   - ERP sem taxa de cartão: "O ERP não tem taxas de cartão cadastradas; vale a grade" e a grade segue editável com o que estava;
   - ERP fora ou chave recusada: "Não foi possível puxar as taxas do ERP" com o motivo; nada muda na grade.
4. **Loja sem ERP** (sem conexão ou sem chave): o quadro diz "Taxas digitadas pela loja" e não há botão.
5. **Sem "Vou ver isso na reunião"** nas etapas Taxas, Troca, Estoque e WhatsApp: cada etapa oferece só "Enviar a planilha modelo" ou "Preencher na grade" (no WhatsApp, só a conexão pelo QR, sem pergunta). Na Revisão sai o grupo "Para a reunião" e a trilha não mostra mais o estado "Na reunião".
6. **Lojas que já tinham marcado "na reunião"**: a marca deixa de valer. Etapa vazia volta a contar como pendente; etapa preenchida segue completa. Loja já liberada continua atendendo normalmente (só muda o progresso de Minha loja).

## Regras de negócio (com exemplos)
| Situação | Resultado esperado |
|---|---|
| Opção ligada, última leitura boa do ERP em 18/12 14:32 | Quadro "Taxas do ERP, atualizadas em 18/12/2026 às 14:32", grade só leitura, botão "Puxar taxas do ERP agora" |
| ERP conectado, opção desligada, grade com taxas digitadas | Quadro "Taxas digitadas pela loja", grade editável, botão visível |
| Clicar no botão com a opção desligada | Pede confirmação; ao confirmar, liga a opção, puxa e a grade vira só leitura com as taxas do ERP |
| Clicar no botão com as taxas já vindo do ERP | Puxa sem confirmação; "Taxas atualizadas do ERP"; a data anda |
| ERP responde sem taxa de cartão | "O ERP não tem taxas de cartão cadastradas; vale a grade"; grade editável, valores como estavam |
| ERP fora do ar ou chave recusada | "Não foi possível puxar as taxas do ERP: <motivo>"; grade e data como estavam |
| Loja sem conexão com o ERP ou sem chave | "Taxas digitadas pela loja", sem botão |
| Etapa Troca vazia, antes marcada "na reunião" | Volta a pendente; a Revisão a lista como pendente |
| Etapa Estoque preenchida, antes marcada "na reunião" | Segue completa |
| Etapa WhatsApp | Mostra direto a conexão pelo QR, sem a pergunta "Como você prefere fazer isto?" |

## Casos de borda
- Dois cliques seguidos no botão → o botão fica desabilitado enquanto puxa; um pedido só.
- A sincronização automática roda enquanto o dono olha a tela → o quadro mostra o estado da última carga; o botão recarrega tudo.
- Vendedor (login sem acesso a Ajustes) → não vê a aba, como hoje.
- Loja com a conexão salva mas a chave removida → sem botão (conta como sem ERP).
- Loja que ainda não enviou o Onboarding e tinha etapas "na reunião" → essas etapas viram pendentes e o envio só sai depois de preenchê-las.

## Fora do escopo
- Puxar o estoque por esse botão (continua no "Sincronizar agora" da Conexão com o ERP).
- Mudar a regra de como as formas de pagamento do ERP viram a tabela de taxas (spec 038).
- Botão de puxar em Troca ou Estoque.
- A reunião de liberação com a equipe (o aviso "a IA começa a atender depois da reunião" continua).
- Apagar a coluna das abas adiadas no banco (fica sem uso; sai numa limpeza futura).

## Critérios de aceite
- [ ] **Dado** taxas vindas do ERP **quando** abro a aba Taxas **então** vejo "Taxas do ERP, atualizadas em <data e hora>" e a grade só leitura.
- [ ] **Dado** taxas digitadas pela loja **quando** abro a aba Taxas **então** vejo "Taxas digitadas pela loja" e a grade editável.
- [ ] **Dado** loja com o ERP conectado **quando** abro a aba Taxas **então** vejo o botão "Puxar taxas do ERP agora"; **dado** loja sem ERP (ou sem chave) **então** não vejo o botão.
- [ ] **Dado** taxas digitadas pela loja e o ERP conectado **quando** clico no botão **então** o painel pede confirmação e, ao confirmar, a opção do ERP é ligada, as taxas do ERP entram e aparece "Taxas atualizadas do ERP".
- [ ] **Dado** o ERP sem taxa de cartão **quando** clico no botão **então** vejo "O ERP não tem taxas de cartão cadastradas; vale a grade" e a grade não muda.
- [ ] **Dado** o ERP fora do ar ou a chave recusada **quando** clico no botão **então** vejo "Não foi possível puxar as taxas do ERP" com o motivo e a grade não muda.
- [ ] **Quando** clico no botão **então** o estoque não é sincronizado (só as taxas).
- [ ] **Dado** as etapas Taxas, Troca, Estoque e WhatsApp **quando** abro cada uma **então** não existe a opção "Vou ver isso na reunião"; a Revisão não tem o grupo "Para a reunião".
- [ ] **Dado** uma loja que marcou Troca "na reunião" com a grade vazia **quando** abro Minha loja **então** a Troca aparece pendente.
- [ ] **Dado** o pedido antigo de adiar uma etapa (rota `PUT /onboarding/adiadas`) **então** ele não existe mais.

## Questões em aberto
- Nenhuma (respondidas na entrevista de 2026-12-18).

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-18 | Rascunho inicial |
