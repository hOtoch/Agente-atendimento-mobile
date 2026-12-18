# PRD 058 — Etapa "Estoque e fotos" de Minha loja para lojas com ERP

- **Status:** aprovado em 2026-12-17
- **Tech-spec:** [tech-spec.md](tech-spec.md)
- **Jira:** [EQ-446](https://otochpower.atlassian.net/browse/EQ-446) (subtarefas EQ-447 e EQ-448)
- **Base:** completa a [spec 049](../049-telas-cadastro-erp/prd.md) (tela **Estoque**) e a [spec 055](../055-correcoes-cadastro-erp/prd.md)
  (o menu virou "Estoque"); mexe na etapa Estoque do onboarding ([docs/apps/onboarding.md](../../apps/onboarding.md)).

## Pedido original
> Como vamos fazer com a aba de estoque da aba de ajustes?
>
> (Proposta aceita: loja com ERP conectado vê na etapa "seu estoque vem do Mercado Phone", com quantos aparelhos entraram, a
> última sincronização e um botão para a tela Estoque; a grade, a planilha e o mapeamento somem para ela; as fotos ficam; a
> etapa conta como pronta quando a sincronização trouxe estoque. Loja sem ERP: nada muda.)

## Problema
Em Ajustes > Minha loja, a etapa **Estoque** mostra a todas as lojas a mesma coisa: a grade "Estoque local", a planilha de
estoque, a grade "Mapeamento de SKU" e as fotos dos aparelhos. Numa loja com o Mercado Phone conectado (Laviola):
- **O que a loja digita some.** A sincronização do ERP apaga e regrava o estoque inteiro da loja a cada rodada. Uma correção
  feita na grade ou uma planilha enviada dura até a sincronização seguinte.
- **Salvar a grade estraga o estoque até a próxima sincronização.** A grade não carrega o código do aparelho no ERP; salvar
  regrava o estoque sem ele, e a exportação do pedido para o ERP no handoff deixa de achar os aparelhos.
- **A grade mostra o estoque do ERP como se fosse da loja**, com até mais de mil linhas editáveis, enquanto o lugar certo
  para mexer no que vem do ERP é a tela **Estoque** (pendentes, regras, importados).
- **"Mapeamento de SKU" não serve para nenhuma loja real.** Só o ERP simulado de desenvolvimento usa esse mapeamento; ele
  nunca deixa a etapa pendente em produção, mas aparece para todo mundo como mais uma grade a preencher.
- **Dois "Estoque" no painel.** Desde a spec 055 o menu tem "Estoque", e a etapa de Minha loja tem o mesmo nome.

## Objetivo
Cada loja vê na etapa só o que ela consegue mudar de verdade: a loja com ERP vê de onde vem o estoque, como ele está e o
caminho para a tela Estoque, além das fotos; a loja sem ERP continua cadastrando o estoque ali. Ninguém consegue, nem por
engano, apagar à mão o estoque que vem do ERP.

## Quem usa
- **Dono da loja / gerente** (e o admin geral quando abre a loja): preenchem Minha loja.
- **Cliente final** (indireto): a IA continua vendendo com o estoque do ERP intacto e com o código certo no pedido.

## Como deve funcionar
1. A etapa passa a se chamar **"Estoque e fotos"** para todas as lojas (trilha, título e Revisão).
2. **Loja com ERP conectado** (a conexão com o ERP está salva em Ajustes > Conexão com o ERP, mesmo com a sincronização
   automática desligada):
   1. No lugar da grade, da planilha e das opções "Enviar a planilha modelo / Preencher na grade", a etapa mostra o quadro
      **"Seu estoque vem do ERP"** com:
      - quantos aparelhos a IA está vendendo agora (ex.: "54 aparelhos no estoque");
      - a última sincronização: quando foi e se deu certo (ex.: "Última sincronização hoje às 19h10"; ou "A última
        sincronização falhou" / "Ainda não sincronizou");
      - quantos aparelhos esperam a confirmação da loja (ex.: "3 aparelhos esperam você"), quando houver;
      - o botão **"Abrir o Estoque"**, que leva à tela Estoque (para Pendentes quando há pendentes).
   2. Abaixo do quadro ficam as **fotos dos aparelhos**, como hoje.
   3. A etapa conta como **pronta quando há pelo menos 1 aparelho no estoque**. Sem nenhum (ex.: a primeira sincronização
      deixou tudo pendente), a pendência diz "confirme os aparelhos pendentes na tela Estoque". A opção "Vou ver isso na
      reunião" continua disponível enquanto a etapa estiver pendente.
   4. O servidor **recusa** salvar o estoque à mão e importar a planilha de estoque, com a mensagem "O estoque desta loja vem
      do ERP. Para mudar um aparelho, use a tela Estoque."
3. **Loja sem ERP**: a etapa continua com a grade "Estoque local", a planilha e as fotos, e a regra de pronta não muda
   (pelo menos 1 item no estoque).
4. **"Mapeamento de SKU" sai da tela de todas as lojas** e deixa de contar para a etapa ficar pronta. O dado continua
   guardado para o ERP simulado de desenvolvimento.

## Regras de negócio (com exemplos)
| Situação | Resultado esperado |
|---|---|
| Laviola: ERP conectado, 54 aparelhos no estoque, 1 pendente, última sincronização ok às 19h10 | Quadro "Seu estoque vem do ERP": "54 aparelhos no estoque", "Última sincronização hoje às 19h10", "1 aparelho espera você", botão "Abrir o Estoque"; fotos abaixo; etapa pronta |
| Loja com ERP conectado, 0 aparelhos (tudo pendente na primeira sincronização) | Quadro com "0 aparelhos no estoque" e os pendentes; etapa pendente com "confirme os aparelhos pendentes na tela Estoque" |
| Loja com ERP conectado e sincronização automática desligada | Mesmo modo ERP (quadro, sem grade nem planilha) |
| Loja com ERP conectado tenta salvar o estoque pela grade (tela antiga aberta) ou subir a planilha de estoque | Recusado com "O estoque desta loja vem do ERP. Para mudar um aparelho, use a tela Estoque."; o estoque não muda |
| Loja sem ERP com 12 itens cadastrados | Grade, planilha e fotos como hoje; etapa pronta |
| Loja sem ERP com 0 itens | Etapa pendente com "cadastre o estoque", como hoje |
| Qualquer loja | Não aparece mais a grade "Mapeamento de SKU"; a etapa se chama "Estoque e fotos" |
| Loja sem ERP salva o estoque pela grade | Funciona como hoje |

## Casos de borda
- A loja **conecta o ERP com a etapa aberta** → ao voltar para a etapa (ou recarregar) ela já mostra o quadro.
- A loja **desconecta o ERP** (apaga a conexão) → a etapa volta a mostrar a grade e a planilha, com o estoque que ficou da
  última sincronização (a loja passa a cuidar dele à mão).
- **A leitura do quadro falha** (rede, servidor) → o quadro mostra "Não foi possível carregar o estoque" com "Tentar de novo";
  as fotos continuam funcionando.
- **Última sincronização com chave recusada ou erro** → o quadro mostra que a última sincronização falhou e o botão para
  Ajustes > Conexão com o ERP; o estoque mostrado é o que ficou da última que deu certo.
- **Admin geral** abrindo a loja → vê o mesmo quadro e o mesmo botão.
- **ERP simulado no ambiente de desenvolvimento** → conta como ERP conectado (mesma regra da conexão salva).

## Fora do escopo
- Apagar a tabela, as rotas ou o uso do mapeamento de SKU no ERP simulado.
- Mudar a tela **Estoque** (spec 049), a sincronização ou o cadastro do ERP.
- Editar foto por aparelho importado do ERP (as fotos continuam por modelo/cor ou SKU, como hoje).
- Mudar as etapas de taxas e troca para lojas com ERP.

## Critérios de aceite
- [ ] **Dado** uma loja com a conexão com o ERP salva e 54 aparelhos no estoque **quando** o dono abre Minha loja > Estoque e
  fotos **então** vê o quadro "Seu estoque vem do ERP" com 54 aparelhos, a última sincronização, os pendentes (se houver) e o
  botão "Abrir o Estoque", as fotos abaixo, e não vê a grade, a planilha nem o mapeamento.
- [ ] **Dado** essa loja **quando** clica em "Abrir o Estoque" **então** vai para a tela Estoque (Pendentes, se houver).
- [ ] **Dado** uma loja com ERP e 0 aparelhos no estoque **quando** o checklist é calculado **então** a etapa fica pendente com
  "confirme os aparelhos pendentes na tela Estoque"; com 1 ou mais aparelhos, fica pronta.
- [ ] **Dado** uma loja com ERP **quando** alguém salva o estoque pela rota da grade ou importa a planilha de estoque **então**
  recebe a recusa "O estoque desta loja vem do ERP. Para mudar um aparelho, use a tela Estoque." e o estoque não muda.
- [ ] **Dado** uma loja sem ERP **quando** abre a etapa **então** vê a grade, a planilha e as fotos, sem o mapeamento, e salvar
  e importar funcionam como hoje.
- [ ] **Dado** qualquer loja **quando** o checklist é calculado **então** o mapeamento de SKU não deixa a etapa pendente.
- [ ] **Dado** qualquer loja **quando** abre Minha loja **então** a etapa se chama "Estoque e fotos" na trilha, no título e na
  Revisão.
- [ ] **Dado** uma loja com ERP cuja última sincronização falhou **quando** abre a etapa **então** o quadro mostra a falha e o
  caminho para a Conexão com o ERP.

## Questões em aberto
- "Vou ver isso na reunião" no modo ERP — suposição adotada: continua disponível enquanto a etapa estiver pendente (0
  aparelhos), como nas outras etapas adiáveis.
- O botão de "Abrir o Estoque" para quem não tem acesso à tela Estoque (vendedor) — suposição adotada: não se aplica, porque
  o vendedor não vê Minha loja (spec 046).

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-17 | Rascunho inicial |
| 2026-12-17 | Aprovado pelo dono |
| 2026-12-17 | Implementada (EQ-447 e EQ-448) |
