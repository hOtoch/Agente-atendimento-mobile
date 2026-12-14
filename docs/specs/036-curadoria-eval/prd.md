# PRD 036 — Curadoria do eval e calibração do juiz

- **Status:** aprovado em 2026-12-14
- **Tech-spec:** [tech-spec.md](tech-spec.md)
- **Jira:** tarefa EQ-238 (subtarefas EQ-239 a EQ-244)

## Pedido original
> ja corrigi a chave no cd, verifique se esta tudo ok e abre a spec da curadoria

Na conversa anterior: "nosso golden dataset ja esta pronto? queria ter uma exibiçao dele na interface do usuario admin para que eu possa aprovar ou nao cada resposta do llm-as-a-judge."

## Problema
O eval de passo (spec 035) tem 45 casos de próximo turno, mas eles ainda não formam um golden dataset:
- **Ninguém revisou os casos.** Os operários converteram os casos do roteiro antigo e dos cenários, e 39 dos 45 ficaram críticos. Um caso mal escrito, com o portão da M46 ligado, trava todos os PRs.
- **O juiz não foi calibrado.** Não se sabe quanto o LLM-as-a-judge concorda com o dono. A primeira rodada real (CD de 2026-12-14, `gpt-6-luna`, US$ 0,19) aprovou 37 de 50 itens. Falta saber, para os 13 reprovados, se o erro está na IA, no caso ou no juiz.
- **Não dá para ver nada.** O resultado fica no log do GitHub Actions, que mostra só o id do caso reprovado. O relatório completo não é guardado.

## Objetivo
Uma tela do admin geral para rodar o eval, ver cada resposta da IA com o veredito do juiz e marcar Concordo/Discordo em cada critério. Nela o admin também decide o destino de cada caso. Assim os 45 casos viram um golden dataset revisado pelo dono, e a M46 só liga o portão no PR quando o dataset estiver pronto (casos aprovados e juiz com pelo menos 90% de concordância).

## Quem usa
O admin geral da plataforma (hoje, o dono). Lojistas e vendedores não veem a tela.

## Como deve funcionar
1. No menu do admin, uma tela nova, **"Eval da IA"**, lista as rodadas com a data, quem disparou, o modelo, o resultado (aprovados/total), o custo e a concordância com o juiz.
2. O botão **"Rodar eval"** pede ao servidor uma rodada completa: os 45 casos, 3 tentativas cada, e as 5 conversas da fumaça. A rodada usa a LLM de produção, custa cerca de US$ 0,27 e tem teto de US$ 1,00. Enquanto ela roda, a tela mostra o andamento ("12 de 45 casos"). O botão fica desligado, com o motivo, quando já há uma rodada em andamento ou quando o limite de 3 por dia foi atingido.
3. Ao abrir uma rodada, o admin vê os indicadores:
   - aprovados e reprovados;
   - custo;
   - concordância com o juiz e quantos casos já foram revisados;
   - o quadro "Golden dataset pronto?", com o que falta.

   Abaixo vem a lista dos casos, com filtros: reprovados, sem revisão nesta rodada, e pela situação do caso.
4. Ao abrir um caso, o admin vê:
   - a conversa congelada (histórico, ficha e a fala do cliente);
   - a resposta da IA em cada tentativa: o texto e as ferramentas, com o que foi pedido e o que voltou;
   - as checagens de código, com passou ou falhou e o motivo;
   - cada critério da rubrica, com o veredito do juiz (aprovou ou reprovou) e a justificativa.
5. Em cada critério do juiz e em cada checagem de código, o admin marca **Concordo** ou **Discordo**. O comentário é opcional e é pedido quando ele discorda. O atalho **"Concordo com tudo"** marca de uma vez a tentativa inteira.
6. No painel de decisão do caso, o admin define:
   - a situação: **aprovado**, **ajustar** ou **arquivar**;
   - a gravidade: crítico ou desejável;
   - com "ajustar", a rubrica, que ele pode reescrever ali mesmo: mudar, tirar ou incluir critérios;
   - um comentário.
7. As conversas da fumaça aparecem na rodada só para leitura: a conversa inteira e o resultado, sem Concordo/Discordo e sem decisão.
8. O botão **"Exportar curadoria"** baixa um arquivo com todas as decisões dos casos, as rubricas reescritas, as discordâncias e a concordância da rodada. O arquivo entra no repositório num PR. Lá um comando aplica as rubricas e gravidades novas aos casos e grava a situação de cada um. Depois do merge e do deploy:
   - o eval deixa de rodar os casos arquivados, inclusive no teste automático do perfil (régua única);
   - o relatório do eval mostra a situação de cada caso;
   - um caso cuja rubrica mudou volta a ficar pendente, para ser aprovado de novo na rodada seguinte.

## Regras de negócio (com exemplos)
| Situação | Resultado esperado |
|---|---|
| O admin clica em "Rodar eval" sem rodada em andamento e com menos de 3 rodadas hoje | A rodada entra na fila, aparece como "na fila" e depois "rodando 0 de 45" |
| Já há uma rodada na fila ou rodando | O botão fica desligado: "Já há uma rodada em andamento". A API recusa um segundo pedido |
| Já houve 3 rodadas hoje (dia de Brasília) | O botão fica desligado: "Limite de 3 rodadas por dia". A API recusa |
| A rodada falhou antes de gastar (sem chave, provedor fora) | Aparece como "falhou", com o motivo, e não conta no limite do dia |
| A estimativa passa do teto de US$ 1,00 | A rodada falha sem gastar, com o motivo "acima do teto", e não conta no limite |
| O admin marca, num caso, 10 critérios do juiz: 9 Concordo e 1 Discordo | Concordância desse caso nesta rodada: 90% |
| Na rodada, 300 critérios marcados: 276 Concordo e 24 Discordo | Concordância da rodada: 92%. Discordâncias em checagens de código não entram na conta |
| A checagem de código reprovou a tentativa | O juiz não rodou nessa tentativa (a regra é do eval de hoje). Só a checagem recebe Concordo/Discordo |
| O juiz ficou indisponível numa tentativa | A tentativa aparece com "juiz indisponível". Não há critério para marcar e nada conta na concordância |
| Os 44 casos não arquivados estão aprovados, todos têm pelo menos uma tentativa revisada na rodada e a concordância é ≥ 90% | "Golden dataset pronto? Sim" |
| 43 de 44 aprovados, concordância de 95% | "Não. Falta aprovar 1 caso", com o link para ele |
| Todos aprovados, concordância de 85% | "Não. Concordância de 85%, abaixo de 90%" |
| O admin aprova um caso, e depois do deploy o caso tem outro conteúdo (a rubrica foi reescrita) | Na rodada seguinte o caso aparece como "pendente: o caso mudou desde a aprovação" |
| O admin arquiva um caso e exporta, e o arquivo entra no repositório | O eval e o teste do perfil deixam de rodar o caso. O arquivo do caso continua no repositório |
| O admin reescreve a rubrica de um caso e marca "ajustar" | A rubrica nova sai no arquivo exportado. A rodada seguinte, antes do deploy, ainda usa a rubrica antiga |

## Casos de borda
- **O worker reinicia no meio da rodada (deploy)**: a rodada fica "falhou: interrompida". Ela não conta no limite quando nada foi gasto. Quando já houve gasto, conta, e o gasto aparece.
- **A rodada passa do teto durante a execução**: os casos que faltam ficam "não executados" e a rodada termina como "parcial", com o motivo. As marcações já feitas valem.
- **Rodada nova depois de marcações na anterior**:
  - as marcações de Concordo/Discordo valem só para a rodada em que foram feitas, porque as respostas da IA mudam;
  - a situação e a gravidade do caso valem entre rodadas enquanto o conteúdo do caso for o mesmo.
- **Caso novo no repositório** (vindo do apontamento na M46 ou escrito à mão): aparece como "pendente".
- **Exportar sem nenhuma decisão**: baixa o arquivo, e todos os casos saem como "pendente".
- **Dois admins marcando ao mesmo tempo**: vale a última marcação de cada critério, com o nome de quem marcou.
- **Uma rodada antiga, de outra versão do código**: continua visível para leitura e não entra no quadro "Golden dataset pronto?", que usa só a rodada mais recente concluída.

## Fora do escopo
- O portão no PR: continua na M46 (EQ-224), que passa a considerar só os casos aprovados e a exigir a concordância de 90%.
- Mostrar as rodadas do CD na tela. O CD continua rodando o eval e só avisando.
- Abrir PR automático no GitHub a partir da tela.
- Editar na tela o histórico da conversa, a fala do cliente ou as checagens de um caso. Só a rubrica e a gravidade são editáveis.
- Criar caso novo pela tela (é a M46, a partir do apontamento).
- Rodar só alguns casos ou mudar o número de tentativas pela tela.
- Avaliar as conversas da fumaça (só leitura).
- Melhorar o prompt do juiz com base nas discordâncias. A tela fornece os dados; a mudança fica para depois.

## Critérios de aceite
- [ ] **Dado** o admin na tela "Eval da IA", sem rodada em andamento e com menos de 3 rodadas hoje, **quando** clica em "Rodar eval", **então** a rodada aparece na fila e depois com o andamento, até terminar com aprovados, custo e itens.
- [ ] **Dado** uma rodada em andamento ou 3 rodadas no dia, **quando** o admin tenta rodar outra, **então** o botão está desligado com o motivo e a API recusa o pedido.
- [ ] **Dado** uma rodada que falhou antes de gastar, **quando** o admin conta as rodadas do dia, **então** ela não entra no limite.
- [ ] **Dado** um caso da rodada, **quando** o admin o abre, **então** vê a conversa congelada, a resposta de cada tentativa (texto e ferramentas), as checagens e os critérios do juiz com a justificativa.
- [ ] **Dado** um critério do juiz, **quando** o admin marca Discordo com um comentário, **então** a concordância do caso e da rodada é recalculada, e a marcação fica salva com o nome do admin.
- [ ] **Dado** uma checagem de código, **quando** o admin marca Discordo, **então** a marcação fica salva e sai no arquivo exportado, sem mexer na concordância do juiz.
- [ ] **Dado** uma tentativa, **quando** o admin clica em "Concordo com tudo", **então** todos os critérios e checagens dela ficam marcados Concordo.
- [ ] **Dado** um caso, **quando** o admin escolhe "ajustar", reescreve a rubrica e muda a gravidade, **então** a decisão fica salva e o arquivo exportado traz a rubrica e a gravidade novas.
- [ ] **Dado** todos os casos não arquivados aprovados, com uma tentativa revisada cada e concordância ≥ 90% na última rodada concluída, **quando** o admin abre a rodada, **então** o quadro mostra "Golden dataset pronto? Sim". Faltando qualquer item, ele mostra "Não" e o que falta.
- [ ] **Dado** o arquivo exportado, **quando** o comando de aplicar a curadoria roda no repositório, **então** as rubricas e gravidades dos casos são reescritas, a situação de cada caso fica gravada no repositório, e o eval e o teste do perfil deixam de rodar os casos arquivados.
- [ ] **Dado** um caso aprovado cujo conteúdo mudou, **quando** uma rodada nova termina, **então** o caso aparece como "pendente: o caso mudou desde a aprovação".
- [ ] **Dado** uma rodada com a fumaça, **quando** o admin a abre, **então** vê as 5 conversas inteiras e o resultado, sem botões de marcação.
- [ ] **Dado** um usuário que não é admin geral, **quando** tenta abrir a tela ou chamar a API, **então** recebe 403 e o menu não mostra a tela.

## Questões em aberto
- **Quantas tentativas o admin precisa revisar por caso para a concordância valer?** Suposição: pelo menos uma tentativa revisada por caso não arquivado. As outras duas são opcionais, e o atalho "Concordo com tudo" torna a revisão rápida.
- **Custo e chave.** Suposição: a rodada do botão usa a mesma chave e o mesmo modelo de produção do worker (`LLM_MODEL`). O gasto entra na conta do provedor de produção, limitado a US$ 3,00 por dia no pior caso.
- **A rodada ocupa uma vaga do worker por uns 20 minutos** (o eval do CD levou cerca de 20 min). Suposição: aceitável, com uma rodada por vez. O worker tem 40 vagas e o eval usa uma.

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-14 | Rascunho inicial (entrevista: botão no admin; Concordo/Discordo por critério e também nas checagens; exportar arquivo; pronto = aprovados + juiz ≥ 90%; ajustar edita rubrica e gravidade na tela; 3 rodadas por dia; fumaça só leitura) |
