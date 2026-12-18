# PRD 062 — Só a marca sem "não consegui" e marca com condição

- **Status:** aprovado em 2026-12-18
- **Tech-spec:** [tech-spec.md](tech-spec.md)
- **Jira:** tarefa [EQ-469](https://otochpower.atlassian.net/browse/EQ-469), com o escopo da [EQ-470](https://otochpower.atlassian.net/browse/EQ-470)

## Pedido original
> Sim, começar a EQ-469

Escopo decidido na entrevista (2026-12-18): a EQ-469 e a EQ-470, as sobras da revisão da spec 060 ([PR #498](https://github.com/hOtoch/Equaitor/pull/498)). A EQ-471 fica para depois.

## Problema
A spec 060 limitou as listas de modelos a 3, e o cliente que diz só a marca agora ouve a pergunta do orçamento. Ficaram quatro pontas soltas:

1. **"Não consegui" no caminho normal.** Quando o cliente diz só a marca ("um iPhone") ou um nome que serve para vários modelos ("Galaxy S"), o sistema avisa a IA como se fosse uma falha. Com o aviso vai a frase pronta "Não consegui fazer isso agora" para o cliente, ao lado da ordem de perguntar o orçamento ou qual modelo. A IA pode repetir a frase, e a conversa normal fica registrada como erro.
2. **O caso novo do eval reprova a resposta certa.** No deploy de 2026-12-18, o caso da lista de 35 iPhones reprovou nas 3 tentativas. Ele exige que a IA consulte o estoque, mas o prompt manda ir direto para a recomendação, e as duas formas chegam à mesma resposta.
3. **Falta um teste.** A documentação diz que um teste confere como o sistema resolve o nome da marca no estoque, mas esse teste não existe.
4. **Palavras que escapam da regra.**
   - "iPhone novo", "iPhone seminovo", "iphone usado" e "iphones" não contam como só a marca. Hoje, "iPhone novo" vira "não temos o iPhone Novo", e "iphones" vira o iPhone SE.
   - "Redmi" e "Poco" contam como só a marca (Xiaomi), quando na verdade são linhas.

## Objetivo
Quem diz só a marca, com ou sem a condição, ouve a pergunta do orçamento sem nenhuma frase de erro. Quem diz uma linha (Redmi, Poco) recebe os 3 modelos mais novos dela. O eval aprova a resposta certa, venha da ferramenta que vier.

## Quem usa
Cliente final no WhatsApp ou no webchat. O dono acompanha pelo aviso do eval no deploy.

## Como deve funcionar
1. **Só a marca** ("quero um iPhone", "celular Samsung", "iphones"): a IA pergunta o orçamento. Isso não é erro: ela não recebe nenhuma frase de "não consegui".
2. **Só a marca com a condição** ("quero um iPhone seminovo", "um iPhone novo", "iphone usado"):
   - a IA pergunta o orçamento;
   - a recomendação seguinte mostra só aparelhos naquela condição.
3. **Nome que serve para vários modelos** ("Galaxy S", "Redmi", "Poco"): a IA mostra os 3 mais novos e pergunta qual. Isso também não é erro.
4. **O caso do eval** confere só a resposta: nenhum modelo listado e uma pergunta sobre o orçamento. Não importa qual ferramenta a IA usou.

## Regras de negócio (com exemplos)
| Situação | Resultado esperado |
|---|---|
| "quero um iPhone", com vários iPhones no estoque | A IA pergunta quanto o cliente pretende investir. Nenhuma frase de "não consegui" |
| "tem Galaxy S?", com S22 a S25 no estoque | "Tenho o S25, o S24 e o S23. Qual deles?", sem "não consegui" |
| "quero um iPhone seminovo" e depois "até 3 mil" | Até 3 iPhones seminovos que cabem no valor |
| "quero um iPhone novo" | A pergunta do orçamento, e não "não temos o iPhone Novo" |
| "vocês têm iphones?" | A pergunta do orçamento, e não o iPhone SE |
| "quero um Redmi", com 5 Redmi no estoque | Os 3 Redmi mais novos e a pergunta de qual |
| "quero um Xiaomi", com vários Xiaomi no estoque | A pergunta do orçamento (só a marca) |
| Eval do caso real: a IA vai direto à recomendação e pergunta o orçamento | Caso aprovado |

## Casos de borda
- "iPhone seminovo" numa loja com um só iPhone seminovo → esse iPhone é resolvido direto, como hoje acontece com um modelo só da marca.
- "quero um iPhone 15 seminovo" → como hoje: segue com o iPhone 15, e a condição vai para a ficha.
- Condição que a loja não tem (só iPhones novos, e o cliente pede seminovo) → a recomendação diz que não tem nessa condição, como hoje.

## Fora do escopo
- A EQ-471:
  - a marca dita por último vencer o modelo da ficha;
  - frases como "o iphone que eu tenho" gravarem a marca;
  - a documentação do estado.
- As outras linhas e submarcas, além de Redmi e Poco.
- Mudar como a recomendação escolhe os 3 aparelhos.

## Critérios de aceite
- [ ] **Dado** "iPhone" com vários iPhones no estoque **quando** a IA consulta o estoque, o preço ou registra o interesse **então** ela recebe a ordem de perguntar o orçamento, sem a frase "Não consegui", e o turno não conta como erro.
- [ ] **Dado** um nome que bate com 4 modelos **quando** a IA consulta **então** ela recebe os 3 mais novos, sem a frase "Não consegui", e o turno não conta como erro.
- [ ] **Dado** "iPhone seminovo", "iPhone novo", "iphone usado" ou "iphones" **então** o texto conta como só a marca e a condição dita é guardada para a recomendação.
- [ ] **Dado** "iPhone seminovo" e depois um orçamento **quando** a IA recomenda **então** só aparecem aparelhos seminovos.
- [ ] **Dado** "Redmi" ou "Poco" **então** o texto não conta como só a marca e a IA recebe os 3 modelos mais novos da linha.
- [ ] **Dado** o nome da marca no estoque **então** um teste confere: com 1 modelo, ele é resolvido; com 2 ou mais, fica ambíguo; com nenhum, fica fora do estoque.
- [ ] **Dado** o caso real no eval de passo **quando** a IA chama só a recomendação e pergunta o orçamento **então** o caso é aprovado.

## Questões em aberto
- "Lacrado" e "vitrine" também são condição? Suposição adotada: "lacrado" = novo; "vitrine" fica de fora (não existe essa condição no estoque).

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-18 | Rascunho inicial. Decisões do dono: só a marca e o modelo ambíguo sem erro; o eval confere pelo resultado; entra a EQ-470; Redmi e Poco → os 3 mais novos; a condição é guardada para a recomendação |
