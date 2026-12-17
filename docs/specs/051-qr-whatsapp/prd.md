# PRD 051 — QR do WhatsApp que aparece, se renova e desvincula

- **Status:** aprovado em 2026-12-16
- **Tech-spec:** [tech-spec.md](tech-spec.md)
- **Jira:** [EQ-377](https://otochpower.atlassian.net/browse/EQ-377) (subtarefas EQ-378 e EQ-379)

## Pedido original
> A tela de conectar o WhatsApp do painel não mostra o QR code. Corrigir e melhorar a exibição do QR code e acrescentar uma opção de desvincular o WhatsApp.

## Problema
O dono abriu, em produção e logado como **admin geral**, a loja de um cliente e foi ao passo WhatsApp do onboarding para conectar o número na reunião. A tela não mostrou QR nem botão Conectar: desde a spec 046 a conexão do WhatsApp é só do gerente, e para o admin geral ela é só leitura (o painel esconde o botão e a API recusa).

Reproduzido no local (2026-12-16) com a loja demo:
- como admin geral, a tela mostra só a situação e "Só leitura: quem conecta é a loja, pelo QR Code";
- como gerente, com o número já em "Conectando" (um QR pendente de uma tentativa anterior), a tela abre com a etiqueta **Conectando** e **sem QR**; o QR só aparece depois de clicar em Conectar.

Também não há como trocar o número: quem conectou o celular errado, ou trocou de chip, precisa pedir à equipe que desligue a conexão na Evolution.

## Objetivo
O gerente e o admin geral conseguem conectar o WhatsApp da loja pelo QR sem tropeço, ver qual número está ligado e desvincular esse número pelo painel, no onboarding ou em Ajustes.

## Quem usa
- **Gerente (dono) da loja**: conecta e troca o número.
- **Admin geral** (equipe da Power): conecta e desvincula no lugar do cliente, na reunião de onboarding.
- O vendedor não vê a tela (sem mudança).

## Como deve funcionar
1. O gerente ou o admin geral abre o passo **WhatsApp** do onboarding ou o novo bloco **WhatsApp** em **Ajustes**.
2. Sem número conectado: a tela mostra a situação e o botão **Conectar**. Se já há uma tentativa em andamento ("Conectando"), o QR aparece sozinho, sem precisar clicar.
3. Ao clicar em Conectar, aparece "Gerando o QR Code…" e logo o QR, grande e legível, com a instrução "No celular, abra Aparelhos conectados no WhatsApp" e um aviso de quando ele se renova.
4. O QR se renova sozinho por cerca de 2 minutos. Ninguém leu nesse tempo: a renovação pausa e aparece o botão **Gerar novo QR**.
5. O celular leu o QR: a etiqueta vira **Conectado** e a tela mostra o número ligado, por exemplo "Conectado: (11) 98765-4321".
6. Conectado, aparece o botão **Desvincular**. Ao clicar, uma confirmação mostra o número e avisa que a loja para de receber as conversas do WhatsApp até conectar de novo. Confirmou: o número sai do WhatsApp da loja e a tela volta ao estado de conectar (botão Conectar, sem número). As conversas e o histórico ficam no painel.

## Regras de negócio (com exemplos)
| Situação | Resultado esperado |
|---|---|
| Admin geral abre o passo WhatsApp da loja de um cliente, sem número conectado | Vê o botão Conectar; ao clicar, vê o QR (caso relatado pelo dono em 2026-12-16) |
| Gerente abre a tela com a conexão em "Conectando" | O QR aparece sozinho, sem clicar em Conectar |
| QR na tela há 20 s sem ser lido | Troca por um QR novo; o aviso de renovação é atualizado |
| QR na tela há cerca de 2 min sem ser lido | Para de renovar; mostra "O QR Code expirou" e o botão Gerar novo QR |
| Clica em Gerar novo QR | Volta a mostrar e renovar o QR por mais 2 min |
| Conectado com o número 55 11 98765-4321 | Mostra "Conectado: (11) 98765-4321" |
| Conectado, clica em Desvincular e confirma | O número é desconectado; a tela mostra Desconectado e o botão Conectar |
| Clica em Desvincular e cancela | Nada muda; continua Conectado |
| Vendedor | Não vê a tela nem os botões (sem mudança) |

## Casos de borda
- Evolution fora do ar ao abrir, conectar ou desvincular → aviso "Evolution indisponível…" com Tentar de novo; nada muda na conexão.
- Desvincular quando o número já caiu (outra aba ou o celular desconectou) → conta como desvinculado; a tela volta ao estado de conectar, sem erro.
- Desvincular numa loja que nunca conectou → idem, sem erro.
- O número ligado não vem da Evolution (resposta sem o número) → mostra só "Conectado", sem número; o Desvincular continua funcionando.
- O número aparece só com o WhatsApp **conectado**: a Evolution guarda o último número mesmo depois de desconectar, e ele não deve aparecer como se estivesse ligado.
- Fechou a tela durante o QR → nada acontece; ao voltar, se ainda está em "Conectando", o QR aparece sozinho.

## Fora do escopo
- Conectar por código de pareamento (digitar um código no celular em vez do QR).
- Apagar a instância na Evolution (o Desvincular só desconecta o número; a instância fica para reconectar na hora).
- Registrar quem conectou ou desvinculou (gerente ou admin).
- Avisar o vendedor ou o dono quando o WhatsApp cai sozinho.
- Mexer no webhook, no envio de mensagens ou no WhatsApp oficial (Cloud API).

## Critérios de aceite
- [ ] **Dado** o admin geral numa loja sem WhatsApp conectado **quando** abre o passo WhatsApp e clica em Conectar **então** vê o QR (regressão do caso de 2026-12-16).
- [ ] **Dado** a conexão em "Conectando" **quando** o gerente abre a tela **então** o QR aparece sem clicar em Conectar.
- [ ] **Dado** o QR na tela **quando** passam 20 s **então** ele é trocado por um novo e o aviso de renovação aparece.
- [ ] **Dado** o QR na tela há cerca de 2 min sem leitura **quando** o tempo acaba **então** a renovação para e aparece Gerar novo QR; clicar volta a mostrar o QR.
- [ ] **Dado** o celular leu o QR **quando** a conexão abre **então** a tela mostra "Conectado: (11) 98765-4321" (o número formatado) e o botão Desvincular.
- [ ] **Dado** conectado **quando** clica em Desvincular e confirma **então** a Evolution desconecta o número e a tela volta a Desconectado com o botão Conectar; cancelando, nada muda.
- [ ] **Dado** o número já desconectado ou a loja sem instância **quando** desvincula **então** não há erro e a tela fica em Desconectado.
- [ ] **Dado** a Evolution fora **quando** conecta ou desvincula **então** aparece o aviso de indisponível, sem mudar a conexão.
- [ ] **Dado** o gerente ou o admin geral **quando** abre Ajustes **então** vê o bloco WhatsApp com a situação (Conectado e o número, ou Desconectado) e, ao abri-lo, a mesma tela de conectar/desvincular.
- [ ] **Dado** um vendedor **quando** chama as rotas de status, conectar ou desvincular **então** recebe 403.

## Questões em aberto
- A Evolution de produção pode estar com outro problema além da permissão (ex.: não gerar QR). Suposição: não; no local a mesma imagem (`v2.3.7`) gera o QR normalmente. Se aparecer, vira outra tarefa.

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-16 | Rascunho inicial |
| 2026-12-16 | Implementada (EQ-378 e EQ-379); PR em revisão |
