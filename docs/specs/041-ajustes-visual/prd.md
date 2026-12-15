# PRD 041 — Ajustes mais visual e didático

- **Status:** aprovado em 2026-12-15
- **Tech-spec:** [tech-spec.md](tech-spec.md)
- **Jira:** [EQ-281](https://otochpower.atlassian.net/browse/EQ-281)

## Pedido original
> Eu queria aproveitar essa repaginação da plataforma para melhorarmos a questão dos textos na tela, sinto que temos muitos subtítulos e informações na tela. A ideia é deixar a plataforma com uma UI/UX mais agradável e simplificada, sem dar esse "susto" no usuário, com vários títulos e subtítulos empilhados. Quero que ela fique mais visual e intuitiva.
>
> (depois de ver a 040 no local) Eu não senti muita diferença na aba de Ajustes, lá que eu quero que haja uma repaginação geral, deixando mais didático e visual.

## Problema
A tela de Ajustes é uma coluna longa com uns 10 cartões, e todos seguem o mesmo padrão: título, "?", linha de apoio, campos e botão. O dono precisa rolar e ler tudo para achar um ajuste e não vê de relance como está cada um (o follow-up está ligado? o ERP sincronizou?). Conectar o ERP mistura chave, teste, campos e sincronização num cartão só, com dois blocos fechados.

## Objetivo
Abrir Ajustes e entender de relance como está cada ajuste, mexer em um de cada vez sem ver os outros, e conectar o ERP seguindo um passo a passo.

## Quem usa
Dono da loja (principal) e admin da plataforma ao abrir uma loja. O vendedor não vê Ajustes.

## Como deve funcionar
1. Ajustes abre com uma **grade de blocos** em **3 grupos com rótulo**:
   - **Sua IA**: Voz da IA, Horário da IA, Regras da equipe.
   - **Atendimento**: Follow-up, Se o vendedor não responder, Programa de indicação.
   - **Loja e sistema**: Conexão com o ERP, Minha loja, Comandos de teste.
2. **Testar a IA** vira um botão no topo da página, ao lado do título.
3. Cada bloco mostra só um **ícone**, o **nome** e o **estado** em poucas palavras (ex.: "24h", "Ligado", "Volta em 5 min", "Em dia", "3 regras"). Nada de linha de apoio: a explicação fica no **"?"** e dentro do painel.
4. Clicar num bloco abre um **painel lateral** só com aquele ajuste, com os mesmos campos e botões de hoje. No celular, o painel ocupa a tela inteira, com um botão de voltar.
5. Ao salvar no painel, o estado do bloco se atualiza na grade.
6. **Conexão com o ERP**:
   - Sem conexão: o painel é um **passo a passo** de 4 passos curtos: 1) colar a chave, 2) testar a conexão, 3) escolher a loja do ERP e o intervalo, 4) sincronizar pela primeira vez. Os passos já feitos ficam marcados, e dá para voltar a um passo anterior.
   - Com a conexão pronta: o bloco mostra o selo (Em dia, Com avisos, Falhou, Chave recusada…) e o horário da última sincronização. O painel mostra **Sincronizar agora**, os detalhes da última sincronização e os ajustes finos (intervalo, sincronização ativa, exportar, taxas do ERP). **Trocar chave** refaz o passo a passo a partir do passo 1.
7. **Minha loja** e **Voz da IA** levam para as páginas que já existem (Onboarding e `/configuracoes/atendimento`). Os blocos só mostram o estado delas.

## Regras de negócio (com exemplos)
| Situação | Resultado esperado |
|---|---|
| Follow-up ligado | Bloco "Follow-up" com o estado "Ligado"; desligado, "Desligado" |
| Horário da IA no padrão | Bloco com "24h"; com horário próprio, "Horário próprio" |
| Retorno da IA em 5 minutos | Bloco "Se o vendedor não responder" com "Volta em 5 min"; com "nunca volta", "Não volta sozinha" |
| Programa de indicação sem texto | Bloco com "Desligado"; com texto, "Ligado" |
| Loja com 3 regras da equipe | Bloco "Regras da equipe" com "3 regras"; sem regras, "Nenhuma" |
| Perfil aprovado em uso | Bloco "Voz da IA" com "Em uso"; sem perfil, "Padrão da Power"; em teste, "Testando" |
| ERP sem chave | Bloco com "Não conectado"; o painel abre no passo 1 |
| ERP com a última sincronização em erro | Bloco com o selo "Falhou" (bolinha e palavra, nunca só cor) |
| Comandos de teste ligados | Bloco "Comandos de teste" com "Ligados" |
| Admin geral abrindo a loja | Vê a grade e os painéis como hoje (o horário da IA só leitura, como já é) |
| Salvar dá erro de campo | O painel continua aberto e o erro aparece no campo, como hoje |

## Casos de borda
- Dado de um bloco não carrega → o bloco mostra "Não carregou" e o painel mostra o erro de hoje; os outros blocos seguem normais.
- Fechar o painel com alteração não salva → as alterações são descartadas sem aviso (como sair de um cartão hoje). Suposição; ver Questões em aberto.
- Passo 2 do ERP (testar) falha → o passo mostra o erro e não avança; dá para voltar ao passo 1 e colar outra chave.
- Servidor sem chave mestra → o passo 1 mostra o aviso de hoje ("O servidor não está pronto para guardar chaves; fale com a equipe.") e não avança.
- Abrir Ajustes com um link para um ajuste (ex.: vindo do aviso de taxas do Onboarding) → abre a grade com aquele painel já aberto.

## Fora do escopo
- Onboarding (Minha loja) e o questionário da voz da IA: tarefa seguinte, no mesmo estilo.
- Passo a passo do follow-up e do horário da IA.
- Mudar regras, campos, validações ou o que cada ajuste faz (só a forma de mostrar).
- Backend, API e banco.

## Critérios de aceite
- [ ] **Dado** a tela Ajustes **quando** abro **então** vejo os 3 grupos (Sua IA, Atendimento, Loja e sistema) com 9 blocos, cada um com ícone, nome e estado, sem linha de apoio.
- [ ] **Dado** o follow-up ligado **quando** abro Ajustes **então** o bloco Follow-up diz "Ligado".
- [ ] **Dado** um bloco **quando** clico nele **então** abre o painel só com aquele ajuste; no celular, em tela cheia com o botão de voltar.
- [ ] **Dado** o painel do horário da IA **quando** salvo "Horário próprio" **então** o bloco passa a dizer "Horário próprio".
- [ ] **Dado** uma loja sem ERP **quando** abro o bloco do ERP **então** vejo o passo 1 de 4 (colar a chave) e só avanço depois de salvar a chave.
- [ ] **Dado** o passo 2 **quando** o teste lista as lojas da chave **então** o passo 3 mostra a lista para escolher, e ao salvar vou para o passo 4 (sincronizar).
- [ ] **Dado** o ERP conectado **quando** abro o bloco **então** vejo Sincronizar agora, os detalhes e os ajustes finos, sem o passo a passo; **Trocar chave** volta ao passo 1.
- [ ] **Dado** o botão Testar a IA no topo **quando** clico **então** abre o Simulador.
- [ ] **Dado** um link para Ajustes com um ajuste indicado **quando** abro **então** o painel daquele ajuste já vem aberto.
- [ ] **Dado** os testes existentes de cada ajuste (follow-up, horário, ERP, regras, comandos) **quando** rodam **então** continuam verdes (só muda onde o ajuste aparece).

## Questões em aberto
- **Fechar com alteração não salva**: suposição: descarta sem aviso, como hoje ao sair da tela. Se o dono quiser um aviso "Descartar alterações?", entra depois.
- **Ícones**: suposição: ícones da biblioteca já usada no painel (lucide), um por bloco.

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-15 | Rascunho inicial |
| 2026-12-15 | Implementada (EQ-289 a EQ-292) |
