# PRD 049 — Telas do cadastro do ERP (revisar pendentes, regras e aparelhos importados)

- **Status:** aprovado em 2026-12-15
- **Tech-spec:** [tech-spec.md](tech-spec.md)
- **Jira:** [EQ-346](https://otochpower.atlassian.net/browse/EQ-346) (subtarefas EQ-347 a EQ-353)
- **Base:** continua a [spec 042](../042-cadastro-erp-por-loja/prd.md) (mesmo PRD de negócio). A 042 entregou o servidor e o
  comando na VPS; esta entrega as telas e a API delas.

## Pedido original
> Onde que está aparecendo os aparelhos que precisam de revisão por parte do lojista ou admin? […] Vamos resolver essa tela.

## Problema
Desde o deploy da 042 (2026-12-15) o servidor traduz o cadastro do Mercado Phone pelas regras de cada loja e deixa
**pendente** o que não fecha, com uma sugestão da IA. Mas nada disso aparece no painel: o lojista não vê que há aparelhos
esperando, não tem onde classificar os tipos do ERP dele, nem como confirmar uma sugestão. Hoje só a equipe resolve, pelo
comando na VPS. Caso real: a Laviola tem 40 aparelhos no estoque e 31 pendentes com sugestão; o Higor não tem como revisar.

## Objetivo
O dono da loja (e o admin geral, por ele) revisa sozinho, no painel, tudo o que o ERP mandou e o código não conseguiu
traduzir: classifica os tipos e textos de disponibilidade, confirma ou corrige as sugestões, corrige aparelho já importado e
fica sabendo quando a sincronização para de trazer aparelhos.

## Quem usa
- **Dono da loja**: revisa e decide.
- **Admin geral**: faz o mesmo ao abrir a loja (implantação) e vê na tela Lojas quais lojas pedem atenção.

## Como deve funcionar
1. **Menu "Estoque do ERP"** (para toda loja; sem conexão com o ERP, a tela diz "Conecte o ERP em Ajustes" com o link). No topo: botão **Sincronizar agora** e a hora da última sincronização. Três abas:
   - **Pendentes** (com contador): os aparelhos que esperam a loja.
   - **Regras**: tipos e textos de disponibilidade vistos no ERP.
   - **Aparelhos importados**: o estoque que veio do ERP.
2. **Aba Pendentes**: cada item mostra o que veio do ERP (descrição, tipo, disponibilidade, preço, quantidade), o motivo em
   palavras simples ("não sabemos o modelo", "estado não informado"…) e a **sugestão da IA** (modelo, marca, capacidade,
   estado, cor). Ações:
   - **Confirmar**: aceita a sugestão como está (só aparece se ela estiver completa); o aparelho entra no estoque na hora.
   - **Editar**: abre o formulário já preenchido com a sugestão: modelo em texto (sugere os modelos que a loja já tem enquanto
     digita), marca numa lista, capacidade numa lista (64GB, 128GB…), estado Novo/Seminovo, cor opcional. Salvar = confirmar.
   - **Não é celular**: tira da fila (dá para desfazer na aba Regras).
   - Item parado por **tipo** ou **disponibilidade** não classificado mostra o texto e os botões da classificação ali mesmo
     ("ANDROID é celular?" Sim / Não); a escolha vale para todos os itens com aquele texto.
   - **Confirmar todas as sugestões completas**: mostra a lista do que vai entrar e só grava depois do OK.
   - Item sem sugestão ainda: "A IA ainda não analisou" (o dono pode editar e confirmar à mão).
3. **Aba Regras**:
   - **Tipos vistos no ERP**: texto, quantos itens, quantos parecem celular, até 3 exemplos e a escolha **É celular / Não é**
     (ou "Ainda não classificado"). Dá para trocar a qualquer momento.
   - **Disponibilidades vistas**: mesmo formato, com **À venda / Fora de venda**.
   - **Itens marcados como "não é celular"**: lista com **Voltar para a fila**.
   - Trocar uma classificação vale na hora para os pendentes; para o estoque, na próxima sincronização (o botão no topo faz
     isso na hora).
4. **Aba Aparelhos importados**: lista do estoque que veio do ERP com busca por modelo (modelo, marca, capacidade, cor,
   estado, preço, quantidade). **Corrigir** abre o mesmo formulário (modelo, marca, capacidade, cor, estado). **Preço e
   quantidade não são editáveis** ("vêm do ERP"). A correção vale na hora, continua depois das sincronizações enquanto o item
   não mudar no ERP, e o modelo corrigido passa a valer para os próximos aparelhos com o mesmo nome no ERP.
5. **Ajustes > ERP** ganha uma linha "N aparelhos esperando revisão" com link para a aba Pendentes (some quando é zero).
6. **Alertas**:
   - **Faixa no topo do painel da loja**, curta e com link para a tela, quando a última sincronização não importou nada,
     quando caiu mais da metade, ou quando há pendentes esperando há mais de 1 dia.
   - **Selo "ERP pede atenção" na tela Lojas** do admin, para as lojas com qualquer um desses alertas.

## Regras de negócio (com exemplos)
| Situação | Resultado esperado |
|---|---|
| Laviola abre "Estoque do ERP" | Aba Pendentes com "31"; o primeiro item: "LG K61 128GB 4GB RAM AZUL SEMINOVO…", motivo "não sabemos o modelo", sugestão "LG K61 · LG · 128GB · Seminovo · Azul" |
| Clica Confirmar nesse item | Sai da fila, o contador vai a 30 e o LG K61 aparece em "Aparelhos importados" na hora |
| Sugestão sem estado ("Redmi Note 13 · Xiaomi · 256GB · estado ?") | Não há botão Confirmar; Editar abre com o estado em branco e obriga a escolher Novo/Seminovo |
| Edita o modelo para "Moto G6 Plus" e salva | Entra no estoque; outro "MOTOROLA G6 PLUS 128GB…" que chegar entra sozinho na próxima sincronização |
| "Confirmar todas as sugestões completas" com 27 completas e 4 incompletas | Mostra as 27; após o OK, as 27 entram e as 4 ficam na fila |
| Na aba Regras, tipo "DRONE" (1 item, 0 parecem celular), marca "Não é" | Fica registrado; nada muda no estoque |
| Marca "Disponível para venda" como "Fora de venda" por engano e depois volta | Os itens saem do estoque na próxima sincronização e voltam na seguinte (ou na hora, com "Sincronizar agora") |
| Item marcado "Não é celular" por engano | Aba Regras > itens marcados > "Voltar para a fila": volta para Pendentes na próxima sincronização (ou na hora, com "Sincronizar agora") |
| Corrige "Samsung A10" para "Galaxy A10" num aparelho importado | Muda na hora no estoque da IA; preço e quantidade seguem os do ERP |
| Duas pessoas confirmam o mesmo pendente | A segunda vê "Este item já foi resolvido" e a lista se atualiza |
| Última sincronização importou 0 | Faixa no topo do painel: "Nenhum aparelho entrou na última sincronização" com link; selo na tela Lojas do admin |
| Pendente mais antigo tem 26 h | Faixa "Aparelhos esperando revisão há mais de 1 dia" |
| Loja sem ERP conectado abre a tela | "Conecte o ERP em Ajustes" com o link; sem abas |

## Casos de borda
- **ERP fora ou chave recusada** → a tela mostra o que foi lido na última vez e o aviso que Ajustes já mostra; Sincronizar
  agora devolve o erro em linguagem simples.
- **Confirmação que ainda não fecha** (ex.: capacidade vazia) → a tela aponta o campo que falta e não grava nada.
- **Item que sumiu do ERP** enquanto a tela estava aberta → ao agir, "Este item já foi resolvido"; a lista atualiza.
- **IA sem sugestão** (ainda não rodou, erro ou teto do dia) → "A IA ainda não analisou"; edição manual funciona.
- **Admin** abrindo a loja → vê e altera tudo, como em Ajustes.
- **Celular estreito** → abas e lista viram coluna única; o formulário abre em tela cheia.

## Fora do escopo
- Apagar uma regra de modelo já aprendida (confirmou errado) — fica para depois; hoje a correção do aparelho resolve o caso.
- Editar preço e quantidade; escrever no ERP.
- Pedir a sugestão da IA sob demanda (ela continua pelo job do worker).
- Aviso por WhatsApp ou e-mail.
- As correções pós-deploy pausadas (IMEI no nome do modelo, modelo da IA por provedor, log do erro da IA) — spec própria.

## Critérios de aceite
- [ ] **Dado** a Laviola com 31 pendentes **quando** o dono abre "Estoque do ERP" **então** vê a aba Pendentes com 31, cada
      item com o que veio do ERP, o motivo em palavras simples e a sugestão.
- [ ] **Dado** um pendente com sugestão completa **quando** clica Confirmar **então** ele sai da fila e aparece em
      "Aparelhos importados" sem recarregar a página.
- [ ] **Dado** uma sugestão incompleta **quando** edita **então** o formulário exige o campo que falta antes de salvar.
- [ ] **Dado** "Confirmar todas as sugestões completas" **quando** confirma o diálogo **então** só as completas entram.
- [ ] **Dado** um item parado por tipo não classificado **quando** responde "É celular" ali mesmo **então** todos os itens
      daquele tipo são reavaliados na hora.
- [ ] **Dado** a aba Regras **quando** troca a classificação de um tipo ou texto **então** a mudança é salva e os pendentes
      são reavaliados.
- [ ] **Dado** um item "Não é celular" **quando** clica "Voltar para a fila" **então** ele sai da lista de marcados e reaparece em Pendentes na próxima sincronização (ou na hora, com "Sincronizar agora").
- [ ] **Dado** um aparelho importado **quando** corrige o modelo **então** a IA passa a oferecê-lo com o modelo novo, e preço e
      quantidade não são editáveis.
- [ ] **Dado** um alerta (zero importados, queda forte ou pendente com mais de 1 dia) **quando** o dono abre o painel
      **então** vê a faixa com o link, e o admin vê o selo na tela Lojas.
- [ ] **Dado** loja sem ERP **quando** abre a tela **então** vê o convite para conectar em Ajustes.
- [ ] **Dado** Ajustes > ERP com pendentes **então** aparece "N aparelhos esperando revisão" com o link.

## Questões em aberto
- Nome no menu — suposição: "Estoque do ERP".
- O vendedor (quando houver logins por papel, spec 046) vê a tela? — suposição: não; só dono e admin.

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-15 | Rascunho inicial |
| 2026-12-15 | Aprovado. Na tech-spec: o menu aparece para toda loja (a tela trata a falta de conexão); "Voltar para a fila" reaparece na próxima sincronização, porque o servidor só guarda o número do item ignorado |
