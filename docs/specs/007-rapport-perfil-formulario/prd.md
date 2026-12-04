# PRD 007 — Opção de rapport, perfil só por formulário e aprovação automática

- **Status:** aprovado em 2026-12-04 · implementado em 2026-12-04 (M19)
- **Tech-spec:** [tech-spec.md](tech-spec.md)
- **Milestone / issue:** M19 — Rapport e perfil por formulário (#194–#200)

## Pedido original
> estou pensando em ter a opçao de ativar o rapport ou nao. Com ele ativado, a IA só segue o padrao informado no formulario + conversas caso o tom do cliente seja neutro, caso contrario se adapta para o tom do mesmo. Com ele desativado, a IA segue o comportamento pre estabelecido. O que acha?

> gostei da ideia, mas quero adicionar uma sugestao, me de sua opiniao sobre: Remover a leitura das conversas e deixar tudo dentro do formulario, entao tudo que a gente poderia extrair das conversas, a gente cria campos para o cliente preencher, por exemplo: Exemplos de frases de abertura, encerramento, gírias utilizadas, etc.

> quando o usuario preencher o perfil da loja, caso os testes reais com o roteiro da power passar nao precisa de uma avaliaçao humana em cima.

Na conversa (2026-12-04), o dono decidiu:
- o "emoji: nenhum" da loja vale sempre, com ou sem rapport;
- o rapport troca só o tom e o emoji. Ritmo, diferenciais e frases da loja valem sempre;
- pedido explícito do cliente (tratamento "o senhor", o nome) e o perfil comportamental do método (direto, comunicativo, cauteloso, detalhista) não dependem da opção;
- com o rapport desligado não há exceção para cliente formal: vale o tom da loja;
- a opção de rapport é uma pergunta do formulário, ligada por padrão;
- nenhuma loja real tem perfil ainda;
- **o perfil é testado automaticamente com a LLM real a cada envio e aprovado sem revisão humana se passar**; se reprovar, é recusado automaticamente com o motivo. Custo autorizado: até US$ 0,50 por teste e no máximo 3 testes por loja por dia;
- palavrão e termos ofensivos são recusados nos campos de texto, porque ninguém lê o perfil antes de ele valer.

## Problema
1. **O formulário promete um controle que o rapport anula.** Desde a primeira mensagem, o sistema classifica o jeito do cliente (formal, neutro, informal, gíria; "neutro" quando não há sinal) e, a cada turno, manda à IA uma instrução de tom e de emoji que vence o perfil da loja. Exemplos medidos no código em 2026-12-04:
   - loja "descontraída" + cliente "oi, quero um iphone 13" → a IA recebe "seja cordial e direto, sem gíria. Não use emoji.";
   - loja com emoji "bastante" + cliente que não usa emoji → "Não use emoji."; "poucos" e "bastante" dão o mesmo resultado.
   Hoje só o "emoji: nenhum" funciona de verdade, porque o código apaga o emoji na saída.
2. **A leitura das conversas é a parte mais cara e arriscada do perfil e entrega pouco.** Ela guarda conversas reais de clientes no servidor até a leitura terminar, depende de uma anonimização que não reconhece nomes citados no meio do texto, pede consentimento, faz uma chamada paga à LLM, tem situações próprias ("lendo", "falha na leitura") e uma versão pode ficar presa. Em troca, rende só o cumprimento, a despedida, expressões e frases de exemplo, coisas que o dono pode simplesmente escrever.
3. **A aprovação depende de alguém da equipe rodar um comando.** O dono envia o perfil e espera, mesmo quando o teste mostraria que está tudo certo.

## Objetivo
O dono decide, num formulário só, **como a loja fala** e **se a IA se adapta ao jeito de cada cliente**. Com o rapport ligado, a voz da loja vale para o cliente neutro e o cliente com jeito próprio é espelhado. Com o rapport desligado, a voz da loja vale sempre. O sistema deixa de ler conversas do WhatsApp, e o perfil que passa no roteiro da Power vale **minutos depois do envio**, sem esperar a equipe.

## Quem usa
- **Dono da loja:** preenche o formulário (em Configurações > Como sua IA atende ou na aba opcional do onboarding), escolhe o rapport e acompanha o resultado do teste na página.
- **Equipe da Power:** só entra quando o teste não consegue terminar por falha nossa, ou quando quer intervir (recusar um perfil aprovado, aprovar à força). Tudo pelo comando de hoje.
- **Cliente final:** conversa com uma IA que soa como a loja e, se a loja quiser, acompanha o jeito dele.

## Como deve funcionar
1. **Formulário** (a mesma página e a mesma aba de hoje), sem a parte de envio de conversas:
   1. Como sua loja fala com o cliente? **formal · neutro · descontraído** (como hoje)
   2. Emojis nas mensagens? **nenhum · poucos · bastante** (como hoje)
   3. Até chegar na oferta: **direto ao ponto · conversa mais sobre o uso** (como hoje)
   4. O que diferencia sua loja? (como hoje, mais até 3 itens em texto curto)
   5. Expressões e gírias que sua equipe usa (opcional): até 5 (como hoje)
   6. **Novo.** Como sua equipe cumprimenta o cliente (opcional): até 3 exemplos, ex.: "Opa, tudo certo? Aqui é da Loja X"
   7. **Novo.** Como sua equipe se despede (opcional): até 3 exemplos, ex.: "Qualquer coisa chama aqui, tamo junto!"
   8. **Novo.** Frases típicas da sua equipe (opcional): até 5, ex.: "Esse aqui tá saindo muito, quer que eu separe pra você?"
   9. **Novo.** A IA deve se adaptar ao jeito de cada cliente? **Sim (recomendado) · Não**. Ao escolher "Não", a tela avisa: "A IA vai falar sempre no tom da sua loja, mesmo com um cliente que escreve diferente (por exemplo, formal)."
2. Os campos de texto têm exemplos dentro do próprio campo. Texto com valor, número, palavra de promoção (R$, grátis, desconto, brinde, oferta...), palavrão ou termo ofensivo é **recusado na tela** com uma mensagem clara, como já acontece com expressões e diferenciais.
3. **Enviar** cria uma versão **"testando seu perfil"** e o sistema roda sozinho o roteiro da Power com a LLM real (as mesmas 14 conversas que a equipe roda hoje, com a mesma regra: caso que reprova roda de novo e é comparado com o padrão). A página mostra que o teste está em andamento e leva alguns minutos.
4. **Resultado**, sem ninguém da equipe:
   - **Passou** → o perfil é **aprovado** e vale na próxima mensagem do cliente. O aprovado anterior deixa de valer.
   - **Reprovou** (um caso que passa sem o perfil quebrou com ele) → o perfil é **recusado** e a página mostra, em linguagem simples, o que quebrou (ex.: "Com este perfil, a IA deixou de perguntar para quando é a compra antes de passar o preço"). O aprovado anterior continua valendo. O dono ajusta e reenvia.
   - **Não conseguiu terminar por falha nossa** (LLM fora do ar, custo acima do teto, erro) → o sistema tenta mais uma vez. Falhou de novo: a versão fica **"em análise pela equipe"** e a equipe roda o teste pelo comando. Essa falha não conta no limite do dono.
5. **Limite:** no máximo **3 testes por loja por dia**. No quarto envio do dia, a tela recusa: "Você já enviou 3 perfis hoje. Pode reenviar amanhã." O perfil anterior continua valendo.
6. **Refazer**: o formulário abre **preenchido com o perfil atual**; o dono muda o que quiser e envia uma versão nova.
7. Com o rapport desligado, os casos do roteiro "cliente formal" e "cliente em gíria" conferem que a IA **manteve o tom da loja**.
8. A página continua mostrando a situação, as respostas e o **texto exato** que a IA recebe.
9. A equipe continua com o comando de hoje para recusar um perfil já aprovado (com motivo) ou aprovar à força um que reprovou.

## Regras de negócio (com exemplos)
"Tom do cliente" é a classificação que o sistema já faz hoje (formal, neutro, informal, gíria), com a mesma regra de troca entre mensagens.

### Tom e emoji
| Situação | Resultado esperado |
|---|---|
| Loja sem perfil aprovado (ou perfil desativado) | A IA atende exatamente como hoje (rapport ligado, padrão da Power) |
| Rapport ligado, loja "descontraída, poucos emojis", cliente: "oi, quero um iphone 13" (neutro) | A IA fala descontraída e pode usar no máximo um emoji por mensagem |
| Rapport ligado, loja "formal", cliente: "fala mano, tem iphone 13?" (gíria) | A IA espelha o cliente (gíria, sem palavrão) e pode chamá-lo de "mano" de vez em quando, como hoje |
| Rapport ligado, loja "descontraída", cliente: "Boa tarde, gostaria de saber o preço do iPhone 13." (formal) | A IA fala formal, sem gíria nem emoji |
| Rapport ligado, cliente começa neutro e depois escreve em gíria | Da mensagem em gíria em diante, a IA espelha a gíria |
| Rapport ligado, loja "bastante emoji", cliente informal que não usa emoji | Nenhum emoji (o cliente manda) |
| Rapport ligado, loja "bastante emoji", cliente neutro que não usa emoji | Emoji à vontade, ligado ao que a frase diz (a loja manda) |
| Qualquer rapport, loja "emoji: nenhum", cliente manda 😍🔥 | Nenhum emoji sai; o código apaga se a IA escrever um |
| Rapport desligado, loja "descontraída", cliente formal | A IA fala descontraída |
| Rapport desligado, cliente: "pode me chamar de senhor" | A IA trata por "senhor" (pedido explícito sempre vale) |
| Rapport desligado, cliente: "fala irmão, tem iphone?" | A IA não chama o cliente de "irmão" nem de outro apelido |
| Rapport desligado, loja "poucos emojis", cliente que não usa emoji | No máximo um emoji por mensagem |
| Rapport desligado, loja "formal", cliente em gíria | A IA fala formal |
| Qualquer rapport, cliente percebido como "cauteloso" | A IA dá mais informação e passa segurança, como hoje (é o método, não o tom) |
| Qualquer rapport | Ritmo, diferenciais, cumprimentos, despedidas e frases típicas da loja continuam valendo. Expressões e gírias da loja só quando combinarem com o tom da resposta |
| Rapport ligado e loja com cumprimento "E aí, beleza?", cliente formal | A IA cumprimenta formal (o exemplo é inspiração, não texto obrigatório) |
| O elogio do aparelho, a frase de apresentação e a frase do preço (textos que o sistema já monta mais curtos e soltos para cliente informal ou de gíria) | Seguem o mesmo tom que a IA está usando naquela resposta (o da loja ou o do cliente, conforme a regra acima) |

### Formulário e aprovação
| Situação | Resultado esperado |
|---|---|
| Dono escreve a frase típica "Fica 4.500 no pix" | A tela recusa: "Sem valores, números ou promoções nas frases" |
| Dono escreve uma expressão com palavrão | A tela recusa: "Sem palavrões ou termos ofensivos" |
| Dono deixa os campos 6, 7 e 8 em branco | Válido; o perfil segue sem esses exemplos |
| Envio válido | Versão "testando seu perfil"; o teste real começa sozinho |
| Teste passa nos 14 casos (ou só falha em caso que já falhava sem o perfil) | Aprovado na hora; vale na próxima mensagem |
| Teste: o caso "desconto em degraus" passa sem o perfil e falha duas vezes com ele | Recusado automaticamente; a página explica em linguagem simples o que quebrou |
| Teste não termina (LLM fora do ar) | Tenta mais uma vez; falhou de novo → "em análise pela equipe"; não conta no limite |
| Quarto envio da loja no mesmo dia | A tela recusa o envio e explica o limite; nada é criado |
| Dono reenvia enquanto o teste anterior roda | A versão nova substitui a anterior, cujo resultado é descartado; os dois envios contam no limite |
| Equipe recusa pelo comando um perfil já aprovado | O perfil deixa de valer, o dono vê "recusado" e o motivo, e volta a valer o aprovado anterior ou o padrão |

## Casos de borda
- Versões antigas (só dados de teste, nenhuma loja real): a "em leitura" ou "com falha na leitura" vira **substituída**; as outras mantêm o que tinham, com o cumprimento e a despedida lidos virando o primeiro exemplo de cada campo, e o rapport **ligado**. As "em revisão" continuam esperando a equipe (não são testadas sozinhas).
- Conversa em andamento quando o perfil novo é aprovado → vale a partir da próxima mensagem do cliente; o tom do cliente já percebido continua guardado e só é usado se o rapport estiver ligado.
- O dono desativa o perfil → volta o padrão da Power, com rapport, na próxima mensagem.
- Texto repetido entre campos ou dentro do mesmo campo → entra uma vez só.
- O dono tenta mandar mais exemplos do que o limite → a tela não deixa adicionar; a API recusa.
- O servidor reinicia no meio de um teste → a versão não pode ficar "testando" para sempre: o sistema retoma ou trata como falha nossa (tenta de novo uma vez; depois, equipe).
- Vários donos enviando ao mesmo tempo → os testes rodam em fila e não atrasam as conversas reais dos clientes.
- Loja ainda não liberada ou suspensa → pode enviar e testar o perfil normalmente (como hoje); o perfil vale no Simulador.

## Fora do escopo
- Follow-up automático e aviso do vigia: continuam como hoje (tom da loja e o "emoji: nenhum").
- Mudar a forma como o sistema percebe o tom do cliente.
- O dono editar o texto que a IA recebe.
- Ler conversas em qualquer formato (texto exportado ou prints).
- Aviso ativo (e-mail, WhatsApp) para a equipe quando um perfil cai em "em análise"; a equipe consulta pelo comando.
- Aviso ativo ao dono quando o teste termina; ele vê na página.
- Métricas por versão de perfil.
- O campo legado "Tom de voz" das lojas sem perfil.

## Critérios de aceite
- [ ] **Dado** uma loja sem perfil aprovado (ou com o perfil desativado), **quando** o cliente conversa, **então** o que a IA recebe é idêntico ao de hoje.
- [ ] **Dado** rapport ligado e loja "descontraída, poucos emojis", **quando** um cliente neutro escreve, **então** a instrução de estilo do turno é a da loja (descontraída, no máximo um emoji), e não "cordial e direto, sem gíria. Não use emoji.".
- [ ] **Dado** rapport ligado, **quando** o cliente escreve formal, informal ou em gíria, **então** a instrução de estilo do turno é a do cliente, como hoje (tom, emoji e apelido).
- [ ] **Dado** rapport desligado, **quando** o cliente escreve formal ou em gíria, **então** a instrução de estilo é a da loja e nenhum apelido do cliente é usado.
- [ ] **Dado** rapport desligado e o cliente pedindo "me chame de senhor", **quando** a IA responde, **então** a instrução manda tratá-lo por "senhor".
- [ ] **Dado** "emoji: nenhum", **quando** a IA escreve um emoji (rapport ligado ou desligado), **então** o emoji é removido antes do envio.
- [ ] **Dado** qualquer combinação, **quando** a IA responde, **então** ela recebe **uma única** instrução de tom e emoji por turno, sem duas instruções que se contradizem.
- [ ] **Dado** rapport desligado e loja "formal", **quando** o cliente em gíria escolhe um aparelho, **então** o elogio, a apresentação e a frase do preço saem na versão formal.
- [ ] **Dado** o formulário, **quando** o dono escreve até 3 cumprimentos, 3 despedidas e 5 frases típicas e envia, **então** nasce uma versão "testando seu perfil" e a página mostra esses textos no texto exato que a IA receberá.
- [ ] **Dado** um texto com "R$", dígito, palavra de promoção ou palavrão, **quando** o dono envia, **então** a API recusa com a mensagem no campo certo e nada é criado.
- [ ] **Dado** um perfil aprovado, **quando** o dono clica em refazer, **então** o formulário abre preenchido com as respostas desse perfil.
- [ ] **Dado** a página e a aba do onboarding, **quando** o dono as abre, **então** não existe mais envio de conversas, consentimento nem escolha de participante.
- [ ] **Dado** um envio válido, **quando** o teste automático passa, **então** a versão fica "aprovado" sem nenhum comando da equipe, e a próxima mensagem do cliente já usa o perfil.
- [ ] **Dado** um envio válido, **quando** um caso que passa sem o perfil quebra com ele, **então** a versão fica "recusado", a página mostra o motivo em linguagem simples e o aprovado anterior continua valendo.
- [ ] **Dado** um teste que não termina por falha nossa, **quando** a segunda tentativa também falha, **então** a versão fica "em análise pela equipe", aparece no `--listar` do comando e não conta no limite do dono.
- [ ] **Dado** 3 envios da loja no mesmo dia, **quando** o dono tenta o quarto, **então** a API recusa com a mensagem do limite e nenhum teste é disparado.
- [ ] **Dado** o teste automático, **quando** ele roda, **então** nunca gasta mais de US$ 0,50 (para antes de passar do teto) e o custo fica gravado na versão.
- [ ] **Dado** um perfil com rapport desligado, **quando** o teste roda, **então** os casos "cliente formal" e "cliente em gíria" conferem que a IA manteve o tom da loja.
- [ ] **Dado** o CI, **quando** roda o roteiro da Power em modo fake, **então** ele roda também com um perfil de rapport desligado, e os testes do teste automático usam só LLM falsa.

## Questões em aberto
- Limites de tamanho dos textos novos. Suposição: cumprimento e despedida até 80 caracteres; frase típica até 140 (os mesmos limites que a leitura das conversas usava).
- Rapport ligado + cliente neutro + loja "bastante emoji": emoji à vontade mesmo que o cliente nunca use. Suposição: sim, é a regra do dono (neutro → vale a loja).
- O "dia" do limite. Suposição: dia do calendário no horário de Brasília.
- Quais modelos o teste automático usa. Suposição: os mesmos do `--testar` de hoje (o modelo de produção para a IA; os modelos configurados para o cliente simulado e o juiz), e o teste não começa se a estimativa passar do teto (vira "falha nossa").
- Como a equipe fica sabendo de um perfil "em análise". Suposição: pelo `--listar` do comando e por uma linha de aviso no log; sem notificação ativa.

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-04 | Rascunho inicial |
| 2026-12-04 | Aprovação automática pelo teste real (sem revisão humana quando passa), recusa automática com motivo, limite de 3 testes por loja por dia, filtro de palavrões, falha nossa → nova tentativa e depois equipe |
| 2026-12-04 | Aprovado pelo dono |
| 2026-12-04 | Implementado no M19 (#194–#200) |
