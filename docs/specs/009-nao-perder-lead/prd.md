# PRD 009 — Não perder lead: plano B no transbordo, menos transbordo e nenhum termo técnico

- **Status:** aprovado em 2026-12-04 · implementado em 2026-12-04 (M21)
- **Tech-spec:** [tech-spec.md](tech-spec.md)
- **Milestone / issue:** M21 — Não perder lead (#218–#224)

## Pedido original
> Spec A — "não perder lead", a partir do relatório da bateria de testes de 2026-12-03. Escopo: (1) plano B no transbordo; (2) menos gatilhos de transbordo; (3) nenhum termo técnico ao cliente.

Origem: relatório externo de uma bateria de testes feita em 02 e 03/12/2026 na loja demo, com 22 personas no chat web, teste de carga e teste no WhatsApp. O relatório não entra no repositório. Esta spec cobre a parte dele que mais perde venda: 7 das 22 conversas terminaram com o cliente falando sozinho.

Na entrevista (2026-12-04), o dono decidiu:
- quando o cliente fica sem resposta depois do transbordo, a IA **assume a conversa de vez**, como no "Devolver" do painel;
- fora do horário da loja, a IA **também volta**, diz quando a loja abre e segue atendendo;
- pedido de brinde **não transfere**: a IA responde e segue a venda;
- o plano B vale **também quando o vendedor clicou em "Assumir" e não mandou mensagem**;
- o tempo de espera fica em **Configurações**: de 2 a 60 min, padrão 5, com a opção "a IA nunca volta sozinha";
- **acordo fechado deixa de transferir a conversa**: a IA continua respondendo as dúvidas do cliente sobre a venda. O vendedor continua sendo escolhido e avisado no WhatsApp com o resumo do pedido, e o lead vai para "Com o vendedor" no kanban.

## Problema
1. **O transbordo vira beco sem saída.** Depois que a conversa passa ao vendedor, a IA não responde mais nada. O cliente recebe "Um vendedor da loja já vai te responder por aqui", no máximo uma vez a cada 10 minutos, e só. No teste, clientes mandaram "alguém vai me responder?" e "oi???" e ficaram sem resposta. Fora do horário, ou com o vendedor ocupado, o lead se perde aqui.
2. **A IA transfere fácil demais.** Hoje ela pode chamar o vendedor sempre que "o assunto foge do escopo". No teste, transferiram:
   - pergunta de brinde, película e carregador;
   - pergunta sobre outra marca que a loja não tem;
   - perguntas de garantia e de entrega;
   - um palavrão junto com um pedido de preço;
   - cliente que só queria vender o usado.
   Somado ao item 1, cada transferência desnecessária virou um cliente sem resposta.
3. **Termo técnico chega ao cliente.** Exemplo do teste: "a consulta ao estoque apresentou um erro". A limpeza de saída já barra "erro interno", JSON e nomes de ferramenta, mas deixa passar frases como essa.

## Objetivo
Nenhum cliente fica sem resposta por mais do que o tempo configurado (padrão 5 min). A IA só transfere quando há motivo de verdade. Nenhuma mensagem fala de erro ou de sistema para o cliente.

## Quem usa
- **Cliente final**, no WhatsApp e no chat web: sempre recebe resposta.
- **Vendedor**: é avisado quando a IA volta a atender um cliente que estava com ele e pode assumir pelo painel.
- **Dono da loja**: escolhe em Configurações o tempo de espera, ou desliga o plano B.

## Como deve funcionar
1. **Transbordo com prazo.** Quando a conversa passa ao vendedor (pedido do cliente, negociação acima do teto, falha da IA etc.) e o cliente manda mensagem, começa a contar o tempo. Se nenhum vendedor falar com o cliente dentro do prazo, contado da primeira mensagem sem resposta:
   - a conversa volta para a IA, como no "Devolver" do painel;
   - a IA responde o que ficou pendente e explica a situação:
     - no horário da loja: "o vendedor está ocupado agora; enquanto isso eu sigo com você";
     - fora do horário: "o vendedor te responde quando a loja abrir, amanhã às 9h; enquanto isso eu sigo com você";
     - loja sem horário cadastrado: "o vendedor te responde assim que puder";
   - o vendedor recebe um aviso no WhatsApp e vê no painel que a IA voltou. Ele pode assumir de novo quando quiser.
2. **O aviso de 1 minuto continua.** A mensagem "Um vendedor da loja já vai te responder…" segue saindo antes do prazo.
3. **Vendedor que falou não perde a conversa.** Se o vendedor mandou alguma mensagem ao cliente desde o transbordo, pelo painel ou pelo celular da loja, a IA não volta sozinha.
4. **Cliente pede pessoa de novo depois que a IA voltou.** A IA diz que o vendedor já foi avisado e segue ajudando. Ela não transfere de novo, e o vendedor recebe um novo aviso.
5. **Acordo fechado.** A IA manda a mensagem final, como hoje, e o vendedor é escolhido e avisado com o resumo do pedido. A conversa continua com a IA, que responde dúvidas como "qual o endereço mesmo?" e "posso pagar metade agora?" com os dados do acordo. Se o cliente mudar o pedido, a IA refaz a proposta, como já faz hoje. O lead vai para "Com o vendedor" no kanban.
6. **Quando a IA transfere.** Só nestes casos:
   - o cliente pediu para falar com uma pessoa (o sistema confere a mensagem do cliente);
   - reclamação ou problema com uma compra já feita (pós-venda);
   - o usado precisa de avaliação na loja e o cliente quer seguir;
   - pedido de desconto acima do que a IA pode dar.
   Qualquer outro motivo é recusado pelo sistema, e a IA responde o cliente.
7. **O que a IA faz em vez de transferir:**
   - **brinde:** "brinde o vendedor vê com você na hora de fechar"; segue a venda, e o pedido vai para o resumo do vendedor;
   - **acessório:** diz que a loja trabalha com celulares e que acessórios o vendedor confirma na loja, e segue;
   - **marca ou modelo que a loja não tem:** diz que não tem e oferece o que tem, como já faz hoje;
   - **pergunta sem dado cadastrado** (garantia, entrega, nota fiscal…): diz que o vendedor confirma esse ponto no fechamento e segue. O assunto vai para o resumo;
   - **palavrão ou cliente irritado:** responde com calma e segue. Só transfere se ele pedir uma pessoa ou reclamar de uma compra.
8. **Nada técnico para o cliente.** Se a resposta da IA falar de erro, falha, sistema ou consulta que deu problema, a frase sai e no lugar vai uma frase nossa, sem termo técnico, como "Não consegui ver isso agora, já te confirmo". As mensagens que as ferramentas devolvem à IA em caso de problema passam a dizer o que falar ao cliente.
9. **Configurações.** Na tela de Configurações, junto do follow-up, fica o campo "Se o vendedor não responder, a IA volta a atender depois de [5] minutos", de 2 a 60, com a opção "A IA nunca volta sozinha". Com a opção marcada, vale o comportamento de hoje.

## Regras de negócio (com exemplos)
| Situação | Resultado esperado |
|---|---|
| Cliente pede "quero falar com um atendente", ninguém responde, prazo de 5 min, dentro do horário | 1 min: aviso "Um vendedor da loja já vai te responder…". 5 min: a conversa volta para a IA, que diz que o vendedor está ocupado e segue ajudando. O vendedor recebe o aviso de que a IA voltou |
| O mesmo, às 22h, com a loja abrindo às 9h | Aos 5 min a IA volta e diz que o vendedor responde quando a loja abrir, amanhã às 9h, e segue ajudando |
| O vendedor respondeu o cliente 2 min depois do transbordo e depois sumiu por 30 min | A IA não volta |
| O vendedor clicou em "Assumir" no painel e não mandou nada | Aos 5 min de espera do cliente, a IA volta |
| Transbordo sem nenhuma mensagem nova do cliente | Nada acontece: só conta quando o cliente está esperando |
| Loja marcou "A IA nunca volta sozinha" | Comportamento de hoje: só o aviso, no máximo a cada 10 min |
| Depois que a IA voltou, o cliente pede uma pessoa de novo | A IA diz que o vendedor já foi avisado e segue ajudando; não transfere de novo; o vendedor recebe novo aviso |
| Acordo fechado; 10 min depois o cliente pergunta "qual o endereço mesmo?" | A IA responde com o endereço do acordo, na hora |
| Acordo fechado | Vendedor escolhido pela distribuição e avisado com o resumo; lead em "Com o vendedor"; a conversa continua com a IA |
| "Vocês dão película de brinde?" | A IA diz que brinde o vendedor vê na hora de fechar e segue; sem transbordo |
| "Tem capinha do 15?" | A IA diz que a loja trabalha com celulares e que acessório o vendedor confirma na loja; sem transbordo |
| "Tem Xiaomi?" com a loja sem Xiaomi | A IA diz que não tem e oferece o que tem; sem transbordo |
| "porra, quanto custa esse iphone 15?" | A IA responde o preço normalmente; sem transbordo |
| "o celular que comprei aí semana passada parou de carregar" | Transbordo (pós-venda) |
| A IA tenta transferir com o motivo "cliente perguntou de garantia" | O sistema recusa e a IA responde o cliente |
| Cliente pede desconto acima do teto da IA | Transbordo (negociação), como hoje; o plano B vale |
| A IA escreve "a consulta ao estoque apresentou um erro, pode repetir?" | A frase técnica sai; vai uma frase nossa sem termo técnico |
| A IA escreve "o iPhone tem o sistema iOS 18" | Fica: "sistema" sem falar de falha não é barrado |

## Casos de borda
- **Vendedor responde pelo celular depois que a IA voltou.** Ele assume, como hoje: a resposta do celular pausa a IA.
- **A IA volta, mas a LLM está fora.** Vale a regra de hoje para falha (mensagem de espera e transbordo `falha_llm`). Na próxima espera, o plano B tenta de novo, no máximo uma vez a cada prazo, para não entrar em laço.
- **Loja não liberada** (situação diferente de "liberado"): nenhum envio automático, como hoje. O Simulador continua isento.
- **Cliente manda várias mensagens durante a espera.** Conta a primeira sem resposta. A IA responde todas juntas, numa resposta só.
- **Prazo mudou no painel durante uma espera.** Vale o prazo da hora da conferência.
- **Conversa com a IA (sem transbordo) e a LLM demorando.** Fora do escopo: o vigia de 60 s de hoje já cobre.
- **Mensagem do vendedor que falhou no envio.** Não conta como resposta.

## Fora do escopo
- Respostas novas para perguntas laterais (nota fiscal, moedas, embalagem…): é a spec C. Aqui a IA só deixa de transferir.
- Preço sem trava (bandeira, data da compra) e anti-repetição de perguntas: spec B.
- Catálogo e equivalentes: spec C.
- Capacidade (pool do banco, workers, carga com 50 conversas): issue separada de infra.
- Horário por vendedor, escala e folga: a distribuição continua considerando todos disponíveis.
- Instagram.

## Critérios de aceite
- [ ] **Dado** uma conversa com o vendedor sem nenhuma fala dele desde o transbordo e prazo de 5 min **quando** o cliente manda mensagem e passam 5 min **então** a conversa volta para a IA, a IA responde o cliente e o vendedor recebe o aviso de que a IA voltou.
- [ ] **Dado** o mesmo cenário fora do horário da loja **quando** passa o prazo **então** a resposta diz quando a loja abre (dia e hora do horário cadastrado) e a IA segue atendendo.
- [ ] **Dado** que o vendedor mandou uma mensagem ao cliente depois do transbordo **quando** o cliente espera mais que o prazo **então** a IA não volta.
- [ ] **Dado** que o vendedor clicou em "Assumir" e não mandou mensagem **quando** o cliente espera o prazo **então** a IA volta.
- [ ] **Dado** a loja com "A IA nunca volta sozinha" **quando** o cliente espera **então** só sai o aviso de hoje (no máximo a cada 10 min).
- [ ] **Dado** que a IA voltou **quando** o cliente pede uma pessoa de novo **então** a IA não transfere, diz que o vendedor já foi avisado e o vendedor recebe novo aviso.
- [ ] **Dado** o acordo fechado **quando** o cliente pergunta o endereço **então** a IA responde com o endereço do acordo; o vendedor foi escolhido e avisado; o lead está em "Com o vendedor".
- [ ] **Dado** um pedido de brinde, acessório, marca que a loja não tem, garantia ou entrega, ou um palavrão junto com pedido de preço **quando** a IA responde **então** não há transbordo.
- [ ] **Dado** a ferramenta de transferir chamada com motivo fora da lista (pedido de pessoa conferido, pós-venda, avaliação na loja, negociação) **quando** executa **então** recusa e orienta a IA a responder o cliente.
- [ ] **Dado** uma mensagem de pós-venda ("o que comprei aí parou de funcionar") **quando** a IA transfere **então** o transbordo acontece.
- [ ] **Dado** uma resposta da IA que fala de erro, falha ou problema de sistema ou de consulta **quando** passa pela limpeza **então** a frase sai, entra a frase nossa, e "sistema iOS" e afins não são barrados.
- [ ] **Dado** a tela de Configurações **quando** o dono muda o prazo (2 a 60) ou marca "nunca volta" **então** vale na próxima conferência; prazo fora de 2 a 60 mostra erro no campo.
- [ ] Roteiro da Power (fake) e eval fake verdes, com casos novos: brinde, acessório, palavrão com preço, pós-venda e acordo fechado seguido de pergunta.

## Questões em aberto
- **Cliente que só quer vender o usado, sem comprar.** Suposição: a IA explica que a loja avalia o usado como parte da troca e pergunta se ele tem interesse num aparelho. Se ele insistir em só vender, cai em "avaliação na loja e cliente quer seguir" e transfere.
- **Texto do aviso ao vendedor quando a IA volta.** Suposição: "O cliente <nome ou contato> esperou <N> min sem resposta e a IA voltou a atender. Assuma pelo painel quando puder: <link>".
- **"Terceiro pedido de desconto" do relatório.** Suposição: continua valendo o teto em degraus de hoje, que na loja demo dá 2 liberações e o 3º pedido transfere.

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-04 | Rascunho inicial |
| 2026-12-04 | Aprovado pelo dono |
| 2026-12-04 | Implementado. O caso de borda "mensagem do vendedor que falhou no envio não conta" ficou fora: o banco não guarda se a mensagem foi enviada (ver decisões da tech-spec) |
