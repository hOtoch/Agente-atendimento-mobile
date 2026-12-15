# Perfil de atendimento da loja ("Como sua IA atende")

> Código: `backend/app/domain/{perfil_atendimento,estilo,palavroes}.py`, `backend/app/application/perfil_atendimento/`, `backend/app/adapters/inbound/http/{perfil_atendimento,schemas_perfil_atendimento}.py`, `backend/app/adapters/outbound/db/perfil_atendimento.py`, `backend/app/infra/{perfil_atendimento,teste_perfil}.py`, `backend/scripts/perfil_atendimento.py`, `backend/evals/passo/{perfis,teste_perfil,voz}.py`. O bloco "Voz da loja" no prompt e a linha de estilo do turno estão em `backend/app/application/agente/` (ver [agente.md](agente.md)). As telas vivem em `frontend/src/features/perfil-atendimento/`, `frontend/src/app/configuracoes/atendimento/` e na aba `atendimento` do onboarding (ver [frontend.md](frontend.md) e [../painel.md](../painel.md)).

## Visão geral (para quem não é técnico)

Toda loja atende com o **método de vendas da Power** (os passos, as regras de preço, troca e parcelas). O perfil de atendimento deixa a loja dar **a própria voz** a esse método: se a equipe é formal ou descontraída, se usa emoji, se vai direto ao ponto ou pergunta mais antes de mostrar aparelhos, que diferenciais tem (garantia própria, entrega no mesmo dia...), que expressões repete ("bora", "show de bola"), como **cumprimenta e se despede**, frases típicas e se a IA deve **se adaptar ao jeito de cada cliente** (o "rapport").

Analogia: o método da Power é o **roteiro do vendedor**; o perfil é o **sotaque e o uniforme**. Troca o jeito de falar, nunca o roteiro: preço, troca, parcelas e desconto continuam sendo do código. O **rapport** é a regra de "quem acompanha quem": ligado, a IA fala como a loja com um cliente neutro, mas acompanha o cliente que escreve formal, informal ou com gíria; desligado, a IA fala **sempre** no tom da loja (só o tratamento que o cliente pediu, como "senhor", vale).

Como funciona, do ponto de vista do dono e da equipe (desde o M19 **tudo é por formulário**; a leitura de conversas do WhatsApp saiu):

1. O dono (em **Configurações > Como sua IA atende**, ou na aba opcional **Atendimento** do onboarding) responde **9 perguntas**: tom, emoji, ritmo, diferenciais, expressões, cumprimentos, despedidas, frases típicas e rapport. Quem refaz abre o formulário **preenchido com o perfil que vale**.
2. Ao enviar, a versão nasce **em teste** e o sistema roda sozinho, em segundo plano, o **teste automático**: os **48 casos de próximo turno** do eval (a mesma régua que a equipe usa para medir a IA: a conversa congelada num ponto e a pergunta "a resposta certa para este ponto, com a voz desta loja?"), com a LLM real e teto de **US$ 0,70** por teste. Leva alguns minutos; a tela se atualiza sozinha.
3. O **código decide** o resultado: o perfil não quebrou nenhum caso e o teste foi até o fim = **aprovado** (já vale na próxima mensagem da loja); algum caso quebrado pelo perfil = **recusado**, com um motivo em linguagem simples ("Com este perfil, a IA prometeu um brinde..."); falha **nossa** (sem chave, erro da LLM, teste incompleto) = repete uma vez, depois vai para **análise da equipe**, sem gastar o limite do dono.
4. A equipe só entra no que sobrar (`em_revisao`), pela tela **Lojas** do admin (botão "Revisar perfil": aprovar ou recusar com motivo) ou, como exceção, por comando no servidor (`scripts/perfil_atendimento.py`), e pode recusar um perfil já aprovado (volta o aprovado anterior).
5. O dono pode **desativar** (volta ao padrão da Power) e **reativar**. Refazer cria uma versão nova; a aprovada anterior segue valendo até a nova ser aprovada. Há um limite de **3 envios por loja por dia** (dia de Brasília); falha nossa não conta.

O que o código garante (e a LLM não decide): frase ou expressão com número, valor, promoção ou **palavrão** nunca entra; "nenhum emoji" é um "nunca" **aplicado pelo código** em toda mensagem que sai ao cliente (resposta da IA, avisos e mensagens prontas, vigia e follow-up); o tom, o emoji e o apelido de **cada resposta** são decididos por uma função do domínio (`estilo_do_turno`) e a LLM só recebe a linha pronta; a LLM nunca escreve o texto do prompt (o bloco é montado pelo código, com frases fixas por valor de escolha); o resultado do teste vira aprovação ou recusa por `decidir_teste`, no domínio.

## Responsabilidades

- Guardar **versões** do perfil por loja (numeradas, com situação) e o liga/desliga (`lojas.perfil_atendimento_ativo`).
- Validar o formulário (limites, número, valor, promoção, palavrão) e decidir o resultado do teste (domínio puro).
- Aplicar o limite diário de envios (3 por loja por dia, em Brasília) com a loja travada contra envios simultâneos.
- Rodar o teste automático fora da requisição (worker) e uma **varredura** dos testes parados.
- Servir o perfil **vigente** (última versão aprovada, se ativo) ao agente a cada turno.
- Decidir o **estilo do turno** (tom, emoji, apelido) a partir do tom do cliente e do perfil (`domain/estilo.py`; ver [agente.md](agente.md)).
- Expor a API do dono (`/lojas/{id}/perfil-atendimento*`) e o comando da equipe (listar, ver, testar, aprovar, recusar).
- Alimentar a aba opcional `atendimento` do onboarding ([onboarding.md](onboarding.md)).
- **Não** faz: mudar preço, troca, parcelas, desconto, etapa do kanban ou as ferramentas do agente; editar o perfil campo a campo (o dono refaz o formulário); ler conversas do WhatsApp (saiu no M19); tela de administração para a equipe (só comando); notificar dono ou equipe quando o teste termina (o dono vê na tela; a equipe usa `--listar`).

## Arquivos (tabela: arquivo → papel)

| Arquivo | Papel |
|---|---|
| `backend/app/domain/perfil_atendimento.py` | Enums (`TomPartida`, `UsoEmoji`, `Ritmo`, `Diferencial`, `SituacaoPerfil`), `RespostasAtendimento` (com `cumprimentos`, `despedidas`, `frases`, `rapport`), `PerfilAtendimento`, `VersaoPerfil` (com `tentativas_teste`, `conta_no_limite`, `aprovado_em`), `NovaVersao`; filtros (`frase_aceitavel`, `expressao_aceitavel`), `validar_respostas`; transições (`aprovar`, `recusar`, `substituir`, `aplicar_decisao`), `perfil_vigente`, `anterior_a_restaurar`; teste automático (`ResultadoTeste`, `DecisaoTeste`, `decidir_teste`, `MOTIVO_POR_CASO`, `motivo_para_o_dono`); limite diário (`inicio_do_dia`, `testes_no_dia`); constantes `LIMITE_TESTES_DIA = 3`, `TETO_TESTE_US = 0.70`, `TENTATIVAS_TESTE_MAX = 2`; `TransicaoPerfilInvalida` |
| `backend/app/domain/estilo.py` | Estilo do turno: `estilo_do_turno`, `linha_de_estilo`, `EstiloLoja`, `EstiloTurno`, `FonteEstilo`, `PoliticaEmoji`, `TOM_DA_LOJA`, `FRASE_TOM`, `FRASE_EMOJI` (ver [dominio.md](dominio.md)) |
| `backend/app/domain/palavroes.py` | `PALAVROES` (lista fixa, ~80 termos normalizados) e `tem_palavrao(texto)`: casa por palavra inteira (`cuscuz` passa, `cu` não); "rola" e "pau" ficam de fora de propósito |
| `backend/app/application/perfil_atendimento/portas.py` | Portas (`Protocol`): `RepositorioPerfis` (inclui `travar_loja`, `salvar_se_situacao`, `em_teste_desde`), `LeitorPerfilAtivo`, `TestadorPerfil`, `FilaTestePerfil`; `ErroTeste` |
| `backend/app/application/perfil_atendimento/casos_de_uso.py` | `CasosPerfilDono` (`estado`, `enviar_versao`, `ativar`, `desativar`), `CasosTestePerfil` (`testar` = o que o job executa; `varrer` = o cron), `CasosPerfilEquipe` (`listar_em_revisao`, `ver`, `registrar_teste`, `aprovar`, `recusar`); `EstadoPerfil`; `VersaoNaoEncontrada`, `LimiteDeTestesAtingido`, `AprovacaoBloqueada`; `ATRASO_REPETICAO_S = 300`, `PARADO_APOS = 40 min` |
| `backend/app/application/perfil_atendimento/memoria.py` | `RepositorioPerfisEmMemoria` (aceita um relógio, para os testes do limite), testador e fila falsos, para testes sem IO |
| `backend/app/adapters/inbound/http/perfil_atendimento.py` | Router `/lojas/{loja_id}/perfil-atendimento` (4 rotas; envio em **JSON**; 429 devolvido pela rota) |
| `backend/app/adapters/inbound/http/schemas_perfil_atendimento.py` | `RespostasAtendimentoSchema` (entrada e saída), `VersaoPerfilSchema` (inclui `texto_prompt`), `EstadoPerfilSchema`, `EnvioPerfilSchema`; enum `SituacaoPerfil` **próprio da API** (as 5 situações) |
| `backend/app/adapters/outbound/db/perfil_atendimento.py` | `RepositorioPerfisSql` (`travar_loja`, `salvar_se_situacao`, `em_teste_desde`; `obter`/`versoes` com `populate_existing`), `LeitorPerfilAtivoSql` (sessão aberta), `LeitorPerfilAtivoPorFabrica` (sessão curta por chamada), conversões JSON (`respostas_para_json`, `respostas_de_json`) |
| `backend/app/infra/perfil_atendimento.py` | `FilaTesteArq`, `FilaTesteAposCommit`, `ConsultaPerfilSql`, `criar_executor_de_teste`, `criar_executor_de_varredura`; constantes `FUNCAO_TESTAR_PERFIL`, `TIMEOUT_TESTAR_PERFIL_S = 1800` |
| `backend/app/infra/teste_perfil.py` | `TestadorPerfilRoteiro` (o nome vem do roteiro da Power, que a régua substituiu): embrulha `evals.passo.teste_perfil.testar_perfil` (o mesmo do `--testar`), traduz para `ResultadoTeste` e vira falha nossa (`ErroTeste`) o que não é culpa do perfil. Importa `evals` só na hora de testar |
| `backend/app/infra/worker.py` | Job `testar_perfil_atendimento` e cron `varrer_testes_perfil` (ver [nucleo-backend.md](nucleo-backend.md)) |
| `backend/app/infra/{composicao,dependencias}.py`, `backend/app/infra/ganchos/vigia.py` | `criar_teste_de_perfil` e `criar_varredura_de_testes` (composição do worker); `LeitorPerfilAtivoPorFabrica` injetado no `ProcessarConversa`, no `Vigia` e no `EnviarFollowups`/`RedatorFollowupLLM`; `get_casos_perfil_dono`, `get_fila_teste_perfil` |
| `backend/app/application/agente/emoji_saida.py` | `perfil_proibe_emoji`, `sem_emoji_se_proibido` e `ler_voz`: o "nunca emoji" para os textos que não passam pelo gancho `validacao_saida` (ver [agente.md](agente.md)) |
| `backend/scripts/perfil_atendimento.py` | CLI da equipe (`--listar`, `--ver`, `--testar`, `--aprovar`, `--recusar`): ferramenta de exceção desde o M19 |
| `backend/evals/passo/perfis.py` | Os 4 perfis de exemplo (entrada dos testes; o CI não roda mais o eval com eles): `PERFIL_FORMAL`, `PERFIL_DESCONTRAIDO`, `PERFIL_NEUTRO_CONSULTIVO`, `PERFIL_SEM_RAPPORT`; dicionário `PERFIS` |
| `backend/evals/passo/voz.py` | Checagens de voz geradas do perfil, critério `voz_da_loja` do juiz (com texto próprio sem rapport) e o controle negativo de voz |
| `backend/evals/passo/teste_perfil.py` | `testar_perfil`: a lógica do teste (um turno por caso, repetição, comparação com o padrão, teto de custo; `TETO_PADRAO_US` = US$ 0,70); usada pelo worker e pelo `--testar`. `ResultadoTestePerfil.quebrados_para_o_dono` traduz o caso de passo de volta ao id do roteiro antigo, que é a chave do `MOTIVO_POR_CASO` |
| `backend/migrations/versions/0012_perfil_atendimento.py`, `0013_perfil_formulario.py` | `lojas.perfil_atendimento_ativo` e `perfis_atendimento` (0012); formulário, colunas do teste automático e fim da leitura de conversas (0013). Ver [../database.md](../database.md) |

## Entidades e dados (resumo + link para ../database.md)

- **`perfis_atendimento`**: uma linha por **versão** (`numero` 1, 2... por loja). Guarda `respostas` (JSONB, o formulário inteiro), `motivo_recusa`, `teste` (resultado do teste, automático ou do `--testar`), `tentativas_teste`, `conta_no_limite`, `criado_em`, `decidido_em` e `aprovado_em`. As colunas `voz`, `conversas` e `divergencias` saíram na migration 0013.
- **`lojas.perfil_atendimento_ativo`** (boolean, padrão `true`): o liga/desliga do dono. Lojas antigas ficam ligadas e **sem versão** = padrão da Power, então o prompt não muda para elas.
- Detalhes de campos, índices e as migrations em [../database.md](../database.md) (seções 3.1, 3.19 e 5).

### Valores das perguntas (formulário)

| Campo | Tipo | Valores / limites |
|---|---|---|
| `tom` | uma | `formal`, `neutro`, `descontraido` (o tom **da loja**; com rapport o cliente que escreve diferente é acompanhado) |
| `emoji` | uma | `nenhum` (o código remove todo emoji), `poucos` (no máximo um por mensagem), `bastante` |
| `ritmo` | uma | `direto`, `consultivo` (uma pergunta a mais sobre o uso do aparelho; a ordem dos passos não muda) |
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
    [*] --> em_teste: envio do formulario (conta no limite do dia)
    em_teste --> aprovado: teste completo, sem caso quebrado
    em_teste --> recusado: caso quebrado pelo perfil (motivo para o dono)
    em_teste --> em_teste: falha nossa, 1a vez (repete em 5 min)
    em_teste --> em_revisao: falha nossa, 2a vez (equipe; nao conta no limite)
    em_teste --> substituido: nova versao do dono
    em_revisao --> aprovado: equipe aprova (--aprovar)
    em_revisao --> recusado: equipe recusa (--recusar, motivo obrigatorio)
    em_revisao --> substituido: nova versao do dono
    recusado --> aprovado: equipe reverte (--aprovar)
    aprovado --> recusado: equipe recusa (volta o aprovado anterior)
    aprovado --> substituido: outra versao aprovada
```

`substituido` é final. Só a **aprovada mais recente** vale, e só se `perfil_atendimento_ativo` for `true` (`perfil_vigente`). `aprovar` carimba `aprovado_em` (a data usada para escolher qual aprovada restaurar); aprovar uma `recusado` limpa o `motivo_recusa`; recusar uma `aprovado` mantém o `aprovado_em`.

## Interfaces

### Rotas (todas com `loja_autorizada_admin_altera`: o dono da loja e o admin geral)

| Método e rota | Handler | O que faz | Erros |
|---|---|---|---|
| `GET /lojas/{loja_id}/perfil-atendimento` | `obter_estado` | `EstadoPerfilSchema`: `ativo`, `vigente` (aprovada em uso) e `em_andamento` (a mais recente ainda sem desfecho: em teste, em revisão pela equipe ou recusada, se mais nova que a vigente). Cada versão traz `numero`, `situacao` (`em_teste`, `em_revisao`, `aprovado`, `recusado`, `substituido`), `respostas` (os 10 campos), `motivo_recusa`, `texto_prompt` (o bloco "Voz da loja" exato que a IA recebe) e `criado_em` | 401 sem login; 403 loja de outra conta |
| `POST .../perfil-atendimento/versoes` | `enviar_versao` | **JSON** `RespostasAtendimentoSchema` (`tom`, `emoji`, `ritmo`, `diferenciais`, `diferenciais_extras`, `expressoes`, `cumprimentos`, `despedidas`, `frases`, `rapport`). Cria a versão `em_teste` (201, `EnvioPerfilSchema` = estado com a versão nova em `em_andamento`) e enfileira o teste | 422 `{"erros": [{"caminho","mensagem"}]}` (valor, dígito, promoção, palavrão, quantidade, tamanho); 429 `{"erros": [{"caminho": "limite", "mensagem": "Você já enviou 3 perfis hoje. Pode reenviar amanhã."}]}` no quarto envio do dia |
| `POST .../perfil-atendimento/ativar` | `ativar` | Liga o perfil da loja (`perfil_atendimento_ativo = true`). Devolve o estado | |
| `POST .../perfil-atendimento/desativar` | `desativar` | Volta ao padrão da Power sem apagar versões. Devolve o estado | |

Pontos do envio: o router comita **antes** de liberar a fila (`FilaTesteAposCommit.liberar()`), para o worker nunca pegar o job antes de a versão existir. O 429 é um `JSONResponse` devolvido pela própria rota (`LimiteDeTestesAtingido` não passa pelo handler global de 422). O `SituacaoPerfil` do schema é um enum **próprio da API** (só as 5 situações atuais), separado do enum do domínio, para o `openapi.json` não depender do domínio.

### Portas -> adaptadores

| Porta | Adaptador | Observação |
|---|---|---|
| `RepositorioPerfis` | `RepositorioPerfisSql` (e `RepositorioPerfisEmMemoria`) | `travar_loja` faz `SELECT ... FOR UPDATE` na linha da loja até o fim da transação: `criar_versao` o chama para duas criações simultâneas não pegarem o mesmo número; `CasosPerfilDono.enviar_versao` o chama **antes** de ler as versões e contar o limite, para que num duplo clique o segundo envio espere o primeiro comitar, o conte e o encontre para substituir; `CasosTestePerfil._aplicar` também o chama antes de reler a versão. `salvar` não reescreve `respostas` (só situação, motivo, teste, tentativas, limite e datas). `salvar_se_situacao(versao, esperada)` é um `UPDATE ... WHERE situacao = esperada` direto no banco (devolve `False` se a situação mudou ou a versão não existe). `em_teste_desde(antes)` usa `coalesce(decidido_em, criado_em) < antes`. Só faz `flush`: quem comita é o router ou o executor do job |
| `LeitorPerfilAtivo` | `LeitorPerfilAtivoPorFabrica` (usado no turno: sessão curta, falha no perfil não suja a transação do turno) e `LeitorPerfilAtivoSql` | Lê só a aprovada mais recente |
| `TestadorPerfil` | `TestadorPerfilRoteiro` (`app/infra/teste_perfil.py`) | Chama `evals.passo.teste_perfil.testar_perfil` com `fabrica_real`; modelos de `resolver_modelos` (`LLM_MODEL` e `EVAL_MODELO_JUIZ`; o cliente simulado só existe na fumaça e aqui não é criado); modelo sem preço, `ChaveAusente` e `ErroLLM` viram `ErroTeste` |
| `FilaTestePerfil` | `FilaTesteArq` (job id `perfil-teste:<versao>:<tentativa>`, com o prefixo de fila do ambiente; `atraso_s` vira `_defer_by`), embrulhada por `FilaTesteAposCommit` | A tentativa entra no id porque o arq ignora job repetido |
| `ConsultaPerfilAtendimento` (do onboarding) | `ConsultaPerfilSql` | "A loja tem alguma versão, de qualquer situação?" |

### Aprovar e recusar pela tela Lojas (admin geral, spec 014)

As mesmas decisões do comando (`--aprovar`, `--recusar`) viraram rotas do admin, em `backend/app/adapters/inbound/http/admin_operacao.py` (detalhes e contrato em [onboarding.md](onboarding.md)): `GET /admin/lojas/{id}/perfil` (versão em análise, tentativas, falha, se foi testada), `POST /admin/lojas/{id}/perfil/aprovar` (`{forcar}`) e `POST /admin/lojas/{id}/perfil/recusar` (`{motivo}`). Usam `CasosPerfilEquipe` (`ver`, `aprovar`, `recusar`, `listar_em_revisao`) e herdam as regras: aprovar sem teste aprovado devolve 409 `aprovacao_bloqueada` com os `casos` que quebraram e só passa com `forcar`; sem versão em análise é 404 `sem_versao_em_analise`. O comando `--testar` (pago) **não** tem tela.

### Comando da equipe (`scripts/perfil_atendimento.py`)

```text
cd backend
uv run python scripts/perfil_atendimento.py --listar
uv run python scripts/perfil_atendimento.py --ver --email dono@loja.com
uv run python scripts/perfil_atendimento.py --testar --email dono@loja.com [--teto-us 0.70] --confirmo-custo
uv run python scripts/perfil_atendimento.py --aprovar --email dono@loja.com [--forcar]
uv run python scripts/perfil_atendimento.py --recusar --email dono@loja.com --motivo "..."
```

Desde o M19 o comando é a **ferramenta de exceção**: o teste automático aprova ou recusa sozinho, e a equipe cuida do que sobra (versões `em_revisao`) ou de uma recusa/aprovação que queira corrigir.

| Ação | O que faz | Saída |
|---|---|---|
| `--listar` | Versões **em análise pela equipe** (`em_revisao`) de todas as lojas, com loja, e-mail, versão, data, **tentativas** do teste automático e a **falha** (sem resultado = erro do testador; `interrompido`; controle do juiz falhou; teste incompleto) | 0 |
| `--ver` | Respostas do formulário (com o rapport), situação, tentativas do teste automático, se conta no limite diário, motivo da recusa, o texto exato do prompt e o resumo do último teste. Mostra a versão em andamento ou, se não houver, a vigente | 0; 1 sem loja ou sem versão |
| `--testar` | Roda os casos de passo (`evals/passo/casos/`, 48) com o perfil (**pago**). Só aceita versão `em_revisao`. Sem `--confirmo-custo` só mostra a estimativa. Grava o resultado na versão (`teste`), mesmo quebrado ou incompleto | 0 ok; 1 caso quebrado pelo perfil ou controle do juiz falho; 2 sem chave do LLM, modelo sem preço ou uso inválido; 3 falta `--confirmo-custo`; 4 estimativa ou gasto acima do teto (igual ao `evals.passo`) |
| `--aprovar` | Aprova a versão **em revisão** ou a **recusada** (a mais recente, mais nova que a aprovada em uso). **Bloqueia** sem teste, com teste incompleto, com `controle_ok = false` ou com caso em `quebrados`; `--forcar` passa por cima. A aprovada anterior vira `substituido` | 1 se bloqueada |
| `--recusar` | Recusa a versão em revisão **ou a aprovada em uso** (a mais recente das duas); `--motivo` obrigatório. Recusar a aprovada **restaura a aprovada anterior** (`anterior_a_restaurar`) ou, se não houver, volta ao padrão | 2 sem motivo |

`--email` é obrigatório menos em `--listar`. Mesmo padrão do `liberar_loja.py`: roda na VPS com o `.env` do servidor (o `evals/` vai junto no release), usa o banco das settings ou `--database-url`. O teto padrão de custo é o de `evals.passo.teste_perfil` (`TETO_PADRAO_US`, US$ 0,70; o do eval geral, `evals.passo`, é US$ 1,00 e é outro).

## Fluxos principais

### Do envio à decisão (dono -> worker)

```mermaid
sequenceDiagram
    participant D as Dono (painel)
    participant API as API perfil-atendimento
    participant DOM as dominio (validar, limite, decidir)
    participant PG as Postgres
    participant R as Redis (arq)
    participant W as Worker (testar_perfil_atendimento)
    participant T as TestadorPerfilRoteiro
    D->>API: POST /versoes (JSON do formulario)
    API->>DOM: validar_respostas
    DOM-->>API: erros (422)
    API->>PG: travar_loja (FOR UPDATE) e ler as versoes anteriores
    API->>DOM: testes_no_dia >= 3 ? (429)
    API->>PG: nova versao em_teste; anteriores em teste/revisao viram substituido
    API->>PG: commit
    API->>R: enfileirar job perfil-teste:versao:0 (so depois do commit)
    API-->>D: estado com a versao em_teste
    R->>W: job (timeout 1800 s, max_tries=1, um teste por vez no processo)
    W->>PG: obter versao (se nao esta em_teste, sai sem gastar)
    W->>PG: commit (fecha a transacao de leitura)
    W->>T: testar(perfil, teto US$ 0,70) (minutos, LLM real, sem transacao)
    T-->>W: ResultadoTeste ou ErroTeste
    W->>PG: travar_loja, reler a versao
    W->>DOM: decidir_teste, aplicar_decisao
    W->>PG: salvar_se_situacao(em_teste): aprovado, recusado, repete ou em_revisao
    W->>R: se repetir: enfileirar com atraso de 300 s (tentativa + 1)
```

Regras de `decidir_teste(resultado, tentativas_feitas)` (quem chama passa `tentativas_teste + 1`, a tentativa que acabou de rodar):

| Resultado | Decisão |
|---|---|
| `quebrados` não vazio (mesmo incompleto) | `RECUSAR`: `motivo_recusa = motivo_para_o_dono(quebrados)` (as frases de `MOTIVO_POR_CASO`, hoje uma por caso dos 21, sem repetir; o id do caso nunca aparece; id desconhecido vira frase genérica) |
| completo e `controle_ok is not False` e sem quebrados | `APROVAR`: a aprovada anterior vira `substituido` |
| qualquer outra coisa (`None` = `ErroTeste`, incompleto, controle do juiz falho) | falha nossa: `REPETIR` se `tentativas_feitas < 2` (tentativas_teste + 1 e novo job em 5 min); senão `EQUIPE` (`em_revisao`, `conta_no_limite = false`) |

O resultado só é gravado se a versão **continuar** `em_teste` (`salvar_se_situacao`). Se o dono reenviou enquanto o teste rodava, a versão já virou `substituido`: o resultado é descartado (log de aviso, `CasosTestePerfil.testar` devolve `None`) e a versão antiga **não ressuscita** (o gasto já aconteceu). Com `REPETIR`, `decidido_em` marca a última tentativa.

### A varredura (`varrer_testes_perfil`)

Cron a cada 10 minutos. Uma versão `em_teste` cuja última tentativa (`coalesce(decidido_em, criado_em)`) tem mais de **40 minutos** conta como falha nossa (o worker morreu no meio, o job se perdeu): `_aplicar(parada, None)` repete (sem atraso) ou manda para a equipe. Cobre a "versão presa" que existia na leitura de conversas.

### O que protege o worker e o bolso

- `TestadorPerfilRoteiro` testa **modelo sem preço** antes de gastar e capta `ChaveAusente`/`ErroLLM` como falha nossa.
- **Trava de segurança:** se o teste é "completo" mas **nenhum caso passou** (nem no padrão), o resultado vira incompleto (`interrompido = "nenhum caso passou: o teste não vale (falha da LLM?)"`). O roteiro engole o `ErroLLM` dentro do caso; sem a trava, um agente fora do ar viraria "já falhava no padrão" em todos os casos e **aprovaria o perfil sozinho**. Para a queda parcial, o roteiro (`_queda_da_llm`) reconhece o caso em que a LLM falhou (erro que escapou da conversa ou evento `erro_llm` do agente, que engole o `ErroLLM` e faz o handoff) na repetição ou no padrão: o caso sai `nao_avaliado` e o resultado `completo = false`. A trava fica de segunda rede.
- Um teste por vez por processo (`asyncio.Semaphore(1)` em `ctx["semaforo_teste_perfil"]`) e `timeout = 1800 s`: com outro teste rodando, o job volta para a fila (60 s, `ESPERA_TESTE_OCUPADO_S`, id novo a cada volta) e termina na hora, sem prender uma vaga do arq; o `timeout` conta só o teste.
- Pior caso por loja: 3 envios + 3 repetições = US$ 3,00 por dia (o teto é por teste).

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
- Falha ao ler o perfil (`_ler_voz`, que delega a `ler_voz` de `emoji_saida.py`) é logada e o turno segue no padrão: o estilo nunca derruba a conversa.
- **O "nunca emoji" cobre tudo o que sai ao cliente** (correção da revisão 1 do PR #189, #180). O gancho `validacao_saida` só vê o texto da LLM; o resto passa por `sem_emoji_se_proibido(texto, voz)`:

| Texto | Onde é filtrado |
|---|---|
| Resposta da LLM e mensagens prontas do fechamento/ficha | `turno/validacao_saida.py` (`ContextoSaida.sem_emoji`) |
| Aviso de handoff/texto da garantia da rodada | `turno/invariante.py::garantir` (roda depois dos ganchos de saída; usa `ctx.voz`) |
| Resposta direta sem LLM (áudio sem transcrição, resposta de gancho) | `ProcessarConversa._resposta_direta` |
| Mensagem de espera da falha do LLM | `ProcessarConversa` (`MENSAGEM_ESPERA`, filtrada antes de gravar na transcrição e de enviar) |
| Mensagem do vigia e aviso ao vendedor | `Vigia._vigiar` (lê o perfil da conversa via `perfis`) |
| Follow-up: texto da LLM, modelo fixo da loja (`textos_etapas`) e recontato | `EnviarFollowups._sem_emoji_do_perfil` e `RedatorFollowupLLM._redigir`; a instrução de reabordagem deixa de sugerir "UM emoji" e passa a dizer "não use emoji", e o redator recebe a voz no `montar_sistema` |

  `Vigia`, `EnviarFollowups` e `RedatorFollowupLLM` ganharam o parâmetro opcional `perfis: LeitorPerfilAtivo | None`; sem ele (o padrão e os testes antigos) nada muda.

### O teste do perfil (`testar_perfil`)

É a mesma lógica para o teste automático e o `--testar`:

1. Estima o custo: **uma tentativa** de cada caso (`estimar_caso`, com o tamanho do histórico) mais 2 controles do juiz. Se passar do teto, não chama a LLM e devolve um resultado "interrompido" (no teste automático, falha nossa).
2. Roda o **controle negativo** do juiz (a resposta ruim de propósito precisa ser reprovada) e o **controle de voz** (resposta no tom oposto ao do perfil). Se o primeiro falha, os vereditos do juiz são ignorados; se o segundo falha, só os de voz.
3. Para cada caso de passo (`executar_passo`: histórico e ficha congelados, a fala do cliente, **um** turno do agente com a voz da loja no prompt): confere as checagens de código do caso mais as de voz; se passaram e há rubrica, o juiz avalia só a resposta do turno (`rubrica_do_caso` troca os critérios pela variante `rubrica_sem_rapport` quando o perfil não espelha). Caso que reprova roda de novo com o perfil; reprovou de novo, roda no **padrão** (sem perfil): passou no padrão = `quebrado_pelo_perfil` (recusa); reprovou também = `ja_falhava_no_padrao` (não é culpa do perfil, não recusa); sem como comparar por teto de custo, ou porque a LLM falhou na repetição ou no padrão = `nao_avaliado` e `completo = false`. Caso com `xfail` que reprova é `ja_falhava_no_padrao` sem repetir. As repetições e o padrão só existem quando um caso reprova, então não entram na estimativa: o teto delas é o **gasto medido**.
4. A **voz nunca bloqueia**, exceto uma checagem de código: com `emoji = nenhum`, qualquer emoji na saída reprova o caso (`voz_sem_emoji`). Emoji demais com "poucos" (3 ou mais numa mensagem) e o critério `voz_da_loja` do juiz viram avisos.

Custo medido em 2026-12-14 (EQ-221, 45 casos, uma tentativa cada): US$ 0,13 com `gpt-4.1-mini` e US$ 0,62 com `claude-sonnet-5-5`, os dois abaixo do teto de US$ 0,70 (o `test_os_casos_de_passo_cabem_no_teto_com_uma_tentativa` quebra se um caso novo estourar).

O resultado (`ResultadoTestePerfil.para_dict`) vai para `perfis_atendimento.teste` com as chaves `quebrados` (ids dos **casos de passo**; é a que o `aprovar` lê), `casos`, `detalhes`, `avisos_voz`, `avisos`, `controle_ok`, `controle_voz_ok`, `completo`, `interrompido`, `custo_us`, `teto_us`. O custo real é gravado ali.

### Os 4 perfis de exemplo (M45)

Antes (M19 a M44) o CI rodava o roteiro da Power no padrão **e** com cada um dos 4 perfis de `perfis.py`. O M45 aposentou o roteiro: o CI roda `python -m evals.passo --modo fake`, que **não** usa perfil. Os 4 perfis (formal sem emoji, descontraído com emoji e expressões, neutro consultivo com diferenciais e **descontraído sem rapport**) continuam em `evals/passo/perfis.py` como exemplo e entrada dos testes (`tests/unit/evals/passo/test_teste_perfil.py`: validade pelo domínio, rubrica sem rapport enviada ao juiz, checagem de emoji). O caminho `perfil` do `executar_passo` e a `rubrica_sem_rapport` do caso são o que sobrou do antigo `Caso.para_perfil`. Ver [agente.md](agente.md), seção "Eval".

## Integração com outros módulos

```mermaid
graph LR
    FE["frontend: Configuracoes e aba do onboarding"] -->|"HTTP JSON"| API["perfil-atendimento (este modulo)"]
    API --> DOM["dominio: perfil_atendimento, estilo, palavroes"]
    API -->|"enfileira job"| NUC["nucleo: arq, worker, Postgres"]
    NUC -->|"testar_perfil_atendimento e varredura"| API
    API -->|"TestadorPerfil"| EVAL["evals: casos de passo (testar_perfil, LLM real)"]
    AGE["agente: ProcessarConversa"] -->|"LeitorPerfilAtivo"| API
    AGE -->|"estilo_do_turno"| DOM
    ATE["atendimento: Vigia e follow-up"] -->|"LeitorPerfilAtivo (sem emoji)"| API
    ONB["onboarding: aba atendimento"] -->|"ConsultaPerfilAtendimento"| API
    EQ["equipe: perfil_atendimento.py"] --> API
    EQ -->|"--testar"| EVAL
```

## Configuração (variáveis de ambiente)

Nenhuma variável nova. O teste usa o LLM já configurado (`LLM_PROVIDER`, `LLM_MODEL`, chave do provedor) e o modelo do juiz de `evals.passo.runner.resolver_modelos` (`EVAL_MODELO_JUIZ`, com `ROTEIRO_MODELO_JUIZ` ainda aceita; ver [agente.md](agente.md)); todos precisam ter preço em `app/domain/precos.py`, senão o teste vira falha nossa. Limites fixos no código: 3 envios por loja por dia, teto de US$ 0,70 por teste, 2 tentativas, repetição após 5 min, varredura a cada 10 min com limite de 40 min, timeout do job de 1800 s.

## Testes (onde estão e o que cobrem)

| Arquivo | Cobre |
|---|---|
| `backend/tests/unit/domain/test_perfil_atendimento.py`, `test_palavroes.py`, `test_estilo.py` | Filtros, validação dos campos novos e palavrões, transições, `perfil_vigente`, `decidir_teste`, `motivo_para_o_dono`, `anterior_a_restaurar`, limite diário (fuso de Brasília); tabela de verdade do estilo do turno |
| `backend/tests/unit/application/perfil_atendimento/` (`test_casos_dono.py`, `test_casos_teste.py`, `test_casos_equipe.py`) | Envio (limite, substituição), job e varredura (aprova, recusa, repete, equipe, reenvio no meio), aprovação/recusa da equipe e restauração |
| `backend/tests/unit/infra/test_teste_perfil.py`, `test_worker_perfil.py` | `TestadorPerfilRoteiro` com LLM falsa (teto, custo, trava "nenhum caso passou"), job e cron do worker |
| `backend/tests/unit/agente/test_prompt.py`, `test_registro_estilo.py`, `test_tom_resposta.py`, `test_texto_resposta.py`, `test_processar_conversa_voz.py` | Bloco "Voz da loja", linha de estilo do turno, `tom_resposta` no preço (elogio e apresentação saíram do código no M29), remoção de emoji, perfil no turno |
| `backend/tests/unit/agente/test_emoji_todas_as_saidas.py` | Regressão #180: com "emojis: nenhum" (com e sem rapport), nenhuma saída ao cliente leva emoji e sem perfil nada muda |
| `backend/tests/contract/test_repositorio_perfis.py` (suíte em `contrato_repositorio_perfis.py`) | Mesma suíte para o repositório em memória e o SQL |
| `backend/tests/integration/test_repositorio_perfis_sql.py`, `test_perfil_atendimento_api.py`, `test_banco.py` | SQL real, rotas JSON (422 com caminho, 429), migrações 0012 e 0013 (`test_0013_converte_voz_e_reverte`) |
| `backend/tests/unit/application/test_onboarding_atendimento.py`, `domain/test_onboarding.py` | Aba opcional `atendimento` |
| `backend/tests/unit/evals/passo/test_teste_perfil.py`, `tests/unit/evals/_perfil_falsos.py` | `testar_perfil` com LLM falsa (quebrado pelo perfil, já falhava, falha nossa, teto, controles do juiz), 4 perfis de exemplo, variantes sem rapport e a estimativa de 45 casos dentro do teto |
| `backend/tests/unit/domain/test_perfil_atendimento.py` (`test_motivo_por_caso_cobre_os_22_casos...`) | `MOTIVO_POR_CASO` contra uma lista **fixa** de 22 ids do roteiro antigo (não lê os casos de passo) |
| `backend/tests/unit/scripts/test_perfil_atendimento_cli.py` | Parser, saídas e textos do comando (inclui `--listar` com tentativas e falha) |
| `frontend/src/features/perfil-atendimento/*.test.tsx`, `features/onboarding/onboarding.test.tsx` | Formulário (9 perguntas, aviso do rapport, 422/429, pré-preenchimento), estados do teste e polling |

## Pegadinhas e dívidas técnicas

- **O worker importa `evals`.** `app/infra/teste_perfil.py` importa `evals.passo.runner`, `evals.passo.caso` e `evals.passo.teste_perfil` de forma tardia, dentro de `TestadorPerfilRoteiro.testar`; a API não carrega `evals`. O import-linter não proíbe (`evals` fica fora de `app`) e o release da VPS já leva `backend/evals/`. Mover os casos para `app` seria uma refatoração grande sem ganho agora.
- **Custo real em produção sem humano no meio.** Exceção autorizada pelo dono ao §1.6 do `CLAUDE.md`: até US$ 0,70 por teste (conferido pela estimativa e pelo gasto medido), 3 testes por loja por dia, falha nossa não conta. Pior caso: US$ 3,00 por loja por dia. Os testes do repositório usam LLM falsa; o teste real só roda em produção.
- **Modelo do teste = modelo de produção.** Se `LLM_MODEL` for um modelo caro (ex.: Sonnet), a estimativa passa do teto, nada roda e o teste vira falha nossa (duas vezes, depois equipe). Com o modelo atual de produção cabe. Ponto de atenção do M18.
- **Teste longo no worker das conversas.** Mitigação: um teste por vez por processo e `timeout` de 30 min; o teste que chega com outro rodando volta para a fila em vez de esperar, então ocupa no máximo uma vaga do arq (das 10 do `max_jobs` padrão). Teste que espera na fila por mais de 40 min é tratado pela varredura como parado (falha nossa). Se o volume crescer, fila separada é o próximo passo (fora do escopo).
- **Sem notificação.** Dono vê o resultado na tela (que se atualiza a cada 15 s); a equipe só descobre `em_revisao` rodando `--listar`. A falha nossa duas vezes só deixa um `log.warning` ("em análise pela equipe").
- **`--testar` só aceita `em_revisao`.** Uma versão `recusado` pelo teste automático não pode ser retestada pelo comando; para reverter, `--aprovar` (que o teste gravado bloqueia, então só com `--forcar`). Idem versão `em_teste`.
- **`aprovar` e `recusar` da equipe não passam pelo limite diário** nem mexem em `conta_no_limite`.
- **Aprovar não passa pela situação da loja.** O perfil vale também antes da liberação (no Simulador) e vale em todos os canais; ele não depende de `situacao_agente = liberado` (essa trava é só da resposta ao cliente real).
- **`ativar` não confere se há versão aprovada**: com `perfil_atendimento_ativo = true` (o padrão) e sem versão aprovada, vale o padrão da Power. O botão do painel só aparece quando existe `vigente`.
- **A aba `atendimento` do onboarding conta como preenchida com qualquer versão**, mesmo substituída ou recusada (`ConsultaPerfilSql.tem_versao`), e nunca é pendência de envio.
- **Reenvio durante o teste.** O envio trava a loja antes de ler as versões anteriores (`travar_loja`), então dois envios simultâneos não deixam duas versões vivas nem furam o limite; o job só grava com `salvar_se_situacao`, então um reenvio no meio do teste não ressuscita a versão substituída. **Resíduo aceito:** o resultado é descartado e o gasto já aconteceu.
- **Dívida #190:** o `--testar` segura uma transação aberta durante as chamadas pagas ao LLM (o job do worker, não: ele fecha a transação antes de testar, `_TestadorSemTransacao`).
- **`respostas` é imutável depois de criada a versão** (`RepositorioPerfisSql.salvar` não as reescreve): mudar o formulário é sempre uma versão nova.
- **Migration 0013 converte dados antigos e apaga a voz lida.** Cumprimento e despedida (um de cada) e até 5 frases viram campos do formulário, as expressões se somam às do formulário (até 5), `rapport = true`; `em_leitura` e `falha_leitura` viram `substituido`; `voz`, `conversas` e `divergencias` são **removidas**. O `downgrade` recria as colunas vazias e `em_teste` volta a `em_revisao`. Só havia dados de teste e demo.
- **O perfil muda só a voz, e isso é testado só com LLM falsa no CI.** O comportamento real do modelo com cada perfil só aparece no teste pago (e nos avisos de voz, que não bloqueiam). O eval real do CD (`.github/workflows/cd.yml`, só quando a conversa da IA muda) roda **sem perfil**.
- **Lista de palavrões é fixa e curta.** Casa por palavra inteira, sem acento; não pega variações inventadas nem ofensas em sequência de palavras. Revisar no PR quando alguém reportar um caso.
- **`tom_de_voz` do `perfil_loja` fica "mudo" com perfil ativo.** O campo continua existindo na configuração da loja ([config-loja.md](config-loja.md)), mas a linha sai do prompt enquanto houver perfil vigente.
- **O tom só é perguntado aqui.** Desde a spec 006 a aba Loja do onboarding não pergunta mais o tom; `tom_de_voz` só existe como legado (lojas que o salvaram antes) e continua valendo sem perfil. Loja nova sem perfil fica com `tom_de_voz = ""` e o prompt não leva a linha `Tom de voz:` (padrão da Power). Não há conversão do tom antigo para o perfil, nem tela que o mostre.
- **O teto do teste subiu para US$ 0,70 porque o roteiro tinha 21 casos (spec 010; 22 desde o M27, 45 casos de passo desde o M45 e 48 desde a spec 037, ainda sob o mesmo teto).** `TETO_TESTE_US` (domínio) e `TETO_PADRAO_US` (`evals/passo/teste_perfil.py`) precisam andar juntos. Mais casos encarecem o teste e aumentam a chance de um caso reprovar por variação da LLM, que o teste repete uma vez antes de culpar o perfil.
- **O admin geral também envia perfil de uma loja** (`loja_autorizada_admin_altera`): o envio dispara o teste automático pago da loja, com o mesmo limite de 3 por dia e o mesmo teto de US$ 0,70; não há trava separada nem registro de quem enviou.
- **A tela Lojas só abre o diálogo para a versão `em_revisao`** (`em_analise`, e só nas lojas com `perfil_em_analise`), mas a API não limita a isso: `POST /admin/lojas/{id}/perfil/recusar` usa `CasosPerfilEquipe.recusar`, que sem versão em revisão recusa a **aprovada em uso** (e restaura a anterior), e `.../aprovar` aprova também a recusada mais recente, como o comando. Quem chamar a API direto tem o mesmo poder do comando.

- **`MOTIVO_POR_CASO` ficou indexado pelos 22 ids do roteiro antigo (M45).** O caso de passo `roteiro:desconto_degraus#3` vale por `desconto_degraus` (e só uma vez, mesmo que vários turnos quebrem); caso de origem `cenario:...` ou `apontamento:...` **não tem frase própria** e o dono vê a frase genérica ("a IA saiu do comportamento esperado em um dos testes de atendimento"). O teste de cobertura do `MOTIVO_POR_CASO` lê uma lista fixa, não os casos de passo: caso novo que quebra um perfil não avisa ninguém de que falta frase.
- **`quebrados` tem dois significados (M45).** Em `perfis_atendimento.teste["quebrados"]` (o que o `aprovar` lê) são os ids dos casos de passo (`roteiro_05_desconto_degraus_t3`); em `ResultadoTeste.quebrados` (que vira o motivo ao dono) são os ids do roteiro antigo, por `quebrados_para_o_dono`.
- **O teste do perfil agora mede um turno por caso, não a conversa (M45).** Um perfil que só quebra a conversa lá pelo 6º turno (tom que escorrega) não aparece: o turno congelado já vem com o histórico gravado no padrão da loja demo, sem a voz do perfil. A voz entra só no turno avaliado.
- **O nome `TestadorPerfilRoteiro` não mudou (M45).** Ele embrulha o teste dos casos de passo, não o roteiro (aposentado).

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
