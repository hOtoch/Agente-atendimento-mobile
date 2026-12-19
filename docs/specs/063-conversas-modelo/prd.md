# PRD 063 — Conversas modelo no prompt da IA

- **Status:** aprovado em 2026-12-18
- **Tech-spec:** [tech-spec.md](tech-spec.md)
- **Jira:** [EQ-479](https://otochpower.atlassian.net/browse/EQ-479)

## Pedido original
> Eu quero uma melhora na conversação da IA imediata.

Na revisão das conversas modelo (2026-12-18), o dono aprovou as 5 conversas do documento de revisão e decidiu:
- "lacrado" no lugar de "novo" só na fala da IA;
- com duas opções, as listas simples que o código monta viram frase;
- quando o cliente não tem certeza do aparelho, a IA pergunta mais antes de recomendar. Nas palavras dele: "Para casos em que o cliente não tem certeza do aparelho, devemos iniciar esse comportamento mais questionativo com o cliente. Quando o cliente já informa o aparelho que deseja, não precisamos seguir nesse caminho."

## Problema
A IA conversa com cara de formulário. O prompt fixo tem 3.594 palavras, com 134 restrições ("nunca", "não", "só") e um único exemplo de frase. O tom sai de proibições, não de exemplos de como um bom vendedor conduz.

Nas edições do dono, três diferenças apareceram em relação a como a IA fala hoje:
- o vendedor diz "lacrado", "a gente tem", "descontinho"; a IA diz "novo";
- com duas opções, o vendedor fala numa frase ("Temos de 256GB e de 512GB"); a IA manda lista em tópicos;
- quem compra sem saber o modelo ("um celular pra minha mãe", "um iPhone") recebe direto a pergunta do orçamento, sem a IA entender para que o aparelho vai servir.

## Objetivo
A IA conduzir a conversa como um bom vendedor da loja, aprendendo com 5 conversas modelo aprovadas pelo dono, sem mudar nenhuma regra de negócio (preço, troca, desconto, fechamento).

## Quem usa
- **Cliente final** no WhatsApp, Instagram e chat do site: é quem lê a conversa.
- **Dono da loja:** avalia no simulador se a conversa ficou mais natural.

## Como deve funcionar
1. As instruções fixas da IA ganham 5 conversas modelo: cliente direto, cliente que pechincha, cliente indecisa comprando para a mãe, cliente formal com troca e fechamento. Elas aparecem como "jeito de conduzir", não como roteiro para copiar, e os valores aparecem como lacunas, porque saem sempre do código.
2. Na fala dela, a IA chama o aparelho novo de "lacrado" e usa o jeito de falar do mercado ("a gente tem"). Os textos que o código monta (lista de opções, ficha de confirmação, fechamento) continuam dizendo "novo".
3. Com duas opções de cor, capacidade ou condição, a resposta fala numa frase. Com três ou mais, fala em lista.
4. Quando o cliente não sabe o aparelho que quer (só diz a marca ou pede uma indicação), a IA pergunta primeiro para que ele vai usar e depois quanto quer investir. Quando o cliente já disse o modelo, a IA segue direto pelas etapas do aparelho. Isso vale para todas as lojas, no ritmo direto e no consultivo.
5. Nenhuma regra atual do prompt sai nesta fase. O corte das regras que os exemplos já cobrem fica para depois do eval de naturalidade (EQ-486).

## Regras de negócio (com exemplos)
| Situação | Resultado esperado |
|---|---|
| Cliente: "queria um iphone" (só a marca, sem modelo) | A IA pergunta o uso numa pergunta só ("Vai usar mais pra quê: tirar foto, trabalhar ou só redes sociais?"). No turno seguinte, pergunta o orçamento. Depois recomenda |
| Cliente: "queria ver um celular pra minha mãe" e a IA pede uma recomendação sem marca | A IA pergunta o uso antes de perguntar a marca ou o orçamento |
| Cliente: "tem iphone 15 pro max?" | A IA segue para a capacidade, sem perguntar o uso (loja de ritmo direto) |
| Cliente já disse o uso ("é pra minha mãe tirar foto") e não disse o modelo | A IA não pergunta o uso de novo: vai ao orçamento |
| A IA perguntou o uso e o cliente respondeu outra coisa | A pergunta do uso não se repete: a IA segue para o orçamento |
| Loja no ritmo consultivo, cliente já escolheu o modelo | Igual a hoje: o uso vem antes do preço, se ainda não foi dito |
| Duas cores no estoque para a capacidade escolhida | "Tem no titânio preto e no titânio branco." (frase) |
| Três cores ou mais | Lista em tópicos, uma cor por linha (como hoje) |
| Cliente pediu a bateria das cores do seminovo | Lista em tópicos, cada cor com a sua bateria (como hoje), mesmo com duas cores |
| A IA fala de um aparelho novo na fala dela | "O 15 Pro Max lacrado"; a ficha e o fechamento continuam com "novo" |
| A IA copia a lacuna de um exemplo ("[preço à vista]") na resposta | O código tira a frase antes de enviar (como faz hoje com campo vazio) e registra a correção |
| Loja com perfil "sem emoji" | O código continua tirando todos os emojis, inclusive os que a IA imitar dos exemplos |
| Loja com a opção "mostrar valor da troca" desligada (o padrão) | A IA dá só o preço final com a troca, como o exemplo 4 mostra |

## Casos de borda
- A IA repete a mesma frase de um exemplo em toda conversa → os exemplos são variados entre si e marcados como "jeito de conduzir"; o eval de passo real roda no deploy e avisa se a conversa piorou.
- O exemplo mostra um passo e o objetivo do turno manda outro → vale o objetivo do turno. Cada exemplo mostra o objetivo que a IA estava seguindo, para ela aprender a seguir o objetivo, não a ordem do exemplo.
- Cliente fala a marca e o modelo juntos depois da pergunta do uso ("quero o 13 mesmo") → a IA segue pelo modelo, sem insistir no orçamento.
- Cliente não responde o uso nem o orçamento → as perguntas não se repetem (regra de hoje).
- O cliente responde "pode ser" (ou "sim", "serve") à única opção que a IA ofereceu → o aparelho fica confirmado e a IA segue; a oferta não se repete (caso da avaliação local de 2026-12-19).
- Prompt maior → cerca de 1,3 mil tokens a mais nas instruções fixas, que ficam no cache. Estimativa: US$ 0,005 a US$ 0,01 a mais por conversa, sobre ~US$ 0,079 hoje.

## Fora do escopo
- Cortar regras do prompt (depois do eval de naturalidade, EQ-486).
- "Lacrado" nos textos que o código monta: lista de opções, ficha e fechamento (EQ-480 tira esses textos prontos).
- O objetivo do turno como intenção, e não pergunta obrigatória (EQ-481), além do caso do cliente que não sabe o aparelho.
- Expressões regionais: ficam para quando chegarem os casos reais. O campo "expressões" do perfil de atendimento já existe e não muda.
- Repassar ao vendedor as dúvidas que aparecem depois do acordo.

## Critérios de aceite
- [ ] **Dado** o prompt fixo **então** ele traz as 5 conversas modelo aprovadas, marcadas como jeito de conduzir, com valores só em lacunas e com o objetivo do turno em cada fala da IA.
- [ ] **Dado** o prompt fixo **então** ele orienta a IA a dizer "lacrado" para aparelho novo na fala dela, e a falar numa frase quando há duas opções.
- [ ] **Dado** um cliente que só disse a marca, sem uso dito nem perguntado **quando** o código decide o passo do turno **então** o passo é o uso, e o orçamento fica para o turno seguinte.
- [ ] **Dado** um cliente que pediu indicação sem marca **quando** a recomendação devolve a pergunta da marca **então** o passo é o uso antes da marca.
- [ ] **Dado** um cliente que disse o modelo **quando** o código decide o passo **então** o uso não é perguntado (loja de ritmo direto).
- [ ] **Dado** o uso já dito ou já perguntado **então** o passo segue para o orçamento ou a marca, sem repetir o uso.
- [ ] **Dado** duas cores **quando** a IA consulta o estoque **então** o texto das cores é uma frase; com três ou mais, lista; com a bateria pedida, lista.
- [ ] **Dado** uma resposta da IA com uma lacuna entre colchetes ("[preço à vista]") **então** o código tira a frase antes de enviar e registra a correção.
- [ ] **Dado** o eval de passo fake **então** ele fica verde; o real roda no deploy (CD).
- [ ] **Dado** o projeto rodando no local **quando** o dono refaz as 5 conversas no simulador **então** a IA conduz no jeito dos exemplos (avaliação do dono antes do merge).

## Questões em aberto
- O que conta como "o cliente não sabe o aparelho"? — suposição adotada: só a marca ("um iPhone", "tem Samsung?") ou pedido de indicação sem modelo. Modelo fora do estoque não conta: o cliente sabia o que queria.

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-18 | Rascunho inicial |
| 2026-12-19 | Caso de borda do aceite curto à opção única (avaliação local do dono) |
