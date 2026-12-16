# PRD 045 — Perfil de atendimento vale na hora, sem teste

- **Status:** aprovado em 2026-12-15
- **Tech-spec:** [tech-spec.md](tech-spec.md)
- **Jira:** [EQ-324](https://otochpower.atlassian.net/browse/EQ-324) (subtarefas EQ-325 a EQ-327)

## Pedido original
> a loja demo celulares criou um perfil de atendimento novo e ficou com o status "testando", o que isso significa? eu nao consigo aprovar esse perfil logo pelo painel de admin?
>
> ta, apareceu que foi reprovado, mas queria entender o por que, com os casos que foram reprovados. Mas sinceramente claude, acredito que nao devemos passar esse teste nesses perfis. É papel nosso colocar apenas configuraçoes que nao vao diminuir a eficiencia da IA. Nao concorda?
>
> pode manter o texto livre. O cliente insere o que quiser, se a IA ficar com frases ruins ou prometendo muito algo, a gente consegue provar pro cliente que foi a configuraçao dele que fez com que isso ocorresse.

## Problema
Hoje cada envio do formulário "Como sua IA atende" fica em **testando**: o worker roda os 48 casos do eval com a LLM real (até US$ 0,70 por envio) e o código aprova ou recusa. Na prática:
- o dono espera minutos sem saber o que acontece, e o admin não consegue aprovar enquanto o teste roda;
- a recusa pode ser ruído da LLM (uma tentativa por caso) e o dono recebe um motivo genérico que não consegue corrigir;
- há um limite de 3 envios por dia só para conter o custo do teste;
- o caso real: em 2026-12-15 a Demo Celulares enviou um perfil, ficou em "testando" e depois apareceu como recusado, sem um caminho claro para o dono ou para a equipe.

O dono da plataforma decidiu (2026-12-15) que a responsabilidade pelo que o dono da loja escreve no formulário é **da loja**: as escolhas fechadas (tom, emoji, ritmo, diferenciais, rapport) já são nossas e montadas pelo código; o texto livre é dele. O que precisamos é **provar** depois que uma frase ruim ou uma promessa saiu da configuração dele.

## Objetivo
O perfil enviado passa a valer **na hora**, sem teste pago, e cada resposta da IA guarda qual versão do perfil estava valendo, junto com o aceite do dono no envio, para que a equipe consiga mostrar à loja de onde veio uma frase.

## Quem usa
- **Dono da loja** (e o admin geral, que também pode enviar pelo painel da loja): envia o formulário.
- **Equipe (admin geral)**: derruba um perfil numa emergência e consulta qual perfil valia numa resposta.
- **Cliente final**: não percebe diferença, a não ser a voz da loja valendo mais cedo.

## Como deve funcionar
1. O dono abre **Configurações > Como sua IA atende** (ou a aba Atendimento do onboarding) e preenche as 9 perguntas, como hoje. Os filtros atuais continuam: frase com número, valor, promoção ou palavrão não entra.
2. Antes de enviar, o dono marca um **aceite**: "Entendo que as frases e expressões que escrevi serão usadas pela IA com os meus clientes como estão, e que elas são responsabilidade da loja." Sem marcar, o botão de enviar não funciona.
3. Ao enviar, a versão nova **passa a valer na hora** (próxima mensagem do cliente) e a anterior vira histórico. A tela mostra "Em uso desde <data>"; não existe mais "testando", "em análise" nem a espera.
4. Cada resposta da IA ao cliente fica registrada com a **versão do perfil** que valia naquele momento (ou "padrão da Power", sem perfil). Junto da versão ficam guardados o formulário inteiro, a data e quem enviou e aceitou.
5. A equipe, na tela **Lojas** do admin, pode **derrubar** o perfil em uso de uma loja numa emergência (ex.: conteúdo ofensivo que passou no filtro), com um motivo obrigatório. A loja volta ao perfil que valia antes ou, se não houver, ao padrão da Power, e o dono vê o motivo na tela dele.
6. O dono continua podendo desativar o perfil (volta ao padrão) e reativar, e pode reenviar quantas vezes quiser: **não há mais limite diário**.

## Regras de negócio (com exemplos)
| Situação | Resultado esperado |
|---|---|
| Dono envia a versão 3 às 10h00 com a frase "aqui a gente cobre qualquer oferta" | A versão 3 vale a partir da próxima resposta; a frase entra no prompt entre aspas, como hoje; nenhum teste roda, nenhuma chamada paga |
| Dono tenta enviar sem marcar o aceite | O envio é recusado com a mensagem "Marque o aceite para enviar"; nada é gravado |
| Dono escreve "parcelamos em 12x" | Recusado pelo filtro atual (número), como hoje |
| Cliente recebe uma resposta da IA às 10h05 | A mensagem fica registrada com a versão 3 da loja |
| Cliente recebe uma resposta da IA de uma loja sem perfil, ou com o perfil desativado | A mensagem fica registrada como "sem perfil" (padrão da Power) |
| Dono envia 5 versões no mesmo dia | As 5 são aceitas; vale a última |
| Admin derruba a versão 3 com o motivo "frase ofensiva" | A versão 3 vira recusada; volta a valer a versão aprovada anterior (ex.: 2) ou o padrão; o dono vê "Perfil recusado pela equipe: frase ofensiva" |
| Demo Celulares tem hoje a versão recusada pelo teste, mais nova que a que vale | Na publicação desta entrega, essa versão passa a valer |
| Loja com uma versão em "testando" ou "em análise" na publicação | Essa versão passa a valer |
| Equipe precisa provar à loja de onde veio uma frase | Consulta a mensagem, vê a versão do perfil que valia, o formulário daquela versão, a data e quem aceitou |

## Casos de borda
- Dono clica duas vezes em enviar → duas versões em sequência; vale a última (a loja continua travada contra envios simultâneos, sem número repetido).
- Envio feito pelo admin geral no painel da loja → mesmo aceite, gravado com o usuário admin que enviou.
- Resposta da IA durante a troca de versão → registra a versão que o turno leu (a que foi usada para montar o prompt).
- Mensagens prontas que saem sem a LLM (aviso de espera, vigia, follow-up) também levam a versão do perfil, porque o perfil decide o "nunca emoji" delas.
- Mensagens antigas (antes desta entrega) ficam sem versão registrada; não há como reconstruir.
- Versões antigas (antes desta entrega) não têm aceite; o registro mostra "sem aceite (versão anterior à regra)".
- O admin derruba e não existe versão anterior aprovada → volta ao padrão da Power.

## Fora do escopo
- Mostrar a versão do perfil em cada mensagem na tela de conversas do painel (a prova sai da consulta da equipe; tela fica para depois, se precisar).
- Mudar as perguntas do formulário, os filtros ou o texto do bloco "Voz da loja" no prompt.
- Termos de uso gerais da plataforma (o aceite é só deste formulário).
- Qualquer avaliação automática do perfil depois de publicado (eval com perfil, alerta de frase ruim).
- Notificar o dono quando a equipe derruba o perfil (ele vê na tela).

## Critérios de aceite
- [ ] **Dado** o formulário preenchido e o aceite marcado **quando** o dono envia **então** a versão nova aparece como "Em uso" na hora e a próxima resposta da IA usa a voz nova.
- [ ] **Dado** o formulário sem o aceite marcado **quando** o dono tenta enviar **então** o envio não acontece e aparece a mensagem pedindo o aceite (também na API: envio sem aceite é recusado).
- [ ] **Dado** um envio **quando** ele é gravado **então** nenhum teste é enfileirado e nenhuma chamada à LLM acontece.
- [ ] **Dado** que o dono já enviou 3 versões hoje **quando** envia a 4ª **então** ela é aceita e passa a valer.
- [ ] **Dado** uma loja com perfil em uso (versão N) **quando** a IA responde ao cliente (resposta normal, mensagem pronta, vigia ou follow-up) **então** a mensagem gravada traz a versão N; sem perfil, traz "sem perfil".
- [ ] **Dado** uma versão enviada **quando** a equipe consulta (comando `--ver` ou tela do admin) **então** vê o formulário, a data e o usuário que enviou e aceitou.
- [ ] **Dado** uma loja com perfil em uso **quando** o admin, na tela Lojas, derruba o perfil com um motivo **então** a loja volta ao perfil aprovado anterior (ou ao padrão) e o dono vê o motivo na tela "Como sua IA atende".
- [ ] **Dado** o admin tentando derrubar sem motivo **quando** confirma **então** a ação é recusada.
- [ ] **Dado** lojas com versão em teste, em análise ou recusada mais nova que a aprovada **quando** esta entrega é publicada **então** a mais recente delas passa a valer em cada loja.
- [ ] **Dado** o painel **quando** o dono abre "Como sua IA atende" **então** não aparecem mais "testando", "em análise", o limite diário nem o motivo de recusa do teste automático.
- [ ] **Dado** o worker em produção **quando** roda **então** não existe mais o job de teste de perfil nem a varredura de testes parados.

## Questões em aberto
- Texto exato do aceite — suposição adotada: o do passo 2 acima; o dono pode ajustar na revisão do PR.
- O que fazer com o código do teste (`testar_perfil`, `--testar`, `MOTIVO_POR_CASO`) — suposição adotada: sai todo, junto com a exceção do §1.6 do `CLAUDE.md` sobre o teste do perfil em produção.

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-15 | Rascunho inicial |
| 2026-12-15 | Implementada (EQ-325 a EQ-327); PR aberto |
