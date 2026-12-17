# PRD 056 — Abertura fixa, voz de vendedora e valor repetido na conversa

- **Status:** aprovado em 2026-12-17
- **Tech-spec:** [tech-spec.md](tech-spec.md)
- **Jira:** tarefa [EQ-430](https://otochpower.atlassian.net/browse/EQ-430) (subtarefas EQ-431 a EQ-436)

## Pedido original
> Analise a conversa abaixo que testei localmente, alguns pontos:
> 1. Acho que podemos deixar fixa a apresentaçao da IA junto com a pergunta do nome da pessoa no inicio de toda conversa.
> 2. A IA as vezes repassa frases como se estivesse explicando o que ela fez no sistema, nesse exemplo: "O iphone 17 ficou confirmado". Ao inves disso, a IA poderia mandar "Vou deixar anotado um iphone 17 preto novo"
>
> Quero que voce me de uma opiniao sobre esses erros que apareceram e como podemos resolver isso sem criar uma correçao no codigo especificamente para esse caso.

Depois da análise, o dono aprovou juntar três frentes numa spec só: abertura fixa, voz de vendedora e valor repetido na conversa.

## Problema
Conversa de teste local de 2026-12-17 (loja demo, ritmo direto, nome do cliente desconhecido):

| Quem | Mensagem |
|---|---|
| Cliente | boa tarde, quanto ta o iphone 17? |
| IA | Boa tarde! Sou a Bia, consultora de vendas da [loja]. Ainda faltam algumas informações pra eu consultar o preço. Como posso te chamar? |
| Cliente | sou o [cliente] |
| IA | [cliente], o iPhone 17 tem só 256GB e está disponível em preto ou Mist Blue. Pra eu passar o valor certinho, quando você pensa em comprar? |
| Cliente | a ideia é que seja semana que vem |
| IA | Boa, semana que vem então. O iPhone 17 256GB novo fica R$ 5.984,05 no Pix ou até 12x de R$ 593,10 no cartão, com 1 ano de garantia do fabricante e nota fiscal. Qual cor você prefere: preto ou Mist Blue? |
| Cliente | preto |
| IA | **O preto ficou confirmado: iPhone 17 256GB novo.** Você tem algum aparelho pra dar na troca? |
| Cliente | tenho nao |
| IA | Beleza, sem aparelho pra troca. **O iPhone 17 256GB novo, preto, fica R$ 5.984,05 no Pix ou até 12x de R$ 593,10 no cartão.** Você prefere pagar à vista ou quer que eu faça uma simulação? |

Três problemas, e nenhum é um caso isolado:
1. **A abertura depende da IA.** Cada conversa começa de um jeito. Na primeira resposta ela ainda explicou o funcionamento interno ("Ainda faltam algumas informações pra eu consultar o preço"). A apresentação e a pergunta do nome são sempre as mesmas; não precisam passar pela IA.
2. **A IA narra o sistema.** "Ficou confirmado", "faltam informações para consultar": ela descreve o que aconteceu na ferramenta, não fala como uma vendedora. A causa é geral (o prompt não pede a voz de loja e os retornos das ferramentas usam palavras de sistema, como `status: confirmado`), então a correção também precisa ser geral.
3. **A IA repete o preço já dito.** O preço saiu na 3ª resposta e voltou igual na 5ª, sem o cliente pedir e sem nada mudar. Hoje a conferência de repetição só olha a resposta imediatamente anterior, e a 4ª resposta não tinha o preço.

## Objetivo
Toda conversa começa com a mesma apresentação, escrita pelo código. A IA fala como vendedora, sem narrar o sistema, e só repete um valor quando há motivo. Tudo isso com regras gerais (prompt, textos das ferramentas, conferências e medição), sem correção feita para esta conversa.

## Quem usa
- **Cliente final:** um começo de conversa claro e sempre igual; uma conversa que soa como uma vendedora, sem números repetidos à toa.
- **Dono da loja:** a apresentação usa a atendente, o papel e o nome da loja que ele já cadastrou em Ajustes.
- **Equipe (admin):** vê na tela Qualidade da IA as respostas com linguagem de sistema.

## Como deve funcionar
1. **Abertura fixa (primeira resposta da conversa).**
   - **Nome do cliente desconhecido:** sai só a mensagem fixa, sem chamar a IA: a saudação da hora, a apresentação (nome e papel da atendente e nome da loja) e "Como posso te chamar?". Vale para os dois ritmos (direto e consultivo). Se o cliente já perguntou algo na primeira mensagem (o preço, por exemplo), a IA responde a isso no turno seguinte, depois que ele disser o nome.
   - **Nome conhecido (vem do WhatsApp):** sai a mensagem fixa com a saudação, o nome do cliente e a apresentação (sem pergunta), e logo depois a resposta da IA, numa mensagem separada.
   - O texto é um modelo nosso, igual para todas as lojas, preenchido com os dados de Ajustes. A loja não edita o texto nesta spec.
   - O emoji segue o perfil da loja: se a loja usa emoji, entra um emoji de cumprimento na apresentação; se não usa, sai sem.
2. **Voz de vendedora.**
   - O prompt fixo ganha a regra: a IA fala como vendedora de loja, sobre o cliente e o aparelho, e nunca descreve o que aconteceu no sistema ("ficou confirmado", "foi registrado", "faltam informações para consultar"). Exemplo do tom esperado: "Vou deixar anotado um iPhone 17 preto novo".
   - Os textos que as ferramentas devolvem para a IA (avisos, instruções e status) são revisados para a linguagem de loja, sem palavras de sistema que a IA tenda a repetir.
   - A conversa acima entra no eval de passo como caso (regra 8): o turno do "preto".
   - A tela Qualidade da IA ganha uma checagem nova, "linguagem de sistema", com uma lista fixa de expressões, sem custo. Cada caso novo que aparecer entra na lista.
3. **Valor repetido na conversa toda.**
   - A IA só repete um valor (preço, parcelas, estimativa da troca, desconto) já dito antes na conversa se:
     - o cliente pediu de novo;
     - o valor mudou (troca, outra condição de pagamento, desconto);
     - é a ficha ou o fechamento (mensagens prontas).
   - Fora disso, a conferência pede uma reescrita, como já faz com a resposta anterior. Nada é cortado (spec 054): se a reescrita não resolver, a resposta sai e o caso fica registrado.

## Regras de negócio (com exemplos)
| Situação | Resultado esperado |
|---|---|
| 1ª mensagem "boa tarde, quanto ta o iphone 17?", às 16h, sem nome do WhatsApp, atendente Bia, papel "consultora de vendas", loja Conecta Cell, loja sem emoji | Sai só: "Boa tarde! Meu nome é Bia, consultora de vendas da Conecta Cell. Como posso te chamar?". A IA não é chamada. |
| O cliente responde "sou o Hugo" | A IA chama o cliente pelo nome e responde à pergunta do preço que ficou para trás (com a trava da data, como hoje). Não pergunta o nome de novo. |
| 1ª mensagem "oi" às 9h, com o nome "Hugo" vindo do WhatsApp | Primeiro sai "Bom dia, Hugo! Meu nome é Bia, consultora de vendas da Conecta Cell." e, em seguida, a resposta da IA, numa mensagem separada. |
| Loja sem nome de atendente cadastrado | A apresentação usa a equipe da loja ("Aqui é da equipe da Conecta Cell"), sem inventar nome. |
| Loja que usa emoji | A apresentação leva um emoji de cumprimento; a loja que não usa sai sem. |
| Cliente responde "preto" à pergunta da cor | A IA fala como vendedora ("Vou deixar anotado o iPhone 17 preto, novo"), sem "ficou confirmado". |
| Preço dito na 3ª resposta; na 5ª, sem o cliente pedir e sem mudar nada, a IA repete o mesmo preço | A conferência pede uma reescrita sem repetir o valor ("no valor que te passei"). |
| O cliente pergunta "quanto era mesmo?" | A IA repete o valor, sem conferência. |
| O cliente entra com um usado na troca e o valor final muda | O valor novo sai normalmente (é informação nova). |

## Casos de borda
- **A 1ª mensagem é um caso de parada** (pedido de atendente, pós-venda, dado de cartão, mídia que a IA não lê, ameaça de golpe): o caso de parada vence e segue como hoje; a abertura não sai.
- **A 1ª mensagem é um áudio que não deu para transcrever:** sai o pedido de texto, como hoje; a abertura sai na próxima.
- **A loja está fora do horário da IA:** vale o aviso de fora do horário, como hoje; a abertura sai na primeira resposta de verdade.
- **O cliente ignora a pergunta do nome e pergunta de novo o preço:** a IA responde; o nome não volta a ser perguntado (regra da 052: o nome nunca bloqueia nem insiste).
- **Conversa que volta depois de dias:** não há abertura de novo; ela é só da primeira resposta da conversa.
- **Vendedor assumiu antes da 1ª resposta da IA:** a IA não responde, então não há abertura.
- **A reescrita do valor repetido não resolve:** a resposta sai como veio e o evento de conferência registra a falta (como na 054).

## Fora do escopo
- Texto da abertura editável pela loja (tela de Ajustes).
- Juiz por IA para o tom das respostas reais (a checagem nova é uma lista fixa).
- Mudar a trava "sem data não há preço" ou a ordem das perguntas da qualificação.
- Mudar a ficha de confirmação e a mensagem de fechamento.

## Critérios de aceite
- [ ] **Dado** a 1ª mensagem de uma conversa, sem nome do cliente **quando** o turno roda **então** sai só a abertura fixa (saudação da hora, atendente, papel, loja e "Como posso te chamar?"), sem chamar a IA, nos dois ritmos.
- [ ] **Dado** a abertura enviada e o cliente dizendo o nome **quando** a IA responde **então** ela não pergunta o nome de novo e trata do que o cliente pediu na 1ª mensagem.
- [ ] **Dado** a 1ª mensagem com o nome vindo do WhatsApp **quando** o turno roda **então** saem duas mensagens: a abertura com o nome (sem pergunta) e a resposta da IA.
- [ ] **Dado** a loja sem atendente cadastrada, ou com emoji ligado ou desligado **então** a abertura segue as regras da tabela.
- [ ] **Dado** um caso de parada, áudio sem transcrição ou fora do horário na 1ª mensagem **então** o comportamento de hoje continua, sem abertura.
- [ ] **Dado** o prompt fixo **então** ele tem a regra da voz de vendedora, com o exemplo, e o tamanho continua dentro do teto.
- [ ] **Dado** os textos que as ferramentas devolvem à IA **então** nenhum usa as palavras de sistema da lista (ex.: "confirmado" como status para a IA repetir).
- [ ] **Dado** o caso do "preto" no eval de passo **então** ele existe, com a rubrica da voz de vendedora, e passa no modo fake.
- [ ] **Dado** uma conversa real com "ficou confirmado" ou outra expressão da lista **quando** a Qualidade da IA analisa o dia **então** aparece a violação "linguagem de sistema".
- [ ] **Dado** um valor dito numa resposta anterior qualquer (não só a última) **quando** a IA o repete sem o cliente pedir e sem mudança **então** a conferência pede uma reescrita; com o pedido do cliente, com valor novo, ou na ficha e no fechamento, não.

## Questões em aberto
- Ordem entre a abertura e os casos de parada — suposição adotada: os casos de parada vencem (tabela de casos de borda).
- A abertura com nome conhecido sai antes da resposta da IA mesmo se a IA demorar — suposição adotada: sim, a abertura sai primeiro e a resposta vem quando ficar pronta.
- A lista de expressões de sistema começa com as da conversa acima e as que aparecerem na revisão das ferramentas — suposição adotada: a lista inicial é curta e conservadora, para não acusar falso positivo.

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-17 | Rascunho inicial |
| 2026-12-17 | Exemplos da abertura com "Meu nome é Bia" (sem artigo: o código não adivinha gênero pelo nome), na tech-spec |
