# PRD 039 — Tela do caso no "Eval da IA" mais simples

- **Status:** aprovado em 2026-12-15
- **Tech-spec:** [tech-spec.md](tech-spec.md)
- **Jira:** [EQ-273](https://otochpower.atlassian.net/browse/EQ-273) (subtarefas EQ-274, EQ-275)

## Pedido original
> essa tela de eval ta bem confuso, nao era pra mostrar so o historico de conversa congelado e a ultima resposta?

## Problema
A tela de um caso na "Eval da IA" (spec 036) mostra tudo de uma vez:
- o histórico aberto, com o pedido e o resultado de cada ferramenta em JSON;
- a ficha e o ambiente em JSON;
- as 3 tentativas inteiras, uma embaixo da outra;
- Concordo/Discordo em cada checagem de código e em cada critério do juiz.

Num caso com 3 checagens e 4 critérios, são 21 pares de botões. O admin se perde e não enxerga o que importa: a conversa até ali, o que a IA respondeu e o que o juiz achou.

## Objetivo
Revisar um caso deve ser como ler uma conversa: o histórico, a última resposta da IA em destaque e, ao lado dela, o veredito do juiz para concordar ou discordar. O resto fica disponível, mas fechado.

## Quem usa
O admin geral da plataforma (hoje, o dono), na curadoria do golden dataset.

## Como deve funcionar
1. O admin abre um caso da rodada.
2. **Conversa congelada como um chat.** Aparecem só as falas do cliente e da IA. Cada ferramenta que a IA usou vira uma linha curta (ex.: "consultou_estoque"), que abre ao clicar para mostrar o que foi pedido e o que voltou.
3. **Última resposta em destaque.** Depois da última fala do cliente vem a resposta da IA na tentativa escolhida, marcada como "Resposta avaliada". As ferramentas dessa resposta aparecem do mesmo jeito: uma linha curta que abre ao clicar.
4. **Seletor de tentativa "1 · 2 · 3".** Mostra uma tentativa por vez, cada número com a marca de passou ou reprovou. A tela abre na primeira tentativa que reprovou; se todas passaram, na 1.
5. **Veredito do juiz junto da resposta.** Cada critério tem a descrição, "Juiz: aprovou/reprovou", a justificativa e Concordo/Discordo. Discordar continua pedindo um comentário opcional. "Concordo com tudo" continua marcando a tentativa inteira de uma vez.
6. **Checagem que reprovou.** Quando uma checagem de código reprovou a tentativa, o juiz não roda. No lugar do veredito aparece a checagem, com o motivo e Concordo/Discordo.
7. **"Detalhes técnicos", fechado.** No fim da tentativa, ao abrir, aparecem todas as checagens (passou, falhou, não se aplica) e o motivo de cada uma, além da ficha, do estado e do ambiente em JSON. As checagens que passaram não têm marcação.
8. A decisão do caso (aprovado, ajustar, arquivar) continua no fim da tela, como hoje. O topo também continua igual: título, gravidade, resultado e concordância.
9. A fumaça (conversa inteira, só leitura) usa o mesmo chat, sem marcação.

## Regras de negócio (com exemplos)
| Situação | Resultado esperado |
|---|---|
| Caso com tentativas 1 passou, 2 reprovou, 3 passou | A tela abre na tentativa 2 |
| Caso com as 3 tentativas aprovadas | A tela abre na tentativa 1 |
| Tentativa em que o juiz rodou com 4 critérios e as 3 checagens passaram | Junto da resposta, 4 critérios com Concordo/Discordo. As checagens ficam só nos detalhes, sem botão. A tentativa conta como revisada com os 4 critérios marcados |
| Tentativa reprovada pela checagem `sem_preco_inventado` (o juiz não rodou) | Junto da resposta aparece "Reprovou na checagem sem_preco_inventado", com o motivo e Concordo/Discordo. A tentativa conta como revisada com essa checagem marcada |
| Tentativa com o juiz indisponível e nenhuma checagem reprovada | Aparece "Juiz indisponível: confira as checagens de código", e as checagens aplicáveis ficam junto da resposta com Concordo/Discordo. Marcá-las revisa a tentativa |
| Caso sem rubrica (10 dos 48), com as checagens passando | Aparece "Este caso não tem critério do juiz: confira as checagens de código", e as checagens aplicáveis ficam junto da resposta com Concordo/Discordo. Marcá-las revisa a tentativa |
| Admin troca da tentativa 2 para a 3 | A resposta, o veredito e os detalhes passam a ser os da 3. As marcações de cada tentativa continuam gravadas |
| Uma marcação antiga numa checagem que passou (feita antes desta mudança) | Fica gravada e não muda nada. Ela não entra na concordância e não é mais exigida para a tentativa contar como revisada |

## Casos de borda
- Caso que começa neste turno, sem histórico: o chat mostra só a fala do cliente e a resposta avaliada.
- A IA respondeu só com ferramentas, sem texto: a resposta avaliada mostra as linhas das ferramentas e "Sem texto nesta resposta".
- Tentativa com erro de execução ou não executada: o seletor mostra o número com "Não contou", e a área da resposta mostra o erro. Não há nada para marcar.
- Uma ferramenta voltou com erro: a linha curta tem a marca "com erro".

## Fora do escopo
- A lista de rodadas e a lista de casos da rodada ficam como estão.
- Mudar o que o juiz avalia, a rubrica, os casos, a regra de concordância ou o limite de 90%.
- Editar a conversa pela tela.
- Apagar as marcações antigas em checagens que passaram.

## Critérios de aceite
- [ ] **Dado** um caso com histórico, **quando** o admin o abre, **então** vê o histórico como um chat só com as falas, e cada ferramenta como uma linha curta que mostra o pedido e o resultado ao clicar.
- [ ] **Dado** um caso aberto, **quando** a tela carrega, **então** a resposta da IA aparece depois da última fala do cliente, marcada como "Resposta avaliada".
- [ ] **Dado** um caso com as tentativas 1 aprovada e 2 reprovada, **quando** o admin o abre, **então** a tentativa 2 está selecionada; com todas aprovadas, a 1.
- [ ] **Dado** o seletor de tentativas, **quando** o admin escolhe outra, **então** só a resposta, o veredito e os detalhes dela aparecem.
- [ ] **Dado** uma tentativa em que o juiz rodou, **quando** o admin a vê, **então** só os critérios do juiz têm Concordo/Discordo, e marcar todos faz a tentativa contar como revisada.
- [ ] **Dado** uma tentativa reprovada por checagem, **quando** o admin a vê, **então** a checagem que reprovou aparece junto da resposta com o motivo e Concordo/Discordo, e marcá-la faz a tentativa contar como revisada.
- [ ] **Dado** uma tentativa, **quando** o admin abre "Detalhes técnicos", **então** vê todas as checagens, a ficha, o estado e o ambiente, sem botões de marcação nas checagens que passaram.
- [ ] **Dado** um caso em que só os critérios do juiz de uma tentativa foram marcados (nenhuma checagem que passou), com os outros itens do golden cumpridos, **quando** o admin abre a rodada, **então** o quadro "Golden dataset pronto?" considera o caso revisado.

## Questões em aberto
- Nenhuma.

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-15 | Ajuste na execução (conferência local, aprovado pelo dono): sem critério do juiz e sem checagem reprovada, as checagens aplicáveis viram o que se marca; antes os 10 casos sem rubrica nunca contariam como revisados |
| 2026-12-15 | Rascunho inicial (entrevista: marcar checagem só quando ela reprovou; abrir na primeira tentativa reprovada; só a tela do caso muda) |
