# PRD 032 — Cliente não fica sem resposta depois do vendedor (opções da loja)

- **Status:** aprovado em 2026-12-12
- **Tech-spec:** [tech-spec.md](tech-spec.md)
- **Jira:** SCRUM-138, épico SCRUM-185 (M42)

## Pedido original
> SCRUM-138 — Cliente não fica sem resposta depois de passar para o vendedor (opções da loja). Prioridade P1, antes de ligar a IA no cliente. Decisão do dono (2026-12-11): os dois casos em que o cliente fica sem resposta viram opções da loja, na mesma tela do "Retorno da IA": [A] "A IA volta mesmo que o vendedor já tenha falado" (cada mensagem do cliente sem resposta do vendedor reabre o prazo) e [B] "A IA retoma se o cliente ficou esperando calado" (passado o prazo desde a transferência sem o vendedor falar, a IA retoma, avisa que o vendedor está ocupado e segue o atendimento). "Nunca" continua desligando tudo.

## Problema
Hoje, quando a conversa passa ao vendedor, a IA só volta sozinha (prazo da loja em Configurações > Follow-up > "Retorno da IA", 2 a 60 min, padrão 5) se **o vendedor não falou nada** desde a transferência **e** o cliente escreveu depois dela. Isso deixa o cliente sem resposta em três situações:

1. **O vendedor falou uma vez e sumiu.** Basta uma mensagem do vendedor (inclusive pelo celular da loja) para a IA nunca mais voltar. O cliente pergunta de novo e ninguém responde.
2. **O cliente ficou calado** depois de "o vendedor já te responde". Como ele não escreveu de novo, não conta como espera, e o follow-up não age com a conversa no vendedor.
3. **Espera velha.** Depois de um deploy ou de o sistema parar por um tempo, espera mais velha que prazo + 60 min é ignorada.

## Objetivo
Depois da transferência, o cliente sempre volta a ser atendido, pela IA se o vendedor não aparecer, do jeito que a loja escolher.

## Quem usa
- Dono da loja: liga ou desliga as duas opções e ajusta o prazo na tela do Retorno da IA.
- Cliente final no WhatsApp: não fica sem resposta.
- Vendedor: continua tendo prioridade enquanto responde; é avisado quando a IA reassume (como hoje).

## Como deve funcionar
1. Na tela do Retorno da IA, abaixo do prazo, aparecem duas opções, **as duas ligadas por padrão** (lojas novas e existentes):
   - **A — "A IA volta mesmo que o vendedor já tenha falado"**: usa o prazo do retorno (2 a 60 min, padrão 5).
   - **B — "A IA retoma se o cliente ficou esperando calado"**, com prazo próprio: **padrão 15 min, de 5 a 120 min**.
2. "A IA nunca volta" continua desligando tudo, inclusive as duas opções.
3. **Opção A:** se o vendedor já falou e depois o cliente mandou mensagem que o vendedor não respondeu, a IA volta quando o prazo do retorno vence, contado da primeira mensagem do cliente sem resposta. Cada nova fala do vendedor responde o cliente e zera a espera.
4. **Opção B:** se o cliente não escreveu nada depois da transferência e o vendedor não falou, passado o prazo de B a IA retoma **uma vez** por transferência. Manda "O vendedor está ocupado agora; enquanto isso eu sigo com você." (ou a variação de hoje para loja fechada) e continua de onde parou (ex.: retoma o aparelho que o cliente queria).
5. A opção B só retoma **no horário da loja**. Fora dele, espera a loja abrir.
6. Quando a IA volta (A ou B), assume a conversa como já faz hoje e o vendedor é avisado.
7. Espera de até **12 h** ainda é atendida (A, B e o retorno normal). Mais velha que isso, não.

## Regras de negócio (com exemplos)
| Situação | Resultado esperado |
|---|---|
| Prazo 5 min, A ligada. Transferência às 10h00, vendedor diz "oi, já vejo" às 10h01, cliente pergunta "e aí?" às 10h03, vendedor calado | Às 10h08 a IA volta e responde |
| Mesmo caso, A desligada | Igual a hoje: a IA não volta (o vendedor já falou) |
| A ligada, vendedor responde o "e aí?" às 10h06 | A IA não volta (o cliente foi respondido) |
| A ligada, o cliente escreve de novo às 10h20 e o vendedor não responde | Às 10h25 a IA volta |
| B ligada (15 min), transferência às 14h00, cliente calado, vendedor calado, loja aberta | Às 14h15 a IA manda "O vendedor está ocupado agora; enquanto isso eu sigo com você." e retoma o assunto |
| B ligada, a IA já retomou o cliente calado nesta transferência e ele segue calado | A IA não retoma de novo (o follow-up normal cuida dele) |
| B ligada, transferência às 21h50, loja fecha às 22h e abre às 9h | Às 9h00 a IA retoma, já que a espera ainda está dentro de 12 h |
| B ligada, transferência às 18h, loja só abre no dia seguinte às 9h | Não retoma: a espera passaria de 12 h |
| B desligada, cliente calado | Igual a hoje: nada acontece |
| Vendedor falou depois da transferência e o cliente ficou calado | B não age (o vendedor está atendendo); A só age se o cliente escrever |
| "A IA nunca volta" escolhido | Nenhum retorno, com as opções ligadas ou não |
| Sistema parado das 10h às 13h com cliente esperando desde 10h05 (prazo 5) | Ao voltar, a IA responde (espera de menos de 12 h) |
| Espera de 13 h | A IA não volta |

## Casos de borda
- Loja sem horário cadastrado → B retoma a qualquer hora (não há horário para respeitar), com a frase "O vendedor te responde assim que puder; enquanto isso eu sigo com você.".
- O vendedor fala no exato minuto do retorno → quem chega primeiro vale; a IA não fala por cima de uma resposta já gravada do vendedor.
- O cliente escreve durante o prazo de B → passa a valer a regra de espera do cliente (retorno normal ou A).
- A loja desliga a opção com uma espera já correndo → vale na próxima rodada (a config da loja é lida a cada vez).
- Com a IA da loja suspensa ou desligada → nada volta (regra atual).

## Fora do escopo
- Follow-up com a conversa no vendedor (o follow-up continua só com a IA).
- Mudar o prazo do retorno normal (2 a 60 min, padrão 5).
- Avisos ao vendedor diferentes dos de hoje.
- Horário de atendimento da IA (SCRUM-143).

## Critérios de aceite
- [ ] **Dado** a opção A ligada, o vendedor que falou uma vez e o cliente que escreveu depois sem resposta, **quando** passa o prazo do retorno, **então** a IA volta.
- [ ] **Dado** a opção B ligada e o cliente calado depois da transferência, **quando** passa o prazo de B sem fala do vendedor e a loja está aberta, **então** a IA manda o aviso e retoma o assunto, uma vez só.
- [ ] **Dado** a opção B ligada e a loja fechada, **quando** a loja abre e a espera tem até 12 h, **então** a IA retoma.
- [ ] **Dado** as opções desligadas, **então** o comportamento é igual ao de hoje.
- [ ] **Dado** "a IA nunca volta", **então** nada volta.
- [ ] **Dado** uma espera de até 12 h (ex.: sistema parado por 3 h), **então** a IA volta; com mais de 12 h, não.
- [ ] Na tela do Retorno da IA, as duas opções aparecem ligadas por padrão, B com o prazo de 15 min (5 a 120), e desaparecem (ou ficam inativas) com "a IA nunca volta".
- [ ] Testes no domínio, no SQL das candidatas e na tela do painel.

## Questões em aberto
- **"Retomar o assunto" na opção B:** a IA recebe um turno sem mensagem nova do cliente. Suposição: o código manda a frase fixa e o turno pede ao LLM que retome de onde parou, sem inventar pedido novo.
- **12 h valem também fora do horário para A e para o retorno normal?** Suposição: sim, como hoje (a IA volta fora do horário dizendo quando a loja abre). Só a opção B espera o horário da loja.

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-12 | Rascunho inicial, com as respostas da entrevista (opções ligadas por padrão, prazo próprio de B 15 min de 5 a 120, B uma vez e só no horário da loja, retomada com aviso e assunto, espera de até 12 h) |
