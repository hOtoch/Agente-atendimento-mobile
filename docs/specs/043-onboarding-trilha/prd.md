# PRD 043 — Onboarding em trilha, com as etapas visíveis e progressivas

- **Status:** aprovado em 2026-12-15
- **Tech-spec:** [tech-spec.md](tech-spec.md)
- **Jira:** [EQ-306](https://otochpower.atlassian.net/browse/EQ-306)

## Pedido original
> Gostei bastante, mas o onboarding ainda não está desse padrão que decidimos anteriormente. Quero que as etapas fiquem mais visíveis e em um formato progressivo.

Decisões do dono (2026-12-15): trilha lateral; ordem livre com sugestão; nesta tarefa só a estrutura, o progresso, a navegação e os cabeçalhos.

## Problema
O topo do Onboarding empilha três camadas antes do conteúdo: os cartões dos 3 capítulos, a barra "Etapas prontas 7 de 10" e os botões das etapas do capítulo atual. Depois vêm o título da etapa e uma linha de apoio. Só aparecem as etapas do capítulo aberto, então o dono não vê de relance o caminho inteiro, o que já fez e o que falta.

## Objetivo
Ver o caminho inteiro do Onboarding numa trilha, saber onde está e o que falta, e ser levado de etapa em etapa sem perder a liberdade de pular.

## Quem usa
Dono da loja (principal), na primeira configuração e depois em Ajustes > Minha loja; admin da plataforma ao abrir uma loja.

## Como deve funcionar
1. À esquerda, uma **trilha vertical** com as 11 etapas, agrupadas pelos 3 capítulos (Sua loja, Suas regras, Conectar) com o nome do capítulo como rótulo.
2. Cada etapa da trilha mostra o estado com ícone **e** palavra, nunca só cor: **feita** (✓), **agora** (em destaque), **na reunião** (adiada), **falta** (apagada) e o selo **opcional** no Atendimento.
3. No topo da trilha, o progresso: "7 de 10 prontas" e a barra.
4. À direita, a etapa aberta com **um título só**, o "?" ao lado (a linha de apoio de hoje vai para dentro dele) e, quando houver, o aviso do que falta.
5. Os cartões dos capítulos e os botões de etapa no topo saem; a trilha os substitui.
6. Qualquer etapa da trilha pode ser aberta com um clique. **Continuar** (e **Salvar e continuar**) leva à **próxima etapa que falta**, na ordem da trilha. Se nada falta, vai para a **Revisão**. **Voltar** volta à etapa anterior da trilha.
7. No celular, a trilha vira uma barra no topo com "Etapa N de 11 · <nome>" e o progresso; tocar nela abre a lista completa para escolher.

## Regras de negócio (com exemplos)
| Situação | Resultado esperado |
|---|---|
| Negócio e Loja feitos, aberto em Vendedores | Trilha: Negócio ✓ feita, Loja ✓ feita, Vendedores "agora", o resto "falta" |
| Taxas marcada "vou ver na reunião" | Trilha: Taxas "na reunião"; conta como pronta no progresso (como hoje) |
| Salvar e continuar em Preço, com Pagamento já feito e Taxas faltando | Vai para Taxas (pula Pagamento) |
| Continuar em Estoque com tudo feito ou adiado | Vai para a Revisão |
| Atendimento (opcional) sem responder | Trilha: "opcional", não conta no progresso; Continuar não para nele se já passou |
| Clicar em WhatsApp estando em Negócio | Abre WhatsApp; nada é salvo nem bloqueado |
| Abrir `/onboarding?passo=taxas` | Abre Taxas, com Taxas "agora" na trilha |

## Casos de borda
- Estado do onboarding não carrega → a mensagem de erro de hoje, sem trilha.
- Etapa salva com pendências (ex.: taxas incompletas) → continua avançando, como hoje; a trilha mostra "falta" nela.
- Loja já enviada / liberada → a trilha continua navegável; a etapa Negócio fica só leitura como hoje.
- Nenhuma etapa feita → abre a primeira que falta (Negócio), como hoje.

## Fora do escopo
- O conteúdo de cada etapa (formulários, grades de taxas, troca e estoque, revisão): fica como está.
- Travar etapas em ordem.
- Backend, API e o que conta como "pronta".

## Critérios de aceite
- [ ] **Dado** o Onboarding **quando** abro **então** vejo a trilha com as 11 etapas em 3 capítulos, cada uma com o estado em ícone e palavra, e o progresso "N de 10 prontas".
- [ ] **Dado** Negócio e Loja feitas **quando** abro em Vendedores **então** Negócio e Loja aparecem "feita" e Vendedores "agora".
- [ ] **Dado** Taxas adiada **então** a trilha mostra "na reunião".
- [ ] **Dado** Preço aberto, Pagamento feito e Taxas faltando **quando** salvo e continuo **então** abre Taxas.
- [ ] **Dado** tudo feito ou adiado **quando** continuo na última etapa de regras **então** abre a Revisão.
- [ ] **Dado** a trilha **quando** clico em qualquer etapa **então** ela abre.
- [ ] **Dado** a etapa aberta **então** há um título só com o "?"; os cartões de capítulo e os botões de etapa no topo não existem mais.
- [ ] **Dado** o celular **quando** abro **então** vejo "Etapa N de 11" no topo e, ao tocar, a lista completa.

## Questões em aberto
- **"Etapa N de 11" no celular conta o Atendimento (opcional)**: suposição: sim, é a posição na trilha; o progresso "N de 10 prontas" continua sem ele.
- **Título da página**: suposição: mantém "Vamos colocar a sua loja no ar" sem a linha de apoio.

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-15 | Rascunho inicial |
| 2026-12-15 | Implementada (EQ-307 a EQ-309) |
