# PRD 052 — Próximo passo único: o código decide o quê, a IA decide como (etapa 1)

- **Status:** aprovado em 2026-12-17
- **Tech-spec:** [tech-spec.md](tech-spec.md)
- **Jira:** tarefa [EQ-389](https://otochpower.atlassian.net/browse/EQ-389) (subtarefas EQ-390 a EQ-395)

## Pedido original
> verifique por que essa frase "e quer conferir esse modelo" apareceu nessa conversa
>
> (depois) voce nao acha melhor nao ficarmos adicionando perguntas e frases na resposta da IA atraves do codigo? isso gera varios bugs nas respostas
>
> (depois) comece, precisamos melhorar esse fluxo de atendimento, estamos criando varios casos para o codigo resolver e isso nao é escalavel.

Base: o levantamento [`docs/levantamentos/2026-12-17-forma-da-resposta.md`](../../levantamentos/2026-12-17-forma-da-resposta.md).

## Problema
Conversa real de 2026-12-17. O cliente escreveu "ola, boa noite quanto ta o iphone 18 pro max branco?" e a IA respondeu:

> Boa noite! Não temos o iPhone 18 Pro Max na loja, mas posso te mostrar o iPhone 17 Pro, que é o equivalente mais próximo. Como posso te chamar **e quer conferir esse modelo?**

Duas partes do sistema mandaram a IA perguntar coisas diferentes no mesmo turno:
- uma mandou perguntar o nome;
- a busca no estoque mandou oferecer o modelo parecido "terminando com uma pergunta".

A IA juntou as duas numa frase só, e a conferência de "uma pergunta por mensagem" não percebeu, porque havia um único ponto de interrogação.

Esse caso não é isolado. Cada erro que apareceu nos últimos meses virou uma regra a mais no código: uma ordem para a IA, uma frase pronta colada ou um corte no texto. O levantamento encontrou:
- **nove pontos diferentes** que decidem "qual é a próxima pergunta", cada um com a sua ordem e o seu texto;
- **16 das 22 ferramentas** mandando perguntar algo ou devolvendo a pergunta já colada no texto;
- **8 regras do turno** dando ordens à IA sem nenhuma prioridade entre elas;
- **30 combinações** que, no mesmo turno, pedem coisas contrárias.

Cada correção nova cria mais um encontro possível com as outras. Isso não escala.

## Objetivo
A cada turno, **um único ponto do código** decide qual é o próximo passo do atendimento. A IA recebe esse objetivo e os fatos do turno, sem ordens soltas de forma, e escreve a resposta do jeito dela, com uma pergunta só.

Esta é a etapa 1, que cuida de tudo que é **pergunta**. A etapa 2, uma spec separada que só começa depois do merge desta e da comparação do eval, tira as frases que o código ainda cola ou corta por outros motivos: preço, cor mais barata, troca presumida, repetição e frase de retorno.

## Quem usa
- **Cliente final** no WhatsApp e no webchat: respostas mais naturais, sem perguntas emendadas ou duplicadas.
- **Dono da loja**: o ritmo escolhido no perfil de atendimento ("ir direto ao ponto" ou "perguntar mais sobre o uso") passa a mandar também na primeira resposta.
- **Equipe**: corrigir um comportamento vira mexer numa ordem só, testada, em vez de criar mais uma regra.

## Como deve funcionar
1. **Uma decisão por turno.** Antes de a IA responder, o código olha a ficha, o que o cliente disse e o que já foi perguntado, e escolhe **um** objetivo para o turno. Exemplos:
   - perguntar o nome;
   - perguntar o uso;
   - oferecer o modelo parecido;
   - perguntar a capacidade, a cor, a data, a troca ou o pagamento;
   - pedir o valor do concorrente;
   - confirmar o fechamento;
   - **nenhuma pergunta**, como na contraproposta depois de uma ameaça de ir embora ou na despedida.

   Esse objetivo é o único pedido de pergunta que a IA recebe.
2. **A pergunta vem como modelo, não como texto fixo.** O objetivo traz a pergunta no tom da loja (as versões formal, neutra e descontraída da spec 050) como exemplo. A IA pode adaptar as palavras, mas não pode trocar o assunto nem fazer outra pergunta.
3. **O nome do cliente.** Se o perfil do WhatsApp não trouxe um nome, a primeira resposta sempre pergunta o nome. O jeito depende do ritmo da loja:
   - **"Ir direto ao ponto":** a IA responde ao que o cliente perguntou, só com fatos e sem pergunta, e a única pergunta é o nome.
   - **"Perguntar mais sobre o uso":** a IA só cumprimenta e pede o nome.

   No turno seguinte o atendimento segue do ponto em que estava. O nome é perguntado uma vez só. Se o perfil do WhatsApp trouxe o nome, a IA não pergunta.
4. **As ferramentas devolvem fatos.** A busca no estoque, o preço, a troca e as outras ferramentas dizem o que existe, os valores e o que não pode ser dito ("não cite valor agora", "não invente cor"). Deixam de mandar "termine com uma pergunta", "numa frase" ou "pergunte se ele quer". Também deixam de pôr a pergunta no fim do texto que devolvem.
5. **As regras do turno passam a informar, não a mandar.** Em vez de "pergunte quanto estava, não faça pergunta de cadastro", a IA recebe "o cliente citou um concorrente sem dizer o valor", e o objetivo do turno é saber o valor. O mesmo vale para "o cliente ignorou a pergunta da cor", "pediu desconto" e "pediu para falar com uma pessoa".
6. **Conferência sem colagem.** Se a IA responde sem a pergunta do objetivo, com duas perguntas, ou com duas perguntas emendadas por "e", o código devolve a resposta uma vez para ela reescrever. Se a segunda versão ainda falhar, a resposta sai como a IA escreveu e o caso fica registrado no Raio-X. O código não cola mais a pergunta que faltou nem corta a segunda pergunta.
7. **O que continua literal.** A ficha com os valores e a pergunta de confirmação, e a mensagem de fechamento (dados do pedido, endereço, Pix) continuam saindo exatamente como o código escreve, porque são documentos do pedido.
8. **O que continua como está nesta etapa.** O código ainda garante o preço quando o cliente pediu, a oferta da cor mais barata, o corte da troca presumida e da frase repetida, a frase de retorno da IA e a barreira de segurança (Pix fora de hora, termo proibido, garantia cadastrada, negar modelo que está no estoque). Esses pontos são da etapa 2, menos a barreira de segurança, que fica.

## Regras de negócio (com exemplos)
| Situação | Resultado esperado |
|---|---|
| Caso de 2026-12-17: loja "direto ao ponto", sem nome no WhatsApp, primeira mensagem "quanto ta o iphone 18 pro max branco?" | "Boa noite! Não temos o iPhone 18 Pro Max; o mais próximo que temos é o iPhone 17 Pro. Como posso te chamar?" Uma pergunta só: o nome. |
| Mesmo caso, loja "perguntar mais sobre o uso" | "Boa noite! Como posso te chamar?" Nada do aparelho ainda. |
| Mesmo caso, com nome no WhatsApp ("Ana") | Sem pergunta de nome: "Boa noite, Ana! Não temos o 18 Pro Max; o mais próximo é o 17 Pro. Quer conferir?" |
| Loja direto, o cliente responde "Carlos" depois da pergunta do nome | A IA chama o cliente de Carlos e o objetivo volta ao atendimento: oferecer o 17 Pro ("quer conferir?"). |
| Loja consultivo, o cliente responde o nome | O objetivo é a pergunta do uso, e depois segue a busca. |
| Cliente só diz "oi", sem nome no WhatsApp | Cumprimento e "Como posso te chamar?" (nos dois ritmos). |
| A IA escreve "Como posso te chamar e quer conferir esse modelo?" | Conta como duas perguntas: o código pede uma reescrita. |
| A IA escreve duas perguntas separadas | O código pede uma reescrita. Se a segunda versão ainda tiver duas, sai como está e fica registrado. Nada é cortado. |
| Ainda falta a data e a IA responde sem pergunta | O código pede uma reescrita com o objetivo. Se ainda faltar, sai como está e fica registrado. Nada é colado. |
| Cliente diz "vi mais barato em outra loja" sem dizer o valor, na primeira mensagem, sem nome | O objetivo é saber o valor do concorrente. O nome fica para depois, sem pergunta de cadastro nessa resposta. |
| Cliente ameaça ir embora depois de ver o preço | O objetivo é a contraproposta, sem pergunta. |
| Cliente ignorou a pergunta da cor | A IA recebe "ignorou a pergunta da cor; a loja separou a cor X" e o objetivo passa para o próximo passo. Não repete a pergunta da cor. |
| Busca de estoque com cores (ritmo da loja com perfil) | A lista de cores vem como fato. A pergunta da cor vem só no objetivo, no tom da loja, e a IA pode adaptar as palavras. |
| Cliente pede o preço com a ficha travada (sem data) | O objetivo é a data, com o motivo ("para te passar o valor certinho"). A ferramenta de preço não manda outra pergunta. |
| Ficha pronta (`calcular_proposta`) | A ficha sai literal, com "Está tudo certo para eu confirmar seu pedido?", como hoje. |

## Casos de borda
- **Duas ferramentas no mesmo turno trazem informação** (por exemplo, a estimativa da troca e o preço) → as duas viram fatos e o turno continua com um objetivo só.
- **O cliente responde o nome e já pergunta outra coisa** ("Carlos, e o 16 Pro?") → a IA registra o nome e o objetivo segue a nova pergunta.
- **O cliente se recusa a dizer o nome ou ignora a pergunta** → não pergunta de novo. Segue o atendimento sem nome.
- **A reescrita falha** (erro do provedor, voltas esgotadas) → sai a primeira versão, sem travar a conversa, e o caso fica registrado.
- **Loja sem perfil de atendimento** → segue o ritmo "direto ao ponto" (o comportamento de hoje).
- **Handoff, despedida ou acordo fechado** → o objetivo é "nenhuma pergunta", e a conferência não cobra pergunta.

## Fora do escopo
- A **etapa 2** (spec própria): o código parar de colar o preço e a oferta da cor mais barata, de cortar a troca presumida e a frase repetida, e de pôr a frase de retorno no começo.
- Mudar as regras de negócio: ordem das pendências da ficha, trava do preço, desconto, teto, handoff, kanban.
- Mudar a ficha e a mensagem de fechamento.
- Telas do painel.
- Os avisos fixos de handoff (`invariante`) e as respostas diretas sem IA (mídia não suportada, dado de cartão).

## Critérios de aceite
- [ ] **Dado** o caso de 2026-12-17 (loja direto, sem nome no WhatsApp) **quando** o cliente pergunta pelo iPhone 18 Pro Max **então** o objetivo do turno é perguntar o nome, a IA recebe o 17 Pro como fato e nenhuma outra ordem de pergunta. Teste de regressão com a conversa anonimizada.
- [ ] **Dado** o mesmo caso com a loja no ritmo consultivo **quando** o cliente manda a primeira mensagem **então** o objetivo é cumprimentar e perguntar o nome, sem tratar do aparelho.
- [ ] **Dado** um nome no perfil do WhatsApp **quando** o cliente manda a primeira mensagem **então** o nome nunca é o objetivo.
- [ ] **Dado** qualquer turno **quando** o código monta o que a IA recebe **então** há no máximo um pedido de pergunta (o objetivo). Nenhuma nota de regra do turno e nenhum retorno de ferramenta contém ordem de perguntar, de terminar com pergunta ou de tamanho ("numa frase", "meia frase", "duas frases").
- [ ] **Dado** uma resposta com duas perguntas, inclusive emendadas por "e" **quando** a conferência roda **então** pede uma reescrita. Se a segunda versão falhar, a resposta sai sem corte e o evento fica registrado.
- [ ] **Dado** uma resposta sem a pergunta do objetivo **quando** a conferência roda **então** pede uma reescrita. Se falhar, a resposta sai sem colagem e o evento fica registrado.
- [ ] **Dado** a ficha ou a mensagem de fechamento **quando** são enviadas **então** saem literais, como hoje.
- [ ] **Dado** o eval de passo real rodado na `main` antes da mudança (base) **quando** roda de novo na branch **então** nenhum caso crítico que passava passa a reprovar. Entra também o caso novo de 2026-12-17.
- [ ] **Dado** a bateria rápida e o eval fake **quando** rodam **então** passam. Os testes que fixavam frase colada ou corte de pergunta passam a testar o objetivo do turno.

## Questões em aberto
- **Loja sem perfil de atendimento: qual ritmo vale para a primeira resposta?** Suposição: "direto ao ponto".
- **O que conta como "conseguimos o nome do WhatsApp"?** Suposição: o que `primeiro_nome_do_perfil` já aceita hoje (descarta emoji, nome de empresa etc.).
- **O cliente pode mandar várias mensagens antes da primeira resposta.** Suposição: a regra do nome vale para a primeira resposta da IA, não para a primeira mensagem do cliente.

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-17 | Rascunho inicial |
