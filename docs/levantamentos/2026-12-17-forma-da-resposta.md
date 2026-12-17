# Levantamento: onde o código interfere na forma da resposta da IA

Data: 2026-12-17. Base para a spec de reorganização do turno (ainda não escrita).
Origem: a conversa em que a IA respondeu "Como posso te chamar **e** quer conferir esse modelo?". A nota do `registro` mandou perguntar o nome, e o `_nao_tem` do estoque mandou "terminar com uma pergunta". A IA emendou as duas, e o `uma_pergunta` não pegou porque só havia um "?".

Caminhos relativos a `backend/app/application/agente/`.

## 1. Resumo em números

| O quê | Quantos | Onde |
|---|---|---|
| Ganchos `antes` que mandam notas ao LLM | 8 de 9 | `turno/__init__.py:94-104` |
| Regra de prioridade ou de conflito entre as notas | **nenhuma** (`notas.extend`) | `processar_conversa.py:558`, `prompt.py:472` |
| Ganchos que **mudam o texto** depois do LLM | 9 (colam, cortam, substituem ou prefixam) | `turno/__init__.py:105-115` |
| Cortes automáticos fora dos ganchos | 2 (`sem_repeticao`, `uma_pergunta`, que mantém a 1ª pergunta) | `processar_conversa.py:1306-1321` |
| Verificadores que pedem reescrita | 6, juntados numa nota só, com uma reescrita | `processar_conversa.py:804-831` |
| Ferramentas que mandam perguntar algo ou trazem pergunta no `texto_pronto` | **16 de 22**, e todo erro de ferramenta soma "Me conta mais um detalhe...?" | `ferramentas/__init__.py:75` |
| Fontes diferentes de "qual é a próxima pergunta" | **9** (ver seção 3) | — |
| Campos do estado que só controlam a conversa (já perguntou, já disse, repetição) | 19 | `estado.py` |
| Pares que podem disparar no mesmo turno com ordens contrárias | 16 entre ganchos, 14 entre ferramentas | seções 4 e 5 |

## 2. O que é negócio e o que é microgestão de forma

O código **deve continuar** decidindo (regra 1):
- Preço, parcelas, estimativa da troca, desconto, teto e oferta da cor mais barata (os valores).
- O que há no estoque, quais são os equivalentes e as cores recusadas.
- A trava "sem data não há preço" e a ordem das pendências da ficha.
- Handoff, ameaça, fraude/cartão, Pix fora do fechamento, garantia cadastrada.
- As mensagens que são documento: a ficha (`calcular_proposta`) e o fechamento (`fechar_acordo`), literais.
- Proibições que impedem a IA de inventar: "não cite valor agora", "não invente cor ou bateria".

O que é **microgestão de forma** e gera os choques:
- **Ordens de pergunta espalhadas.** Exemplos: "pergunte como pode chamar", "termine com uma pergunta", "siga com uma pergunta só sua", "pergunte se ele quer nessa cor", "pergunte se quer ver na ficha", "volte à pergunta pendente".
- **Ordens de tamanho e formato.** Exemplos: "numa frase", "em meia frase", "em duas frases", "curto", "elogio curto", "no máximo 3".
- **Frases prontas com a pergunta colada no fim, que a IA não pode mudar.** Exemplos: `texto_pronto` do preço, das cores e das condições, a estimativa da troca, a recomendação.
- **Código que mexe no texto da IA.**
  - `pergunta_final` cola a frase da pendência.
  - `preco_pedido` refaz o texto e descarta todas as perguntas da IA.
  - `cor_mais_barata` cola a oferta.
  - `troca_presumida` e `repeticao.depois` cortam frases.
  - `retorno` prefixa uma frase.
  - `uma_pergunta` corta tudo depois da 1ª pergunta.
- **Proibições que se cruzam.** Exemplos: "nunca faça pergunta de cadastro" (ameaça, desconto) no mesmo turno em que outra nota manda perguntar o nome.

## 3. Nove fontes da "próxima pergunta"

Não há um decisor único. Cada peça tem a sua ordem e o seu texto:

1. `pendencias(ficha)` em `domain/ficha.py:281`. É a base de quase tudo, mas não tem **nome**, **uso** nem **condição**.
2. A "PRÓXIMA PERGUNTA" da mensagem de estado (`prompt.py:427-434`, textos `_PERGUNTAS` :61-88).
3. `domain/pergunta_pendente.py` (`_FRASES`), usada pelo `pergunta_final`.
4. `ferramentas/_comum.py` (`_TEXTOS_PENDENCIA`), na `proxima_pergunta` das ferramentas.
5. `ferramentas/preco.py:257-272` (`_pergunta_final`), com **ordem própria**: usado, cor, troca, pagamento.
6. As etapas do `consultar_estoque` (`ferramentas/estoque.py:438-569`): capacidade, condição, cor, uso.
7. `ferramentas/usado.py` e `ferramentas/fechamento.py` (`_proxima_pergunta`).
8. `domain/perguntas.py` (`texto_da_pergunta`, no tom da loja).
9. As notas dos ganchos: o nome (`registro`), "pergunte quanto estava" (`desconto_pedido`), o padrão da pergunta ignorada (`repeticao`).

## 4. Os choques mais graves entre ganchos

Lista completa: 16 pares.

- **`registro` (pergunte o nome) contra qualquer outra pergunta pedida no turno.** As outras vêm de ferramenta, de `perguntas.antes`, de `pergunta_final`, de desconto ou de ameaça. Daí saem a pergunta emendada (o caso de hoje) ou duas perguntas. Se a IA escrever duas, o corte mantém a **primeira**, que costuma ser o nome, e corta a da etapa.
- **`preco_pedido` (depois) descarta toda frase com "?" da IA.** Uma pergunta que uma nota mandou fazer é apagada pelo código.
- **`repeticao.depois` corta a pergunta e `pergunta_final` cola outra.** O código troca a pergunta da IA por uma frase pronta dele.
- **`troca_presumida` corta e `pergunta_final` cola "Vai dar um aparelho usado na troca?".** O mesmo efeito do item anterior.
- **`repeticao.antes` ("sem perguntar de novo") contra `pergunta_final.falta` ("termine com uma única pergunta").** As duas ordens valem para o mesmo texto.
- **`desconto_pedido` e `cor_mais_barata` na mesma nota de reescrita.** São duas frases-alvo diferentes, e ainda pode haver colagem depois.
- **`pedido_atendente` ("diga em uma frase") com `pergunta_final` e `retorno`.** A resposta sai em 3 partes, 2 delas escritas pelo código.
- **A nota de reescrita diz "mantendo o que já disse".** Ao mesmo tempo, `uma_pergunta` manda tirar uma pergunta e `ameaca` manda responder com o `texto_pronto`.

## 5. Os choques mais graves entre ferramentas

Lista completa: 14 casos.

- **`_nao_tem` ("termine com uma pergunta") com a `proxima_pergunta` de outra ferramenta ou a nota do nome.** Quando `registrar_interesse` e `consultar_estoque` rodam juntos, a mesma ordem chega duas vezes.
- **`consultar_preco` bloqueado ("envie só essa frase, sem acrescentar nada") contra `registrar_compra`** ("avise o desconto de oportunidade NESTA resposta").
- **`consultar_preco` e a estimativa do `registrar_usado`.** São dois `texto_pronto` intocáveis, cada um com a sua pergunta final.
- **`calcular_proposta` bloqueada e `consultar_preco` bloqueado.** Cada um traz uma `proxima_pergunta` com outro texto e, às vezes, outro dado.
- **`confirmar_item`, `enviar_foto` e `consultar_preco`.** O elogio é pedido duas vezes, e a `proxima_pergunta` disputa com a pergunta final do preço.
- **`sugerir_upgrade` depois de `calcular_proposta`.** A ficha literal substitui o texto e a oferta some.
- **Dentro de um único resultado do estoque.** "Termine com a pergunta_pronta" e "termine dizendo que existem mais" vêm juntos.

## 6. Direção proposta para a spec

**O código decide o quê, a IA decide como.**

1. **Um decisor só do próximo passo, no domínio.** As pendências da ficha passam a incluir nome, uso, condição e as ofertas (equivalente, cor mais barata, upgrade), numa ordem única e testada. A cada turno sai **um** objetivo, que vira a única "PRÓXIMA PERGUNTA" da mensagem de estado. As fontes 3 a 9 da seção 3 passam a ler dele ou deixam de existir.
2. **Ferramentas devolvem fatos e proibições de negócio, sem ordem de forma.** Sai "termine com pergunta", "numa frase" e a pergunta colada no `texto_pronto`. Os valores continuam vindo prontos, e a ficha e o fechamento continuam literais.
3. **As notas dos ganchos viram contexto, não ordens.** Exemplos: "o cliente se chama X", "o cliente ignorou a pergunta da cor", "pediu desconto". Quem diz o que perguntar é só o decisor.
4. **O código para de colar e de cortar o texto da IA.** Ficam a `validacao_saida` (Pix, termo proibido, garantia, negação de modelo em estoque) e a garantia de aviso no handoff. Os verificadores ficam só nos fatos, como "o preço saiu sem mudar número" e "a ferramenta de desconto foi chamada", e no limite de uma pergunta, com a contagem corrigida para pegar perguntas emendadas.
5. **Medir antes e depois com o eval de passo.** Rodar o eval real antes da mudança (base) e depois, com o OK do dono: cerca de US$ 0,75 por rodada. Os testes de regressão que hoje fixam texto colado viram testes do decisor (o objetivo certo naquele turno) ou casos do eval.

Riscos:
- Vários desses ganchos nasceram de casos reais (regra 8). Removê-los sem ter o decisor pronto traz os casos de volta.
- Por isso a ordem tem que ser: primeiro o decisor, depois ferramentas e notas, por último tirar as colagens.
- São de 2 a 3 tarefas, cada uma do tamanho de uma semana.
