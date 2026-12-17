# PRD 054 — O código para de reescrever a resposta da IA (etapa 2 do próximo passo único)

- **Status:** aprovado em 2026-12-17
- **Tech-spec:** [tech-spec.md](tech-spec.md)
- **Jira:** tarefa [EQ-408](https://otochpower.atlassian.net/browse/EQ-408) (subtarefas EQ-409 a EQ-414; junta EQ-396 e EQ-397)

## Pedido original
> vamos fazer isso junte a 396 e a 397 com a etapa 2 e vamos implementa-la agora

Contexto: a spec 052 (EQ-389) criou o decisor único do próximo passo e tirou do código tudo que era **pergunta**. Ela deixou para esta etapa os pontos em que o código ainda cola, corta ou troca o texto da IA por outros motivos. Também entram duas tarefas da revisão da 052: [EQ-396](https://otochpower.atlassian.net/browse/EQ-396) (o prompt fixo descreve retornos antigos) e [EQ-397](https://otochpower.atlassian.net/browse/EQ-397) (falsos positivos na contagem de perguntas emendadas).

## Problema
Depois da 052, o código ainda mexe no texto da IA em seis lugares:
- **Preço pedido** (`preco_pedido`): se a IA não diz o valor, o código refaz o texto inteiro. Tira frases que citam o aparelho, reordena e cola o valor.
- **Cor mais barata** (`cor_mais_barata`): cola a oferta "Na cor X ele sai por R$ Y" antes da pergunta final.
- **Ameaça de ir embora** (`ameaca`): se a IA não chama o desconto, o código roda o desconto sozinho e troca a resposta inteira pela contraproposta.
- **Troca presumida** (`troca_presumida`): corta a frase em que a IA fala de troca antes de o cliente tocar no assunto.
- **Repetição** (`repeticao`, saída): corta a pergunta que a IA repetiu e as frases com valor que já estavam na resposta anterior.
- **Frase de retorno** (`retorno`): quando a IA reassume depois que o vendedor não respondeu, o código cola no começo uma frase pronta com o horário da loja.

São os mesmos sintomas da 052: frases coladas que não combinam com o resto, cortes que deixam a resposta capenga e regras que se chocam.

Além disso:
- o prompt fixo (`sistema_base.md`) ainda diz que o texto do preço "traz a pergunta da troca no fim" e manda "fazer a `pergunta`" da leitura de imagem, coisas que a 052 mudou, e ainda tem ordens de tamanho ("em uma frase", "meia frase");
- a contagem de perguntas emendadas acusa duas onde há uma ("Posso te mandar as fotos e você me diz qual prefere?"), o que gasta reescritas pagas à toa e suja o Raio-X.

## Objetivo
O código deixa de reescrever a resposta da IA. Em cada caso, a IA recebe o fato no objetivo do turno ou nas notas e escreve do jeito dela. Uma conferência pede uma reescrita quando falta algo, e só os **valores de dinheiro** continuam com uma rede mínima, que acrescenta só a frase do valor, sem mexer no resto.

## Quem usa
- **Cliente final:** respostas inteiras, sem cortes nem colagens que destoam.
- **Dono da loja:** o preço continua sempre saindo quando pedido, e a ameaça de ir embora nunca fica sem resposta.
- **Equipe:** o prompt descreve o que o código faz de verdade, e o Raio-X para de acusar perguntas duplas que não existem.

## Como deve funcionar
1. **Valores (preço, estimativa da troca, cor mais barata).**
   - O valor continua vindo da ferramenta, como hoje.
   - Se a IA responde sem ele, a conferência pede uma reescrita, como hoje.
   - Se ainda faltar, o código **acrescenta só a frase do valor** no fim (antes da pergunta da IA, se houver). Não tira, não reordena e não troca nenhuma outra frase da IA.
2. **Ameaça de ir embora.**
   - A IA continua sendo orientada a chamar o desconto, e a conferência pede uma reescrita se ela não chamar.
   - Se ainda assim não chamar, o código **passa a conversa ao vendedor**, com o aviso fixo de passagem que já existe. O código não escreve mais a contraproposta no lugar da IA.
3. **Troca presumida.**
   - Enquanto a troca não entrou na conversa, a IA recebe o fato "o cliente ainda não falou de troca".
   - Se mesmo assim ela afirmar algo sobre troca, a conferência pede uma reescrita sem essa afirmação.
   - Se a reescrita falhar, a resposta sai como está e o caso fica registrado. **Nada é cortado.**
4. **Repetição.**
   - Pergunta que o cliente ignorou: a 052 já tira esse assunto do objetivo. Se a IA repetir a pergunta, a conferência pede uma reescrita.
   - Frase com valor que já estava na resposta anterior: a conferência pede uma reescrita sem repetir o valor (exceto quando o cliente pediu o valor de novo).
   - Se a reescrita falhar, sai como está e fica registrado. **Nada é cortado.**
5. **Frase de retorno.**
   - Quando a IA reassume, o objetivo do turno leva o fato: o vendedor não respondeu, a IA segue o atendimento, e o horário da loja.
   - A IA diz isso com as palavras dela. A conferência pede uma reescrita se ela não disser.
   - Se a reescrita falhar, sai como está e fica registrado. **Nada é colado.**
6. **Prompt fixo (EQ-396).** O `sistema_base.md` passa a descrever os retornos atuais das ferramentas:
   - o texto do preço sem pergunta no fim;
   - a leitura da imagem no campo `leitura`;
   - a recomendação sem "uma pergunta só".

   Saem as ordens de tamanho ("em uma frase", "meia frase", "frase curta"). O tamanho do prompt continua dentro do teto que os testes já medem.
7. **Contagem de perguntas (EQ-397).** "Posso te mandar as fotos e você me diz qual prefere?" e "Quer saber como funciona a troca e quanto vale o seu?" passam a contar **uma** pergunta. "Como posso te chamar e quer conferir esse modelo?" continua contando **duas**.
8. **Uma reescrita por turno, como hoje.** Se mais de uma conferência falhar, todas entram na mesma nota de reescrita.

## Regras de negócio (com exemplos)
| Situação | Resultado esperado |
|---|---|
| Cliente pediu o preço; a IA respondeu "Boa tarde! O iPhone 13 é ótimo. Você vai dar um aparelho na troca?" sem o valor, e a reescrita também veio sem | Sai "Boa tarde! O iPhone 13 é ótimo. O iPhone 13 128GB seminovo sai por R$ 2.399,00 no Pix [...]. Você vai dar um aparelho na troca?": as frases da IA ficam todas, e só a frase do valor entra, antes da pergunta. |
| Mesmo caso, mas a IA disse o valor na reescrita | Sai a reescrita, sem colagem. |
| Cliente disse "achei caro" com o preço mostrado e há cor mais barata; a IA não ofereceu a cor nem na reescrita | Entra só a frase "Na cor Rosa ele sai por R$ X à vista." antes da pergunta da IA. |
| "Se não der desconto eu vou embora", a IA não chamou o desconto nem na reescrita | A conversa passa ao vendedor (motivo negociação) com o aviso fixo de passagem; a resposta da IA não é substituída por uma contraproposta. |
| A IA abriu com "vou te ajudar com a troca" e o cliente não falou de troca | Reescrita pedida. Se a segunda versão ainda falar da troca, sai como está e fica registrado. |
| A IA repetiu "Qual capacidade você prefere?" depois que o cliente ignorou | Reescrita pedida. Se a segunda versão ainda repetir, sai como está e fica registrado. |
| A resposta repete "Pela tabela, seu iPhone 11 vale até R$ 1.050" que já estava na anterior, e o cliente não pediu o valor de novo | Reescrita pedida, sem repetir o valor. Se falhar, sai como está e fica registrado. |
| A IA reassumiu depois do vendedor não responder | A resposta diz, com as palavras da IA, que ela segue o atendimento e o horário; nada é colado no começo. |
| "Posso te mandar as fotos e você me diz qual prefere?" | Conta 1 pergunta: nenhuma reescrita. |
| "Como posso te chamar e quer conferir esse modelo?" | Conta 2 perguntas: reescrita (regra da 052, mantida). |

## Casos de borda
- **A reescrita falha** (erro do provedor, voltas esgotadas): vale a regra de cada caso. Os valores recebem a frase do valor, a ameaça passa ao vendedor, e o resto sai como está, com o caso registrado.
- **Preço e estimativa da troca no mesmo turno, ambos faltando:** entram as duas frases de valor, na ordem preço e depois estimativa, antes da pergunta da IA.
- **Mensagem pronta de ferramenta** (ficha, fechamento): continua literal, e nenhuma conferência mexe nela.
- **O cliente pede o valor de novo:** a frase repetida com valor não é cobrada.
- **Frase de retorno e outro objetivo no mesmo turno:** o retorno é um fato a dizer, e o objetivo do turno continua o mesmo (uma pergunta só).

## Fora do escopo
- A barreira de segurança (`validacao_saida`: Pix fora de hora, termo proibido, garantia cadastrada, negar modelo que está no estoque) e o aviso fixo de handoff (`invariante`) continuam como estão.
- As respostas diretas sem IA (mídia não suportada, dado de cartão).
- As demais tarefas `pos-revisao` da 052 (EQ-398, EQ-399, EQ-400, EQ-407).
- Mudar regras de negócio: valores, teto de desconto, ordem da ficha.

## Critérios de aceite
- [ ] **Dado** um preço pedido e a IA sem o valor depois da reescrita **quando** a resposta sai **então** todas as frases da IA estão lá, na mesma ordem, e só a frase do valor foi acrescentada (antes da pergunta da IA).
- [ ] **Dado** a cor mais barata a oferecer e a IA sem a oferta depois da reescrita **então** só a frase da oferta foi acrescentada.
- [ ] **Dado** uma ameaça de ir embora e a IA sem chamar o desconto depois da reescrita **então** o handoff é feito (motivo negociação), o aviso fixo sai, e o código não escreve contraproposta.
- [ ] **Dado** uma afirmação de troca presumida, uma pergunta repetida ou uma frase com valor repetida **quando** a conferência roda **então** pede uma reescrita. Se falhar, a resposta sai sem corte e o evento fica registrado.
- [ ] **Dado** a IA reassumindo **então** a frase de retorno não é colada. O objetivo leva o fato, a conferência cobra, e se falhar fica registrado.
- [ ] **Dado** o `sistema_base.md` **então** ele não cita a pergunta no fim do texto do preço nem a "`pergunta`" da leitura de imagem, e não tem "em uma frase", "meia frase" nem "frase curta". O teste de tamanho do prompt passa.
- [ ] **Dado** as frases de exemplo da EQ-397 **então** contam uma pergunta, e a frase de 2026-12-17 continua contando duas.
- [ ] **Dado** o eval real na `main` (base, já com a 052) **quando** roda na branch **então** nenhum caso crítico que passava passa a reprovar.
- [ ] **Dado** a bateria rápida e o eval fake **então** passam. Os testes que fixavam colagem ou corte passam a testar a conferência e a rede mínima.

## Questões em aberto
- **Ordem das frases de valor quando faltam o preço e a estimativa.** Suposição: preço e depois estimativa, como hoje.
- **O que conta como "a IA disse o retorno".** Suposição: a conferência procura o horário da loja ou a menção de que a IA segue o atendimento; se não achar nenhum dos dois, pede reescrita.

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-17 | Rascunho inicial |
