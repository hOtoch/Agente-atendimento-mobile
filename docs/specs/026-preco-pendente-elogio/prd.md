# PRD 026 — Preço pedido não se perde e elogio uma vez só

- **Status:** aprovado em 2026-12-11 (aprovação automática autorizada pelo dono)
- **Origem:** caso real reportado pelo dono em 2026-12-11 (WhatsApp, iPhone 15 256GB rosa)

## Problema
A cliente pediu o valor ("Quanto fica cada um?"), e a IA perguntou a data da compra, como manda a trava de preço (spec 023). Quando ela respondeu "Queria ainda essa semana se possível", a IA não passou o valor. Em vez disso, elogiou de novo a cor rosa e os 256GB, coisa que já tinha feito na resposta anterior, e perguntou da troca. A resposta não tinha nada a ver com o que a cliente acabou de dizer.

Causas:
1. O pedido de preço só vale no turno em que o cliente pede. Quando o dado que faltava chega em outra mensagem, o pedido se perde.
2. A regra "elogie uma vez por aparelho" está só no prompt: nada no código garante que o elogio não se repita.
3. O prompt manda elogiar e perguntar da troca quando o item é confirmado, mas não manda reagir primeiro ao que o cliente acabou de dizer.

## Comportamento esperado
- **O pedido de preço fica pendente** até o valor sair (`preco` ou `dois_precos`).
  - Enquanto estiver pendente, cada turno trata o preço como pedido, mesmo sem um novo "quanto fica?".
  - Se a ferramenta ainda bloquear porque falta um dado, a IA faz a próxima pergunta.
  - Se a ferramenta pedir a cor, a IA manda a lista e o pedido continua pendente.
- **No caso real**, a resposta certa ao "essa semana" é uma frase curta sobre a data seguida dos dois preços (o novo primeiro), sem elogio e sem pergunta de troca antes do valor.
- **O elogio sai uma vez por aparelho**, na resposta em que o item é confirmado. Depois disso, o estado avisa que o elogio já foi feito. Antes de o item ser confirmado, não há elogio da escolha.
- **A primeira frase de toda resposta reage ao que o cliente acabou de dizer.**
- **Com preço pendente**, o valor vem antes de qualquer pergunta de troca ou de pagamento.

## Fora do escopo
- Mudar as regras da trava de preço (spec 023).
- Detectar elogio no texto da IA por expressão regular.

## Critérios de aceite
1. Preço pedido e bloqueado por falta da data; na mensagem seguinte o cliente diz só a data e não pede de novo: o turno recebe a nota de preço, e o gancho do preço pedido garante o `texto_pronto` de `dois_precos` na resposta (o caso real, como teste de regressão).
2. Depois que o valor sai, a pendência é apagada e a nota de preço deixa de vir sem um novo pedido.
3. Com `pedir_cor` ou `bloqueado`, a pendência continua.
4. Com o item confirmado em um turno, a mensagem de estado dos turnos seguintes diz que o elogio daquele aparelho já foi feito. Com outro aparelho confirmado depois, o elogio vale de novo uma vez.
5. O prompt pede que a resposta comece reagindo ao que o cliente disse, que o elogio só saia na confirmação do item e que, com preço pendente, o valor venha antes da troca.
