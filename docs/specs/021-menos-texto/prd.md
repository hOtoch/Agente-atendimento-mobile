# PRD 021 — Menos texto: Ajustes, Desempenho, telas do admin e um limite de 60 caracteres no painel todo

- **Status:** aprovado em 2026-12-09
- **Tech-spec:** [tech-spec.md](tech-spec.md)
- **Milestone / issue:** milestone `M33 — Menos texto` (#369–#375)

## Pedido original
> estou sentindo que estamos colocando muito texto ainda, igual a esses subtitulos que destaquei. Precisamos pensar em uma forma de deixar a plataforma mais simples e prática, pro cliente bater o olho e nao se assustar com muita informaçao. Talvez jogar isso para uma tip, nao sei, me de sugestoes

Depois das sugestões, o dono escolheu "Abrir a spec". Respostas da entrevista (2026-12-09): limite de **60 caracteres, sem ponto e vírgula**; no Follow-up **só o essencial à vista**; no Desempenho as partes técnicas num **bloco fechado**; Lojas e Qualidade da IA **entram**.

## Problema
As milestones 31 e 32 tiraram texto do onboarding, de Hoje e de Conversas, mas as outras telas continuam com parágrafos. Exemplo real (Ajustes, cartão Follow-up): um subtítulo de 304 caracteres e três frases, seguido de um campo com o mesmo nome do cartão e de 15 controles abertos. O cartão do ERP explica a chave de acesso; o Desempenho tem uma frase sob cada gráfico e mistura vendas com tokens e dólares; os diálogos do admin têm duas frases cada. A regra de hoje ("uma frase de apoio por cartão") não segura uma frase longa.

## Objetivo
O lojista bate o olho em qualquer tela e entende o que é e o que fazer sem ler um parágrafo: título, controle e no máximo uma linha curta. A explicação continua disponível no "?" e o painel não volta a crescer em texto, porque um teste barra.

## Quem usa
Dono da loja e vendedores (Ajustes, Desempenho, Como sua IA atende, onboarding) e o admin da plataforma (Lojas, Qualidade da IA).

## Como deve funcionar
1. **Regra do painel todo:** todo texto de apoio visível (subtítulo de cartão, dica de campo, descrição de página, descrição de opção, texto de estado vazio, descrição de diálogo) tem **no máximo 60 caracteres**, **uma frase** e **nenhum ponto e vírgula**. O que passar disso vai para o "?" ao lado do título, sem perder regra de negócio nenhuma. Palavras do balcão: "cliente", nunca "lead".
2. **Follow-up (Ajustes):** título com um **interruptor** Ligado/Desligado (salva na hora) e uma linha: "A IA chama de volta quem parou de responder." Abaixo, a **sequência** desenhada: ① Reabordagem → ② Preocupação → ③ Encerramento, e as **etiquetas** "Horário comercial", "Sem valores" e "Só clientes com a IA". O "?" guarda a explicação completa. Prazos por etapa, tentativas, intervalo, "parar após", horário comercial, textos das mensagens e o aviso do recontato ficam em **Ajustar detalhes**, fechado, com o próprio Salvar. Desligado, a sequência aparece apagada.
3. **Se o vendedor não responder (Ajustes):** sai do cartão do follow-up e vira um cartão próprio, com o campo de minutos e a opção "A IA nunca volta sozinha", cada um com uma linha curta.
4. **Programa de indicação e Comandos do cliente (Ajustes):** uma linha cada, o resto no "?". O programa mostra a etiqueta "Desligado" quando o texto está vazio. Os comandos mostram a etiqueta "Só para testes" (o aviso de desligar em produção vai para a etiqueta e o "?").
5. **Conexão com o ERP (Ajustes):** ao lado do título, um **selo com bolinha** e uma ou duas palavras: **Em dia** (última sincronização ok), **Com avisos** (parcial), **Falhou** (erro), **Sem sincronizar** (conexão salva, nunca sincronizou) ou **Não conectado** (conexão não salva). Embaixo, quando foi a última sincronização e os botões **Sincronizar agora** e **Testar conexão**. Unidade, filtro, intervalo, sincronização ativa e exportar para o ERP ficam em **Ajustar conexão**, fechado; quando a conexão ainda não foi salva, ele já vem aberto. O relatório da sincronização (itens lidos, importados, descartados) fica em **Ver detalhes**, fechado.
6. **Como sua IA atende:** descrição da página, estado vazio, dicas do questionário e o aviso de tom com uma linha cada; explicações no "?". O link de voltar diz "Ajustes".
7. **Desempenho:** à vista, **Visão geral**, **Volume**, **Resultado** e **Demanda**. **Custo e uso** e **Qualidade** (gasto em dólares, tokens, cache, tempo de processamento, erros) vão para **Detalhes técnicos**, fechado, para todos. Na Visão geral ficam à vista Conversas atendidas, Acordos fechados, Conversão, Tempo de resposta e Passadas ao vendedor; Gasto, Custo por conversa e Erros vão para os Detalhes técnicos. Cada gráfico tem **título curto e o "?"** no lugar da frase de baixo, e os gráficos de série no tempo mostram **um número em destaque** do período.
8. **Lojas e Qualidade da IA (admin):** mesmas regras. Nos diálogos de confirmação (liberar, suspender, redefinir senha, aprovar perfil, nova loja) fica uma frase curta com a consequência, porque ela importa para decidir.
9. **Onboarding (revisão e envio) e o que sobrar no painel:** os textos acima do limite são encurtados do mesmo jeito.

## Regras de negócio (com exemplos)
| Situação | Resultado esperado |
|---|---|
| Subtítulo "A IA chama de volta quem parou de responder." (44 caracteres) | Aceito |
| Subtítulo de 61 caracteres, ou com ";", ou com duas frases | O teste do painel falha e aponta o texto |
| Texto dentro do "?" | Sem limite (é onde a explicação mora) |
| Mensagem de erro, texto que vem do servidor (pendências, resultado do teste do ERP, motivo de recusa), exemplo de preenchimento ("Ex.: …") | Fora do limite |
| Número em destaque de "Conversas por dia" | Total de conversas novas no período |
| Número em destaque de "Mensagens recebidas por dia" | Total de mensagens no período |
| Número em destaque de "Gasto por dia" | Gasto total no período, em US$ (o mesmo valor que o servidor já manda para o número "Gasto") |
| Número em destaque de "Tempo de resposta por dia" | Tempo médio do período (o mesmo valor que o servidor já manda para o número "Tempo de resposta") |
| Gráfico de barras ou mapa (funil, motivos, tokens, erros, modelos, horários) | Sem número em destaque |
| ERP: conexão salva, última sincronização ok às 14h02 | Selo "Em dia" (verde) e "Última sincronização às 14:02" |
| ERP: última sincronização parcial | Selo "Com avisos" (amarelo) |
| ERP: última sincronização com erro | Selo "Falhou" (vermelho); o estoque anterior foi mantido (no "?" ou nos detalhes) |
| ERP: conexão salva, nunca sincronizou | Selo "Sem sincronizar" (neutro) |
| ERP: conexão não salva | Selo "Não conectado" (neutro) e "Ajustar conexão" aberto |
| Interruptor do follow-up ligado | Salva na hora e avisa "Follow-up ligado" |
| Programa de indicação sem texto | Etiqueta "Desligado" |

## Casos de borda
- Salvar o interruptor falha → ele volta ao estado anterior e aparece o erro de hoje.
- Ligar o follow-up sem nenhuma etapa com prazo → não salva, "Ajustar detalhes" abre e mostra o erro de hoje nos prazos.
- Detalhes do follow-up editados e não salvos quando o interruptor muda → o interruptor salva só o ligado/desligado; as edições continuam no formulário, esperando o Salvar dos detalhes.
- Campo com erro dentro de um bloco fechado (Ajustar detalhes, Ajustar conexão) ao salvar → o bloco abre e o erro aparece no campo.
- Período sem dados no Desempenho → o estado vazio de hoje, com uma linha.
- Celular (390 px) → selo, interruptor e etiquetas quebram linha sem rolar a página para o lado.
- Leitor de tela → selo e etiquetas com texto (nunca só cor), blocos fechados anunciados como expansíveis.

## Fora do escopo
- Mudar regras do follow-up, do ERP, do retorno da IA ou das métricas (só muda o que está à vista).
- Dicas de passar o mouse nos números do Desempenho e da Qualidade (já ficam escondidas).
- Barra de navegação inferior no celular.
- Novas métricas ou o "estado de conexão" medido no servidor (o selo do ERP usa o que a tela já recebe).
- Textos que a IA escreve para os clientes.

## Critérios de aceite
- [ ] **Dado** qualquer tela do painel **então** nenhum texto de apoio visível passa de 60 caracteres, tem mais de uma frase ou tem ponto e vírgula; **e** um texto novo fora da regra quebra o teste.
- [ ] **Dado** Ajustes **então** o Follow-up mostra o interruptor no título, uma linha, a sequência de três passos e as três etiquetas; os 12 ajustes finos (prazos das 3 etapas, tentativas, intervalo, parar após, início e fim do horário, 3 textos e o recontato) só aparecem ao abrir "Ajustar detalhes"; o nome "Follow-up automático" não se repete.
- [ ] **Dado** o interruptor do follow-up desligado **quando** ligo **então** a configuração é salva com o follow-up ligado e os demais valores salvos, e aparece "Follow-up ligado".
- [ ] **Dado** Ajustes **então** "Se o vendedor não responder" é um cartão próprio e continua salvando os minutos e "A IA nunca volta sozinha" como hoje.
- [ ] **Dado** cada estado do ERP (ok, parcial, erro, nunca sincronizou, não salvo) **então** o selo mostra Em dia, Com avisos, Falhou, Sem sincronizar ou Não conectado; os campos da conexão ficam em "Ajustar conexão" (aberto só quando não salvo) e o relatório em "Ver detalhes".
- [ ] **Dado** o Programa de indicação vazio **então** vejo a etiqueta "Desligado"; **dado** Comandos do cliente **então** vejo a etiqueta "Só para testes".
- [ ] **Dado** o Desempenho com dados **então** vejo Visão geral (5 números), Volume, Resultado e Demanda; Custo e uso, Qualidade, Gasto, Custo por conversa e Erros só aparecem ao abrir "Detalhes técnicos".
- [ ] **Dado** os gráficos do Desempenho **então** cada um tem título e "?" (sem frase de baixo), e Conversas, Mensagens, Gasto e Tempo de resposta mostram o número do período (ex.: 3 dias com 4, 6 e 2 conversas novas → 12).
- [ ] **Dado** Lojas e Qualidade da IA **então** os textos à vista e os diálogos de confirmação seguem o limite, e cada diálogo diz a consequência numa frase.
- [ ] **Dado** o painel **então** nenhum texto visível diz "lead".
- [ ] **Dado** o celular (390 px) **então** Ajustes e Desempenho não rolam para o lado.
- [ ] **Dado** os fluxos de hoje (salvar follow-up, indicação, comandos, ERP, testar e sincronizar, enviar perfil, liberar/suspender loja, marcar "não é erro") **então** continuam funcionando.

## Questões em aberto
- "Sem valores" como etiqueta: vale para as três mensagens do follow-up, como hoje — suposição adotada.
- Ponto e vírgula também dentro do "?": permitido (o limite é para o que fica à vista) — suposição adotada; os textos novos evitam mesmo assim.

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-09 | Rascunho inicial |
| 2026-12-09 | Tech-spec: Gasto e Tempo de resposta usam o valor do período que o servidor já manda; caso de borda de ligar o follow-up sem prazos |
| 2026-12-09 | Implementada na M33 (#369–#375) |
