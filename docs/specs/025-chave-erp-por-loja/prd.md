# PRD 025 — Chave do Mercado Phone por loja

- **Status:** aprovado em 2026-12-11
- **Tech-spec:** [tech-spec.md](tech-spec.md)
- **Milestone / issue:** M36 — Chave do Mercado Phone por loja (#419 a #423)

## Pedido original
> Chave do Mercado Phone por loja: cada cliente novo tem a própria conta no Mercado Phone e cria em platform.mercadophone.tech/account uma chave (somente leitura, escopada às lojas dele) com link MCP (?key=mpl_...; ou mpk_ no header X-API-Key). Hoje a chave é uma só no .env (MERCADOPHONE_API_KEY) e o cliente HTTP é singleton (backend/app/infra/mercadophone.py). Queremos: chave por loja guardada criptografada no banco (só escrita no painel, mostra "configurada"), dono cola o link no painel em Ajustes > Conexão com o ERP durante a call; Testar conexão lista as unidades da chave e a unidade vira seleção; um cliente por loja em sincronização, conferência ao vivo, importação de vendedores e handoff; loja sem chave própria cai na do .env (Power continua igual); chave revogada/inválida vira aviso claro mantendo o estoque. Conferir na spec mpl_ (query key) vs mpk_ (header X-API-Key).
>
> (dono, 2026-12-11, entrevista) O campo aceita o link MCP ou a chave. **Toda loja passa a ter chave própria, inclusive a Power**: a chave sai do `.env`, e um comando de uma vez só copia a chave atual para as lojas que já têm conexão. O dono e o admin geral podem colar ou trocar a chave. A conexão continua em Ajustes, fora do onboarding. Com a chave recusada, o painel avisa e a sincronização continua tentando. O smoke do terminal passa a usar a chave da loja, por `--email`.

## Problema
Cada cliente novo tem a **própria conta** no Mercado Phone. Hoje o servidor guarda **uma chave só** (`MERCADOPHONE_API_KEY` no `.env`), e todas as lojas usam essa chave; o que muda entre elas é a **unidade do ERP**. Essa chave é da conta da Power, então ela não enxerga as unidades de outra empresa. Resultado: não dá para ligar o estoque de nenhum cliente novo sem derrubar o ERP da Power.

No Mercado Phone, quem gera a chave é o próprio cliente, em platform.mercadophone.tech/account → **Nova chave**:
- ele escolhe **quais lojas** a chave enxerga e se ela é **Somente leitura** ou **Leitura e escrita**;
- a chave (`mpk_...`) aparece uma vez só;
- cada chave tem um **link MCP** (`.../mcp/platform/?key=mpl_...`) que fica listado no /account;
- não existe acesso de parceiro: para ler a conta de uma empresa, só com uma chave criada por ela.

## Objetivo
Na call de onboarding, o cliente gera a chave dele, cola no nosso painel, escolhe a loja numa lista e o estoque sincroniza. Cada loja fala com o Mercado Phone com a **própria chave**, e nenhuma chave aparece de volta na tela, no log ou no terminal.

## Quem usa
- **Dono da loja**: gera a chave no Mercado Phone e cola no painel, durante a call.
- **Admin geral** (equipe): pode colar ou trocar a chave pela loja e diagnosticar pelo terminal.
- Indiretamente o **cliente final**: a IA passa a conhecer o estoque real da loja.

## Como deve funcionar
1. **Na call**, o dono entra em platform.mercadophone.tech/account com a conta dele, clica em **Nova chave**, marca a loja que vamos atender e escolhe **Somente leitura**. Depois copia o **link MCP** (ou a chave).
2. No nosso painel, em **Ajustes → Conexão com o ERP**, ele cola o link ou a chave no campo **Chave do Mercado Phone** e salva. O campo não mostra a chave de volta: só "Chave configurada", com o botão **Trocar chave**.
3. **Testar conexão** mostra as lojas que a chave enxerga, pelo nome. A **Unidade do ERP** vira uma **lista para escolher**, sem digitar número. Se a chave enxerga uma loja só, ela já vem escolhida.
4. Depois disso: **Sincronizar agora**, ligar a sincronização automática e **Importar do ERP** nos vendedores, como hoje.
5. Sincronização, conferência ao vivo do aparelho na conversa, importação de vendedores e o orçamento do handoff usam **a chave da própria loja**.
6. **Loja sem chave** fica com o ERP desligado. O painel mostra "Cole a chave do Mercado Phone para conectar"; a IA atende com o estoque que já está salvo, como hoje quando o ERP está fora.
7. **Chave recusada** (revogada no Mercado Phone, colada errada): o estoque salvo continua valendo e o painel mostra "O Mercado Phone recusou a chave. Gere uma nova e cole aqui". A sincronização automática continua tentando e volta sozinha quando a chave for trocada.
8. **Power, no deploy:** um comando de uma vez só, rodado na VPS, grava a chave atual do `.env` em cada loja que já tem conexão com o ERP. Depois a equipe apaga a linha do `.env`. A Power não fica nenhum minuto sem ERP.
9. **Terminal:** o teste só de leitura (`mercadophone_smoke.py`) passa a receber `--email` do dono e usa a chave salva daquela loja, sem imprimi-la.

## Regras de negócio (com exemplos)
| Situação | Resultado esperado |
|---|---|
| Dono cola `https://platform.mercadophone.tech/mcp/platform/?key=mpl_abc123` | Aceita; o sistema guarda o token do link |
| Dono cola `mpk_abc123` | Aceita; o sistema guarda a chave |
| Dono cola `mpl_abc123` sozinho (só o token, sem o link) | Aceita, como o token do link |
| Dono cola um texto qualquer (`minha senha`, link de outro site, vazio) | Recusa com "Cole o link MCP ou a chave que o Mercado Phone mostrou" e não grava nada |
| Dono cola com espaço ou quebra de linha no começo ou no fim | Aceita, sem os espaços |
| Abrir Ajustes de loja com chave salva | Mostra "Chave configurada" e nunca a chave, nem parte dela |
| Testar conexão, chave enxerga "Loja Centro" (1252) e "Loja Shopping" (1300) | Lista as duas pelo nome; o dono escolhe uma e salva |
| Testar conexão, chave enxerga só "Loja Centro" | Já vem escolhida |
| Duas lojas nossas com contas diferentes do Mercado Phone sincronizam no mesmo minuto | Cada uma lê o estoque da própria conta; uma não vê o estoque da outra |
| Chave revogada no Mercado Phone, sincronização automática roda | Estoque mantido; painel com "O Mercado Phone recusou a chave…"; tenta de novo na próxima rodada |
| Dono troca a chave revogada por uma nova | A próxima sincronização volta a funcionar sem reiniciar nada |
| Loja sem chave, cliente pergunta por um aparelho | A IA responde com o estoque salvo (conferência ao vivo "não conferida", como hoje com o ERP fora) |
| Comando de transição na VPS com a chave no `.env` e 2 lojas da Power com conexão salva | As 2 lojas ficam com a chave própria; rodar de novo não muda nada; loja que já tem chave própria não é sobrescrita |
| Admin geral abre Ajustes de uma loja e troca a chave | Pode (como o resto da conexão do ERP) |
| `mercadophone_smoke.py --email dono@loja.com` | Lista as unidades e lê o estoque com a chave daquela loja, sem imprimir a chave |

## Casos de borda
- Mercado Phone fora do ar ao testar → "Não foi possível falar com o Mercado Phone agora". A chave **continua salva** (salvar não depende de testar).
- Chave que não enxerga nenhuma loja → "Essa chave não tem nenhuma loja liberada. No Mercado Phone, marque a loja ao criar a chave".
- Unidade salva que sumiu da chave (o cliente gerou outra chave para outra loja) → Testar conexão avisa "A loja escolhida não está nesta chave" e pede para escolher de novo. O estoque salvo continua.
- Chave somente leitura com "Exportar handoff para o ERP" ligado → o orçamento falha com erro tipado (o Mercado Phone responde 403), o handoff acontece normalmente e o painel mostra "A chave é só de leitura: o orçamento não foi criado no ERP".
- Chave mestra de criptografia ausente no servidor → salvar a chave é recusado ("O servidor não está pronto para guardar chaves; fale com a equipe"), o ERP de todas as lojas fica desligado e o log registra o erro. Nunca grava chave sem proteção. (A API sobe normalmente, para não quebrar o ambiente de desenvolvimento sem `.env`.)
- Chave mestra trocada ou banco restaurado com outra chave mestra → a chave da loja não abre; conta como "chave recusada" e o painel pede para colar de novo.
- Dono apaga a chave (botão "Remover chave") → volta a "Cole a chave do Mercado Phone"; estoque salvo continua.

## Fora do escopo
- Passo do Mercado Phone dentro do onboarding (fica em Ajustes).
- Mais de um ERP (só Mercado Phone).
- Gerar a chave no Mercado Phone por nós (não existe acesso de parceiro).
- Uma chave cobrindo várias lojas nossas com ligação automática entre elas: cada loja nossa cola a sua (pode ser a mesma chave em duas lojas, e cada uma escolhe a sua unidade).
- Avisar o dono por e-mail ou WhatsApp quando a chave for recusada (só o aviso no painel).
- Validar a escrita no ERP real (continua pendente; `exportar_handoff` segue desligado por padrão).
- Rotação automática da chave mestra.

## Critérios de aceite
- [ ] **Dado** uma loja sem chave **quando** o dono cola o link MCP e salva **então** Ajustes mostra "Chave configurada" e a resposta da API nunca traz a chave.
- [ ] **Dado** o campo da chave **quando** o dono cola `mpk_...`, `mpl_...` ou o link com `?key=mpl_...` **então** os três são aceitos; um texto qualquer é recusado sem gravar.
- [ ] **Dado** uma chave salva **quando** o banco é lido direto **então** a chave está criptografada (o texto colado não aparece na coluna).
- [ ] **Dado** uma chave que enxerga duas lojas **quando** o dono clica em Testar conexão **então** as duas aparecem pelo nome e a unidade é escolhida numa lista.
- [ ] **Dado** duas lojas com chaves diferentes **quando** a sincronização automática roda **então** cada uma chama o Mercado Phone com a própria chave.
- [ ] **Dado** uma chave revogada **quando** a sincronização roda **então** o estoque é mantido, o painel mostra o aviso de chave recusada e a rodada seguinte tenta de novo.
- [ ] **Dado** a chave trocada no painel **quando** a próxima sincronização roda **então** usa a chave nova, sem reiniciar API nem worker.
- [ ] **Dado** uma loja sem chave **quando** o cliente pergunta por um aparelho **então** a IA responde com o estoque salvo e nada quebra.
- [ ] **Dado** a conferência ao vivo, a importação de vendedores e o orçamento do handoff **quando** rodam **então** usam a chave da loja da conversa.
- [ ] **Dado** o `.env` com a chave antiga e lojas com conexão salva **quando** a equipe roda o comando de transição **então** cada uma dessas lojas fica com a chave própria; rodar de novo não muda nada; loja com chave própria não é sobrescrita.
- [ ] **Dado** a chave fora do `.env` **quando** API e worker sobem **então** nada depende de `MERCADOPHONE_API_KEY` (só do comando de transição).
- [ ] **Dado** `mercadophone_smoke.py --email dono@loja.com` **quando** roda **então** usa a chave daquela loja e a saída não contém a chave.
- [ ] **Dado** o admin geral **quando** troca a chave de uma loja **então** consegue; outro dono de loja não consegue (404/403 como as demais rotas).
- [ ] **Dado** qualquer erro do Mercado Phone **quando** é registrado no log ou devolvido ao painel **então** a chave aparece mascarada.

## Questões em aberto
- O formato exato da resposta do Mercado Phone ao listar lojas da chave (nome em `name`?) — suposição adotada: `stores[].system_unit_id` e `stores[].name`, como no exemplo da documentação; sem nome, mostra "Unidade <id>".
- A chave `mpk_` funciona no MCP pelo header `X-API-Key` (documentado) — suposição adotada: sim; o token `mpl_` vai na query `key`, como hoje.
- Qual é o prefixo da chave que está hoje no `.env` — suposição adotada: o comando de transição usa o mesmo reconhecimento de formato do painel; se não reconhecer, para e avisa sem gravar.

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-11 | Rascunho inicial |
| 2026-12-11 | Implementada no M36 (#419–#423) |
