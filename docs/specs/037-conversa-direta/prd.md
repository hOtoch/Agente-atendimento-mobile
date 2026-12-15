# PRD 037 — Conversa direta: uma etapa por mensagem, cor única e troca depois do preço

- **Status:** aprovado em 2026-12-14
- **Tech-spec:** [tech-spec.md](tech-spec.md)
- **Jira:** tarefa EQ-245 (subtarefas EQ-246 a EQ-251)

## Pedido original
> olha esse historico abaixo, a conversa da ia esta muito ruim, alguns pontos que estou notando:
>
> 1. Mensagens muito longas, juntando varias informaçoes ao mesmo tempo, precisamos deixar ela mais direta, respondendo o que o cliente pediu e fazendo uma pergunta para prosseguir com a venda. [...] Acredito que temos que responder algo como: "Boa noite, Otoch! Tenho o Iphone 15 de 256gb rosa nas condiçoes novas e seminovas. Para te passar o valor certinho preciso primeiro que voce escolha entre o aparelho novo ou seminovo." [...]
> 2. A IA se referiu a cor inicialmente como rosa e depois falou Pink.
> 3. [...] a IA deveria passar o preço e logo apos perguntar se o mesmo tem algum aparelho para dar em troca, inves de perguntar como o cliente quer pagar.
>
> (ajustes do dono, 2026-12-14) a cor deve ser perguntada quando o cliente esta passando as informacoes do aparelho desejado ainda. [...] podemos remover a frase de ultimas unidades, alem de que para evitarmos a frase de instruçao sem bateria, podemos fazer o seguinte: ao listar os aparelhos seminovos, nao vamos passar a saude da bateria de primeira, caso o cliente informe que quer o seminovo ou pergunte sobre a bateria, ai sim passamos a bateria e ai pode acontecer esse caso de vim sem bateria.
>
> Capacidade -> condiçao -> cor -> data, sempre que o cliente responder uma dessas etapas, passamos a disponibilidade da proxima etapa. As etapas nao sao bloqueantes, caso o cliente nao responda ou diga algo como "tanto faz" a IA seleciona a opçao mais cara. Apos essas etapas, pergunta da troca.

## Problema
Conversa real de 2026-12-14 (WhatsApp, loja demo). O cliente pergunta "quanto tá o iPhone 15 de 256?" e recebe 5 frases de uma vez: as duas condições, "ambos com últimas unidades", o aviso de que o vendedor confirma a bateria do seminovo, "ainda preciso saber para quando você pensa em comprar" e "qual opção prefere, novo ou seminovo?". São duas perguntas na mesma mensagem e três avisos que o cliente não pediu.

A causa é do código:
- No mesmo turno, várias ferramentas mandam a IA "dizer" algo: a lista do estoque marca as últimas unidades e manda avisar da bateria sem dado, e o preço bloqueado manda explicar que falta a data. A IA obedece a todas.
- O código pede a **data** antes da **condição** (a spec 023 mostrava os dois preços depois da data), enquanto a IA, olhando o estoque, quer perguntar a condição. Por isso saem as duas perguntas.
- Nada garante **uma** pergunta por mensagem. O código só garante que haja **pelo menos** uma.

Na mesma conversa, a cor aparece como "rosa" na lista do estoque e como "Pink" no preço: a ferramenta do preço usa o nome do cadastro, e a do estoque o traduz. E, depois do preço, a IA perguntou "à vista ou simulação?" em vez de perguntar da troca: a pergunta que fecha a mensagem do preço não confere se a troca já foi perguntada.

## Objetivo
Cada mensagem responde o que o cliente perguntou e faz **uma** pergunta, a da próxima etapa. O aparelho é definido em etapas, na ordem capacidade → condição → cor → data. Depois sai o preço e, em seguida, a pergunta da troca. A cor tem sempre o mesmo nome, em português.

## Quem usa
Cliente final (WhatsApp e site). Dono da loja, que quer uma conversa curta e conduzida para a venda.

## Como deve funcionar
1. **Etapas do aparelho, uma por mensagem**, na ordem **capacidade → condição (novo ou seminovo) → cor → data da compra**. Uma etapa que o cliente já respondeu é pulada.
2. **Cada resposta mostra a disponibilidade da próxima etapa.** Se o cliente disse a capacidade, a IA diz quais condições a loja tem para ela e pergunta qual ele prefere. Se escolheu a condição, a IA lista as cores dessa condição. Se a próxima etapa só tem uma opção (só novo, só rosa), a IA diz qual é e segue para a etapa seguinte, sem perguntar.
3. **As etapas do aparelho não travam a conversa.** Se o cliente não responde a capacidade, a condição ou a cor, ou diz "tanto faz", a IA assume a **opção mais cara** e diz qual assumiu em meia frase ("te passo o valor do novo; se preferir o seminovo, me avisa").
4. **A data continua travando o preço.** Sem a data, o preço não sai. A IA explica em uma frase que precisa dela para passar o valor certo. "Ainda não sei" vale como resposta.
5. **Preço pedido antes da hora.** A IA responde com a próxima etapa e uma justificativa na mesma frase, como no exemplo do dono, mas em forma de pergunta para a mensagem terminar com uma pergunta só: "Pra te passar o valor certinho, você prefere o novo ou o seminovo?" A exceção é a cor: se todas as cores daquele aparelho e daquela condição têm o mesmo preço, a cor não segura o valor. Nesse caso, depois da data, o preço sai e a pergunta da mensagem é a cor (como na spec 029). Se as cores têm preços diferentes, a cor é perguntada antes (como na spec 023).
6. **Depois da data, o preço sai** com a pergunta da troca no fim ("Você tem algum aparelho pra dar na troca?"), e não mais "à vista ou simulação?". Se o cliente já disse que é compra sem troca, a pergunta é a do pagamento.
7. **A bateria do seminovo não aparece na lista** das condições nem das opções. Ela só entra quando o cliente escolhe o seminovo ou pergunta da bateria. Só então pode sair o aviso de que o vendedor confirma a bateria na loja, quando o cadastro não traz o dado.
8. **Fim do "últimas unidades"**: a IA não fala mais disso em nenhum momento da conversa.
9. **A cor sai sempre em português** (rosa, preto, azul) na lista, no preço, na ficha e na mensagem final. Nomes próprios de cor ("Titânio Deserto", "Sierra Blue") continuam como a loja cadastrou, como já acontece hoje.
10. **Uma pergunta por mensagem.** Se a IA escrever duas perguntas ou mais, o sistema pede que ela reescreva uma vez, mantendo só a da próxima etapa. Se a reescrita também vier errada, a mensagem sai como está.

## Regras de negócio (com exemplos)
Estoque dos exemplos: iPhone 15 256GB rosa novo (R$ 3.100) e rosa seminovo (R$ 2.500), sem outras cores nem capacidades.

| Situação | Resultado esperado |
|---|---|
| "Boa noite, quanto tá o iPhone 15 de 256?" (o caso real) | "Boa noite, Otoch! Tenho o iPhone 15 de 256GB rosa nas condições novo e seminovo. Pra te passar o valor certinho, você prefere o novo ou o seminovo?" Sem últimas unidades, sem bateria, sem pergunta da data |
| Cliente responde "Novo" (só a cor rosa existe) | Reação curta, a cor dita ("o rosa") sem perguntar, e só a pergunta da data |
| Cliente responde "Amanhã" | O preço do novo rosa ("rosa", nunca "Pink"), à vista e parcelado, e no fim "Você tem algum aparelho pra dar na troca?" |
| Cliente responde "Seminovo" e o cadastro não tem a bateria | Agora sim, uma vez: o vendedor confirma a saúde da bateria na loja. Depois a próxima etapa |
| Cliente responde "Seminovo" e o cadastro tem a bateria (92%) | A bateria aparece agora (no item escolhido ou na lista de seminovos) |
| Na lista das condições, o cliente pergunta "e a bateria do seminovo?" | A IA responde a bateria (ou que o vendedor confirma na loja) e repete a pergunta da etapa |
| Cliente diz "tanto faz" para a condição | Assume o novo (o mais caro) e avisa em meia frase. Segue para a cor |
| Cliente ignora a pergunta da capacidade (fala de outra coisa) com 128GB e 256GB em estoque | Assume a 256GB (a mais cara) e avisa em meia frase. Segue para a condição |
| Cliente pede o preço com capacidade, condição e data ditas, e há rosa e preto com o mesmo preço | O preço sai e a pergunta da mensagem é a cor (rosa ou preto) |
| Mesmo caso, mas o preto custa mais | A IA lista as cores e diz que precisa da cor para passar o valor. Se o cliente insistir sem escolher, o valor sai pela mais cara, citando a cor |
| Preço passado e o cliente já disse que é compra sem troca | A pergunta do fim é a forma de pagamento |
| A IA escreve "Qual cor você prefere? E pra quando seria a compra?" | O sistema pede uma reescrita com uma pergunta só |

## Casos de borda
- Cliente responde várias etapas de uma vez ("quero o novo rosa pra amanhã") → registra tudo e passa para a primeira etapa que falta (aqui, o preço com a pergunta da troca).
- Cliente muda de condição depois do preço → o preço é recalculado para a nova condição e a bateria passa a valer se for seminovo.
- Cliente que não responde a data → a IA não repete a mesma pergunta com as mesmas palavras e explica em uma frase que precisa dela para o valor (regra de hoje).
- Avaliação da troca pela metade quando o cliente pede o preço → a pergunta do fim continua sendo a próxima da avaliação (regra de hoje, spec 016).
- Recomendação por orçamento ou uso (`recomendar_aparelho`) → não muda: a lista já sai com preço.
- Reescrita com mais de uma pergunta de novo → a mensagem sai como está e o caso fica registrado no rastro do turno.
- Lista de opções com duas ou mais condições e cores (cliente pulou etapas) → a lista mostra o rótulo sem a bateria até o cliente escolher o seminovo.

## Fora do escopo
- Mudar a avaliação do usado, a ficha, a negociação de desconto ou o fechamento.
- Limite de tamanho da mensagem por código (o prompt pede mensagens curtas; o eval de passo já mede o tamanho).
- Mudar a voz da loja (perfil de atendimento) ou a abertura com apresentação.

## Critérios de aceite
- [ ] **Dado** o estoque dos exemplos **quando** o cliente pergunta "quanto tá o iPhone 15 de 256?" **então** a resposta cita as duas condições, a cor em português e só pergunta a condição, sem "últimas unidades", sem bateria e sem pergunta da data (caso real de 2026-12-14).
- [ ] **Dado** a condição respondida e uma cor só **quando** a IA responde **então** ela diz a cor sem perguntar e pergunta a data.
- [ ] **Dado** capacidade, condição, cor e data respondidas **quando** o preço sai **então** a cor vem em português e a pergunta do fim é a da troca.
- [ ] **Dado** o cliente que já disse "sem troca" **quando** o preço sai **então** a pergunta do fim é a do pagamento.
- [ ] **Dado** cores com o mesmo preço e cor não escolhida **quando** o preço sai **então** a pergunta do fim é a cor.
- [ ] **Dado** "tanto faz" ou pergunta ignorada na capacidade, na condição ou na cor **quando** a IA segue **então** ela assume a opção mais cara e diz qual assumiu.
- [ ] **Dado** a data não respondida **quando** o cliente pede o preço **então** o valor não sai.
- [ ] **Dado** novo e seminovo em estoque **quando** a lista é apresentada **então** não há bateria nem aviso de bateria; **quando** o cliente escolhe o seminovo ou pergunta da bateria **então** a bateria (ou o aviso, uma vez) aparece.
- [ ] **Dado** qualquer etapa da conversa **então** a IA nunca fala em "últimas unidades".
- [ ] **Dado** cor cadastrada como "Pink" **então** o cliente lê "rosa" na lista, no preço, na ficha e na mensagem final.
- [ ] **Dado** uma resposta da IA com duas perguntas **quando** o turno termina **então** o sistema pede uma reescrita, uma vez.
- [ ] A conversa real de 2026-12-14 (anonimizada) entra como teste de regressão e como caso do eval de passo.

## Questões em aberto
- Sem o cliente pedir, o preço sai logo depois da data? — suposição adotada: sim. As etapas do aparelho terminam na data, e a mensagem seguinte é o preço com a pergunta da troca (itens 6 e 3 do pedido).
- "Opção mais cara" na capacidade e na condição: a de maior preço à vista no Pix entre as do estoque. Em geral é a maior capacidade e o novo.
- A pergunta "à vista ou simulação?" fica só para depois da troca resolvida (sem troca, ou com a avaliação fechada).

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-14 | Rascunho inicial |
| 2026-12-14 | Na execução (EQ-249): a justificativa do bloqueio vira pergunta ("Pra te passar o valor certinho, você prefere o novo ou o seminovo?"). Uma frase sem "?" faria o gancho `pergunta_final` acrescentar outra pergunta |
