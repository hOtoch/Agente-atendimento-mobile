# PRD 034 — Horário de atendimento da IA

- **Status:** aprovado em 2026-12-14
- **Tech-spec:** [tech-spec.md](tech-spec.md)
- **Jira:** SCRUM-143, épico SCRUM-201 (M44)

## Pedido original
> SCRUM-143 — Horário de atendimento da IA: 24h ou por dia da semana. Prioridade P1 (item 10), antes de ligar a IA no cliente. Pedido pela Achei. Decisões do dono (2026-12-11): "IA atende 24h" (padrão) ou início e fim por dia da semana (seg–dom), separado do horário da loja, sem feriados por enquanto. Fora da janela a IA fica calada, a conversa fica com a equipe e não há retorno automático da IA. Ao abrir a janela, a IA retoma o que ficou sem resposta. Critérios: tela em Ajustes com validação no backend; mensagem fora da janela não gera resposta, aparece no painel e o vendedor é avisado; na abertura, conversas com cliente esperando e sem resposta da equipe são retomadas; retorno da IA (SCRUM-138) e follow-up respeitam a janela; testes com relógio falso (virada de dia, domingo fechado, meia-noite).

## Problema
Hoje a IA responde 24 horas. Ela só fica calada quando a loja está suspensa ou não liberada, ou quando o vendedor é o dono da conversa. Algumas lojas querem que, em certos horários (à noite, domingo), o cliente seja atendido só pela equipe, ou por ninguém até a loja abrir. Os horários que já existem servem para outras coisas: o horário de funcionamento (texto do perfil, usado no prompt, na retirada e no retorno) e a janela do follow-up.

## Objetivo
A loja escolhe quando a IA atende: 24 horas ou uma janela por dia da semana. Fora dela a IA não fala, a equipe é avisada, e na abertura a IA retoma quem ficou esperando.

## Quem usa
- Dono da loja: configura o horário da IA em Ajustes.
- Vendedor: é avisado das mensagens que chegam com a IA fora do horário e pode responder.
- Cliente final: é atendido pela IA dentro da janela e, se escreveu fora dela, recebe a resposta na abertura.

## Como deve funcionar
1. Em Ajustes, a loja escolhe **"IA atende 24h"** (padrão, igual a hoje) ou **"Horário próprio"**. No horário próprio há uma linha por dia (segunda a domingo), e cada dia fica **fechado** ou com **início e fim**.
2. A janela de um dia vale só nesse dia: o fim é depois do início e vai no máximo até 23h59. **Não pode passar da meia-noite.** Para atender de madrugada, a loja marca o dia seguinte começando às 0h. A validação é do backend.
3. O horário da IA é **separado** do horário de funcionamento da loja. Feriados ficam fora.
4. **Mensagem fora da janela:** a IA não responde, e a mensagem continua gravada e visível em Hoje e Conversas. A conversa não muda de dono.
5. **Aviso ao vendedor:** na primeira mensagem do cliente com a IA fora do horário, o vendedor do lead recebe um aviso no WhatsApp com o link do painel. Se o lead não tem vendedor, vai para o próximo da distribuição. O aviso sai **uma vez por conversa** a cada período fechado.
6. Fora da janela não há retorno automático da IA (SCRUM-138), nem follow-up, nem retomada pela varredura de mensagens sem resposta.
7. **Na abertura da janela:** a IA retoma cada conversa em que o cliente escreveu com ela fechada e ninguém da equipe respondeu depois. Entra tudo desde o último fechamento, mesmo um fim de semana inteiro, com teto de segurança de 72 h.
8. Na retomada, a IA **pede desculpa pela demora numa frase curta** e responde o que o cliente pediu.
9. Se a equipe respondeu nesse meio tempo (pelo painel ou pelo celular da loja), a conversa fica com a equipe e a IA não retoma.
10. O simulador ignora o horário da IA: a loja testa a qualquer hora.
11. A janela segue o fuso da loja (Brasília), como o follow-up e a retirada.

## Regras de negócio (com exemplos)
| Situação | Resultado esperado |
|---|---|
| Loja em "24h" | Igual a hoje: a IA responde a qualquer hora |
| Seg–sex 9h–18h, sábado 9h–13h, domingo fechado; cliente escreve na segunda às 10h | A IA responde normalmente |
| Mesma loja; cliente escreve na terça às 20h | Sem resposta da IA; vendedor do lead avisado no WhatsApp; mensagem aparece no painel |
| O mesmo cliente manda mais 3 mensagens às 20h05 | Nenhum aviso novo (um por conversa no período fechado) |
| Quarta às 9h, ninguém da equipe respondeu | A IA retoma: "Desculpe a demora!" + resposta ao que o cliente pediu |
| Cliente escreve no sábado às 15h; segunda às 9h a IA abre (42 h depois) | A IA retoma (dentro do teto de 72 h) |
| Cliente escreveu na terça às 20h e o vendedor respondeu às 21h | Na abertura a IA não retoma; a conversa segue com o vendedor |
| Domingo fechado, cliente escreve no domingo às 11h | Sem resposta; retomada na segunda na abertura |
| Janela com fim antes do início (ex.: 18h–2h) ou início igual ao fim | Não salva; aviso "o fim precisa ser depois do início, no mesmo dia" |
| "Horário próprio" com todos os dias fechados | Não salva; aviso para marcar pelo menos um dia ou escolher 24h |
| Follow-up agendado para as 19h com a IA fechada às 18h | Não sai; fica para quando a IA e a janela do follow-up estiverem abertas |
| Retorno da IA (opção A ou B) venceria às 22h com a IA fechada | Não volta às 22h; na abertura, a retomada cuida de quem estava esperando |
| Simulador às 23h com a IA fechada | A IA responde (o simulador ignora o horário) |

## Casos de borda
- A loja troca de "Horário próprio" para "24h" com a IA fechada → a abertura é imediata: quem estava esperando é retomado no próximo minuto.
- A loja muda a janela durante o período fechado → vale a configuração atual na hora de decidir (lida a cada vez, como o resto da config da loja).
- Muitas conversas esperando na abertura → a retomada vai em lotes por minuto, a mais antiga primeiro.
- Cliente esperando há mais de 72 h (ex.: a loja ficou fechada uma semana) → não é retomado; segue com a equipe.
- Loja suspensa ou não liberada → continua valendo a regra atual (a IA não atende); o horário não libera nada.
- Lead sem vendedor e sem vendedor disponível → sem aviso no WhatsApp; a conversa segue visível no painel.

## Fora do escopo
- Feriados e exceções por data.
- Janela que passa da meia-noite.
- Mensagem automática ao cliente fora do horário ("voltamos às 9h").
- Mais de uma faixa por dia (ex.: 9h–12h e 14h–18h).

## Critérios de aceite
- [ ] **Dado** a tela de Ajustes, **então** a loja escolhe "24h" ou um horário por dia (fechado ou início–fim), e o backend recusa fim ≤ início, horário fora de 0h–23h59 e "horário próprio" sem nenhum dia aberto.
- [ ] **Dado** uma mensagem do cliente fora da janela, **então** a IA não responde, a mensagem aparece no painel e o vendedor recebe um aviso no WhatsApp, só um por conversa no período fechado.
- [ ] **Dado** a abertura da janela, **então** as conversas com cliente esperando desde o fechamento (até 72 h) e sem resposta da equipe são retomadas pela IA, que pede desculpa pela demora; as respondidas pela equipe não são.
- [ ] **Dado** a IA fora da janela, **então** o retorno da IA (SCRUM-138), o follow-up e a varredura de mensagens sem resposta não disparam.
- [ ] **Dado** o simulador, **então** a IA responde mesmo fora da janela.
- [ ] Testes com relógio falso: virada de dia, domingo fechado, fim às 23h59, mudança de 24h para horário próprio e de volta.

## Questões em aberto
- **Relação com o horário de funcionamento da loja:** suposição: nenhuma. O horário de funcionamento continua sendo o que a IA informa ao cliente e o que vale para retirada e para a opção B do retorno. O horário da IA só decide quando ela fala.

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-14 | Rascunho inicial, com as decisões do Jira e da entrevista (sem passar da meia-noite, retomada desde o fechamento com teto de 72 h, aviso no WhatsApp uma vez por conversa, desculpa pela demora na retomada) |
