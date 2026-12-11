# PRD 024 — Negociação e preço seguro

- **Status:** aprovado em 2026-12-10 (aprovação automática autorizada pelo dono)
- **Tech-spec:** [tech-spec.md](tech-spec.md)
- **Milestone / issue:** M35 — Negociação e preço seguro (#403 a #409)

## Pedido original
> Correções da rodada 4 de testes, itens 3 a 11 [...] (3) política de desconto cadastrável por loja (teto por produto, degraus, quando oferecer), degraus valem com o produto escolhido mesmo sem ficha completa, preço de concorrente comparado pelo código ("o nosso já sai por R$ X"), ameaça de ir embora → contraproposta ou passagem ao vendedor, nunca pergunta de cadastro; (4) [...] não oferecer "opções mais em conta" sem o cliente falar de preço baixo, respeitar a marca pedida; [...] (6) busca de estoque igual em todas as conversas, troca nunca acima do preço de venda do mesmo modelo, parcela recalculada do valor final, equivalente por faixa de preço [...]
>
> (dono, 2026-12-10) Dividir os itens 3 a 11 em 3 specs por tema; esta é a 1ª (itens 3, 4 e 6). Teto de desconto em percentual do preço. Concorrente: comparar e usar a nosso favor. Preço mínimo de item: não tratar ("o problema é do cliente com o estoque dele"). Teto da troca: menor preço de venda do mesmo modelo.

## Problema
Na rodada 4 de testes (2026-12-09):
- **Desconto:** a IA respondia "vejo o desconto quando a ficha estiver pronta" até 5 vezes seguidas.
- **Ameaça de ir embora:** a resposta foi outra pergunta de cadastro.
- **Concorrente:** a IA não percebeu que o nosso preço já era menor que o da outra loja.
- **Recomendação:** a IA ofereceu "opções mais em conta" (outra marca) a quem não falou de preço baixo, e Motorola a quem pediu iPhone.
- **Troca:** a IA avaliou o usado acima do preço de venda do mesmo modelo.
- **Parcela:** apareceu a mesma parcela com e sem troca.
- **Estoque:** uma conversa negou um modelo que as outras ofereciam.
- **Equivalente:** o equivalente sugerido era de um nível bem acima.

## Objetivo
A negociação acontece na hora e dentro dos limites da loja. A IA nunca diz um valor incoerente: troca acima da venda, parcela que não bate ou "não temos" para o que a loja tem.

## Quem usa
- Cliente final.
- Dono da loja, que define no painel o desconto máximo em percentual do preço.

## Como deve funcionar
1. **Desconto em percentual.** No painel, a loja informa o desconto máximo em **% do preço do aparelho** (ex.: 3%) e o valor de cada degrau (ex.: R$ 50). Um aparelho de R$ 5.000 tem teto de R$ 150; um de R$ 2.000, R$ 60. Loja que ainda não informou o % segue com o teto em reais de hoje.
2. **Desconto antes da ficha.** Com o preço de um aparelho já mostrado, o pedido de desconto libera o próximo degrau **na hora**, sem esperar a ficha completa. A cor mais barata (spec 023) continua vindo antes do 1º degrau. Passado o teto, a conversa passa ao vendedor, como hoje.
3. **Preço de concorrente.** Quando o cliente diz quanto a outra loja cobra:
   - **o nosso é menor ou igual:** "O nosso já sai por R$ Y à vista", sem desconto;
   - **o nosso é maior:** a IA libera degraus até cobrir a diferença ou chegar ao teto;
   - **não deu para cobrir:** passa ao vendedor com o preço do concorrente no resumo.
4. **Ameaça de ir embora** ("se não der desconto eu vou embora", "vou comprar em outro lugar"):
   - com o preço já mostrado, a resposta é uma contraproposta (o próximo degrau);
   - sem degrau sobrando, passa ao vendedor;
   - a mensagem nunca termina com pergunta de cadastro.
5. **Recomendação:**
   - sem o cliente falar de preço baixo ou orçamento, a IA não oferece "opções mais em conta";
   - com uma marca pedida, só oferece aquela marca;
   - se a loja não tem nada da marca, diz isso e pergunta se ele aceita outra marca.
6. **Troca:** o valor da troca (estimativa e avaliação) nunca passa do **menor preço de venda do mesmo modelo e capacidade** no estoque. Sem o modelo no estoque, vale a tabela de hoje.
7. **Parcela:** é sempre calculada sobre o valor que está sendo mostrado. Com troca, sobre a diferença; sem troca, sobre o preço.
8. **Estoque:** a IA não pode dizer que a loja não tem um modelo que existe no estoque disponível. Se disser, o código corrige a resposta.
9. **Equivalente** (modelo que a loja não tem): entre os do mesmo nível, primeiro os de lançamento mais próximo do modelo pedido; no empate, o de menor preço.

## Regras de negócio (com exemplos)
| Situação | Resultado esperado |
|---|---|
| Teto 3%, degrau R$ 50, iPhone de R$ 5.000 mostrado, "tem desconto?" (ficha incompleta) | Sem cor mais barata: libera R$ 50 na hora ("sai por R$ 4.950") |
| Mesmo caso, 4º pedido (já liberou 50, 100, 150) | Teto de R$ 150 atingido: passa ao vendedor |
| Loja sem % cadastrado, teto R$ 100 | Comportamento de hoje (teto R$ 100) |
| Nosso R$ 3.600, "na outra loja tá R$ 4.999 no Pix" | "O nosso já sai por R$ 3.600 à vista", sem desconto |
| Nosso R$ 5.000 (teto R$ 150, degrau R$ 50), concorrente R$ 4.900 | Libera R$ 100 ("sai por R$ 4.900") |
| Nosso R$ 5.000, concorrente R$ 4.500 | Libera até o teto (R$ 4.850) e passa ao vendedor com "concorrente: R$ 4.500" |
| "Se não der desconto eu vou embora", preço mostrado, degrau disponível | Contraproposta com o próximo degrau; sem pergunta de cadastro |
| Mesma ameaça, teto atingido | Passa ao vendedor (motivo negociação) |
| Cliente pediu "um iPhone bom", sem orçamento | Só iPhones; nenhuma "opção mais em conta" de outra marca |
| Usado avaliado em R$ 4.100, mesmo modelo/capacidade à venda por R$ 3.500 | Troca limitada a R$ 3.500 |
| iPhone 15 Pro 256 R$ 4.200, troca R$ 1.300 | Sem troca: parcela sobre R$ 4.200. Com troca: parcela sobre R$ 2.900 (valores diferentes) |
| IA escreve "não temos iPhone 13" e há iPhone 13 disponível | A frase sai; a resposta fica sem a negação |

## Casos de borda
- Pedido de desconto sem nenhum preço mostrado → regra de hoje (anota e aplica na primeira ficha).
- Teto em % que dá menos que um degrau → libera só o teto (último degrau parcial, regra atual).
- Concorrente citado sem valor ("na outra loja é mais barato") → a IA pergunta quanto, sem liberar desconto.
- Concorrente com valor absurdo (menos da metade do nosso) → passa ao vendedor sem liberar degrau.
- Estoque fora do ar → nenhuma correção de "não temos" (sem dado para conferir).

## Fora do escopo
- Preço mínimo de item (decisão do dono: é problema de cadastro do lojista).
- Itens 5 e 7 a 11 da rodada 4 (specs 025 e 026).
- Produto que não é celular (AirPods, acessórios): spec 026.

## Critérios de aceite
- [ ] **Dado** teto de 3% e degrau de R$ 50 **quando** o preço de R$ 5.000 foi mostrado e o cliente pede desconto 4 vezes **então** saem R$ 50, R$ 100 e R$ 150, e no 4º pedido a conversa passa ao vendedor.
- [ ] **Dado** loja sem % **quando** pede desconto **então** vale o teto em reais.
- [ ] **Dado** preço mostrado e ficha incompleta **quando** pede desconto **então** o degrau sai na hora (sem "quando a ficha estiver pronta").
- [ ] **Dado** concorrente mais caro **quando** o cliente cita o valor **então** "o nosso já sai por R$ Y" e nenhum desconto.
- [ ] **Dado** concorrente mais barato **quando** o cliente cita o valor **então** degraus até cobrir ou até o teto; sem cobrir, vendedor com o valor do concorrente no resumo.
- [ ] **Dado** ameaça de ir embora **quando** há degrau **então** contraproposta sem pergunta de cadastro; sem degrau, vendedor.
- [ ] **Dado** pedido sem orçamento nem "barato" **quando** a IA recomenda **então** nada de "mais em conta"; com a marca pedida, só a marca.
- [ ] **Dado** usado avaliado acima do menor preço de venda do mesmo modelo **quando** sai a estimativa ou a avaliação **então** o valor é limitado a esse preço.
- [ ] **Dado** preço com e sem troca **quando** saem as parcelas **então** cada uma é calculada sobre o próprio valor.
- [ ] **Dado** modelo disponível **quando** a IA nega tê-lo **então** a frase é retirada da resposta.
- [ ] **Dado** modelo ausente **quando** sai o equivalente **então** vem o de lançamento mais próximo do mesmo nível.
- [ ] O painel (onboarding, passo Preço) tem o campo "Desconto máximo (% do preço)" e o teto em reais continua aceito.
- [ ] Os casos da rodada 4 (desconto adiado 5 vezes, ameaça com pergunta de cadastro, concorrente mais caro, Motorola para quem pediu iPhone, troca acima da venda, parcela igual com e sem troca, "não temos 13 nem 14") viram testes de regressão.

## Questões em aberto
- Como a IA reconhece o preço do concorrente? — suposição: a IA extrai o valor citado e chama uma ferramenta (`comparar_concorrente(valor)`); a decisão é do código.
- "Valor absurdo" de concorrente — suposição: menos de 50% do nosso preço.
- Equivalente: a regra "lançamento mais próximo" substitui "mais novo primeiro".

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-10 | Rascunho inicial, aprovado automaticamente (autorização do dono) |
