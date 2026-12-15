# PRD 044 — Ligar e desligar a IA da loja em Ajustes

- **Status:** aprovado em 2026-12-15
- **Tech-spec:** [tech-spec.md](tech-spec.md)
- **Jira:** [EQ-311](https://otochpower.atlassian.net/browse/EQ-311)

## Pedido original
> Preciso subir uma alteração rápida para ter um botão no Ajustes para ligar e desligar a IA do cliente.

Decisões do dono (2026-12-15): o dono da loja **e** o admin usam o mesmo botão; desligada, a IA se comporta como numa loja suspensa.

## Problema
Hoje só a equipe liga e desliga a IA de uma loja, pelos botões Liberar IA e Suspender IA da tela Lojas. O dono não tem como pausar a IA da loja dele (feriado, promoção feita à mão, equipe atendendo tudo) e precisa pedir à equipe. E o admin, quando abre uma loja, não vê nem mexe nisso em Ajustes.

## Objetivo
Um interruptor em Ajustes para o dono (e o admin ao abrir a loja) desligar e religar a IA na hora, sem depender da equipe e sem mexer na liberação.

## Quem usa
Dono da loja e admin da plataforma (ao abrir a loja). O vendedor não vê Ajustes.

## Como deve funcionar
1. No topo de Ajustes, ao lado de Testar a IA, um interruptor **IA atendendo: Ligada / Desligada**.
2. Desligar pede confirmação ("Desligar a IA? Os clientes ficam sem resposta automática até você religar.") e vale na próxima mensagem. Ligar não pede confirmação.
3. Desligada, a IA **não responde** ninguém (como numa loja suspensa): a mensagem fica guardada e o vendedor atende pelo painel. Follow-up, retorno da IA, vigia e varredura também ficam calados. O Simulador continua funcionando.
4. Ao religar, a IA volta a atender as **mensagens novas**; não responde as que chegaram enquanto estava desligada.
5. A pausa do dono é separada da liberação da equipe:
   - Loja **aguardando liberação**: o interruptor aparece travado, com "Aguardando liberação da equipe".
   - Loja **suspensa pela equipe**: travado, com "Suspensa pela equipe".
   - A equipe continua liberando e suspendendo pela tela Lojas, como hoje; a pausa do dono fica guardada e volta a valer quando a loja for liberada de novo.
6. Na tela **Lojas** (admin), a loja liberada com a IA desligada pelo dono mostra o selo **"IA desligada pela loja"**.

## Regras de negócio (com exemplos)
| Situação | Resultado esperado |
|---|---|
| Loja liberada, interruptor Ligada | A IA responde normalmente |
| Loja liberada, dono desliga | A próxima mensagem do cliente não tem resposta da IA; o vendedor vê a conversa no painel |
| Loja liberada, desligada, cliente parado há 24 h | Nenhum follow-up sai |
| Dono religa às 15h; cliente escreveu às 14h50 | A IA não responde a das 14h50; responde a próxima |
| Loja suspensa pela equipe | Interruptor travado com "Suspensa pela equipe"; a IA não responde (como hoje) |
| Loja aguardando liberação | Interruptor travado com "Aguardando liberação da equipe" |
| Equipe suspende e depois libera uma loja que o dono tinha desligado | Continua desligada até o dono religar |
| Simulador com a IA desligada | O Simulador responde normalmente |

## Casos de borda
- Falha ao salvar → o interruptor volta ao estado anterior e aparece "Não foi possível salvar. Tente de novo."
- Dois navegadores mexendo ao mesmo tempo → vale o último que salvou; a tela relê o estado ao abrir.

## Fora do escopo
- Desligar por horário (já existe o Horário da IA).
- Aviso ao vendedor quando um cliente escreve com a IA desligada.
- Responder, ao religar, o que ficou sem resposta.

## Critérios de aceite
- [ ] **Dado** uma loja liberada **quando** o dono desliga a IA em Ajustes (confirmando) **então** a próxima mensagem do cliente não é respondida pela IA e nenhum follow-up sai.
- [ ] **Dado** a IA desligada **quando** o dono religa **então** a IA responde a próxima mensagem.
- [ ] **Dado** o Simulador **quando** a IA está desligada **então** ele responde normalmente.
- [ ] **Dado** uma loja suspensa ou aguardando liberação **então** o interruptor aparece travado com o motivo.
- [ ] **Dado** o admin abrindo uma loja **então** ele vê e usa o mesmo interruptor.
- [ ] **Dado** a tela Lojas **quando** uma loja liberada está com a IA desligada pelo dono **então** aparece o selo "IA desligada pela loja".
- [ ] **Dado** a equipe suspende e libera de novo uma loja desligada pelo dono **então** ela continua desligada.

## Questões em aberto
- **Texto da confirmação**: suposição: o do item 2.

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-15 | Rascunho inicial |
| 2026-12-15 | Implementada (EQ-312 e EQ-313) |
