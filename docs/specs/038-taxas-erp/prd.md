# PRD 038 — Taxas da maquininha puxadas do ERP (Mercado Phone)

- **Status:** aprovado em 2026-12-15
- **Tech-spec:** [tech-spec.md](tech-spec.md)
- **Jira:** [EQ-144](https://otochpower.atlassian.net/browse/EQ-144) (subtarefas EQ-263 a EQ-267)

## Pedido original
> Puxar do ERP (Mercado Phone) as taxas da maquininha. Pedido por Achei, Laviola e grupo, antes de ligar a IA no cliente.
> "vamos para a eq 144 logo entao ja que ja temos a fonte"

## Problema
Hoje o dono digita as taxas do cartão (por parcela e bandeira) na grade do onboarding ou sobe a planilha. As mesmas taxas
já estão cadastradas no Mercado Phone, que a loja usa no balcão. É trabalho repetido e as duas cópias podem ficar
diferentes: o dono muda a taxa no ERP e a IA continua calculando a parcela com a taxa velha.

A investigação da EQ-145 (catálogo do MCP em `docs/mercadophone.md`) mostrou que o ERP entrega essas taxas: cada forma de
pagamento vem com uma lista `parcela → percentual`. O ERP não tem campo de bandeira: a bandeira, quando existe, está
no nome da forma de pagamento.

## Objetivo
Loja conectada ao Mercado Phone usa as taxas cadastradas no ERP, atualizadas sozinhas, sem digitar nada no painel.
Loja sem taxas no ERP continua como hoje, com a grade ou a planilha.

## Quem usa
- **Dono da loja**: deixa de preencher as taxas; vê no painel que elas vêm do ERP e pode desligar se preferir a planilha.
- **Cliente final**: recebe a parcela calculada com a taxa que a loja cobra de verdade.

## Como deve funcionar
1. A loja tem a conexão com o ERP configurada (chave e unidade, como hoje).
2. Em Ajustes, na seção **Conexão com o ERP**, há a opção **Usar as taxas do cartão do ERP**, ligada por padrão.
3. A cada sincronização do estoque (automática ou pelo botão **Sincronizar agora**), o sistema lê as formas de pagamento
   do ERP e monta a tabela de taxas da loja a partir delas.
4. Se o ERP trouxe alguma taxa de cartão, ela **substitui a tabela inteira** da loja. A grade de taxas no painel passa a
   mostrar o selo **Do ERP**, fica só para leitura e avisa o que faltou (ex.: "o ERP não tem taxa de débito").
5. A IA calcula preço e parcela com essas taxas, do jeito de sempre (repasse, sem juros até N vezes, regra do débito e a
   maior taxa entre as bandeiras continuam vindo do painel).
6. Se o dono desligar a opção, a grade volta a ser editável, com as últimas taxas do ERP já preenchidas, e o ERP para de
   mexer nelas.

## Regras de negócio (com exemplos)
| Situação | Resultado esperado |
|---|---|
| Forma "Cartão de crédito" com 1x = 3,5%, 12x = 12,9% | Crédito 1x e 12x valem para **todas** as bandeiras (3,5% e 12,9%) |
| Formas "Crédito Visa" (12x = 11%) e "Crédito Master" (12x = 10,5%) | 12x Visa = 11%, 12x Mastercard = 10,5%; a IA, que usa a maior taxa, calcula com 11% |
| "Crédito" genérico (12x = 12%) e "Crédito Visa" (12x = 11%) | Visa usa 11%; as outras bandeiras usam 12% |
| Só "Crédito Visa" cadastrado, sem genérico | As bandeiras que não vieram usam a maior taxa das que vieram (aqui, a da Visa) |
| Forma "Débito" com taxa 1,99% | Débito = 1,99% para todas as bandeiras (bandeira no nome segue a mesma regra do crédito) |
| Duas formas para a mesma coisa ("Crédito Visa Stone" 11%, "Crédito Visa Cielo" 11,5%) | Vale a **maior** (11,5%), para a IA nunca cobrar menos que a maquininha mais cara |
| PIX, Dinheiro, APARELHO, Boleto, forma inativa | Ignoradas: não são cartão |
| Parcela fora de 1 a 21, ou percentual negativo | Ignorada, e entra no aviso do que faltou |
| ERP com crédito até 12x e sem débito | A tabela da loja fica só com o que veio do ERP (até 12x, sem débito). O painel avisa o que falta, como hoje quando a planilha está incompleta |
| A loja não tem nenhuma taxa de cartão no ERP | Nada muda: a loja segue com a grade ou a planilha, editável |
| O ERP tinha taxas e passou a vir sem nenhuma | A origem volta a ser **planilha**, a grade é liberada com as últimas taxas do ERP preenchidas e o painel avisa |
| Opção desligada | O ERP não toca nas taxas. A grade fica editável |

## Casos de borda
- ERP fora do ar, chave recusada ou resposta com erro → as taxas da loja **ficam como estavam**; a sincronização do estoque
  segue o seu caminho (uma falha não derruba a outra) e o painel mostra o aviso da última tentativa.
- Loja sem chave ou sem conexão salva → nada muda (a opção não tem efeito).
- O dono edita a grade enquanto as taxas vêm do ERP → a API recusa ("as taxas vêm do ERP; desligue a opção em Ajustes
  para editar"). O mesmo para a importação da planilha de taxas (as regras de preço da mesma planilha continuam aceitas).
- Aba **Taxas** do onboarding: com as taxas vindas do ERP, ela conta como preenchida.

## Fora do escopo
- Repasse da taxa, "sem juros até Nx", regra do débito e número máximo de parcelas: o ERP não tem esses campos; continuam no painel.
- Tabela de troca (EQ-145: o ERP não tem).
- Escrever taxas no ERP.
- Bandeiras além das 5 de hoje (Mastercard, Visa, Elo, Hipercard, Amex).

## Critérios de aceite
- [ ] **Dado** uma loja com a opção ligada e o ERP com "Cartão de crédito" (1x a 12x) e "Débito", **quando** a sincronização
  roda, **então** a tabela de taxas da loja é exatamente a do ERP e a grade mostra o selo **Do ERP**, sem edição.
- [ ] **Dado** formas com bandeira no nome, genéricas e duplicadas, **quando** a tabela é montada, **então** valem as regras da
  tabela acima (bandeira do nome, genérica para as demais, maior taxa entre duplicadas, só cartão).
- [ ] **Dado** o ERP fora do ar ou com a chave recusada, **quando** a sincronização roda, **então** as taxas da loja não mudam e o
  painel avisa.
- [ ] **Dado** o ERP sem nenhuma taxa de cartão, **quando** a sincronização roda, **então** a loja segue com a grade/planilha
  editável (e, se antes vinha do ERP, volta para planilha com as últimas taxas).
- [ ] **Dado** a opção desligada, **quando** a sincronização roda, **então** as taxas não mudam e a grade fica editável.
- [ ] **Dado** taxas vindas do ERP, **quando** alguém tenta salvar a grade ou importar a planilha de taxas, **então** a API recusa
  as taxas com a mensagem certa.
- [ ] **Dado** uma loja cujas taxas vieram do ERP, **quando** a IA calcula a parcela de 12x, **então** o valor bate com a taxa do ERP.
- [ ] O mapeamento da resposta de `list_payment_methods` tem teste de contrato com resposta gravada.

## Questões em aberto
- Como Achei e Laviola cadastram as formas de cartão no Mercado Phone (uma por bandeira ou uma genérica)? — suposição: as
  duas formas existem e o código aceita as duas. A loja do hackathon só tem PIX e APARELHO, sem taxas: **o formato com taxas
  precisa ser conferido numa loja real** (smoke só de leitura) antes de ligar em produção; se o nome não indicar crédito ou
  débito, a forma é ignorada e aparece no aviso.
- O percentual do ERP é "quanto a maquininha desconta da venda", o mesmo número que o dono digita hoje na planilha. —
  suposição: usar como está, sem conversão.

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-15 | Rascunho inicial (entrevista: aceitar bandeira no nome ou genérica; só ERP quando tiver taxas; junto com o estoque; opção em Ajustes ligada por padrão; ERP vazio volta à planilha) |
