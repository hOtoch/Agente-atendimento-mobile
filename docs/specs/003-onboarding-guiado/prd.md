# PRD 003 — Onboarding guiado e liberação do agente

- **Status:** aprovado em 2026-12-02
- **Tech-spec:** [tech-spec.md](tech-spec.md)
- **Milestone / issue:** M16 — Onboarding guiado e liberação do agente (#144–#152)

## Pedido original
> eu quero implementar um onboarding dos novos clientes. A ideia é melhorar esse onboarding atual, divindo cada etapa em abas e fazendo as perguntas em um estilo de formulario com opçoes pre-estabelecidas de resposta ou inputs de texto/numero quando necessario. O ideal seria esse onboarding aparecer na primeira vez que o cliente entrar na conta dele. Apos o preenchimento, iremos fazer uma reuniao com o cliente para fechar o contrato de vez, liberando o acesso ao agente de fato. Deixe o onboarding mais visual e prático para o novo cliente.

## Problema
O onboarding de hoje (`/onboarding`) foi feito para quem já sabe o que configurar:
- é uma lista de 9 passos na lateral, com grades e campos técnicos; o lojista novo não sabe por onde começar nem o que é obrigatório;
- nada leva o cliente até ele: no primeiro acesso o painel só pede a troca da senha e depois cai no Kanban;
- não há nenhuma pergunta sobre o negócio do cliente (volume, equipe, sistemas, objetivos), que a nossa equipe precisa saber antes da reunião de fechamento;
- não existe o conceito de "agente liberado": assim que o WhatsApp é conectado, a IA já responde clientes reais, antes de o contrato estar fechado.

## Objetivo
Um cliente novo entra pela primeira vez, é levado a um onboarding visual em abas, responde perguntas de opção pronta (e campos de texto ou número quando precisa) e envia as respostas. A IA só passa a atender clientes reais da loja depois que a nossa equipe fecha o contrato na reunião e libera a loja.

## Quem usa
- **Dono da loja (cliente novo do EquAItor)**: preenche o onboarding no primeiro acesso e ajusta depois quando quiser.
- **Equipe EquAItor (nós)**: lê as respostas antes da reunião, entra em contato, e libera (ou suspende) o agente da loja por um comando no servidor.
- **Cliente final da loja**: não percebe nada até a liberação, além de a IA não responder (o vendedor pode responder pelo painel).

## Como deve funcionar
1. A equipe cria a loja e o login (como hoje). **Loja nova nasce com a IA desligada** ("aguardando liberação").
2. O dono entra pela primeira vez e troca a senha provisória (como hoje). Em seguida o painel **abre direto no onboarding**.
3. O onboarding mostra no topo: título de boas-vindas, **barra de progresso** ("3 de 10") e **abas** com ícone, que ganham um ✓ quando completas. No celular as abas rolam na horizontal.
4. Abas, nesta ordem:
   1. **Sobre o seu negócio** (nova): perguntas de opção pronta (ver Regras).
   2. **Dados da loja**: nome, WhatsApp de contato, endereço, tom de voz (opções prontas), responder em áudio (sim/não), horários.
   3. **Vendedores**: quem atende e a fatia de clientes de cada um (soma 100%).
   4. **Preço**: parcelas máximas, desconto no Pix, degrau e teto de desconto, com opções prontas onde fizer sentido (ex.: parcelas 10x / 12x / 18x / outro).
   5. **Pagamento**: formas aceitas e chave Pix.
   6. **Taxas da maquininha**, 7. **Tabela de troca**, 8. **Estoque**: em cada uma o cliente escolhe **enviar a planilha modelo**, **preencher na grade** ou **"vou ver isso na reunião"**.
   9. **WhatsApp**: conectar agora pelo QR ou "vou ver isso na reunião".
   10. **Revisão e envio**: resumo do que está completo e do que ficou para a reunião, atalho para testar a IA no Simulador e o botão **Enviar onboarding**.
5. Cada pergunta fica num cartão; as opções prontas aparecem como botões grandes (escolha única ou várias). No rodapé: **Voltar** e **Salvar e continuar** (salva a aba e vai para a próxima). Dá para pular de aba clicando nela.
6. O cliente pode sair a qualquer momento: o que foi salvo fica. Enquanto não enviar, um **aviso no topo do painel** lembra "Complete o onboarding da sua loja" com o progresso e um botão para continuar.
7. Ao enviar, aparece a tela **"Recebemos suas respostas"**: a equipe vai entrar em contato para a reunião, e a IA começa a atender depois dela. O aviso do topo muda para "Aguardando liberação: a IA começa a atender depois da reunião com a nossa equipe".
8. Enquanto não é liberado, o cliente **usa o painel inteiro**: Kanban, Conversas, Simulador (com a IA respondendo, para testar), Desempenho e Configurações. As respostas do onboarding continuam editáveis.
9. A equipe usa um comando no servidor para **listar** as lojas e a situação de cada uma, **ver as respostas** de uma loja antes da reunião, **liberar** e **suspender** o agente.
10. Depois de liberado, o aviso do topo some e a IA passa a atender WhatsApp e chat público. O onboarding continua no menu para ajustes do dia a dia; a aba "Sobre o seu negócio" fica só leitura.

## Regras de negócio (com exemplos)

### Situação do agente da loja
| Situação | Quando | IA responde cliente real? |
|---|---|---|
| Aguardando onboarding | Loja nova, onboarding ainda não enviado | Não |
| Aguardando liberação | Onboarding enviado, reunião ainda não feita | Não |
| Liberado | Equipe liberou pelo comando | Sim |
| Suspenso | Equipe suspendeu pelo comando | Não |

| Situação | Resultado esperado |
|---|---|
| Cliente final manda "oi, tem iPhone 13?" no WhatsApp de uma loja ainda não liberada | A conversa entra no Kanban e em Conversas normalmente; **a IA não responde**; o vendedor pode assumir e responder pelo painel |
| Mesmo caso no chat público `/chat/<loja>` | Igual: a mensagem fica guardada e a IA não responde |
| Dono da loja testa no Simulador antes de liberar | A IA responde normalmente, com as regras que ele preencheu |
| Lead parado de uma loja não liberada | O follow-up automático não envia nada |
| Equipe roda `liberar` na loja Power | Na próxima mensagem do cliente final a IA já responde; o aviso do topo some no painel |
| Equipe roda `suspender` na loja Power | A partir da próxima mensagem a IA para de responder (as mensagens continuam guardadas); o painel mostra "O atendimento da IA está pausado. Fale com a equipe EquAItor" |
| Lojas que já existem hoje (Power, loja demo) | Entram como **Liberado**: nada muda para elas |
| Loja criada pelo `criar_loja` a partir de agora | Nasce **Aguardando onboarding** |

### Aba "Sobre o seu negócio"
| Pergunta | Tipo | Opções |
|---|---|---|
| Quantos atendimentos por mês chegam no WhatsApp? | escolha única | até 100 · 100 a 500 · 500 a 2.000 · mais de 2.000 |
| Quantos vendedores atendem clientes? | escolha única | 1 · 2 a 5 · 6 a 10 · mais de 10 |
| O que a loja vende? | escolha única | novos · seminovos · novos e seminovos |
| Quais marcas? | várias | Apple · Samsung · Motorola · Xiaomi · outras |
| Aceita aparelho usado na troca? | sim / não | |
| Ticket médio | escolha única | até R$ 1.500 · R$ 1.500 a 3.000 · R$ 3.000 a 6.000 · mais de R$ 6.000 |
| Qual sistema (ERP) a loja usa? | escolha única + texto | Mercado Phone · outro (qual?) · nenhum |
| Onde atende clientes hoje? | várias | WhatsApp · Instagram · site · loja física |
| O que espera da IA? | várias | responder mais rápido · atender fora do horário · qualificar antes do vendedor · vender mais na troca |
| Qual o maior desafio do atendimento hoje? | texto curto (opcional, até 500 caracteres) | |

Exemplo: marcou "outro" no ERP e deixou o "qual?" vazio → a aba fica incompleta e o cartão mostra "Diga qual sistema a loja usa".

### O que torna cada aba completa
| Aba | Completa quando |
|---|---|
| Sobre o seu negócio | Todas as perguntas respondidas (o desafio é opcional) |
| Dados da loja, Vendedores, Preço, Pagamento, Estoque | Mesmas regras do checklist de hoje (ex.: percentuais somam 100; Pix aceito exige chave Pix) |
| Taxas, Troca, Estoque, WhatsApp | Preenchida/conectado **ou** marcada "vou ver isso na reunião" |
| Revisão e envio | Onboarding enviado |

| Situação | Resultado esperado |
|---|---|
| Negócio, Loja, Vendedores, Preço e Pagamento completos; Taxas, Troca e Estoque marcados "na reunião"; WhatsApp não conectado e sem marcação | **Enviar** fica desabilitado, com a lista do que falta: "WhatsApp: conecte ou marque 'vou ver na reunião'" |
| Vendedores somando 90% | A aba fica pendente; Enviar desabilitado com "Vendedores: os percentuais precisam somar 100%" |
| Tudo obrigatório completo e o resto marcado "na reunião" | Enviar habilitado; ao enviar, situação vira "Aguardando liberação" e a data do envio é guardada |
| Cliente envia e depois corrige o desconto no Pix | Pode: salva normalmente; a situação continua "Aguardando liberação" |
| Cliente marca Troca "na reunião" e depois importa a planilha | A aba fica completa pela planilha; a marcação deixa de importar |

## Casos de borda
- Sessão expira no meio de uma aba → volta ao login e depois ao onboarding, na mesma aba (comportamento atual de "voltar para onde estava"); o que não foi salvo se perde.
- Cliente fecha o onboarding sem salvar a aba → nada daquela aba é gravado; o aviso do topo continua.
- Erro ao salvar (ex.: chave Pix inválida) → a aba mostra o erro no campo e não avança.
- Cliente tenta enviar com abas obrigatórias pendentes → o botão fica desabilitado e lista o que falta; a API também recusa.
- Equipe tenta liberar uma loja que ainda não enviou o onboarding → o comando pede confirmação explícita (`--forcar`), porque a reunião pode ter acontecido antes do envio.
- Equipe libera/suspende uma loja inexistente ou e-mail errado → o comando avisa e não muda nada.
- Loja suspensa entra no painel → vê o aviso de pausa; o painel continua funcionando.
- Mensagem chega no exato momento da liberação → vale a situação lida no início do processamento da mensagem (a próxima já pega a nova situação).

## Fora do escopo
- Tela de administração da equipe (lista de lojas e botão liberar no painel): fica para quando existir o perfil admin (#115).
- Agendamento da reunião pelo sistema (agenda, link, aviso automático para a equipe): a equipe entra em contato por fora.
- Contrato, cobrança e assinatura digital.
- Cadastro público de lojas: continua pelo comando `criar_loja`.
- Mudar as regras de cálculo (preço, troca, taxas) ou a validação dos dados da loja: só a forma de preencher muda.
- WhatsApp oficial da Meta no onboarding (#114).
- Mensagem automática para o cliente final enquanto a IA está desligada.

## Critérios de aceite
- [ ] **Dado** um dono de loja nova que acabou de trocar a senha provisória **quando** o painel carrega **então** abre o onboarding na primeira aba pendente.
- [ ] **Dado** o onboarding aberto **quando** o dono olha o topo **então** vê a barra de progresso "N de 10" e as 10 abas na ordem do PRD, com ✓ nas completas.
- [ ] **Dado** a aba "Sobre o seu negócio" **quando** o dono escolhe as opções e clica **Salvar e continuar** **então** as respostas ficam salvas, a aba ganha ✓ e abre a próxima aba.
- [ ] **Dado** "ERP: outro" sem o nome do sistema **quando** salvar **então** aparece "Diga qual sistema a loja usa" e a aba não fica completa.
- [ ] **Dado** as abas Taxas, Troca, Estoque e WhatsApp **quando** o dono marca "vou ver isso na reunião" **então** a aba conta como completa.
- [ ] **Dado** alguma aba obrigatória pendente **quando** o dono abre "Revisão e envio" **então** Enviar está desabilitado e a tela lista o que falta; a API recusa o envio do mesmo jeito.
- [ ] **Dado** tudo completo **quando** o dono clica **Enviar onboarding** **então** vê "Recebemos suas respostas" e o aviso do topo passa a "Aguardando liberação".
- [ ] **Dado** um onboarding não enviado **quando** o dono navega por qualquer tela **então** vê o aviso "Complete o onboarding da sua loja" com o progresso e o botão para continuar.
- [ ] **Dado** uma loja não liberada (aguardando onboarding, aguardando liberação ou suspensa) **quando** chega mensagem no WhatsApp ou no chat público **então** a conversa aparece no painel e a IA não responde.
- [ ] **Dado** uma loja não liberada **quando** o dono conversa no Simulador **então** a IA responde normalmente.
- [ ] **Dado** uma loja não liberada com lead parado **quando** chega a hora do follow-up **então** nada é enviado.
- [ ] **Dado** uma loja aguardando liberação **quando** a equipe roda o comando de liberar **então** a próxima mensagem de cliente real é respondida pela IA e o aviso do topo some.
- [ ] **Dado** uma loja liberada **quando** a equipe roda o comando de suspender **então** a IA para de responder clientes reais e o painel mostra o aviso de pausa.
- [ ] **Dado** o comando da equipe **quando** roda a listagem **então** vê cada loja com a situação e a data de envio do onboarding; e consegue imprimir as respostas de "Sobre o seu negócio" de uma loja.
- [ ] **Dado** as lojas que já existem antes desta mudança **quando** a atualização é instalada **então** continuam liberadas e atendendo.
- [ ] **Dado** uma loja liberada **quando** o dono abre o onboarding **então** pode editar as abas de configuração, e "Sobre o seu negócio" aparece só para leitura.
- [ ] **Dado** um celular de 390 px **quando** o dono usa o onboarding **então** as abas rolam na horizontal, sem rolagem horizontal da página, e todos os botões são alcançáveis.

## Questões em aberto
- Nome no menu depois da liberação — suposição: continua "Onboarding" (renomear para "Configuração da loja" pode vir depois).
- Indicação, em Conversas, de que a IA está desligada naquela loja — suposição: basta o aviso global do topo; nada por conversa.
- O vendedor recebe a notificação de lead novo (WhatsApp do vendedor) quando a IA está desligada? — suposição: não; a distribuição e a notificação só acontecem no handoff, que não ocorre sem a IA.

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-02 | Rascunho inicial |
| 2026-12-02 | Aprovado; implementado no M16 (rodapé "Salvar e continuar" em todas as abas de configuração confirmado pelo dono) |
