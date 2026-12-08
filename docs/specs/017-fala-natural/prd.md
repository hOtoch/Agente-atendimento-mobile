# PRD 017 — Fala natural: menos frase colada pelo código, cores certas e lista no lugar

- **Status:** aprovado em 2026-12-08
- **Tech-spec:** [tech-spec.md](tech-spec.md)
- **Milestone / issue:** M29 — Fala natural (#318, #319, #320)

## Pedido original
> olha essa conversa abaixo, separei alguns pontos que nao curti nas respostas da IA [...] 1. Cliente perguntou se tem rosa ou azul e a atendente entendeu que queria o black. 2. A IA está muito engessada, repetindo "boa escolha!" em todo inicio de frase, nao quero que ela siga padroes sempre, a ideia é deixar mais humanizado. 3. Na última mensagem, a atendente passa as capacidades encontradas no estoque de forma bem encurtada e depois explica o que encontrou. Nesses casos devemos iniciar explicando o que temos em estoque e logo apos passar a lista dos dispositivos, com nome cor e capacidade. 4. Toda hora a IA informa que a saude é confirmada na loja, alem de que na ultima mensagem ela repete isso 2 vezes seguidas, novamente dando essa impressao de estar engessada.
>
> (depois) Acho que podemos remover todos esses casos em que o codigo acrescenta frase e jogar tudo para o prompt, dessa forma a IA ficará mais natural. — Acordado com a divisão: tirar o que é estilo, manter o que é regra de negócio ou segurança, com a IA reescrevendo antes de o código colar texto.

## Problema
Conversa de teste de 2026-12-08 (cliente quer um iPhone colorido, "nada de preto", uns R$ 3 mil):

1. **Cor errada.** O cliente perguntou "tem rosa ou azul?" e a IA separou o iPhone 15 Plus preto, e ainda disse "Boa escolha! A cor black é muito bonita.". A busca no estoque aceita uma cor só, não guarda a cor que o cliente recusou, e o elogio colado pelo código cita a cor do aparelho sem conferir se é a que o cliente pediu. A cor sai em inglês (black, pink, blue), como está no cadastro.
2. **"Boa escolha!" em quase toda mensagem.** É o sistema que cola o elogio toda vez que um aparelho é separado, inclusive na mensagem que dava uma notícia ruim ("não apareceu outra rosa com bateria mais alta").
3. **Lista no lugar errado.** Na última mensagem a lista veio no topo ("• 128GB Pink (seminovo, bateria 100%)"), sem o nome do aparelho, e de outra busca: a lista era do iPhone 15 rosa e o texto falava do 15 Plus azul. O sistema cola a lista antes da linha da pergunta, e a mensagem era uma linha só.
4. **"O vendedor confirma na loja" repetido.** A IA fala isso em toda busca com seminovo sem bateria cadastrada, e na última mensagem saiu duas vezes seguidas: o sistema trocou uma frase da IA pela frase fixa "O vendedor confirma esse detalhe na loja.".

Causa comum: o sistema cola frases prontas na fala da IA (elogio, apresentação, lista, resposta do FAQ, frase neutra), e isso deixa o atendimento com cara de robô.

## Objetivo
A IA fala com as próprias palavras, sem fórmulas repetidas, oferece só as cores que o cliente quer e apresenta as opções na ordem certa. O sistema continua garantindo o que é regra de negócio (preço quando pedido, pergunta do próximo passo) e segurança, mas pedindo à IA que reescreva antes de colar texto pronto.

## Quem usa
Cliente final no WhatsApp e no webchat. Indiretamente, o dono da loja, que quer um atendimento que pareça de gente.

## Como deve funcionar
1. **Cores.** O cliente pode pedir mais de uma cor ("rosa ou azul") e a busca traz as duas. A cor que ele recusa ("nada de preto") não é oferecida até o fim da conversa, a não ser que ele mesmo peça essa cor depois. Ao cliente, as cores comuns saem em português (preto, rosa, azul); nomes próprios da Apple sem tradução simples (Desert Titanium, Ultramarine) ficam como estão.
2. **Elogio e apresentação só pela IA.** O sistema deixa de colar "Boa escolha!" e a apresentação ("Aqui é ... da equipe da loja"). O prompt orienta: elogiar a escolha uma vez por aparelho, com palavras variadas, ligado a algo verdadeiro do aparelho e à cor só quando é a que o cliente pediu; não elogiar em mensagem que dá notícia ruim; apresentar-se na primeira resposta.
3. **Lista de opções pela IA.** O sistema deixa de colar a lista. A busca devolve cada opção já com o nome completo (aparelho, capacidade, cor em português, condição e bateria), e o prompt orienta a ordem: primeiro explica o que tem no estoque, depois a lista, uma opção por linha, e por fim a pergunta.
4. **Resposta do FAQ pela IA.** O sistema deixa de colar a linha do FAQ quando a IA não respondeu; a IA já recebe a resposta pronta antes de escrever.
5. **Preço e pergunta do próximo passo continuam garantidos, mas reescritos pela IA.** Se a resposta sai sem o preço que o cliente pediu, ou sem nenhuma pergunta quando ainda falta algo para fechar, o sistema devolve a mensagem para a IA uma vez, dizendo o que faltou, e ela reescreve. Só se a segunda versão ainda falhar o sistema cola a frase pronta de hoje.
6. **Bateria sem dado: aviso uma vez por aparelho.** A IA diz que o vendedor confirma a saúde da bateria na primeira vez que oferece aquele aparelho; não repete se voltar a falar dele. Outro aparelho sem bateria ganha o aviso.
7. **Frase proibida é apagada, não trocada.** Quando a IA escreve algo que não pode chegar ao cliente (termo técnico, "não cadastrado", falha do sistema, chave Pix fora do fechamento), o sistema apaga a frase. A frase fixa de hoje só entra se não sobrar nada na mensagem.
8. **Tudo que o sistema mexe fica registrado.** Cada vez que o sistema corta, troca, acrescenta ou pede reescrita, fica um registro do que fez, para o Raio-X mostrar se a IA está cumprindo sozinha o que foi para o prompt.
9. **Continua como hoje:** a frase de volta da IA depois que o vendedor não respondeu; o corte de pergunta repetida, de mais de uma pergunta na mensagem e de troca presumida.

## Regras de negócio (com exemplos)
| Situação | Resultado esperado |
|---|---|
| Caso de 2026-12-08: "tem rosa ou azul?" depois de "nada de preto" | A busca traz rosa e azul; preto não aparece; nenhuma frase elogia o preto |
| Cliente recusou preto e, 5 mensagens depois, pergunta "e o 16, que cores tem?" | Preto não é oferecido |
| Cliente recusou preto e depois diz "pensando bem, pode ser preto" | Preto volta a ser oferecido |
| Item com cor Pink no cadastro | Ao cliente sai "rosa" |
| Item com cor Desert Titanium | Sai "Desert Titanium" |
| Aparelho separado e a IA não elogiou | Nada é colado |
| Caso de 2026-12-08: a IA diz que não achou outra rosa com bateria maior | Nenhum "Boa escolha!" na mensagem |
| Primeira resposta sem apresentação | Nada é colado (o prompt orienta a apresentação) |
| Caso de 2026-12-08: duas opções e a pergunta "qual você prefere?" | Se a IA listar, sai explicação → lista → pergunta, com "iPhone 15 rosa 128GB (seminovo, bateria 100%)"; o sistema não cola lista |
| Cliente pediu o preço e a IA não pôs o valor | A IA reescreve com o valor; se ainda faltar, o sistema cola o valor pronto como hoje |
| Resposta sem pergunta e falta a forma de pagamento | A IA reescreve com a pergunta; se ainda faltar, o sistema cola a pergunta pronta como hoje |
| Caso de 2026-12-08: duas buscas com seminovo sem bateria do mesmo aparelho | O aviso da bateria sai só na primeira |
| Caso de 2026-12-08: a IA escreve "precisa ser confirmada pelo vendedor na loja" e mais uma frase com "sem percentual cadastrado" | A frase com "cadastrado" é apagada; a mensagem não ganha "O vendedor confirma esse detalhe na loja." |
| A mensagem inteira era uma frase proibida | Sai a frase fixa de hoje |

## Casos de borda
- Cliente diz "tanto faz a cor" depois de recusar preto → oferece qualquer cor, menos preto.
- Todas as unidades do modelo são da cor recusada → a IA diz que naquele modelo só tem essa cor e oferece outro modelo ou pergunta se ele aceita.
- A reescrita da IA falha (erro do provedor) → sai a versão do sistema de hoje (texto da IA + frase pronta), sem travar a conversa.
- A reescrita chama uma ferramenta (por exemplo, consulta o preço) → é permitido, conta como parte da mesma rodada.
- Chegou mensagem nova do cliente enquanto a IA reescrevia → vale a regra de hoje (a resposta é descartada e a próxima responde tudo junto).
- Mensagem pronta do sistema (ficha, acordo fechado) → nunca é reescrita nem alterada.

## Fora do escopo
- Mudar os textos prontos do sistema (ficha, fechamento, frase de volta da IA).
- Tirar as garantias de preço e de pergunta do próximo passo (ficam, só passam a pedir reescrita antes).
- Tela nova no painel para os registros (o Raio-X e o simulador mostram os eventos como já fazem).
- Traduzir nomes próprios de cor da Apple.

## Critérios de aceite
- [ ] **Dado** o caso de 2026-12-08 ("nada de preto", depois "tem rosa ou azul?") **quando** a IA busca **então** a busca aceita rosa e azul juntas e não traz preto.
- [ ] **Dado** uma cor recusada **quando** a IA busca outro modelo mais tarde na mesma conversa **então** a cor recusada não aparece, até o cliente pedi-la de novo.
- [ ] **Dado** um item com cor Pink, Black ou Blue **quando** a busca o devolve **então** a cor vem como rosa, preto ou azul; Desert Titanium vem igual.
- [ ] **Dado** um aparelho separado sem elogio no texto, ou uma primeira resposta sem apresentação **quando** a resposta sai **então** nada é colado.
- [ ] **Dado** o prompt **então** ele orienta: elogio uma vez por aparelho, variado, sem elogio em notícia ruim, cor só se for a pedida; apresentação na primeira resposta; explicação → lista (nome completo) → pergunta.
- [ ] **Dado** uma pergunta de escolha sem as opções **quando** a resposta sai **então** o sistema não cola lista; e cada opção da busca traz o rótulo completo (aparelho, capacidade, cor, condição, bateria).
- [ ] **Dado** uma pergunta do FAQ não respondida pela IA **quando** a resposta sai **então** nada é colado.
- [ ] **Dado** que faltou o preço pedido ou a pergunta do próximo passo **quando** a IA termina **então** ela recebe a mensagem de volta uma vez com o que faltou; se a segunda versão estiver certa, ela sai sem frase colada; se não, sai como hoje.
- [ ] **Dado** um seminovo sem bateria cadastrada já avisado na conversa **quando** a busca o devolve de novo **então** a instrução de avisar não vem; outro aparelho sem bateria vem com a instrução.
- [ ] **Dado** o caso de 2026-12-08 (frase com "cadastrado" depois de a IA já dizer que o vendedor confirma) **quando** a resposta sai **então** a frase é apagada e "O vendedor confirma esse detalhe na loja." não aparece; mensagem só com frase proibida ganha a frase fixa.
- [ ] **Dado** qualquer gancho que corta, troca, acrescenta ou pede reescrita **quando** ele age **então** grava um evento com o tipo do que fez.
- [ ] O roteiro da Power (fake) continua passando.

## Questões em aberto
- Reescrita custa uma chamada extra à IA nos turnos em que ela falha — suposição adotada: aceitável, porque só acontece na falha; o custo fica visível pelo evento de reescrita e pelo uso já registrado por rodada.
- O roteiro real da Power avalia "aprovação da escolha" e "apresentação" pelo juiz; sem o código colando, pode reprovar se a IA esquecer — suposição adotada: o roteiro só avisa (não bloqueia o deploy) e o resultado mostra se o prompt basta.

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-08 | Rascunho inicial |
| 2026-12-08 | Implementada no M29 (#318, #319, #320) |
