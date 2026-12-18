# PRD 059 — Momento do preço sem colagem e oferta da opção única

- **Status:** aprovado em 2026-12-18
- **Tech-spec:** [tech-spec.md](tech-spec.md)
- **Jira:** tarefa [EQ-449](https://otochpower.atlassian.net/browse/EQ-449) (subtarefas EQ-459 a EQ-461)

## Pedido original
> eu acho que podemos remover essa inserçao da frase do valor pelo codigo. Caso o cliente perguntou do valor do iphone, devemos passar apenas na ficha final ou caso ele peça uma 2 vez. O que acha?

Contexto (2026-12-18): o dono sente a conversa "muito engessada". Na análise do que o código muda na resposta da IA, a frase do valor colada pelo código no meio do texto da IA foi apontada como a parte que mais soa fora do tom. O dono aprovou a sugestão do orquestrador (valor com o produto definido ou no 2º pedido; a ficha final continua igual) e pediu para juntar a [EQ-449](https://otochpower.atlassian.net/browse/EQ-449) (opção única), que mexe no mesmo trecho da conversa.

## Problema
1. **Valor colado.** Quando o cliente pede o preço e a IA esquece o valor mesmo depois de reescrever, o código cola a frase pronta do valor antes da última pergunta da IA. O mesmo vale para a estimativa da troca. O texto fica com duas vozes: a da IA e a frase pronta enfiada no meio.
2. **O cliente que insiste não recebe nada.** Desde a spec 023 o 2º pedido não libera mais o valor: enquanto faltar capacidade, condição ou a data da compra, a IA só pergunta o que falta, por mais que o cliente peça. Na regra de 2026-11-30 o 2º pedido liberava um "a partir de".
3. **Opção única confirmada sozinha** (caso real do dono, 2026-12-17, teste local): o cliente disse "quero um iphone 17 pro max", sem capacidade nem cor. O estoque tinha uma única opção (256GB Azul intenso, novo); o sistema a confirmou como a escolha do cliente, a IA elogiou "a escolha" e passou para a data. O cliente nunca escolheu.

## Objetivo
A conversa fica mais natural no trecho que vai da escolha do aparelho até o preço: o valor sai na voz da IA, na hora certa (produto definido ou o cliente pediu de novo), e o aparelho só vira a escolha do cliente quando ele aceita.

## Quem usa
Cliente final no WhatsApp ou no webchat; indiretamente o dono da loja e o vendedor, que leem a conversa no painel.

## Como deve funcionar
1. **1º pedido de preço** com o produto ainda não definido: a IA reconhece o pedido com as palavras dela e pergunta o próximo detalhe ("Te passo o valor certinho, é 128 ou 256GB?"). O pedido fica guardado.
2. **Produto definido** (modelo, capacidade, condição e cor) e a **data da compra** respondida, com o pedido guardado: o valor sai, sem esperar a troca e o pagamento. A data continua vindo antes do preço, como hoje ("ainda não sei" vale).
3. **2º pedido de preço** com o valor ainda não dado: o valor sai na hora, mesmo sem a data. Se o produto está definido, sai o valor dele; se falta capacidade, condição ou cor, sai "a partir de" com a opção mais barata entre as que batem com o que o cliente já disse. Na mesma mensagem vem a pergunta do que falta (a data ou o detalhe do aparelho).
4. **Ficha final** (proposta completa, com troca e pagamento): continua igual.
5. **Sem colagem:** se a IA esquecer o valor (do aparelho ou da estimativa da troca) quando ele deveria sair, o sistema pede que ela reescreva, uma vez. Se ainda faltar, a resposta sai como ela escreveu e o caso fica marcado na Qualidade da IA. O código não cola mais frase de valor no texto.
6. **Opção única:** o cliente pediu um modelo sem dizer tudo e o estoque tem uma única opção. A IA oferece: "No momento só tenho o iPhone 17 Pro Max de 256GB na cor Azul intenso, serve pra você?". O aparelho só vira a escolha do cliente quando ele aceita; só então vem o elogio da escolha.
7. **Recusa da opção única:** a IA pergunta o que ele queria diferente (cor, capacidade) e oferece um modelo parecido do estoque.

## Regras de negócio (com exemplos)
| Situação | Resultado esperado |
|---|---|
| "quanto tá o iPhone 16?" (1º pedido), sem capacidade | Nenhum valor. A IA reconhece o pedido e pergunta a capacidade. O pedido fica guardado |
| Cliente responde "256" sem pedir de novo, ainda falta condição | Nenhum valor. A IA pergunta a condição (o 2º pedido é só quando ele pede de novo) |
| "e o valor?" (2º pedido), sem capacidade; o iPhone 16 tem 128GB a R$ 4.299 e 256GB a R$ 4.999 no Pix | "a partir de R$ 4.299 no Pix" (o 128GB) e, na mesma mensagem, a pergunta da capacidade |
| 2º pedido, produto definido, sem a data | O valor exato do aparelho e, na mesma mensagem, "pra quando você pensa em comprar?" |
| Produto definido, data respondida, pedido guardado | O valor exato sai na resposta, sem esperar troca e pagamento |
| Produto definido, data respondida, o cliente nunca pediu o preço | Como hoje (o valor sai depois da data, no fluxo normal) |
| A IA esqueceu o valor que devia sair | Pedido de reescrita, uma vez; se faltar de novo, sai como está e a Qualidade marca. Nada colado |
| A avaliação do usado fechou e a IA esqueceu a estimativa da troca | Pedido de reescrita, uma vez; se faltar de novo, sai como está. Nada colado |
| "quero um iphone 17 pro max"; estoque com só o 256GB Azul intenso novo | "No momento só tenho o iPhone 17 Pro Max de 256GB na cor Azul intenso, serve pra você?". Não confirma, não elogia |
| Cliente aceita a opção única ("serve", "pode ser") | O item vira a escolha; a IA elogia e segue (data) |
| Cliente recusa a opção única ("queria preto") | A IA pergunta o que mudaria ou oferece um modelo parecido do estoque. O item não é confirmado |
| "quero o 17 pro max 256 azul intenso novo" e é a única opção | Confirma direto, como hoje (o cliente já disse tudo) |
| Várias opções compatíveis | Lista as opções disponíveis, como hoje |

## Casos de borda
- O cliente pede o preço duas vezes na mesma mensagem ("quanto tá? qual o valor?") → conta como um pedido só.
- O valor saiu e depois o cliente muda de modelo e pede o preço → a contagem recomeça para o novo aparelho.
- 2º pedido com o estoque fora do ar → a mesma resposta de hoje para o estoque fora (nenhum valor inventado).
- 2º pedido com cores de preços diferentes e cor não escolhida → "a partir de" com a cor mais barata e a pergunta da cor.
- Opção única com o cliente já tendo recusado aquela cor → a cor recusada não é oferecida (regra atual das cores recusadas); sem outra opção, a IA diz que no momento não tem e pergunta o que mais serviria.
- O vendedor assumiu a conversa → nada muda (a IA não responde).

## Fora do escopo
- Encomenda quando não há estoque ([EQ-147](https://otochpower.atlassian.net/browse/EQ-147)).
- Mudanças na ficha final, no desconto, na negociação e no concorrente.
- As outras colagens do código (cor mais barata, frases apagadas pela validação da saída) e o decisor do próximo passo como um todo.
- A trava da data para o valor no 1º pedido (continua como hoje).

## Critérios de aceite
- [ ] **Dado** o cliente pediu o preço uma vez e o produto não está definido **quando** a IA responde **então** não sai nenhum valor e o pedido fica guardado.
- [ ] **Dado** o pedido guardado e o valor não dado **quando** o cliente pede o preço de novo sem capacidade **então** sai "a partir de" com o menor preço entre as opções que batem e a pergunta da capacidade na mesma mensagem.
- [ ] **Dado** o produto definido, sem a data **quando** o cliente pede o preço pela 2ª vez **então** sai o valor exato e a pergunta da data na mesma mensagem.
- [ ] **Dado** o produto definido, a data respondida e o pedido guardado **quando** a IA responde **então** o valor exato sai, sem esperar a troca.
- [ ] **Dado** o valor (ou a estimativa da troca) devia sair **quando** a IA esquece mesmo depois da reescrita **então** a resposta sai sem nenhuma frase colada pelo código e a Qualidade registra a falta.
- [ ] **Dado** o cliente pediu um modelo sem capacidade nem cor e há uma única opção **quando** a IA responde **então** ela oferece a opção ("serve pra você?"), o item não fica confirmado e não há elogio da escolha.
- [ ] **Dado** a opção única oferecida **quando** o cliente aceita **então** o item vira a escolha e a IA segue para a data.
- [ ] **Dado** a opção única oferecida **quando** o cliente recusa **então** o item não é confirmado e a IA pergunta o que mudaria ou oferece um modelo parecido.
- [ ] **Dado** o cliente disse modelo, capacidade, cor e condição da única opção **quando** a IA responde **então** o item é confirmado direto.
- [ ] A conversa do dono de 2026-12-17 (opção única) vira teste de regressão e caso no eval de passo (regra 8).

## Questões em aberto
- O que conta como "2º pedido"? — suposição adotada: cada mensagem do cliente que pede preço conta uma vez, enquanto o valor daquele aparelho ainda não saiu; quando o valor sai (ou o aparelho muda), a contagem recomeça.
- O "a partir de" cita a opção que dá o menor valor ("(128GB)")? — suposição adotada: sim, entre parênteses, para o cliente saber o que está vendo.

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-18 | Rascunho inicial (entrevista: data continua antes no 1º pedido; 2º pedido vence a data; "a partir de" com o menor preço; sem colagem do preço nem da estimativa da troca; EQ-449 na mesma spec; recusa da opção única pergunta o que mudaria) |
