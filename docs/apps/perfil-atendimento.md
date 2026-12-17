# Perfil de atendimento da loja ("Como sua IA atende")

> Código: `backend/app/domain/{perfil_atendimento,estilo,palavroes}.py`, `backend/app/application/perfil_atendimento/`, `backend/app/adapters/inbound/http/{perfil_atendimento,schemas_perfil_atendimento}.py`, `backend/app/adapters/outbound/db/perfil_atendimento.py`, `backend/app/infra/perfil_atendimento.py`, `backend/scripts/perfil_atendimento.py`. O bloco "Voz da loja" no prompt e a linha de estilo do turno estão em `backend/app/application/agente/` (ver [agente.md](agente.md)). As telas vivem em `frontend/src/features/perfil-atendimento/`, `frontend/src/app/configuracoes/atendimento/`, na aba `atendimento` do onboarding e no diálogo "Derrubar perfil" da tela Lojas (ver [frontend.md](frontend.md) e [../painel.md](../painel.md)).

## Visão geral (para quem não é técnico)

Toda loja atende com o **método de vendas da Power** (os passos, as regras de preço, troca e parcelas). O perfil de atendimento deixa a loja dar **a própria voz** a esse método: se a equipe é formal ou descontraída, se usa emoji, se vai direto ao ponto ou pergunta mais antes de mostrar aparelhos, que diferenciais tem (garantia própria, entrega no mesmo dia...), que expressões repete ("bora", "show de bola"), como **cumprimenta e se despede**, frases típicas e se a IA deve **se adaptar ao jeito de cada cliente** (o "rapport").

Analogia: o método da Power é o **roteiro do vendedor**; o perfil é o **sotaque e o uniforme**. Troca o jeito de falar, nunca o roteiro: preço, troca, parcelas e desconto continuam sendo do código. O **rapport** é a regra de "quem acompanha quem": ligado, a IA fala como a loja com um cliente neutro, mas acompanha o cliente que escreve formal, informal ou com gíria; desligado, a IA fala **sempre** no tom da loja (só o tratamento que o cliente pediu, como "senhor", vale).

Como funciona, do ponto de vista do dono e da equipe (desde a spec 045 o perfil **vale na hora, sem teste**; o teste automático que existia desde o M19 saiu):

1. O dono (em **Configurações > Como sua IA atende**, ou na aba opcional **Atendimento** do onboarding) responde **9 perguntas**: tom, emoji, ritmo, diferenciais, expressões, cumprimentos, despedidas, frases típicas e rapport. Quem refaz abre o formulário **preenchido com o perfil em uso**.
2. Para enviar, o dono precisa **marcar o aceite**: "Entendo que as frases e expressões que escrevi serão usadas pela IA com os meus clientes como estão, e que elas são responsabilidade da loja." Sem a marcação o botão fica travado (e a API devolve 422).
3. Ao enviar, a versão **vale na próxima mensagem da loja**. A versão anterior vira "substituída". O sistema guarda **quem enviou, quando e o texto do aceite**: é a prova, se um dia uma frase do perfil aparecer numa resposta ruim da IA.
4. Cada mensagem que a IA manda (resposta, avisos, follow-up, retorno) guarda **qual versão do perfil valia** naquele momento. A equipe pega o id da mensagem e vê, pelo comando, o formulário e o aceite daquela versão.
5. A equipe **não aprova nada**. Só pode **derrubar** a versão em uso (tela **Lojas** do admin, botão "Derrubar perfil", ou `scripts/perfil_atendimento.py --recusar`), sempre com motivo: a versão fica "recusada", volta a anterior (ou o padrão da Power, se não houver) e o dono vê o motivo na tela dele.
6. O dono pode **desativar** (volta ao padrão da Power) e **reativar**. Não há limite de envios por dia.

O que o código garante (e a LLM não decide): frase ou expressão com número, valor, promoção ou **palavrão** nunca entra (o filtro roda no envio, antes de gravar); "nenhum emoji" é um "nunca" **aplicado pelo código** em toda mensagem que sai ao cliente (resposta da IA, avisos e mensagens prontas, vigia e follow-up); o tom, o emoji e o apelido de **cada resposta** são decididos por uma função do domínio (`estilo_do_turno`) e a LLM só recebe a linha pronta; a LLM nunca escreve o texto do prompt (o bloco é montado pelo código, com frases fixas por valor de escolha).

## Responsabilidades

- Guardar **versões** do perfil por loja (numeradas, com situação, quem enviou e o aceite) e o liga/desliga (`lojas.perfil_atendimento_ativo`).
- Validar o formulário (limites, número, valor, promoção, palavrão) e exigir o aceite (domínio puro).
- Publicar a versão na hora, com a loja travada contra envios simultâneos (a anterior aprovada vira `substituido`).
- Servir o perfil **vigente** (última versão aprovada, se ativo) ao agente a cada turno, **junto com o id da versão** (`PerfilAtendimento.versao_id`).
- Derrubar a versão em uso a pedido da equipe (com motivo), restaurando a anterior.
- Responder "que versão valia nesta mensagem?" (`mensagens.perfil_versao_id`).
- Decidir o **estilo do turno** (tom, emoji, apelido) a partir do tom do cliente e do perfil (`domain/estilo.py`; ver [agente.md](agente.md)).
- Expor a API do dono (`/lojas/{id}/perfil-atendimento*`), as rotas do admin (`/admin/lojas/{id}/perfil*`) e o comando da equipe (ver, derrubar, provar a mensagem).
- Alimentar a aba opcional `atendimento` do onboarding ([onboarding.md](onboarding.md)).
- **Não** faz: testar o perfil com a LLM (saiu na spec 045), mudar preço, troca, parcelas, desconto, etapa do kanban ou as ferramentas do agente; editar o perfil campo a campo (o dono refaz o formulário); ler conversas do WhatsApp (saiu no M19); aprovar versão pela equipe; limitar envios por dia; notificar o dono quando a equipe derruba (ele vê na tela).

## Arquivos (tabela: arquivo → papel)

| Arquivo | Papel |
|---|---|
| `backend/app/domain/perfil_atendimento.py` | Enums (`TomPartida`, `UsoEmoji`, `Ritmo`, `Diferencial`, `SituacaoPerfil` com `aprovado`, `recusado`, `substituido`), `RespostasAtendimento` (com `cumprimentos`, `despedidas`, `frases`, `rapport`), `PerfilAtendimento` (`respostas` + `versao_id`), `VersaoPerfil` (com `aprovado_em`, `enviado_por`, `aceite_em`, `aceite_texto`, `enviado_por_email` só leitura), `NovaVersao` (nasce `aprovado`); `TEXTO_ACEITE`, `AceiteAusente`, `exigir_aceite`; filtros (`frase_aceitavel`, `expressao_aceitavel`), `validar_respostas`, `sem_repetidos`; transições (`recusar`, `substituir`), `perfil_vigente`, `anterior_a_restaurar`; `TransicaoPerfilInvalida` |
| `backend/app/domain/estilo.py` | Estilo do turno: `estilo_do_turno`, `linha_de_estilo`, `EstiloLoja`, `EstiloTurno`, `FonteEstilo`, `PoliticaEmoji`, `TOM_DA_LOJA`, `FRASE_TOM`, `FRASE_EMOJI` (ver [dominio.md](dominio.md)) |
| `backend/app/domain/palavroes.py` | `PALAVROES` (lista fixa, ~80 termos normalizados) e `tem_palavrao(texto)`: casa por palavra inteira (`cuscuz` passa, `cu` não); "rola" e "pau" ficam de fora de propósito |
| `backend/app/application/perfil_atendimento/portas.py` | Portas (`Protocol`): `RepositorioPerfis` (`travar_loja`, `criar_versao`, `obter`, `versoes`, `salvar`, `em_uso`, `da_mensagem`, `definir_ativo`, `ativo`) e `LeitorPerfilAtivo`; `MensagemNaoEncontrada` |
| `backend/app/application/perfil_atendimento/casos_de_uso.py` | `CasosPerfilDono` (`estado`, `enviar_versao(loja_id, respostas, aceite, enviado_por)`, `ativar`, `desativar`) e `CasosPerfilEquipe` (`estado`, `listar_em_uso`, `ver(loja_id, numero=None)`, `derrubar(loja_id, motivo)`, `versao_da_mensagem`); `EstadoPerfil` (`ativo`, `vigente`, `recusada`); `SemPerfilEmUso` |
| `backend/app/application/perfil_atendimento/memoria.py` | `RepositorioPerfisEmMemoria` (com `registrar_mensagem(mensagem_id, versao_id)` para simular `perfil_versao_id`) e `LeitorPerfilAtivoEmMemoria`, para testes sem IO |
| `backend/app/adapters/inbound/http/perfil_atendimento.py` | Router `/lojas/{loja_id}/perfil-atendimento` (4 rotas; envio em **JSON**, com o aceite; `enviado_por` = usuário logado) |
| `backend/app/adapters/inbound/http/schemas_perfil_atendimento.py` | `RespostasAtendimentoSchema`, `NovaVersaoPerfilSchema` (formulário + `aceite`), `VersaoPerfilSchema` (inclui `texto_prompt`, `aprovado_em`, `enviado_por_email`, `aceite_em`, `aceite_texto`), `EstadoPerfilSchema` (`ativo`, `vigente`, `recusada`, `texto_aceite`); enum `SituacaoPerfil` **próprio da API** (as 3 situações) |
| `backend/app/adapters/inbound/http/admin_operacao.py` | `GET /admin/lojas/{id}/perfil` (versão em uso) e `POST /admin/lojas/{id}/perfil/recusar` (derrubar), usados pela tela Lojas; `GET /admin/lojas` traz `perfil_em_uso` (em `admin.py`) |
| `backend/app/adapters/outbound/db/perfil_atendimento.py` | `RepositorioPerfisSql` (`travar_loja`, `em_uso` com `DISTINCT ON`, `da_mensagem`; `obter`/`versoes` com `populate_existing` e `LEFT JOIN usuarios` para o e-mail de quem enviou), `LeitorPerfilAtivoSql` (sessão aberta), `LeitorPerfilAtivoPorFabrica` (sessão curta por chamada), conversões JSON (`respostas_para_json`, `respostas_de_json`) |
| `backend/app/infra/perfil_atendimento.py` | Só `ConsultaPerfilSql` (onboarding: "a loja tem alguma versão?"). Saíram `FilaTesteArq`, `FilaTesteAposCommit`, os executores do teste e a varredura |
| `backend/app/infra/{composicao,dependencias}.py`, `backend/app/infra/ganchos/{vigia,retorno_ia}.py` | `LeitorPerfilAtivoPorFabrica` injetado no `ProcessarConversa`, no `Vigia`, no `EnviarFollowups`/`RedatorFollowupLLM` e no `RetornarIA`; `get_casos_perfil_dono` (sem fila) |
| `backend/app/application/agente/emoji_saida.py` | `perfil_proibe_emoji`, `sem_emoji_se_proibido` e `ler_voz`: o "nunca emoji" para os textos que não passam pelo gancho `validacao_saida` (ver [agente.md](agente.md)) |
| `backend/app/application/{canal,vigia,followup,retorno_ia}.py`, `backend/app/application/agente/processar_conversa.py` | `MensagemSaida.perfil_versao_id`: quem monta a saída da IA preenche com `voz.versao_id` |
| `backend/app/adapters/outbound/db/{processamento,repositorios}.py` | `registrar_saida` e `MensagemRepositorio.salvar` gravam `mensagens.perfil_versao_id` |
| `backend/scripts/perfil_atendimento.py` | CLI da equipe (`--ver`, `--recusar`, `--mensagem`): consulta e prova, nada pago |
| `backend/migrations/versions/0012_perfil_atendimento.py`, `0013_perfil_formulario.py`, `0030_perfil_sem_teste.py` | `lojas.perfil_atendimento_ativo` e `perfis_atendimento` (0012); formulário e fim da leitura de conversas (0013); fim do teste, aceite, `enviado_por` e `mensagens.perfil_versao_id` (0030). Ver [../database.md](../database.md) |

## Entidades e dados (resumo + link para ../database.md)

- **`perfis_atendimento`**: uma linha por **versão** (`numero` 1, 2... por loja). Guarda `respostas` (JSONB, o formulário inteiro), `motivo_recusa`, `criado_em`, `decidido_em`, `aprovado_em` e, desde a 0030, `enviado_por` (FK `usuarios`, `SET NULL`), `aceite_em` e `aceite_texto`. A coluna `teste` (jsonb) ficou como histórico, sem uso. As colunas `tentativas_teste` e `conta_no_limite` ficam sem uso desde a 0030 (só aditiva, para o rollback do CD); `voz`, `conversas` e `divergencias` saíram na 0013.
- **`mensagens.perfil_versao_id`** (FK `perfis_atendimento`, `SET NULL`, sem índice): a versão que valia na resposta da IA. `NULL` = sem perfil, mensagem do cliente ou do vendedor, ou mensagem anterior à 0030.
- **`lojas.perfil_atendimento_ativo`** (boolean, padrão `true`): o liga/desliga do dono. Lojas antigas ficam ligadas e **sem versão** = padrão da Power, então o prompt não muda para elas.
- Detalhes de campos, índices e as migrations em [../database.md](../database.md) (seções 3.1, 3.19 e 5).

### Valores das perguntas (formulário)

| Campo | Tipo | Valores / limites |
|---|---|---|
| `tom` | uma | `formal`, `neutro`, `descontraido` (o tom **da loja**; com rapport o cliente que escreve diferente é acompanhado) |
| `emoji` | uma | `nenhum` (o código remove todo emoji), `poucos` (no máximo um por mensagem), `bastante` |
| `ritmo` | uma | `direto`, `consultivo` (uma pergunta a mais sobre o uso do aparelho; a ordem dos passos não muda; desde a spec 050 a pergunta é feita pelo código, uma vez, antes das opções: ver [agente.md](agente.md#voz-da-loja-nas-perguntas-prontas-seminovo-só-quando-escolhido-e-bateria-por-cor-spec-050)) |
| `diferenciais` | várias | `garantia_propria`, `assistencia_propria`, `entrega_mesmo_dia`, `aparelhos_revisados` |
| `diferenciais_extras` | até 3 textos | até 60 caracteres cada; recusa valor, palavra de promoção (`R$`, grátis, desconto, brinde, oferta...) e palavrão (**aceita dígito**, como sempre) |
| `expressoes` | até 5 textos | até 30 caracteres; recusa dígito, valor, promoção e palavrão |
| `cumprimentos` | até 3 textos | até 80 caracteres; recusa dígito, valor, promoção e palavrão |
| `despedidas` | até 3 textos | até 80 caracteres; mesmas recusas |
| `frases` | até 5 textos | até 140 caracteres; mesmas recusas |
| `rapport` | sim/não | padrão `true` (recomendado). `false` = a IA mantém o tom da loja e não usa apelido |

Nos campos novos (`cumprimentos`, `despedidas`, `frases`) o erro de item leva o índice no caminho (`frases.2`) e o de quantidade o nome do campo; texto repetido não é erro (a quantidade máxima conta os itens distintos, normalizados), e `sem_repetidos` o tira antes de gravar: dentro do campo e entre campos fica a primeira ocorrência, na ordem do formulário, então a versão e o prompt nunca trazem o mesmo texto duas vezes nem mais itens que o limite.


### Situações de uma versão

```mermaid
stateDiagram-v2
    [*] --> aprovado: envio do formulario com aceite (vale na hora)
    aprovado --> substituido: nova versao do dono
    aprovado --> recusado: equipe derruba (motivo obrigatorio; volta a anterior)
    substituido --> aprovado: restaurada quando a aprovada em uso e derrubada
```

`substituido` e `recusado` não voltam por ação do dono nem da equipe; `substituido` só volta a `aprovado` quando a versão em uso é derrubada e ela é a candidata (`anterior_a_restaurar`: a `substituido` com `aprovado_em` mais recente; versão que nunca valeu não serve). Só a **aprovada mais recente** vale, e só se `perfil_atendimento_ativo` for `true` (`perfil_vigente`). Recusar mantém o `aprovado_em` da versão. Não há mais `aprovar`: a equipe não reverte uma recusa, o dono reenvia.

A migration 0030 trocou as situações antigas: o domínio não grava mais `em_teste` e `em_revisao` (a CHECK ainda as aceita, só para o rollback do CD) e as pendentes foram promovidas (ver [../database.md](../database.md)).

## Interfaces

### Rotas (todas com `loja_autorizada_admin_altera`: o dono da loja e o admin geral)

| Método e rota | Handler | O que faz | Erros |
|---|---|---|---|
| `GET /lojas/{loja_id}/perfil-atendimento` | `obter_estado` | `EstadoPerfilSchema`: `ativo`, `vigente` (aprovada em uso), `recusada` (a derrubada pela equipe mais nova que a vigente, com `motivo_recusa`) e `texto_aceite` (o `TEXTO_ACEITE`, para a tela). Cada versão traz `numero`, `situacao` (`aprovado`, `recusado`, `substituido`), `respostas` (os 10 campos), `motivo_recusa`, `texto_prompt` (o bloco "Voz da loja" exato que a IA recebe), `criado_em`, `aprovado_em`, `enviado_por_email`, `aceite_em` e `aceite_texto` | 401 sem login; 403 loja de outra conta |
| `POST .../perfil-atendimento/versoes` | `enviar_versao` | **JSON** `NovaVersaoPerfilSchema` (os 10 campos do formulário + `aceite: bool`, padrão `false`). Valida, grava a versão `aprovado` (201, `EstadoPerfilSchema` com ela em `vigente`) e substitui a anterior. `enviado_por` = usuário da sessão | 422 `{"erros": [{"caminho","mensagem"}]}` (valor, dígito, promoção, palavrão, quantidade, tamanho) e, sem o aceite, `{"caminho": "aceite", "mensagem": "Marque o aceite para enviar."}` (vem junto dos erros do formulário); nada é gravado |
| `POST .../perfil-atendimento/ativar` | `ativar` | Liga o perfil da loja (`perfil_atendimento_ativo = true`). Devolve o estado | |
| `POST .../perfil-atendimento/desativar` | `desativar` | Volta ao padrão da Power sem apagar versões. Devolve o estado | |

Pontos do envio: o router comita e **não** há fila, job nem teste: quando a resposta volta, a versão já vale. Não há 429 (o limite diário saiu). O `SituacaoPerfil` do schema é um enum **próprio da API** (só as 3 situações atuais), separado do enum do domínio, para o `openapi.json` não depender do domínio.

### Rotas do admin geral (tela Lojas)

Em `backend/app/adapters/inbound/http/admin_operacao.py` (detalhes e contrato em [onboarding.md](onboarding.md)):

| Método e rota | O que faz | Erros |
|---|---|---|
| `GET /admin/lojas/{id}/perfil` | A versão em uso (`VersaoPerfilSchema`: número, respostas, texto do prompt, quem enviou, aceite) | 404 `sem_perfil_em_uso` (e loja inexistente) |
| `POST /admin/lojas/{id}/perfil/recusar` | Corpo `{motivo}` (1 a 500 caracteres). **Derruba** a versão em uso: `CasosPerfilEquipe.derrubar` a marca `recusado`, restaura a anterior (ou o padrão) e devolve o `EstadoPerfilSchema` | 404 `sem_perfil_em_uso`; 422 sem motivo |

`GET /admin/lojas` ganhou `perfil_em_uso: int | null` (o número da aprovada mais recente da loja, **mesmo com o perfil desligado pela loja**) no lugar do antigo `perfil_em_analise`. Saiu `POST /admin/lojas/{id}/perfil/aprovar`.

### Portas -> adaptadores

| Porta | Adaptador | Observação |
|---|---|---|
| `RepositorioPerfis` | `RepositorioPerfisSql` (e `RepositorioPerfisEmMemoria`) | `travar_loja` faz `SELECT ... FOR UPDATE` na linha da loja até o fim da transação: `criar_versao` o chama para duas criações simultâneas não pegarem o mesmo número; `CasosPerfilDono.enviar_versao` e `CasosPerfilEquipe.derrubar` o chamam **antes** de ler as versões, para que num duplo clique o segundo envio espere o primeiro comitar e o encontre para substituir. `salvar` não reescreve `respostas` nem o aceite (só situação, motivo e datas). `em_uso()` devolve (loja, versão) da aprovada mais recente de cada loja (`DISTINCT ON`). `da_mensagem(id)` lê `mensagens.perfil_versao_id` (levanta `MensagemNaoEncontrada` se a mensagem não existe; `None` se saiu sem perfil). Só faz `flush`: quem comita é o router ou o comando |
| `LeitorPerfilAtivo` | `LeitorPerfilAtivoPorFabrica` (usado no turno: sessão curta, falha no perfil não suja a transação do turno) e `LeitorPerfilAtivoSql` | Lê só a aprovada mais recente e devolve o `PerfilAtendimento` com o `versao_id` |
| `ConsultaPerfilAtendimento` (do onboarding) | `ConsultaPerfilSql` | "A loja tem alguma versão, de qualquer situação?" |

### Comando da equipe (`scripts/perfil_atendimento.py`)

```text
cd backend
uv run python scripts/perfil_atendimento.py --ver --email dono@loja.com [--versao N]
uv run python scripts/perfil_atendimento.py --recusar --email dono@loja.com --motivo "..."
uv run python scripts/perfil_atendimento.py --mensagem <uuid-da-mensagem>
```

Nada é pago (não há LLM). O comando serve para **provar**, diante de uma resposta ruim da IA, que a frase saiu da configuração da loja. Saíram `--listar`, `--testar` e `--aprovar`.

| Ação | O que faz | Saída |
|---|---|---|
| `--ver` | A versão em uso da loja (ou a `--versao N`, também para ver uma antiga ou recusada): loja, dono, se a loja ligou o perfil, situação, enviada em, **enviada por**, em uso desde, **aceite** (data e texto; "sem aceite (versão anterior à regra)" nas antigas), motivo da derrubada, as respostas do formulário e o texto exato que entra no prompt | 0; 1 sem loja, sem perfil em uso ou versão inexistente |
| `--recusar` | **Derruba** a versão em uso (`--motivo` obrigatório): fica `recusado` e volta a anterior, ou o padrão da Power se não houver; imprime para qual das duas voltou | 0; 1 sem perfil em uso; 2 sem motivo |
| `--mensagem <uuid>` | A versão do perfil que valia **naquela mensagem da IA** (`mensagens.perfil_versao_id`), com o formulário e o aceite. Não usa `--email` (a mensagem já diz a loja). Sem versão: diz que saiu sem perfil (ou é anterior ao registro) | 0; 1 mensagem inexistente |

`--email` é obrigatório com `--ver` e `--recusar`; `--versao` só vale com `--ver`; `--motivo` só com `--recusar`; combinação inválida sai com 2. Mesmo padrão do `liberar_loja.py`: roda na VPS com o `.env` do servidor, usa o banco das settings ou `--database-url`.

## Fluxos principais

### Do envio ao uso (dono -> próxima mensagem)

```mermaid
sequenceDiagram
    participant D as Dono (painel)
    participant API as API perfil-atendimento
    participant DOM as dominio (validar, exigir_aceite)
    participant PG as Postgres
    participant AG as Agente (proximo turno)
    D->>API: POST /versoes (JSON do formulario + aceite)
    API->>DOM: validar_respostas e exigir_aceite
    DOM-->>API: erros (422, caminho do campo ou "aceite")
    API->>PG: travar_loja (FOR UPDATE) e ler as versoes anteriores
    API->>PG: nova versao aprovada (enviado_por, aceite_em, aceite_texto); a aprovada anterior vira substituido
    API->>PG: commit
    API-->>D: estado com a versao nova em vigente
    AG->>PG: LeitorPerfilAtivo (aprovada mais recente, se ativo)
    PG-->>AG: PerfilAtendimento(respostas, versao_id)
    AG->>PG: registrar_saida grava mensagens.perfil_versao_id = versao_id
```

### Derrubar a versão em uso (equipe)

```mermaid
sequenceDiagram
    participant E as Equipe (tela Lojas ou comando)
    participant C as CasosPerfilEquipe.derrubar
    participant PG as Postgres
    E->>C: motivo
    C->>PG: travar_loja e ler as versoes
    C-->>E: SemPerfilEmUso (404) se nao ha aprovada; 422 se o motivo esta vazio
    C->>PG: em uso vira recusado (motivo_recusa, decidido_em)
    C->>PG: anterior_a_restaurar volta a aprovado (se houver)
    C-->>E: estado (vigente = a restaurada, ou None = padrao da Power)
```

O dono passa a ver a versão derrubada em `recusada` (com o motivo) enquanto ela for mais nova que a vigente.

### A prova da frase (qual versão valia na mensagem)

A versão gravada em `mensagens.perfil_versao_id` vem do **mesmo** `PerfilAtendimento` que montou o prompt do turno (`voz.versao_id`, lido junto com as respostas numa consulta só), e não de uma consulta nova na hora de gravar: um reenvio do dono no meio do turno não grava a versão errada. As respostas de uma versão são imutáveis, então a versão sempre aponta para o texto que valia.

| Quem monta a saída | Grava a versão? |
|---|---|
| Resposta da IA no turno (`ProcessarConversa._Turno`) e a mensagem de espera da falha da LLM | Sim (`voz.versao_id`; `NULL` se a loja não tem perfil em uso) |
| Aviso do vigia (`Vigia._vigiar`) | Sim |
| Follow-up (`EnviarFollowups._enviar`: texto e áudio) | Sim; o `EnviarFollowups` lê a voz **uma vez** por envio (filtra o texto e dá a versão). O `RedatorFollowupLLM` lê a voz por conta própria (ver pegadinhas) |
| Retorno da IA (`RetornarIA`, frase do `CALADO`) | Sim (`perfis_ativos`, opcional no construtor) |
| Mensagem do vendedor, comandos do cliente, saída de garantia de um turno que falha antes de ler o perfil | Não (`NULL`) |

### Como o perfil chega ao agente

```mermaid
graph TD
    TURNO["ProcessarConversa._Turno (a cada turno)"] -->|"_ler_voz(loja_id)"| LEI["LeitorPerfilAtivoPorFabrica"]
    LEI --> SQL["lojas.perfil_atendimento_ativo + ultima versao aprovada"]
    SQL --> VOZ["PerfilAtendimento ou None"]
    VOZ --> PROMPT["montar_sistema(..., voz=)  bloco 'Voz da loja' no fim do bloco da loja"]
    VOZ --> REG["gancho turno/registro: estilo_do_turno (tom do cliente x perfil)"]
    REG --> LINHA["nota do turno: linha 'Estilo desta resposta' + estado.tom_resposta"]
    LINHA --> TXT2["frase do preco (ferramentas/preco.py) le tom_da_resposta; elogio e apresentacao sao da IA desde o M29"]
    VOZ --> CTX["ContextoTurno.voz"]
    CTX --> SAIDA["validacao_saida: emoji NENHUM -> ContextoSaida.sem_emoji"]
    SAIDA --> TXT["validar_saida remove todo emoji (correcao sem_emoji)"]
    VOZ --> GAR["garantir (invariante), resposta direta e mensagem de espera: sem_emoji_se_proibido"]
    LEI2["LeitorPerfilAtivoPorFabrica (ler_voz)"] --> VIG["Vigia: aviso ao cliente sem emoji"]
    LEI2 --> FUP["Follow-up: instrucao sem emoji, texto da LLM e modelo fixo da loja sem emoji"]
```

- O bloco "Voz da loja" (`bloco_voz`) usa **frases fixas por valor de escolha** (`FRASE_TOM`, `FRASE_EMOJI`, agora em `domain/estilo.py`) e só cita, entre aspas e numa linha, os textos do perfil (diferenciais extras, expressões, cumprimentos, despedidas, frases). Ele informa o **tom da loja** e os **emojis da loja**, manda seguir a linha "Estilo desta resposta" do turno e, sem rapport, diz que a loja não espelha o cliente nem usa apelido. O prompt base (`sistema_base.md`) **não muda**.
- **Estilo do turno (`estilo_do_turno`)** decide, a cada turno, o tom efetivo, a política de emoji e se o apelido do cliente é espelhado:

| Perfil | Tom do cliente | Resultado |
|---|---|---|
| nenhum | nenhum detectado | sem nota (como antes do M19) |
| nenhum | qualquer | o do cliente (igual ao `linha_de_registro` de sempre) |
| com rapport | neutro ou não detectado | o tom e o emoji da loja; apelido espelhado |
| com rapport | formal, informal ou gíria | o do cliente; mas loja com "emoji: nenhum" fica sem emoji |
| sem rapport | qualquer | sempre o tom e o emoji da loja; **sem apelido** (só o tratamento pedido, como "senhor", vale) |

- Com perfil, a linha `Tom de voz:` do `perfil_loja` **sai** do bloco da loja (o perfil a substitui). Sem perfil, o texto é o de sempre.
- O bloco vai no **bloco da loja** (índice 1 de `montar_sistema`), então o prefixo cacheado (índice 0) não muda.
- O tom efetivo fica em `EstadoAtendimento.tom_resposta` (JSON do estado, sem migration; estado antigo cai no `registro_cliente`). Elogio da escolha, frase de apresentação e frase do preço leem `tom_da_resposta(estado)`.
- **Perguntas prontas no tom da loja (spec 050).** O estilo do turno também grava `fonte_estilo` e `emoji_resposta` no estado. Com a fonte `loja` (perfil sem rapport, ou rapport com cliente neutro ou não detectado), as perguntas montadas pelo código (capacidade, condição, cor, data, troca, pagamento e a do uso) saem na versão formal, neutra ou descontraída do tom, e o emoji da pergunta vai no fim **só com "bastante"** (`livre`); com "poucos" ou "nenhum" a pergunta pronta sai sem emoji (a IA cuida do resto). Com a fonte `cliente` (rapport seguindo o cliente) ou sem perfil, o texto é o de sempre. Tabela de textos em `domain/perguntas.py`; ver [dominio.md](dominio.md) (seção 39).
- Falha ao ler o perfil (`_ler_voz`, que delega a `ler_voz` de `emoji_saida.py`) é logada e o turno segue no padrão: o estilo nunca derruba a conversa.
- **O "nunca emoji" cobre tudo o que sai ao cliente** (correção da revisão 1 do PR #189, #180). O gancho `validacao_saida` só vê o texto da LLM; o resto passa por `sem_emoji_se_proibido(texto, voz)`:

| Texto | Onde é filtrado |
|---|---|
| Resposta da LLM e mensagens prontas do fechamento/ficha | `turno/validacao_saida.py` (`ContextoSaida.sem_emoji`) |
| Aviso de handoff/texto da garantia da rodada | `turno/invariante.py::garantir` (roda depois dos ganchos de saída; usa `ctx.voz`) |
| Resposta direta sem LLM (áudio sem transcrição, resposta de gancho, abertura sem nome) | `ProcessarConversa._resposta_direta` |
| Abertura com o nome conhecido (enviada antes da resposta da LLM; spec 056) | `ProcessarConversa._Turno._enviar_antes` (mesma `sem_emoji_se_proibido`); o emoji da abertura só entra com o perfil em "poucos" ou "bastante" (`turno/abertura.py`) |
| Mensagem de espera da falha do LLM | `ProcessarConversa` (`MENSAGEM_ESPERA`, filtrada antes de gravar na transcrição e de enviar) |
| Mensagem do vigia e aviso ao vendedor | `Vigia._vigiar` (lê o perfil da conversa via `perfis`) |
| Follow-up: texto da LLM, modelo fixo da loja (`textos_etapas`) e recontato | `EnviarFollowups._texto` (com a `voz` lida em `_enviar`) e `RedatorFollowupLLM._redigir`; a instrução de reabordagem deixa de sugerir "UM emoji" e passa a dizer "não use emoji", e o redator recebe a voz no `montar_sistema` |

  `Vigia`, `EnviarFollowups` e `RedatorFollowupLLM` ganharam o parâmetro opcional `perfis: LeitorPerfilAtivo | None`; sem ele (o padrão e os testes antigos) nada muda.

## Integração com outros módulos

```mermaid
graph LR
    FE["frontend: Configuracoes, aba do onboarding e tela Lojas"] -->|"HTTP JSON"| API["perfil-atendimento (este modulo)"]
    API --> DOM["dominio: perfil_atendimento, estilo, palavroes"]
    AGE["agente: ProcessarConversa"] -->|"LeitorPerfilAtivo (respostas + versao_id)"| API
    AGE -->|"estilo_do_turno"| DOM
    AGE -->|"MensagemSaida.perfil_versao_id"| MSG["mensagens.perfil_versao_id"]
    ATE["atendimento: Vigia, follow-up e retorno da IA"] -->|"LeitorPerfilAtivo (sem emoji e versao)"| API
    ATE -->|"MensagemSaida.perfil_versao_id"| MSG
    ONB["onboarding: aba atendimento"] -->|"ConsultaPerfilAtendimento"| API
    EQ["equipe: perfil_atendimento.py"] -->|"ver, derrubar, --mensagem"| API
    API -->|"da_mensagem"| MSG
```

## Configuração (variáveis de ambiente)

Nenhuma variável. Desde a spec 045 o perfil não usa LLM, fila nem worker. Não há limite diário nem teto de custo.

## Testes (onde estão e o que cobrem)

| Arquivo | Cobre |
|---|---|
| `backend/tests/unit/domain/test_perfil_atendimento.py`, `test_palavroes.py`, `test_estilo.py` | Filtros, validação dos campos e palavrões, `exigir_aceite`, transições (`recusar`, `substituir`), `perfil_vigente` (com `versao_id`), `anterior_a_restaurar`; tabela de verdade do estilo do turno |
| `backend/tests/unit/application/perfil_atendimento/` (`test_casos_dono.py`, `test_casos_equipe.py`) | Envio com aceite (vira vigente e substitui, grava quem enviou e o aceite, sem aceite não grava, sem fila nem limite diário, texto repetido uma vez, envios simultâneos), `ver`, `derrubar` (restaura a anterior, volta ao padrão, sem motivo, sem perfil em uso) e `versao_da_mensagem` |
| `backend/tests/unit/infra/test_worker.py` | `test_worker_sem_job_de_teste_de_perfil`: o worker não registra o job nem o cron do teste |
| `backend/tests/unit/agente/test_prompt.py`, `test_registro_estilo.py`, `test_tom_resposta.py`, `test_texto_resposta.py`, `test_processar_conversa_voz.py` | Bloco "Voz da loja", linha de estilo do turno, `tom_resposta` no preço, remoção de emoji, perfil no turno e a saída que leva a versão (`test_saida_leva_a_versao_do_perfil`, `test_sem_perfil_saida_sem_versao`) |
| `backend/tests/unit/application/test_vigia.py`, `test_followup.py`, `test_retorno_ia.py` | O aviso, o follow-up (texto e áudio) e o retorno da IA levam a versão do perfil |
| `backend/tests/unit/agente/test_emoji_todas_as_saidas.py` | Regressão #180: com "emojis: nenhum" (com e sem rapport), nenhuma saída ao cliente leva emoji e sem perfil nada muda |
| `backend/tests/contract/test_repositorio_perfis.py` (suíte em `contrato_repositorio_perfis.py`) | Mesma suíte para o repositório em memória e o SQL (inclui `em_uso` e `da_mensagem`) |
| `backend/tests/integration/test_repositorio_perfis_sql.py`, `test_perfil_atendimento_api.py`, `test_processamento_sql.py`, `test_banco.py` | SQL real, rotas JSON (envio vale na hora, 422 com caminho e com `aceite`), `registrar_saida` grava `perfil_versao_id`, migrações 0013 e 0030 (`test_0030_promove_pendentes_e_reverte`) |
| `backend/tests/unit/adapters/test_admin_operacao_api.py`, `tests/unit/test_rotas_admin.py` | `GET /admin/lojas/{id}/perfil` e `POST .../recusar` (derruba, sem motivo 422, sem perfil 404) e `perfil_em_uso` na lista |
| `backend/tests/unit/application/test_onboarding_atendimento.py`, `domain/test_onboarding.py` | Aba opcional `atendimento` |
| `backend/tests/unit/scripts/test_perfil_atendimento_cli.py` | Parser, saídas e textos do comando (`--ver` com aceite, `--recusar`, `--mensagem`) |
| `frontend/src/features/perfil-atendimento/*.test.tsx`, `features/onboarding/onboarding.test.tsx`, `features/lojas/__tests__/derrubar-perfil.test.tsx` | Formulário (9 perguntas, aviso do rapport, aceite obrigatório, 422, pré-preenchimento), estados "em uso" e "recusada pela equipe", diálogo "Derrubar perfil" |

## Pegadinhas e dívidas técnicas

- **O perfil não passa pela situação da loja.** O perfil vale também antes da liberação (no Simulador) e vale em todos os canais; ele não depende de `situacao_agente = liberado` (essa trava é só da resposta ao cliente real).
- **`ativar` não confere se há versão aprovada**: com `perfil_atendimento_ativo = true` (o padrão) e sem versão aprovada, vale o padrão da Power. O botão do painel só aparece quando existe `vigente`.
- **A aba `atendimento` do onboarding conta como preenchida com qualquer versão**, mesmo substituída ou recusada (`ConsultaPerfilSql.tem_versao`), e nunca é pendência de envio.
- **`respostas` é imutável depois de criada a versão** (`RepositorioPerfisSql.salvar` não as reescreve): mudar o formulário é sempre uma versão nova.
- **Migration 0013 converte dados antigos e apaga a voz lida.** Cumprimento e despedida (um de cada) e até 5 frases viram campos do formulário, as expressões se somam às do formulário (até 5), `rapport = true`; `em_leitura` e `falha_leitura` viram `substituido`; `voz`, `conversas` e `divergencias` são **removidas**. O `downgrade` recria as colunas vazias e ``em_teste` volta a `em_revisao` (situações que o domínio deixou de gravar na spec 045). Só havia dados de teste e demo.
- **O perfil muda só a voz, e nenhum teste automático a confere mais.** Desde a spec 045 o que protege a loja é o filtro do envio (número, valor, promoção, palavrão), o aceite do dono e a possibilidade de a equipe derrubar a versão; o comportamento real do modelo com cada perfil não é medido em lugar nenhum (o eval real do CD, `.github/workflows/cd.yml`, roda **sem perfil**).
- **Lista de palavrões é fixa e curta.** Casa por palavra inteira, sem acento; não pega variações inventadas nem ofensas em sequência de palavras. Revisar no PR quando alguém reportar um caso.
- **`tom_de_voz` do `perfil_loja` fica "mudo" com perfil ativo.** O campo continua existindo na configuração da loja ([config-loja.md](config-loja.md)), mas a linha sai do prompt enquanto houver perfil vigente.
- **O tom só é perguntado aqui.** Desde a spec 006 a aba Loja do onboarding não pergunta mais o tom; `tom_de_voz` só existe como legado (lojas que o salvaram antes) e continua valendo sem perfil. Loja nova sem perfil fica com `tom_de_voz = ""` e o prompt não leva a linha `Tom de voz:` (padrão da Power). Não há conversão do tom antigo para o perfil, nem tela que o mostre.
- **Sem teste, o texto do dono vale como veio (spec 045).** Frase que passa nos filtros mas faz a IA sair do tom ou prometer algo só aparece numa conversa real. A defesa é a prova (versão em cada mensagem, aceite e quem enviou) e o "derrubar" da equipe, que restaura a anterior.
- **A migration 0030 publicou o que o teste tinha recusado.** Por decisão do dono (spec 045), a versão mais nova entre `em_teste`, `em_revisao` e as `recusado` pelo teste automático (sem `aprovado_em` e com caso quebrado em `teste`) virou `aprovado` quando era mais nova que a aprovada em uso (ex.: Demo Celulares). Recusas feitas pela equipe (aprovada derrubada, ou `em_revisao` recusada à mão) **não** foram promovidas. O `downgrade` não desfaz a promoção.
- **Versões anteriores à spec 045 não têm aceite.** `enviado_por`, `aceite_em` e `aceite_texto` ficam `NULL`; a tela mostra "Sem aceite (versão anterior à regra)" e o comando "sem aceite (versão anterior à regra)". Também `mensagens.perfil_versao_id` é `NULL` em tudo o que saiu antes da 0030: não dá para provar a versão de mensagem antiga.
- **`enviado_por` vira `NULL` se o usuário for apagado** (FK `SET NULL`); `aceite_em` e `aceite_texto` ficam, e a tela mostra "usuário não identificado". O mesmo vale para `mensagens.perfil_versao_id` se a versão for apagada.
- **O admin geral também envia perfil de uma loja** (`loja_autorizada_admin_altera`): o envio exige o aceite e grava o **admin** em `enviado_por` (o aceite, na prática, é dele, não do dono). Não há trava separada.
- **Janela aceita no follow-up.** O `RedatorFollowupLLM` lê a voz por conta própria e o `EnviarFollowups._enviar` lê de novo no mesmo envio; um reenvio do perfil entre as duas leituras gravaria a versão nova com o texto da antiga. No turno da conversa a voz é lida uma vez só. Fechar exigiria passar a voz ao redator (mudar o `Protocol`).
- **Job `testar_perfil_atendimento` já na fila do Redis no deploy** é descartado pelo arq (função desconhecida, só um log); a versão dessa loja já foi promovida pela migration.
- **A coluna `perfis_atendimento.teste` ficou sem uso** (histórico dos testes antigos). Remover é dívida deliberada (fora do escopo da spec 045).
- **Sobrou o caminho `perfil` do `executar_passo` e a `rubrica_sem_rapport` dos casos de passo** (`backend/evals/passo/{executor,caso}.py`), sem chamador em produção nem no CD; `evals/passo/{perfis,voz,teste_perfil}.py` e `app/infra/teste_perfil.py` foram removidos. Servem a um eval com perfil, se um dia voltar.
- **Recusa da equipe não tem volta.** Sem `--aprovar`, uma versão derrubada só reaparece se o dono reenviar; se a equipe derrubou a única versão, a loja fica no padrão da Power.
- **`perfil_em_uso` da lista de lojas ignora o liga/desliga da loja**: a tela Lojas mostra "Perfil em uso (vN)" e o botão "Derrubar perfil" mesmo quando o dono desativou o perfil (a versão aprovada existe, só não vale).
- **O texto do aceite vive no backend** (`TEXTO_ACEITE`) e chega à tela em `texto_aceite`; `aceite_texto` grava o que valia em cada envio, então mudar o texto não reescreve as provas antigas.
- **A pergunta de capacidade só é pronta com a fonte `loja` (spec 050).** Sem perfil, a IA escreve a pergunta da capacidade com as próprias palavras (só há instrução na etapa); condição, cor, data, troca e pagamento já saem prontos mesmo sem perfil, no texto de sempre.
- **Os emojis das perguntas são fixos, um por pergunta (spec 050)**, e só aparecem em "bastante emoji"; o dono não escolhe qual.

## Specs relacionadas

- [005-perfil-atendimento](../specs/005-perfil-atendimento/prd.md) — voz da loja por cima do método da Power, leitura de conversas do WhatsApp e aprovação pela equipe, **a leitura e a aprovação só por comando foram substituídas pela spec 007** (milestone M18, issues #178 a #188) ([tech-spec](../specs/005-perfil-atendimento/tech-spec.md)).
- [006-tom-so-no-atendimento](../specs/006-tom-so-no-atendimento/prd.md) — o tom da IA passa a ser perguntado só no Atendimento; a aba Loja não pergunta mais (issue #192) ([tech-spec](../specs/006-tom-so-no-atendimento/tech-spec.md)).
- [007-rapport-perfil-formulario](../specs/007-rapport-perfil-formulario/prd.md) — opção de rapport, perfil só por formulário (sai a leitura de conversas) e aprovação automática pelo teste da Power, com limite diário (milestone M19, issues #194 a #200) ([tech-spec](../specs/007-rapport-perfil-formulario/tech-spec.md)).
- [010-preco-sem-trava](../specs/010-preco-sem-trava/prd.md) — roteiro da Power com 21 casos e teto do teste automático de US$ 0,70 (#240) ([tech-spec](../specs/010-preco-sem-trava/tech-spec.md)).
- [012-ci-enxuto-cd](../specs/012-ci-enxuto-cd/prd.md): o roteiro real do deploy passa a rodar no CD (`cd.yml`), ainda sem perfil.
- [014-admin-geral](../specs/014-admin-geral/prd.md) — aprovar e recusar perfil em análise pela tela Lojas (`/admin/lojas/{id}/perfil*`) e escrita do admin nas rotas do perfil (#287, #289) ([tech-spec](../specs/014-admin-geral/tech-spec.md)).
- [015-troca-sem-repeticao](../specs/015-troca-sem-repeticao/prd.md) — o roteiro da Power passa a 22 casos (`troca_valor_no_fim`, com `MOTIVO_POR_CASO` em `domain/perfil_atendimento.py`) e o motivo de `giria_troca` é reescrito: o teste automático do perfil roda o caso novo ([tech-spec](../specs/015-troca-sem-repeticao/tech-spec.md)).
- [017-fala-natural](../specs/017-fala-natural/prd.md) — elogio e apresentação saem do código e voltam ao prompt; a frase do preço continua lendo `tom_da_resposta`.
- [035-eval-proximo-turno](../specs/035-eval-proximo-turno/prd.md) — o teste automático e o `--testar` passam a rodar os 45 casos de passo (no lugar dos 22 do roteiro), 1 tentativa por caso, `evals/roteiro_power/{perfis,teste_perfil,voz}.py` movidos para `evals/passo/`; teto continua US$ 0,70 (M45, EQ-221) ([tech-spec](../specs/035-eval-proximo-turno/tech-spec.md)).
- [036-curadoria-eval](../specs/036-curadoria-eval/prd.md) — o `carregar_casos` que o teste do perfil usa passa a deixar de fora os casos `arquivado` no `curadoria.json` (`test_teste_perfil.py::test_arquivado_fora_do_teste_do_perfil`); um `curadoria.json` quebrado também quebra o teste do perfil, só em tempo de execução ([curadoria-eval.md](curadoria-eval.md)).
- [045-perfil-sem-teste](../specs/045-perfil-sem-teste/prd.md) — o perfil vale na hora, com aceite do dono e prova (quem enviou, quando, versão em cada mensagem da IA); saem o teste automático, a aprovação pela equipe e o limite diário (as specs 007, 010 e 035 acima descrevem o que existiu antes); migration 0030 (EQ-324 a EQ-327) ([tech-spec](../specs/045-perfil-sem-teste/tech-spec.md)).
- [050-voz-e-bateria](../specs/050-voz-e-bateria/prd.md) — as perguntas prontas da qualificação seguem o tom e o emoji da loja e o ritmo consultivo faz a pergunta do uso pelo código ([tech-spec](../specs/050-voz-e-bateria/tech-spec.md)).
