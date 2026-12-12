# PRD 031 — Primeira mensagem garantida

- **Status:** aprovado em 2026-12-12
- **Tech-spec:** [tech-spec.md](tech-spec.md)
- **Jira:** SCRUM-137, épico SCRUM-167 (M41)

## Pedido original
> SCRUM-137 — Não perder a primeira mensagem com muita gente ao mesmo tempo. Prioridade P1, antes de ligar a IA no cliente. É preventivo: o teste de carga (k6) deu 0 perdidas, mas o diagnóstico achou buracos. Decisão do dono (2026-12-11): fechar todos os riscos, com teste para cada um; mensagem que a IA não entende → avisar o vendedor (passar a conversa para a equipe).

## Problema
Nenhum cliente pode mandar mensagem e ficar sem resposta sem que ninguém fique sabendo. O teste de carga não perdeu nada, mas a leitura do código mostrou cinco situações em que isso acontece:

1. **A fila cai no instante errado.** A mensagem é guardada, mas o pedido de "responder esta conversa" não chega à fila. Se o WhatsApp reenviar, ela é reconhecida como repetida e ninguém volta a pedir a resposta. O cliente fica sem resposta para sempre.
2. **A IA demora demais e o turno é cortado.** Passado o tempo-limite, o sistema interrompe o turno sem a mensagem de garantia e sem marcar a conversa para nova tentativa. Pior: a mensagem do cliente já tinha sido marcada como lida antes da resposta, então ela some em silêncio.
3. **Dois turnos ao mesmo tempo na mesma conversa.** A trava que impede isso vale 2 minutos, mas um turno pode durar até 5. Depois de 2 minutos outro turno pode entrar e o cliente recebe respostas cruzadas.
4. **Duas primeiras mensagens no mesmo segundo.** O cliente que manda "oi" e "quero um iPhone" juntas pode ganhar duas conversas, com duas respostas e o contexto partido.
5. **Mensagem que a IA não lê.** Vídeo, localização e contato são descartados sem registro. O cliente não recebe nada e a loja nem sabe que ele escreveu.

## Objetivo
Toda mensagem de cliente recebe resposta da IA ou chega à equipe da loja. Nenhuma se perde em silêncio, nem com muita gente ao mesmo tempo, nem com falha momentânea do sistema.

## Quem usa
- Cliente final no WhatsApp: sempre recebe resposta.
- Vendedor e dono da loja: são avisados quando a IA não consegue atender.

## Como deve funcionar
1. O cliente manda a mensagem. Ela é guardada e entra na fila para a IA responder, como hoje.
2. Se a fila falhar nesse instante, o sistema tenta de novo quando o WhatsApp reenviar a mesma mensagem. Se nada disso acontecer, uma varredura acha a conversa sem resposta em até 5 minutos e manda a IA responder.
3. Se a IA travar ou passar do tempo, a conversa tem **uma nova tentativa**. Se falhar de novo, vai ao vendedor e o cliente recebe "Vou pedir pro vendedor te responder, ele já te chama.".
4. Uma conversa só é atendida por um turno de cada vez, do começo ao fim.
5. Mensagens que chegam juntas do mesmo cliente caem sempre na mesma conversa.
6. Se o cliente mandar vídeo, localização ou contato, em qualquer momento, a conversa passa ao vendedor e a equipe é avisada. O cliente recebe "Vou chamar alguém da equipe pra ver isso com você.".
7. Figurinha e reação (o "curtir" com emoji) continuam sem resposta. A exceção é quando forem a primeira coisa que o cliente manda: aí a IA cumprimenta e pergunta como pode ajudar.

## Regras de negócio (com exemplos)
| Situação | Resultado esperado |
|---|---|
| A fila falha quando chega "oi, tem iPhone 13?"; o WhatsApp reenvia a mesma mensagem | A IA responde normalmente, uma vez só |
| A fila falha e o WhatsApp não reenvia | Em até 5 min a varredura encontra a conversa sem resposta e a IA responde |
| A IA passa do tempo-limite no 1º turno | Nova tentativa; a resposta sai normalmente |
| A IA passa do tempo duas vezes seguidas na mesma mensagem | A conversa vai ao vendedor, o cliente recebe "Vou pedir pro vendedor te responder, ele já te chama." e a equipe é avisada |
| A varredura acha uma conversa sem resposta que já teve nova tentativa | Passa ao vendedor (não fica tentando para sempre) |
| Turno longo (4 min) e o cliente manda outra mensagem no meio | O segundo turno espera o primeiro terminar; nunca rodam juntos |
| "oi" e "quero um iPhone 15" chegam no mesmo segundo, de cliente novo | Uma conversa só, com uma resposta para as duas |
| Cliente manda um vídeo (1ª mensagem ou no meio da conversa) | Conversa com o vendedor; cliente recebe "Vou chamar alguém da equipe pra ver isso com você."; vendedor avisado com o motivo "o cliente mandou algo que a IA não consegue abrir (vídeo)" |
| Cliente manda localização ou contato | Igual ao vídeo, com o tipo no motivo |
| Cliente manda só uma figurinha como primeira mensagem | A IA cumprimenta e pergunta como pode ajudar |
| Cliente reage com 👍 a uma mensagem da IA no meio da conversa | Nada acontece |
| Conversa já está com o vendedor e o cliente manda um vídeo | O vendedor é avisado de novo; não há transferência nova |

## Casos de borda
- A fila fica fora por vários minutos → as mensagens ficam guardadas e a varredura responde quando a fila volta. Nenhuma é perdida.
- A loja está com a IA desligada ou suspensa → a varredura não chama a IA para essa loja, que segue a regra atual da loja desligada.
- A conversa já está com o vendedor → a varredura não age, porque o retorno da IA ao vendedor já tem a sua própria regra.
- O sistema é reiniciado no meio de um turno (deploy) → a conversa volta para a fila e a mensagem não é dada como lida.
- O cliente manda mais mensagens durante a nova tentativa → elas entram juntas no mesmo turno, como hoje.

## Fora do escopo
- Responder em vídeo, localização ou contato (a IA continua sem ler esses tipos).
- Horário de atendimento da IA (SCRUM-143).
- Mudanças na janela de 6 s ou no número de conversas simultâneas (spec 022).
- Encerrar uma conversa e abrir outra para o mesmo cliente: continua uma conversa por cliente.

## Critérios de aceite
- [ ] **Dado** que a fila falha ao agendar, **quando** o WhatsApp reenvia a mesma mensagem, **então** a conversa é agendada e a IA responde uma vez.
- [ ] **Dado** uma conversa da IA com mensagem do cliente sem resposta há mais de 5 min, **quando** a varredura roda, **então** a IA é chamada; se a conversa já teve nova tentativa, ela vai ao vendedor.
- [ ] **Dado** um turno que passa do tempo-limite, **então** há uma nova tentativa, e a mensagem do cliente não é dada como lida antes de a resposta sair.
- [ ] **Dado** dois tempos-limite seguidos na mesma mensagem, **então** a conversa vai ao vendedor com a frase "Vou pedir pro vendedor te responder, ele já te chama." e a equipe é avisada.
- [ ] **Dado** um turno de até 5 min, **então** nenhum outro turno entra na mesma conversa enquanto ele roda.
- [ ] **Dado** duas primeiras mensagens simultâneas do mesmo cliente, **então** existe uma conversa só.
- [ ] **Dado** um vídeo, uma localização ou um contato, **então** a conversa vai ao vendedor com um motivo próprio, o cliente recebe a frase da equipe e o vendedor é avisado.
- [ ] **Dado** uma figurinha ou uma reação como primeira mensagem, **então** a IA cumprimenta; no meio da conversa, nada acontece.
- [ ] O teste de carga ganha um cenário com primeiras mensagens simultâneas do mesmo contato e confere que toda mensagem recebeu resposta.

## Questões em aberto
- **A Evolution reenvia o webhook depois de um erro (5xx)?** Suposição: talvez não. Por isso a varredura de 5 min é a rede de segurança, e o reagendamento da mensagem repetida é só um atalho.
- **Cliente com identificador oculto do WhatsApp (`@lid` sem número):** hoje entra como lead, com o identificador no lugar do telefone. Não se sabe se a resposta chega a ele. Suposição: fica como está nesta spec. Conferir em produção e, se não chegar, abrir tarefa própria.
- **Figurinha como primeira mensagem:** a "saudação" é o turno normal da IA recebendo "[cliente enviou uma figurinha]". Suposição: o prompt atual já cumprimenta quando a primeira mensagem não tem pedido.

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-12 | Rascunho inicial, com as respostas da entrevista (mídia sempre ao vendedor, figurinha e reação ignoradas fora da 1ª mensagem, 1 nova tentativa e depois vendedor, varredura de 5 min) |
