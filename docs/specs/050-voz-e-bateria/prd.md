# PRD 050 — Voz da loja nas perguntas prontas, seminovo só quando escolhido e bateria por cor

- **Status:** aprovado em 2026-12-16
- **Tech-spec:** [tech-spec.md](tech-spec.md)
- **Jira:** [EQ-354](https://otochpower.atlassian.net/browse/EQ-354) (subtarefas EQ-355 a EQ-357)

## Pedido original
> ok, eu peguei alguns problemas no primeiro teste que fiz para esse perfil que eu criei da loja demo celulares:
>
> 1. Coloquei a loja como distraido e com muito emoji, nao ir direto ao ponto e com varias frases de exemplo para usar. O atendente nao parece ter acatado nada.
> 2. A IA assumiu que o cliente queria o seminovo mesmo ele nao tendo confirmado que queria.
> 3. A IA disse que nao possui info da bateria, mas logo depois ela passa a saude da bateria do white titanium. O certo aqui seria passar as cores disponiveis com a saude da bateria de cada cor.

## Problema
Conversa de teste do dono em 2026-12-16, na loja Demo Celulares. O perfil estava assim: tom descontraído, bastante emoji, ritmo "conversa mais sobre o uso", várias frases de exemplo e **rapport desligado**. O cliente queria um iPhone 16 Pro Max de 256 GB. A conversa, sem dados de cliente:

| Quem | Mensagem |
|---|---|
| IA | Boa noite! Sou o Pedrinho, especialista em smartphones da Loja Demo Celulares 😊 Pra te passar o valor certinho, qual capacidade de armazenamento você prefere? |
| Cliente | o de 256gb ja ta bom |
| IA | Pra te passar o valor certinho, você prefere o novo ou o seminovo? |
| Cliente | o seminovo tem quanto de % de bateria? |
| IA | A saúde da bateria desse seminovo é confirmada pelo vendedor na loja, então não consigo garantir um percentual específico agora. As cores disponíveis são: Black Titanium, Desert Titanium, Natural Titanium, White Titanium. Qual cor você prefere? |
| Cliente | pode ser o white titanium |
| IA | Pra te passar o valor certinho, quando você pensa em comprar? |
| Cliente | acho que amanha irmao |
| IA | Amanhã, então 😊 Esse iPhone 16 Pro Max 256GB seminovo, na cor White Titanium, com bateria em 90%, fica R$ 5.500,00 no Pix ou até 18x de R$ 356,40 no cartão. Você tem algum aparelho pra dar na troca? |

O que deu errado:
1. **A voz da loja quase não aparece.** As perguntas da qualificação ("Pra te passar o valor certinho, …") são texto pronto do código, iguais para todas as lojas, sem o tom nem os emojis do perfil. A IA só repassa esse texto, e a maior parte da conversa é ele. O ritmo "conversa mais sobre o uso" também não aparece: a primeira pergunta já foi a da capacidade.
2. **A IA tratou uma pergunta como escolha.** "O seminovo tem quanto de % de bateria?" é uma pergunta, mas a condição seminovo ficou gravada e a conversa seguiu como se o cliente tivesse escolhido.
3. **A bateria se contradiz.** A IA disse que não tinha a bateria e, duas mensagens depois, deu 90% do White Titanium. Ao perguntar da bateria, o cliente deveria ver as cores do seminovo com a bateria de cada uma.

## Objetivo
A voz do perfil aparece nas perguntas que o código faz. O ritmo consultivo pergunta o uso antes de qualificar. A condição só é gravada quando o cliente escolhe. A pergunta sobre a bateria do seminovo é respondida cor a cor, sem contradição com o preço.

## Quem usa
- **Cliente final** (WhatsApp, Instagram, webchat): recebe as perguntas no jeito da loja e a bateria de cada cor.
- **Dono da loja**: vê o perfil que configurou refletido na conversa.

## Como deve funcionar
1. **Perguntas prontas no tom do turno.** Cada pergunta que o código escreve tem três versões: formal, neutra e descontraída. São elas: capacidade, condição, cor, data da compra, troca, "à vista ou simulação" e a pergunta do uso (passo 2). O sentido e a ordem não mudam, só o jeito. O tom é o da linha de estilo do turno: o da loja, ou o do cliente quando o rapport está ligado e o cliente foge do neutro. Sem perfil, vale o tom do cliente, como hoje. Os emojis seguem a regra do turno:
   - **à vontade** ("bastante"): a pergunta pronta leva um emoji;
   - **um por mensagem** ("poucos"): o código não põe emoji (a IA decide no resto da mensagem);
   - **nunca** ("nenhum"): sem emoji.
2. **Ritmo consultivo pergunta o uso antes.** Com o ritmo "conversa mais sobre o uso", a primeira pergunta da qualificação, antes da capacidade (mesmo que o cliente já tenha dito a capacidade na primeira mensagem), é sobre como o cliente vai usar o aparelho (fotos, jogos, trabalho, redes sociais…). A resposta vai para a ficha (o campo de uso), e a IA pode citá-la ao comentar a escolha. Se o cliente pula ou diz "tanto faz", a conversa segue para a capacidade. No ritmo "direto", nada muda.
3. **Pergunta não é escolha.** Quando o cliente só pergunta sobre o novo ou o seminovo ("o seminovo tem quanto de bateria?", "o novo tem garantia?"), a condição continua sem escolha. A IA responde a pergunta e repete a pergunta da etapa.
4. **Bateria por cor.** Quando o cliente pergunta a bateria do seminovo antes de escolher a cor, a resposta lista cada cor disponível no seminovo, na capacidade dele, com a bateria. Exemplo: "White Titanium: 90%". Cor sem o dado no cadastro aparece como "bateria confirmada na loja". Cor com mais de uma unidade mostra os valores ("90% e 85%"). Depois vem a pergunta da etapa em que a conversa está: na condição, "Prefere o novo ou o seminovo?"; na cor, "Qual cor você prefere?".
5. **Sem contradição.** A IA nunca diz que não tem a bateria de um aparelho cujo cadastro tem o dado. O aviso "o vendedor confirma na loja" vale só para as cores sem o dado.

## Regras de negócio (com exemplos)
| Situação | Resultado esperado |
|---|---|
| Perfil descontraído e "bastante emoji", rapport desligado, falta a capacidade | Pergunta descontraída com um emoji, ex.: "Show! Qual capacidade você quer? 😊" (texto final na tech-spec) |
| Perfil formal e "nenhum emoji", falta a data | Pergunta formal sem emoji, ex.: "Para lhe passar o valor correto, quando o senhor pretende comprar?" (sem "senhor" se o cliente não pediu) |
| Loja sem perfil, cliente informal, falta a condição | Igual a hoje: "Pra te passar o valor certinho, você prefere o novo ou o seminovo?" |
| Ritmo consultivo, primeira mensagem do cliente "quero um iPhone 16 Pro Max" | A IA pergunta o uso antes da capacidade, ex.: "Você vai usar mais pra quê: fotos, jogos, trabalho?" |
| Ritmo consultivo, cliente responde "pra tirar foto da minha filha" | O uso vai para a ficha; a próxima pergunta é a capacidade |
| Ritmo consultivo, cliente responde "tanto faz, quero saber o preço" | Segue para a capacidade sem insistir no uso |
| Cliente na etapa da condição pergunta "o seminovo tem quanto de bateria?" (4 cores: 3 com bateria, 1 sem) | A resposta lista as 4 cores com a bateria de cada uma (a sem dado: "confirmada na loja") e pergunta "Prefere o novo ou o seminovo?"; a condição continua sem escolha |
| Cliente responde "quero o seminovo" | Aí a condição seminovo é gravada |
| Cliente pergunta "o novo tem garantia?" | A IA responde a garantia; a condição continua sem escolha |
| Cliente escolhe o seminovo White Titanium (bateria 90%) | O preço sai com "com bateria em 90%", como hoje |
| Seminovo sem a bateria no cadastro | "O vendedor confirma a bateria desse seminovo na loja", e o preço sai sem percentual |

## Casos de borda
- Só uma cor no seminovo → a resposta traz só a bateria dela e segue a etapa (a cor não é perguntada se só há uma).
- Nenhuma cor do seminovo tem a bateria → uma frase só: "a bateria dos seminovos é confirmada pelo vendedor na loja".
- O cliente pergunta a bateria já com a cor escolhida → só a bateria daquela cor.
- O cliente pergunta a bateria e escolhe na mesma mensagem ("quero o seminovo, qual a bateria?") → é escolha: grava o seminovo e responde a bateria por cor.
- Perfil desativado pelo dono → as perguntas prontas voltam ao texto de hoje (tom do cliente).
- Rapport ligado e cliente de gíria → a pergunta pronta sai com o texto de antes (o registro do cliente, sem emoji do código); a IA cuida do emoji no resto da mensagem.
- O cliente já disse o uso antes de a IA perguntar ("quero um celular bom pra foto") → a IA não pergunta de novo.
- Ritmo consultivo e a primeira consulta traz algo a dizer ao cliente ("Não há 512GB…", "Não há seminovo…", cor que não existe, ou a bateria que ele pediu) → a resposta sai primeiro, com a pergunta daquela etapa, e a pergunta do uso fica para a consulta seguinte (revisão 2).

## Fora do escopo
- As frases de exemplo, cumprimentos e despedidas continuam como inspiração para a IA (decisão do dono em 2026-12-16).
- O comportamento do rapport não muda.
- Mudar a ordem das etapas da conversa direta (spec 037) ou as mensagens prontas fora da qualificação (ficha, fechamento, avisos).
- Mostrar a bateria na lista de condições ou de opções quando o cliente não perguntou (segue a spec 037).

## Critérios de aceite
- [ ] **Dado** um perfil descontraído com "bastante emoji" e rapport desligado **quando** falta a capacidade **então** a pergunta pronta sai na versão descontraída e com um emoji.
- [ ] **Dado** um perfil formal com "nenhum emoji" **quando** o código faz qualquer pergunta da qualificação **então** ela sai na versão formal e sem emoji.
- [ ] **Dado** uma loja sem perfil **quando** o código faz a pergunta **então** o texto é o mesmo de hoje.
- [ ] **Dado** o ritmo consultivo e o uso ainda não dito **quando** a qualificação começa **então** a primeira pergunta é a do uso, e a resposta vai para a ficha.
- [ ] **Dado** o ritmo consultivo **quando** o cliente pula a pergunta do uso **então** a conversa segue para a capacidade sem repetir a pergunta.
- [ ] **Dado** a etapa da condição **quando** o cliente pergunta "o seminovo tem quanto de % de bateria?" **então** a condição continua sem escolha na ficha. Isto é a regressão da conversa de 2026-12-16.
- [ ] **Dado** 4 cores no seminovo, 3 com bateria e 1 sem **quando** o cliente pergunta a bateria **então** a resposta lista as 4 cores com a bateria de cada uma ("confirmada na loja" na sem dado) e repete a pergunta da etapa.
- [ ] **Dado** um seminovo com a bateria no cadastro **quando** a conversa segue até o preço **então** nenhuma mensagem diz que a bateria não é conhecida.
- [ ] **Dado** o eval de passo **quando** roda **então** um caso novo da conversa de 2026-12-16 cobre "pergunta não é escolha" e "bateria por cor".

## Questões em aberto
- Texto exato das versões por tom — suposição adotada: a tech-spec traz a tabela com os textos, e o dono ajusta na revisão.
- Confirmar que a conversa de teste usou a versão do perfil com rapport desligado — suposição adotada: sim. Dá para conferir na VPS com `scripts/perfil_atendimento.py --mensagem <id>` (spec 045).
- Emoji da pergunta pronta com "bastante": um emoji fixo por tipo de pergunta (tabela na tech-spec).

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-16 | Rascunho inicial |
| 2026-12-16 | Aprovado; na tech-spec, o emoji da pergunta pronta virou um fixo por tipo de pergunta (mais simples que a lista curta) |
| 2026-12-16 | Implementada (EQ-355 a EQ-357); PR aberto |
| 2026-12-16 | Revisão 1: a pergunta do uso sai na primeira consulta mesmo com a capacidade dita; com rapport seguindo o cliente, a pergunta pronta fica com o texto de antes (sem emoji do código) |
