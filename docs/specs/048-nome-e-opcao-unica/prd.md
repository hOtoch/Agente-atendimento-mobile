# PRD 048 — Nome antes do preço e confirmação da opção única

- **Status:** aprovado em 2026-12-15
- **Tech-spec:** [tech-spec.md](tech-spec.md)
- **Jira:** [EQ-342](https://otochpower.atlassian.net/browse/EQ-342) (subtarefas EQ-343, EQ-344 e EQ-345)

## Pedido original
> eu discordo, pois pedir o nome do cliente é essencial antes de passarmos o valor de cara.

> nesse caso eu nao concordo com uma decisao antes da ultima resposta, que foi essa do consultar_estoque. Mesmo com um unico aparelho no estoque encontrado na busca feita pela IA utilizando a entrada do cliente, devemos solicitar uma confirmaçao do cliente antes de afirmar que o mesmo iria comprar. Exemplo nesse caso, ao inves de "Tenho o iPhone 15 256GB Azul. Você vai dar um aparelho usado na troca?" , o ideal seria "No momento tenho apenas uma unidade do iPhone 15 de 256gb: * iPhone 15 256gb Azul (Novo) Podemos prosseguir com essa opçao?"

(O dono, revisando o eval da IA em 2026-12-15.)

## Problema
Dois comportamentos da IA vão contra o jeito de vender da loja. Os dois vêm de regras do código, não de deslizes da IA.

1. **O preço sai antes do nome.** O código manda a IA perguntar o nome uma vez, mas não segura nenhum valor até o cliente responder. No caso "Compra só daqui a 20 dias", o cliente escreveu "quero um iphone 15 de 256gb, sem troca, só vou comprar daqui a 20 dias, pago no Pix". Em uma das tentativas a IA respondeu com o preço; na outra, pediu o nome e não deu o preço. O eval premiou a resposta com o preço.
2. **Com uma única opção no estoque, a IA decide pelo cliente.** Quando a busca chega a um aparelho só, o código já o marca como escolhido e manda a IA "dizer qual é, sem perguntar, e seguir". O cliente pediu "iPhone 15 de 256GB" e a IA respondeu "Tenho o iPhone 15 256GB Azul. Você vai dar um aparelho usado na troca?", como se ele já tivesse aceitado o azul.

Os casos do eval de passo foram escritos com o comportamento de hoje: 24 casos têm, no histórico, a IA confirmando sozinha a opção única, e 17 esperam um valor sem o nome do cliente.

## Objetivo
A IA só passa valores depois de saber o nome do cliente (ou de tê-lo pedido uma vez), e só considera um aparelho escolhido depois de o cliente aceitá-lo, quando foi a busca que completou a escolha. O eval passa a cobrar essas duas regras.

## Quem usa
Cliente final no WhatsApp e no chat da loja. O dono da loja, que vê o resultado nas conversas e no kanban, e o admin, que revisa o eval.

## Como deve funcionar
1. O cliente pede um aparelho, por exemplo "quero um iPhone 15 de 256GB".
2. A IA consulta o estoque.
   - **Várias opções:** como hoje, ela lista e o cliente escolhe.
   - **Uma opção só, e o cliente já disse modelo, capacidade e cor** (e existe exatamente esse aparelho): como hoje, a IA segue sem perguntar.
   - **Uma opção só, mas foi a busca que completou a escolha** (o cliente não disse a cor, disse "tanto faz", ou não disse a capacidade): a IA mostra a opção e pergunta se pode prosseguir:
     > No momento tenho apenas esta opção do iPhone 15 de 256GB:
     > • iPhone 15 256GB Azul (Novo)
     >
     > Podemos prosseguir com essa opção?
3. O cliente aceita: o aparelho fica escolhido e a IA segue.
   O cliente não aceita: a IA mostra o que mais existe do mesmo modelo (outras capacidades, cores ou seminovo) e, se não houver nada, oferece aparelhos equivalentes, como já faz com modelo em falta.
4. Se a IA ainda não sabe o nome do cliente, ela pergunta o nome **depois** de o aparelho estar escolhido e **antes** de qualquer valor. Uma pergunta por mensagem.
5. O cliente diz o nome: a IA segue com a qualificação e, quando a ficha estiver completa, passa o preço chamando o cliente pelo nome.
   O cliente não diz o nome (ignora ou se recusa): na mensagem seguinte a IA segue normalmente e libera os valores, sem perguntar o nome de novo.

## Regras de negócio (com exemplos)
| Situação | Resultado esperado |
|---|---|
| Chat web, primeira mensagem: "quero um iphone 15 de 256gb, sem troca, só vou comprar daqui a 20 dias, pago no Pix". O estoque tem só o iPhone 15 256GB Azul novo | A IA mostra a opção ("No momento tenho apenas esta opção do iPhone 15 de 256GB: • iPhone 15 256GB Azul (Novo). Podemos prosseguir com essa opção?"). **Não** passa preço nem dá o aparelho como escolhido |
| Cliente responde "sim" à opção, nome ainda desconhecido | O aparelho fica escolhido; a IA pergunta como pode chamar o cliente. Ainda sem preço |
| Cliente responde "Pode me chamar de Ana" | A IA registra o nome e segue (com a ficha completa, passa a proposta: "Ana, …") |
| Cliente responde "pra que meu nome? quanto fica?" (não diz o nome) | A IA segue e passa o preço, sem perguntar o nome de novo |
| WhatsApp com perfil "Marcos" | O nome já é conhecido: a IA não pergunta e não segura o preço por causa do nome |
| Cliente diz o nome sozinho no começo ("oi, sou o João") | A IA não pergunta o nome; nada fica preso por causa dele |
| "quero o iPhone 15 de 256GB azul" e existe exatamente esse aparelho | A IA segue sem perguntar se pode prosseguir (o cliente escolheu tudo) |
| "quero o iPhone 15 de 256GB, a cor tanto faz" e sobra um só | A IA mostra a opção e pergunta se pode prosseguir |
| "quero o iPhone 16 de 128GB, a cor tanto faz" e a loja tem Preto, Branco e Rosa | A IA separa uma (a mais cara) e pergunta: "Separei o iPhone 16 128GB Branco (Novo) para você. Podemos prosseguir com essa opção?". Não diz "apenas esta opção" (decisão do dono, 2026-12-16) |
| Cliente diz "não, queria preto" para a opção única | A IA mostra o que mais existe do iPhone 15 (outras capacidades, cores, seminovos); sem nada, oferece equivalentes |
| Há 3 unidades iguais do iPhone 15 256GB Azul novo | Aparecem como uma opção só, com a mesma frase ("apenas esta opção") |
| Nome desconhecido e o cliente manda um orçamento ("até 3 mil, o que tem?") | A lista de sugestões sai **sem preço** até a IA ter perguntado o nome; depois, com preço |
| Nome desconhecido e a avaliação do usado termina | O valor da troca só sai depois de a IA ter perguntado o nome |

"Valor" quer dizer qualquer valor em reais do aparelho ou da compra: preço do aparelho, proposta com parcelas, valor do usado na troca, diferença com a troca, preços da lista de sugestões e valores de desconto ou de contraproposta.

## Casos de borda
- O cliente pede o preço antes de o aparelho estar escolhido → a trava de hoje continua (o preço depende do aparelho e da data); a IA mostra a opção e pergunta se pode prosseguir.
- O cliente insiste no preço depois de a IA ter pedido o nome e ele não respondeu → libera (a pergunta do nome sai uma vez só).
- O cliente aceita a opção e diz o nome na mesma mensagem ("pode sim, sou a Ana") → aparelho escolhido e nome registrado; a IA segue.
- A opção única é seminovo → mostra como hoje (com a bateria) e pergunta se pode prosseguir.
- O cliente muda de aparelho depois de aceitar → a escolha é desfeita como hoje e a nova busca segue as mesmas regras.
- Capacidade, condição ou cor únicas nas etapas intermediárias → a IA continua dizendo sem perguntar; a pergunta "podemos prosseguir?" vem só quando sobra um aparelho e a busca completou a escolha.
- Cliente volta dias depois → o nome e o aparelho escolhido continuam na ficha.

## Fora do escopo
- Mudar a forma de pegar o nome pelo perfil do WhatsApp (decisão de 2026-12-11).
- Mudar a ordem das etapas do estoque (capacidade → condição → cor) e a trava da data (spec 037).
- Pedir o nome mais de uma vez.
- Mudar a tela do eval.

## Critérios de aceite
- [ ] **Dado** o chat web sem nome e o estoque com um só iPhone 15 256GB (Azul, novo), **quando** o cliente pede "iphone 15 de 256gb", **então** a resposta mostra a opção, pergunta se pode prosseguir e o aparelho não fica escolhido.
- [ ] **Dado** a opção única mostrada, **quando** o cliente aceita, **então** o aparelho fica escolhido e, sem nome conhecido, a próxima pergunta é o nome.
- [ ] **Dado** a opção única mostrada, **quando** o cliente recusa, **então** a IA mostra as outras opções do modelo ou equivalentes, e nada fica escolhido.
- [ ] **Dado** o cliente que disse modelo, capacidade e cor, e existe exatamente esse aparelho, **quando** a IA consulta o estoque, **então** ele fica escolhido sem a pergunta.
- [ ] **Dado** nome desconhecido e ainda não pedido, **quando** a ficha permitiria passar um valor (preço, proposta, troca, sugestões com preço, desconto), **então** o valor não sai e a IA pergunta o nome.
- [ ] **Dado** o nome já pedido e o cliente sem responder, **quando** ele pede o preço, **então** o valor sai e o nome não é pedido de novo.
- [ ] **Dado** o nome conhecido (perfil do WhatsApp ou dito pelo cliente), **então** nenhum valor é segurado por causa do nome.
- [ ] **Dado** o eval de passo, **quando** roda no modo falso, **então** os casos refletem as regras novas (histórico com a confirmação da opção e o nome pedido antes do valor) e há casos novos para as duas regras, entre eles o "Compra só daqui a 20 dias" esperando a opção mostrada e nenhum valor.

## Questões em aberto
- "Valor" inclui o desconto da oportunidade única ("você ganha R$ 100,00 de desconto") — suposição adotada: sim, é um valor e espera o nome como os outros.

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-15 | Rascunho inicial; aprovado pelo dono |
| 2026-12-16 | Implementada (EQ-343, EQ-344 e EQ-345) |
| 2026-12-16 | Revisão do PR #486: com "tanto faz" e várias opções, o texto é "Separei o … para você. Podemos prosseguir com essa opção?" (decisão do dono) |
