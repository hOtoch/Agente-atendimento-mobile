# PRD 057 — Conversas do simulador fora do painel

- **Status:** aprovado em 2026-12-17
- **Tech-spec:** [tech-spec.md](tech-spec.md)
- **Jira:** [EQ-437](https://otochpower.atlassian.net/browse/EQ-437) (subtarefas EQ-438 e EQ-439)

## Pedido original
> Quero remover as conversas do simulador tanto do kanban quanto da lista de conversas, incluindo as conversas de simulador ja criadas em produçao.

## Problema
Toda conversa aberta no Simulador ("Testar a IA") vira um lead de verdade: aparece no Kanban, na lista de Conversas, na tela Hoje,
conta nos números da tela Desempenho e, se chegar ao handoff, é distribuída a um vendedor, que recebe um aviso no WhatsApp sobre um
"cliente" que não existe. Na loja que testa bastante a IA, o quadro fica poluído de conversas de teste misturadas com clientes reais.

## Objetivo
Conversa do simulador é só teste: não aparece no painel de atendimento, não entra nos números e não mobiliza vendedor. Vale para as
conversas novas e para as que já existem em produção, sem apagar nada.

## Quem usa
Dono da loja e vendedores (painel); o dono que testa a IA no Simulador.

## Como deve funcionar
1. O dono abre o Simulador e conversa com a IA, como hoje. A conversa, a barra de depuração e o "Apontar erro" continuam funcionando.
2. A conversa de teste **não aparece** no Kanban, na lista de Conversas nem na tela Hoje (nem no contador "precisa de você").
3. A tela Desempenho **não conta** a conversa de teste (leads novos, funil, acordos, mensagens, custo da IA, horários).
4. Se a conversa de teste chegar ao handoff, ela **não é distribuída** a vendedor e **ninguém recebe aviso** no WhatsApp.
5. As conversas de simulador que já existem em produção somem das mesmas telas na hora do deploy, sem comando extra: o banco não é tocado.

## Regras de negócio (com exemplos)
| Situação | Resultado esperado |
|---|---|
| Loja com 3 clientes do WhatsApp e 2 conversas do Simulador | Kanban e Conversas mostram só os 3 clientes |
| Dono manda a 1ª mensagem no Simulador | Nenhum card novo surge no Kanban de quem está com o painel aberto |
| Conversa do Simulador antiga (antes do deploy), na etapa "Negociação" | Some do Kanban; continua no banco e a barra de depuração dela continua abrindo |
| Desempenho do mês com 10 leads reais e 4 do Simulador | Leads novos = 10 |
| Conversa do Simulador pede um vendedor (handoff) | O handoff acontece na conversa (a IA para), mas nenhum vendedor é atribuído nem avisado |
| Leads de demonstração do `popular_metricas_demo.py` (telefone `demo:`) | Continuam aparecendo: são dados de demonstração do Desempenho, não do Simulador |

"Conversa do simulador" = lead do canal **webchat**. Desde o M17 o chat web público não existe mais: todo webchat é o Simulador
(os poucos leads antigos do chat público também somem, o que é o desejado).

## Casos de borda
- Admin geral abrindo uma loja → mesma regra: não vê as conversas de teste no Kanban/Conversas.
- Link direto para a conversa do simulador (`/conversas?lead=<id>`) → o detalhe continua abrindo (a barra de depuração depende dele); só as listas filtram.
- Erros apontados no Simulador → continuam na fila do admin com origem `simulador`, como hoje.
- Canal novo no futuro (Instagram) → é cliente real, aparece normalmente.

## Fora do escopo
- Apagar do banco as conversas de simulador existentes (decisão do dono: só esconder).
- Exportação do handoff ao ERP (`exportar_handoff`) para conversa do simulador: não muda nesta spec (ver questões).
- Follow-up e retorno automático da IA no simulador: não mudam.
- Uma tela nova para listar as conversas de teste antigas.

## Critérios de aceite
- [ ] **Dado** uma loja com leads do WhatsApp e do Simulador **quando** o dono abre o Kanban **então** só os leads do WhatsApp aparecem.
- [ ] **Dado** o mesmo cenário **quando** abre Conversas (lista) **então** só os leads do WhatsApp aparecem.
- [ ] **Dado** uma conversa do Simulador com mensagem do cliente sem resposta **quando** o vendedor abre a tela Hoje **então** ela não conta em "precisa de você".
- [ ] **Dado** leads e mensagens do Simulador no período **quando** o dono abre Desempenho **então** nenhum número inclui o Simulador.
- [ ] **Dado** uma conversa do Simulador que entra em handoff **quando** o gancho do handoff roda **então** nenhum vendedor é atribuído e nenhuma mensagem de WhatsApp é enviada.
- [ ] **Dado** uma conversa do Simulador **quando** o dono abre a barra de depuração **então** a ficha e o rastro aparecem como hoje.
- [ ] **Dado** conversas do Simulador criadas antes do deploy **quando** o deploy entra **então** elas somem do Kanban, Conversas, Hoje e Desempenho sem nenhum comando.

## Questões em aberto
- Exportação ao ERP no handoff de conversa do Simulador (gera cliente + orçamento no Mercado Phone quando a loja liga `exportar_handoff`) — suposição adotada: fica como está (pode servir para testar a integração); se quiser cortar, entra nesta spec.

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-17 | Rascunho inicial |
