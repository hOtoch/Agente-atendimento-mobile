# PRD 047 — Conversas do jeito do atendente

- **Status:** aprovado em 2026-12-15 · implementado em 2026-12-16
- **Tech-spec:** [tech-spec.md](tech-spec.md)
- **Jira:** [EQ-332](https://otochpower.atlassian.net/browse/EQ-332)
- **Depende de:** [046 — Logins da equipe da loja: gerente e vendedor](../046-logins-papeis/prd.md). Esta spec começa depois do merge da 046. Quem está atendendo vem do login; o "Atendendo como" saiu na 046.

## Pedido original
> Ok, agora precisamos resolver mais algumas coisas nessa sprint, tudo na aba de conversas:
> 1. Na lista, precisamos deixar as conversas ordenadas por mais recentes;
> 2. Na lista, precisamos que ao selecionar um vendedor, filtramos as conversas para exibir apenas as conversas que foram atribuidas a aquele vendedor. Alem disso, precisamos deixar explicito conversas atribuidas a ele que ainda nao foram visualizadas (abertas) por esse atendente. Alem das conversas atribuidas para ele, o atendente tambem pode visualizar as conversas em andamento com a IA.
> 3. Precisamos ajustar a conversa aberta para ficar responsivo no celular, tive que diminuir o zoom para ver toda a tela.
>
> Pense sempre no seguinte: O atendente ficara sempre olhando essa aba de conversas para saber o estado das conversas com a IA e se cair algum lead para ele, deve ficar bem evidente para o mesmo que existem conversas com pendencias de um atendimento humano.

## Problema
- A Lista de Conversas não segue a última mensagem. Ela ordena pela data de criação do cliente ou pela última troca de etapa. Por isso um cliente antigo que acabou de escrever fica lá embaixo. Só as mensagens que chegam com a tela aberta reordenam; ao recarregar, a ordem volta a ser a errada.
- Com a 046, o vendedor já vê só as conversas dele e as da IA. Mesmo assim, nada diz que um cliente caiu para ele, nem se ele já abriu essa conversa.
- No celular, a conversa aberta fica embaixo do topo da página (título, Quadro/Lista, "Atendendo como"). A altura é fixa, então o campo de resposta fica abaixo da dobra e o vendedor precisa diminuir o zoom.

## Objetivo
O vendedor deixa a aba Conversas aberta o dia todo. Ali ele acompanha o que a IA está atendendo e percebe na hora, sem procurar, quando um cliente caiu para ele. No celular, ele lê e responde sem zoom.

## Quem usa
O vendedor logado, no computador ou no celular, e o gerente, que vê tudo.

## Como deve funcionar
1. A Lista mostra as conversas **da mensagem mais recente para a mais antiga**, contando a mensagem de qualquer pessoa (cliente, IA ou vendedor). A ordem é a mesma ao recarregar a página.
2. O **vendedor** vê na Lista o recorte da 046: as conversas atribuídas a ele, as da IA sem vendedor e as aguardando sem vendedor definido.
3. O **gerente** vê todas as conversas. Acima da Lista há um filtro **Todas / Minhas / <cada vendedor>**, lembrado no navegador, que só recorta a visão.
4. No topo da Lista fica o bloco fixo **"Precisa de você"**, em cor de alerta, com as conversas que esperam um humano:
   - atribuídas a ele que ele **ainda não abriu** (selo **Nova**);
   - atribuídas a ele com **mensagens do cliente que ele ainda não viu** (contador, como no WhatsApp);
   - aguardando vendedor sem ninguém definido.
   Abaixo vem o resto, com o título **"Com a IA e já vistas"**.
5. Abrir a conversa marca que **quem está logado** a viu. O selo Nova some e o contador zera. Isso fica salvo no servidor, por login: abrir no celular vale também no computador.
6. O número de conversas do bloco "Precisa de você" aparece ao lado de **Conversas** no menu e no título da aba do navegador, como "(2) Conversas · EquAItor".
7. Quando cai uma conversa nova para ele, ou chega mensagem do cliente numa conversa dele, a tela:
   - toca um **som curto**;
   - mostra uma **notificação do navegador**, se ele permitiu.
   A permissão é pedida por um botão "Ativar avisos", nunca sozinha. O som tem um botão para silenciar, lembrado no navegador.
8. Para o gerente, "Precisa de você" junta:
   - as conversas atribuídas a ele que ele ainda não viu;
   - as aguardando sem ninguém definido.
   Ele também recebe som e notificação por essas. As conversas dos vendedores que eles ainda não abriram levam o selo **Nova (Ana)** na Lista, mas não entram no número do menu dele.
9. No celular, abrir uma conversa ocupa a **tela inteira**, como no WhatsApp:
   - em cima, a seta de voltar, o nome do cliente e o botão da ficha;
   - no meio, as mensagens, que rolam;
   - embaixo, a situação e o campo de resposta, sempre visíveis.
   Nada da página fica por cima, e não há rolagem lateral nem zoom.

## Regras de negócio (com exemplos)
| Situação | Resultado esperado |
|---|---|
| Cliente A criado ontem escreve agora; cliente B criado hoje cedo, última mensagem há 1 h | A aparece acima de B, também depois de recarregar a página |
| Ana logada; conversa Z com a IA, sem vendedor atribuído | Z aparece para a Ana, fora do bloco "Precisa de você" |
| Gerente logado; conversa Y atribuída ao Bruno, nunca aberta por ele | Y aparece em "Todas" com "Nova (Bruno)", fora do número do gerente |
| A IA fechou o acordo e avisou a Ana, mas segue conversando (IA dona, Ana atribuída) | A conversa é da Ana: aparece com o selo Nova até ela abrir |
| A IA chamou um vendedor e ninguém estava disponível (aguardando, sem vendedor definido) | Aparece para todos no bloco "Precisa de você" até alguém assumir |
| Conversa nova atribuída à Ana e nunca aberta por ela | Selo **Nova** no bloco "Precisa de você"; menu "Conversas (1)" |
| Ana abriu a conversa; depois o cliente mandou 3 mensagens | Contador **3** na conversa, que volta ao bloco "Precisa de você" |
| Ana abre a conversa | O contador zera e a conversa sai do bloco (se não estiver aguardando sem vendedor) |
| O admin da plataforma ou o gerente abre a conversa da Ana | Não conta como vista pela Ana |
| Ana está com a conversa aberta e o cliente escreve | Conta como vista na hora: sem contador, sem som |
| Conversa devolvida para a IA, mas ainda atribuída à Ana | Continua dela; só entra no bloco se tiver mensagem não vista |

## Casos de borda
- O navegador bloqueou o som até o primeiro clique → o som começa a tocar depois do primeiro clique na página, sem erro na tela.
- A notificação foi negada → nada é pedido de novo e o botão some. O som e o destaque continuam.
- O tempo real caiu → o aviso "reconectando" continua. Ao voltar, a lista e os contadores são recarregados, sem tocar som pelo que chegou enquanto estava fora.
- A conversa foi atribuída a outro vendedor depois que a Ana a abriu → some da Lista da Ana na próxima atualização.
- Mensagens antigas (antes desta mudança) → para conversas já atribuídas, o primeiro carregamento as trata como vistas. Assim ninguém começa o dia com dezenas de conversas "Nova" do passado.

## Fora do escopo
- Logins e papéis: estão na spec 046.
- O Quadro (Kanban) e a tela Hoje. O Quadro já tem o próprio filtro por vendedor.
- Aviso com o painel fechado (push pelo celular, app instalado). O aviso no WhatsApp do vendedor continua como hoje.
- Mudar como a distribuição escolhe o vendedor.

## Critérios de aceite
- [ ] **Dado** um cliente antigo que acabou de mandar mensagem **quando** a Lista carrega **então** ele aparece antes dos clientes com mensagens mais antigas.
- [ ] **Dado** o gerente com o filtro "Bruno" **quando** a Lista carrega **então** aparecem só as conversas atribuídas ao Bruno; em "Todas", todas.
- [ ] **Dado** uma conversa atribuída à Ana que ela nunca abriu **quando** a Ana olha a Lista **então** a conversa está no bloco "Precisa de você" com o selo Nova.
- [ ] **Dado** uma conversa da Ana já aberta e 2 mensagens novas do cliente **quando** a Ana olha a Lista **então** a conversa mostra o contador 2 no bloco "Precisa de você".
- [ ] **Dado** uma conversa com o selo Nova **quando** a Ana a abre (no celular) **então** ao abrir a Lista no computador o selo sumiu.
- [ ] **Dado** 2 conversas no bloco "Precisa de você" **quando** a Ana olha o menu e a aba do navegador **então** aparecem "Conversas" com 2 e "(2) Conversas · EquAItor".
- [ ] **Dado** a Lista aberta como Ana **quando** cai uma conversa nova para ela **então** toca o som e, se ela ativou os avisos, aparece a notificação do navegador.
- [ ] **Dado** o som silenciado **quando** cai uma conversa **então** não toca som, mas o destaque e o contador aparecem.
- [ ] **Dado** o gerente ou o admin "vendo como loja" **quando** abre uma conversa Nova da Ana **então** ela continua Nova para a Ana.
- [ ] **Dado** um celular de 375 px **quando** o vendedor abre uma conversa **então** ela ocupa a tela, o campo de resposta fica visível sem rolar a página e não há rolagem lateral; a seta volta à Lista.

## Questões em aberto
- O que conta como "mais recente": a última mensagem de qualquer pessoa ou só a do cliente? Suposição: **qualquer pessoa** (cliente, IA ou vendedor), como no WhatsApp.
- Uma conversa aguardando sem vendedor definido conta no número do menu de todos os vendedores? Suposição: **sim**, porque qualquer um pode assumir.

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-15 | Rascunho inicial, numerado 046 (entrevista: opção "Todas", Nova + contador salvos no servidor, bloco no topo, contador no menu e na aba, som, notificação do navegador e conversa em tela cheia no celular) |
| 2026-12-15 | Vira 047 e passa a depender da 046 (logins com papéis): quem atende vem do login, sem o "Atendendo como"; o filtro por vendedor fica só para o gerente; o "visto" vale por login |
