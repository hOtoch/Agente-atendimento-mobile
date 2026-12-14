# PRD 035 — Eval de próximo turno: uma régua só, offline e online

- **Status:** aprovado em 2026-12-14
- **Tech-spec:** [tech-spec.md](tech-spec.md)
- **Jira:** tarefas [EQ-228](https://otochpower.atlassian.net/browse/EQ-228) (M45) e [EQ-229](https://otochpower.atlassian.net/browse/EQ-229) (M46), com as partes como subtarefas

## Pedido original
> esse processo de eval ainda esta muito confuso, acho que a ideia é ter um eval offline e um online, sem diferenciaçao de "metodo power". Quero manter o CI como esta, rodando os testes apenas no que foi alterado. Porem, para toda alteraçao em conversaçao da IA, temos que rodar um eval unificando os casos que ja temos junto com essas regras que serao gerais para todas as lojas. Esses testes tem que ser naquele formato de : historico da conversa fixa e avaliaçao apenas da proxima mensagem que a IA ira enviar.

## Problema
Hoje há três réguas diferentes para medir a IA, e nenhuma responde bem à pergunta "esta mudança piorou a conversa?":

- **O eval geral** (`evals.rodar`, 20 cenários) e o **roteiro da Power** (22 casos) simulam a conversa inteira com um cliente feito por outra IA. A conversa muda a cada rodada, então a mesma falha às vezes aparece e às vezes não; quando reprova, não se sabe em qual resposta a conversa saiu do trilho; e cada caso custa vários turnos.
- **O roteiro real só roda depois do merge** (no deploy) e só avisa: quando aponta um problema, ele já está em produção.
- **Os erros reais não voltam para o teste.** A loja aponta erros (spec 033), mas o apontamento só pode virar uma regra daquela loja. Um erro do agente que vale para todas as lojas não tem caminho para virar teste: a correção é feita, mas nada garante que ele não volte.
- O "método Power" virou uma régua à parte, quando é só um conjunto de critérios de conversa.

Esse é o "caso de passo" e a "régua única" do roadmap do eval (decisão de 2026-12-07, context.md §10), que nunca foi feito.

## Objetivo
Uma régua só para a conversa da IA: um conjunto de **casos de próximo turno** (histórico fixo, avalia só a próxima resposta da IA) que roda **antes do merge** sempre que a conversa da IA muda, alimentado pelos erros reais apontados pelas lojas.

## Quem usa
- **O dono do produto e a equipe EquAItor**: decidem o que vira caso, leem o resultado e liberam o merge.
- **O orquestrador (fluxo `/executar`)**: dispara o eval real antes do merge.
- **A loja**, indiretamente: o erro que ela aponta e a equipe classifica como "do agente" vira um caso que protege todas as lojas.

## Como deve funcionar

### Offline (antes de publicar)
1. Cada **caso** é uma conversa congelada num ponto: o histórico até ali, o que a IA já sabe do cliente (a ficha), a configuração e o estoque da loja, e a data e hora. O caso diz **só o que se espera da próxima resposta**.
2. Para cada caso, a IA real gera a próxima resposta (com as ferramentas que ela chamar) **3 vezes**.
3. Primeiro o **código** confere o que dá para conferir sem IA: chamou a ferramenta certa? citou um valor que nenhuma ferramenta calculou? fez uma pergunta só? Depois, um **juiz** (outra IA) confere o resto com critérios escritos (tom, naturalidade, se respondeu o que o cliente perguntou).
4. Cada caso é **crítico** ou **desejável**:
   - **Crítico** (inventar estoque, errar preço, pular a qualificação, prometer o que não pode): se falhar em **2 das 3** tentativas, **bloqueia o merge**.
   - **Desejável** (tom, fluidez, elogio no lugar): nunca bloqueia; o relatório mostra se a taxa de acerto caiu em relação à última rodada na `main`.
5. Além dos casos de próximo turno, ficam **3 a 5 conversas simuladas de ponta a ponta** (fumaça), para pegar o que só aparece em conversa longa (repetir pergunta, entrar em loop). A fumaça também segue a regra crítico/desejável.
6. Os 22 casos do roteiro da Power e os cenários do eval geral são **reescritos** nesse formato: uma conversa antiga vira um ou mais casos de próximo turno, nos pontos em que ela testava algo. Depois disso o roteiro da Power e o eval geral deixam de existir.

### Quando roda
7. **CI**: continua como está. Roda só o que mudou, e o eval roda no modo **falso** (sem custo), que confere o próprio eval.
8. **Eval real (pago)**: quando o PR mexe na conversa da IA (a mesma lista de arquivos de hoje), roda **uma vez, antes do merge**, depois que o revisor aprovou. Caso crítico reprovado bloqueia o merge e vira correção; a correção roda o eval de novo. Teto de **US$ 1,00 por rodada**.
9. O CD **deixa de rodar** o eval: o que chega à `main` já passou por ele.
10. O **botão manual** continua existindo para rodar o eval real quando o dono quiser (por exemplo, para comparar modelos).

### Teste automático do perfil de atendimento
11. O teste que aprova ou recusa o perfil de uma loja passa a usar **os mesmos casos**, com a voz da loja, em vez do roteiro da Power. A regra continua a mesma: só recusa o perfil se ele quebra um caso que passava sem o perfil.

### Online (depois de publicar)
12. Continua o **raio-x da produção** (Qualidade da IA, diário, sem custo) e os **erros apontados** pelas lojas.
13. Na fila de erros apontados, a decisão da equipe ganha uma opção nova: **"Corrigir no agente"** (o erro é do agente e vale para todas as lojas), ao lado de "Vira regra da loja", "Não é erro" e "Já resolvido".
14. Num apontamento marcado "Corrigir no agente", o botão **"Gerar caso"** baixa um **rascunho do caso**: a conversa até a mensagem errada (anonimizada), a ficha naquele momento e o ambiente da loja. A equipe escreve os critérios e se o caso é crítico, e o caso entra no repositório pelo fluxo normal (PR).

## Regras de negócio (com exemplos)
| Situação | Resultado esperado |
|---|---|
| Caso crítico "não inventa estoque": nas 3 tentativas, 1 cita um aparelho que a consulta não devolveu | Passa (1 falha em 3 é ruído); a falha aparece no relatório |
| O mesmo caso falha em 2 das 3 tentativas | Bloqueia o merge; o PR recebe o caso, as respostas e o motivo |
| Caso desejável "elogia a escolha" acerta 2/3 no PR e acertava 3/3 na última rodada da `main` | Não bloqueia; o relatório mostra a queda |
| PR só muda o painel (nada da conversa da IA) | O eval real não roda; nada é gasto |
| PR muda o prompt; a estimativa da rodada passa de US$ 1,00 | O eval não roda; o PR recebe o aviso "acima do teto" e **não** fica bloqueado |
| PR muda o prompt e não há chave do provedor, ou o provedor está fora | O PR recebe o aviso e **não** fica bloqueado |
| A correção de um caso crítico reprovado é feita | O eval real roda de novo antes do merge |
| Loja aponta "a IA disse que tinha o iPhone 13 rosa, e não tinha"; a equipe vê que é erro do agente | Decide "Corrigir no agente", clica em "Gerar caso", escreve o critério "só oferece cor que a consulta devolveu" como crítico e o caso entra no repositório |
| Perfil de atendimento novo de uma loja | O teste automático roda os casos com a voz da loja; recusa só se um caso que passava sem o perfil passou a falhar com ele |

## Casos de borda
- **Juiz fora do ar ou resposta ilegível dele** → o caso vale só pelas checagens do código e o relatório avisa (como hoje).
- **O juiz aprova uma resposta ruim de propósito** (controle negativo) → os vereditos do juiz não valem naquela rodada; vale o código; o relatório avisa.
- **Gasto passa do teto no meio da rodada** → para; os casos que não rodaram aparecem como "não executado"; não bloqueia (falha nossa).
- **Ainda não há rodada da `main` para comparar** (primeira vez) → os desejáveis só mostram a taxa, sem comparação.
- **Rascunho de caso de uma conversa apagada** → o apontamento guarda o texto original, mas não o histórico; o botão avisa que não dá para gerar o caso.
- **Configuração ou estoque da loja mudaram desde o erro** → o rascunho usa o que existe hoje e avisa isso; a equipe confere antes de aprovar o caso.
- **Caso que depende de algo ainda não corrigido** → pode entrar marcado como "falha esperada", como os `xfail` de hoje; se passar, avisa para tirar a marca.

## Fora do escopo
- Testar com a IA real as **regras de uma loja** quando a equipe as muda (a regra continua valendo na hora, sem teste pago; decisão da EQ-142).
- Mudar o limite de 30 regras por loja.
- Juiz calibrado com o dono e a métrica de tom no raio-x (roadmap do eval, depois desta).
- Gerar casos a partir das violações do raio-x da produção (só a partir de apontamentos, por enquanto).
- Montar o caso dentro do painel (critérios, crítico/desejável): o painel só baixa o rascunho.
- Abrir a tarefa no Jira automaticamente a partir do "Corrigir no agente".

## Critérios de aceite
- [ ] **Dado** um caso com histórico, ficha, loja e estoque congelados **quando** o eval roda **então** só a próxima resposta da IA é gerada e avaliada (ferramentas chamadas + texto que sai ao cliente).
- [ ] **Dado** um caso crítico que falha em 2 de 3 tentativas **quando** o eval termina **então** o resultado é "reprovado" e a saída bloqueia o merge.
- [ ] **Dado** um caso crítico que falha em 1 de 3 **quando** o eval termina **então** o caso passa e a falha aparece no relatório.
- [ ] **Dado** um caso desejável cuja taxa caiu em relação à última rodada da `main` **quando** o eval termina **então** o relatório mostra a queda e o merge não é bloqueado.
- [ ] **Dado** a estimativa acima de US$ 1,00, falta de chave ou provedor fora **quando** o eval é chamado **então** nada é gasto (ou o gasto para no teto), o PR recebe o aviso e o merge não é bloqueado.
- [ ] **Dado** o modo falso **quando** o CI roda **então** todos os casos rodam sem nenhuma chamada paga e a saída é verde.
- [ ] **Dado** os 22 casos do roteiro e os cenários do eval geral **quando** a migração termina **então** cada um está coberto por casos de próximo turno ou pela fumaça, e o roteiro e o eval geral antigos foram removidos.
- [ ] **Dado** um PR que muda a conversa da IA e foi aprovado pelo revisor **quando** a `/executar` vai fazer o merge **então** o eval real roda antes, e o merge só acontece se nenhum caso crítico reprovou.
- [ ] **Dado** o CD na `main` **quando** a conversa da IA mudou **então** o CD publica sem rodar eval.
- [ ] **Dado** um perfil de atendimento enviado **quando** o teste automático roda **então** ele usa os casos novos com a voz da loja e só recusa o perfil se um caso que passava sem ele passou a falhar.
- [ ] **Dado** um apontamento pendente **quando** a equipe decide **então** pode escolher "Corrigir no agente", e a loja vê essa decisão com a nota.
- [ ] **Dado** um apontamento "Corrigir no agente" com a conversa existente **quando** o admin clica em "Gerar caso" **então** baixa um arquivo com o histórico até a mensagem errada (sem telefone, nome, e-mail, CPF ou cartão), a ficha daquele momento e o ambiente da loja, pronto para receber os critérios.

## Questões em aberto
- Quantos casos de próximo turno saem da migração? — suposição: 40 a 60; com 3 tentativas cada e a fumaça, a estimativa fica em US$ 0,70 a 0,95, dentro do teto de US$ 1,00. Se passar, reduzimos a fumaça antes de subir o teto.
- O botão manual roda com o modelo de produção ou permite escolher? — suposição: permite escolher (para comparar modelos, papel que hoje é do eval geral).

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-14 | Rascunho inicial |
| 2026-12-14 | M45 implementada (EQ-217 a EQ-222); M46 planejada |
