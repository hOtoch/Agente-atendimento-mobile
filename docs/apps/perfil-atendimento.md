# Perfil de atendimento da loja ("Como sua IA atende")

> Código: `backend/app/domain/{perfil_atendimento,exportacao_whatsapp}.py`, `backend/app/application/perfil_atendimento/`, `backend/app/adapters/inbound/http/{perfil_atendimento,schemas_perfil_atendimento}.py`, `backend/app/adapters/outbound/db/perfil_atendimento.py`, `backend/app/adapters/outbound/llm/extrator_voz.py`, `backend/app/infra/perfil_atendimento.py`, `backend/scripts/perfil_atendimento.py`, `backend/evals/roteiro_power/{perfis,teste_perfil,voz}.py`. O bloco "Voz da loja" no prompt está em `backend/app/application/agente/prompt.py` (ver [agente.md](agente.md)). As telas vivem em `frontend/src/features/perfil-atendimento/`, `frontend/src/app/configuracoes/atendimento/` e na aba `atendimento` do onboarding (ver [frontend.md](frontend.md) e [../painel.md](../painel.md)).

## Visão geral (para quem não é técnico)

Toda loja atende com o **método de vendas da Power** (os passos, as regras de preço, troca e parcelas). O perfil de atendimento deixa a loja dar **a própria voz** a esse método: se a equipe é formal ou descontraída, se usa emoji, se vai direto ao ponto ou pergunta mais antes de mostrar aparelhos, que diferenciais tem (garantia própria, entrega no mesmo dia...), que expressões repete ("bora", "show de bola") e, opcionalmente, **como ela cumprimenta e se despede, lido de conversas reais de WhatsApp**.

Analogia: o método da Power é o **roteiro do vendedor**; o perfil é o **sotaque e o uniforme**. Troca o jeito de falar, nunca o roteiro: preço, troca, parcelas e desconto continuam sendo do código.

Como funciona, do ponto de vista do dono e da equipe:

1. O dono (em **Configurações > Como sua IA atende**, ou na aba opcional **Atendimento** do onboarding) responde 5 perguntas e, se quiser, envia até 5 conversas exportadas do WhatsApp (`.txt`), marcando quem é a loja em cada uma e confirmando que a loja autoriza o uso.
2. O sistema **apaga do texto o que identifica o cliente** (nome, telefone, e-mail, valores) e entrega as conversas a um trabalho em segundo plano, que pede à LLM só para **preencher campos** (cumprimento, despedida, expressões, frases de exemplo). Terminada a leitura, as conversas são apagadas do banco.
3. A versão fica **em revisão**. A equipe EquAItor roda um **teste pago** (os 14 casos do roteiro da Power com o perfil) e só então **aprova** ou recusa, por comando no servidor (`scripts/perfil_atendimento.py`). Perfil que quebra o método não é aprovado sem `--forcar`.
4. Aprovado, o perfil passa a valer **na próxima mensagem** da loja. O dono pode **desativar** (volta ao padrão da Power) e **reativar** quando quiser; refazer cria uma versão nova e a aprovada anterior segue valendo até a nova ser aprovada.

O que o código garante (e a LLM não decide): as respostas do questionário **vencem** o que foi observado nas conversas; frase ou expressão com número, valor, promoção ou nome de cliente **nunca entra**; "nenhum emoji" é um "nunca" **aplicado pelo código** em toda mensagem que sai ao cliente (resposta da IA, avisos e mensagens prontas, vigia e follow-up), não um pedido ao prompt; a LLM nunca escreve o texto do prompt (o bloco é montado pelo código, com frases fixas por valor de escolha).

## Responsabilidades

- Guardar **versões** do perfil por loja (numeradas, com situação) e o liga/desliga (`lojas.perfil_atendimento_ativo`).
- Validar o questionário, ler e anonimizar a conversa exportada do WhatsApp (domínio puro) e filtrar o que a LLM devolveu.
- Rodar a leitura das conversas fora da requisição (worker) e apagar as conversas anonimizadas sempre que a leitura termina, com sucesso ou erro.
- Servir o perfil **vigente** (última versão aprovada, se ativo) ao agente a cada turno.
- Expor a API do dono (`/lojas/{id}/perfil-atendimento*`) e o comando da equipe (listar, ver, testar, aprovar, recusar).
- Alimentar a aba opcional `atendimento` do onboarding ([onboarding.md](onboarding.md)).
- **Não** faz: mudar preço, troca, parcelas, desconto, etapa do kanban ou as ferramentas do agente; editar o perfil campo a campo (o dono refaz o questionário); tela de administração para a equipe (só comando).

## Arquivos (tabela: arquivo → papel)

| Arquivo | Papel |
|---|---|
| `backend/app/domain/perfil_atendimento.py` | Enums (`TomPartida`, `UsoEmoji`, `Ritmo`, `Diferencial`, `SituacaoPerfil`), `RespostasAtendimento`, `VozExtraida`, `PerfilAtendimento`, `VersaoPerfil`, `NovaVersao`; filtros (`frase_aceitavel`, `expressao_aceitavel`), `validar_respostas`, `combinar`, `expressoes_efetivas`, `divergencias`; transições (`concluir_leitura`, `falhar_leitura`, `aprovar`, `recusar`, `substituir`), `perfil_vigente`; `TransicaoPerfilInvalida` |
| `backend/app/domain/exportacao_whatsapp.py` | `participantes(texto)`, `anonimizar(texto, participante_loja)`, `contar_mensagens_loja`, `ExportacaoInvalida`, `MensagemExportada` |
| `backend/app/application/perfil_atendimento/portas.py` | Portas (`Protocol`): `RepositorioPerfis` (inclui `travar_loja` e `salvar_se_situacao`), `LeitorPerfilAtivo`, `ExtratorVoz`, `FilaLeituraPerfil`; `ResultadoExtracao`, `ErroExtracao` |
| `backend/app/application/perfil_atendimento/casos_de_uso.py` | `CasosPerfilDono` (`estado`, `enviar_versao`, `ativar`, `desativar`), `CasosLeituraPerfil.ler` (o que o job executa), `CasosPerfilEquipe` (`listar_em_revisao`, `ver`, `registrar_teste`, `aprovar`, `recusar`); `EstadoPerfil`, `ResultadoEnvio`, `ArquivoConversa`; `VersaoNaoEncontrada`, `AprovacaoBloqueada`; constantes `ARQUIVOS_MAX = 5`, `MENSAGENS_LOJA_MINIMO = 20` |
| `backend/app/application/perfil_atendimento/memoria.py` | `RepositorioPerfisEmMemoria` e extrator falso, para testes sem IO |
| `backend/app/adapters/inbound/http/perfil_atendimento.py` | Router `/lojas/{loja_id}/perfil-atendimento` (4 rotas, multipart no envio) |
| `backend/app/adapters/inbound/http/schemas_perfil_atendimento.py` | `RespostasAtendimentoSchema`, `VozExtraidaSchema`, `VersaoPerfilSchema` (inclui `texto_prompt`), `EstadoPerfilSchema`, `EnvioPerfilSchema` |
| `backend/app/adapters/outbound/db/perfil_atendimento.py` | `RepositorioPerfisSql` (`travar_loja`, `salvar_se_situacao`; `obter`/`versoes` com `populate_existing`), `LeitorPerfilAtivoSql` (sessão aberta), `LeitorPerfilAtivoPorFabrica` (sessão curta por chamada), conversões JSON |
| `backend/app/adapters/outbound/llm/extrator_voz.py` | `ExtratorVozLLM`: chama a ferramenta `registrar_voz` do `LLMPort` (saída estruturada) e converte em `VozExtraida` |
| `backend/app/infra/perfil_atendimento.py` | `FilaLeituraArq`, `FilaLeituraAposCommit`, `ConsultaPerfilSql`, `criar_leitor_perfil`, `criar_leitor_perfil_padrao`; constantes `FUNCAO_LER_PERFIL`, `TIMEOUT_LER_PERFIL_S` |
| `backend/app/infra/worker.py` | Tarefa `ler_perfil_atendimento` (ver [nucleo-backend.md](nucleo-backend.md)) |
| `backend/app/infra/{composicao,dependencias}.py`, `backend/app/infra/ganchos/vigia.py` | `LeitorPerfilAtivoPorFabrica` injetado no `ProcessarConversa`, no `Vigia` (`criar_job`) e no `EnviarFollowups`/`RedatorFollowupLLM` (`criar_followups`); `get_casos_perfil_dono`, `get_fila_leitura_perfil` |
| `backend/app/application/agente/emoji_saida.py` | `perfil_proibe_emoji`, `sem_emoji_se_proibido` e `ler_voz`: o "nunca emoji" para os textos que não passam pelo gancho `validacao_saida` (ver [agente.md](agente.md)) |
| `backend/scripts/perfil_atendimento.py` | CLI da equipe (`--listar`, `--ver`, `--testar`, `--aprovar`, `--recusar`) |
| `backend/evals/roteiro_power/perfis.py` | Os 3 perfis do CI: `PERFIL_FORMAL`, `PERFIL_DESCONTRAIDO`, `PERFIL_NEUTRO_CONSULTIVO`; dicionário `PERFIS` |
| `backend/evals/roteiro_power/voz.py` | Checagens de voz geradas do perfil, critério `voz_da_loja` do juiz e o controle negativo de voz |
| `backend/evals/roteiro_power/teste_perfil.py` | `testar_perfil`: a lógica do `--testar` (repetição, comparação com o padrão, teto de custo) |
| `backend/migrations/versions/0012_perfil_atendimento.py` | Coluna `lojas.perfil_atendimento_ativo` e tabela `perfis_atendimento` ([../database.md](../database.md)) |

## Entidades e dados (resumo + link para ../database.md)

- **`perfis_atendimento`**: uma linha por **versão** (`numero` 1, 2... por loja). Guarda `respostas` (JSONB), `voz` (JSONB, nula até a leitura terminar), `divergencias`, `conversas` (JSONB, só o texto **anonimizado**, apagado ao fim da leitura), `motivo_recusa`, `teste` (resultado do `--testar`), `criado_em`, `decidido_em`.
- **`lojas.perfil_atendimento_ativo`** (boolean, padrão `true`): o liga/desliga do dono. Lojas antigas ficam ligadas e **sem versão** = padrão da Power, então o prompt não muda para elas.
- O arquivo `.txt` bruto **nunca** é gravado nem logado: o router só o decodifica e entrega ao caso de uso, que anonimiza.
- Detalhes de campos, índices e a migration em [../database.md](../database.md) (seções 3.1, 3.19 e 5).

### Valores das perguntas (questionário)

| Campo | Tipo | Valores / limites |
|---|---|---|
| `tom` | uma | `formal`, `neutro`, `descontraido` (ponto de partida: o registro do cliente tem prioridade) |
| `emoji` | uma | `nenhum` (o código remove todo emoji), `poucos` (no máximo um por mensagem), `bastante` |
| `ritmo` | uma | `direto`, `consultivo` (uma pergunta a mais sobre o uso do aparelho; a ordem dos passos não muda) |
| `diferenciais` | várias | `garantia_propria`, `assistencia_propria`, `entrega_mesmo_dia`, `aparelhos_revisados` |
| `diferenciais_extras` | até 3 textos | até 60 caracteres cada; recusa valor e palavra de promoção (`R$`, grátis, desconto, brinde, oferta...) |
| `expressoes` | até 5 textos | até 30 caracteres; recusa dígito, valor e palavra de promoção |

### Situações de uma versão

```mermaid
stateDiagram-v2
    [*] --> em_leitura: envio com conversas
    [*] --> em_revisao: envio so com questionario
    em_leitura --> em_revisao: leitura ok (conversas apagadas)
    em_leitura --> falha_leitura: ErroExtracao ou ErroLLM (conversas apagadas)
    em_revisao --> aprovado: equipe aprova (teste ok ou --forcar)
    em_revisao --> recusado: equipe recusa (motivo obrigatorio)
    em_leitura --> substituido: nova versao do dono
    em_revisao --> substituido: nova versao do dono
    aprovado --> substituido: outra versao aprovada
```

`recusado` e `substituido` são finais. `falha_leitura` também fica como está (o dono refaz o envio, que cria outra versão). Só a **aprovada mais recente** vale, e só se `perfil_atendimento_ativo` for `true` (`perfil_vigente`).

## Interfaces

### Rotas (todas com `loja_autorizada`)

| Método e rota | Handler | O que faz | Erros |
|---|---|---|---|
| `GET /lojas/{loja_id}/perfil-atendimento` | `obter_estado` | `EstadoPerfilSchema`: `ativo`, `vigente` (aprovada em uso) e `em_andamento` (a mais recente ainda sem desfecho: em leitura, com falha, em revisão ou recusada, se mais nova que a vigente). Cada versão traz `numero`, `situacao`, `respostas`, `voz`, `motivo_recusa`, `texto_prompt` (o bloco "Voz da loja" exato que a IA recebe) e `criado_em` | 401 sem login; 403 loja de outra conta |
| `POST .../perfil-atendimento/versoes` | `enviar_versao` | **Multipart**: `respostas` (JSON do questionário), `arquivos` (até 5 `.txt`, 1 MB cada), `participantes` (quem é a loja em cada arquivo, na mesma ordem) e `consentimento`. Cria a versão (201) com `aviso` opcional (menos de 20 mensagens da loja) | 422 no padrão `{"erros": [{"caminho","mensagem"}]}`: questionário inválido, arquivo que não é `.txt` ou passa de 1 MB, participante vazio ou ausente do arquivo, mais de 5 arquivos, conversas sem consentimento |
| `POST .../perfil-atendimento/ativar` | `ativar` | Liga o perfil da loja (`perfil_atendimento_ativo = true`). Devolve o estado | |
| `POST .../perfil-atendimento/desativar` | `desativar` | Volta ao padrão da Power sem apagar versões. Devolve o estado | |

Pontos do envio: o arquivo é decodificado em UTF-8 (com ou sem BOM) e, se falhar, em latin-1. O router comita **antes** de liberar a fila (`FilaLeituraAposCommit.liberar()`), para o worker nunca pegar o job antes de a versão existir. Enviar sem conversas cria direto uma versão `em_revisao`, com a voz da versão vigente (se houver) e as divergências recalculadas contra as novas respostas (`_sem_conversas`).

### Portas -> adaptadores

| Porta | Adaptador | Observação |
|---|---|---|
| `RepositorioPerfis` | `RepositorioPerfisSql` (e `RepositorioPerfisEmMemoria`) | `travar_loja` faz `SELECT ... FOR UPDATE` na linha da loja até o fim da transação: `criar_versao` o chama para duas criações simultâneas não pegarem o mesmo número, e `CasosPerfilDono.enviar_versao` o chama **antes** de ler as versões anteriores, para que num duplo clique o segundo envio espere o primeiro comitar e o encontre para substituir. `salvar` não reescreve `respostas`. `salvar_se_situacao(versao, esperada)` é um `UPDATE ... WHERE situacao = esperada` direto no banco (devolve `False` se a situação mudou ou a versão não existe), independente da linha em cache na sessão. `obter` e `versoes` usam `populate_existing` para não devolver linha velha do identity map. Só faz `flush`: quem comita é o router (ou o leitor do job) |
| `LeitorPerfilAtivo` | `LeitorPerfilAtivoPorFabrica` (usado no turno: sessão curta, falha no perfil não suja a transação do turno) e `LeitorPerfilAtivoSql` | Lê só a aprovada mais recente |
| `ExtratorVoz` | `ExtratorVozLLM` (usa o `LLMPort` configurado, o mesmo do agente) | Falha com `ErroExtracao` (resposta inutilizável) ou `ErroLLM` |
| `FilaLeituraPerfil` | `FilaLeituraArq` (job id `perfil:<versao>`, com o prefixo de fila do ambiente), embrulhada por `FilaLeituraAposCommit` | |
| `ConsultaPerfilAtendimento` (do onboarding) | `ConsultaPerfilSql` | "A loja tem alguma versão, de qualquer situação?" |

### Comando da equipe (`scripts/perfil_atendimento.py`)

```text
cd backend
uv run python scripts/perfil_atendimento.py --listar
uv run python scripts/perfil_atendimento.py --ver --email dono@loja.com
uv run python scripts/perfil_atendimento.py --testar --email dono@loja.com [--teto-us 0.50] --confirmo-custo
uv run python scripts/perfil_atendimento.py --aprovar --email dono@loja.com [--forcar]
uv run python scripts/perfil_atendimento.py --recusar --email dono@loja.com --motivo "..."
```

| Ação | O que faz | Saída |
|---|---|---|
| `--listar` | Versões **em revisão** de todas as lojas | 0 |
| `--ver` | Respostas, voz lida, divergências, o texto exato do prompt e o resumo do último teste | 0; 1 sem loja ou sem versão |
| `--testar` | Roda os 14 casos do roteiro com o perfil (**pago**). Sem `--confirmo-custo` só mostra a estimativa. Grava o resultado na versão (`teste`), mesmo quebrado ou incompleto | 0 ok; 1 caso quebrado pelo perfil ou controle do juiz falho; 2 sem chave do LLM, modelo sem preço ou uso inválido; 3 falta `--confirmo-custo`; 4 estimativa ou gasto acima do teto (igual ao `evals.roteiro`) |
| `--aprovar` | Aprova a versão em revisão. **Bloqueia** sem teste, com teste incompleto, com `controle_ok = false` ou com caso em `quebrados`; `--forcar` passa por cima. A aprovada anterior vira `substituido` | 1 se bloqueada |
| `--recusar` | Recusa a versão em revisão; `--motivo` obrigatório | 2 sem motivo |

`--email` é obrigatório menos em `--listar`. Mesmo padrão do `liberar_loja.py`: roda na VPS com o `.env` do servidor (o `evals/` vai junto no release), usa o banco das settings ou `--database-url`. O teto padrão de custo é o de `evals.roteiro` (`TETO_PADRAO_US`, US$ 0,50).

## Fluxos principais

### Do envio à leitura (dono -> worker)

```mermaid
sequenceDiagram
    participant D as Dono (painel)
    participant API as API perfil-atendimento
    participant DOM as dominio (anonimizar, validar)
    participant PG as Postgres
    participant R as Redis (arq)
    participant W as Worker (ler_perfil_atendimento)
    participant LLM as LLM (registrar_voz)
    D->>API: POST /versoes (respostas + .txt + participantes + consentimento)
    API->>DOM: validar_respostas, anonimizar cada conversa
    DOM-->>API: erros (422) ou conversas sem dado de cliente
    API->>PG: travar_loja (FOR UPDATE) e ler as versoes anteriores
    API->>PG: nova versao em_leitura (conversas anonimizadas) e anteriores em leitura/revisao viram substituido
    API->>PG: commit
    API->>R: enfileirar job perfil (so depois do commit)
    API-->>D: estado + aviso (menos de 20 mensagens da loja)
    R->>W: job (timeout 120 s, max_tries=1)
    W->>PG: obter versao (se nao esta em_leitura, nao gasta chamada)
    W->>LLM: conversas anonimizadas, uma unica chamada
    LLM-->>W: VozExtraida (campos)
    W->>DOM: combinar (filtros), divergencias, concluir_leitura
    W->>PG: salvar_se_situacao(em_leitura): versao em_revisao, voz, divergencias, conversas = NULL
```

O resultado da leitura só é gravado se a versão **continuar** `em_leitura` (`salvar_se_situacao`). Se o dono reenviou enquanto a LLM respondia, a versão já virou `substituido`: o resultado é descartado (log de aviso, `CasosLeituraPerfil.ler` devolve `None`) e a versão antiga **não ressuscita**. Em erro (`ErroExtracao` ou `ErroLLM`) a versão vira `falha_leitura` e o erro **não** sobe (sem reenfileirar um gasto pago). Erro inesperado sobe, mas o `finally` já salvou a versão sem as conversas e o leitor comita antes de repropagar.

### A anonimização (`anonimizar`)

Tira, antes de qualquer processamento: telefones, e-mails (`[telefone]`, `[email]`), valores (`R$ ...` e números de 3+ dígitos viram `[valor]`) e o nome de **cada participante que não é a loja** (nome completo e primeiro nome viram `Cliente`). Linhas de sistema saem (mídia oculta, mensagem apagada, aviso de criptografia, chamadas). Lê os formatos Android (`dd/mm/aaaa hh:mm - Nome: texto`) e iOS (`[dd/mm/aaaa, hh:mm:ss] Nome: texto`), hora de 12h, mensagens de várias linhas e os caracteres invisíveis do WhatsApp. Depois da LLM, `CasosLeituraPerfil` ainda descarta qualquer campo que contenha marcador (`[valor]`, `[telefone]`, `[email]`) ou a palavra `Cliente`.

### Como o perfil chega ao agente

```mermaid
graph TD
    TURNO["ProcessarConversa._Turno (a cada turno)"] -->|"_ler_voz(loja_id)"| LEI["LeitorPerfilAtivoPorFabrica"]
    LEI --> SQL["lojas.perfil_atendimento_ativo + ultima versao aprovada"]
    SQL --> VOZ["PerfilAtendimento ou None"]
    VOZ --> PROMPT["montar_sistema(..., voz=)  bloco 'Voz da loja' no fim do bloco da loja"]
    VOZ --> CTX["ContextoTurno.voz"]
    CTX --> SAIDA["validacao_saida: emoji NENHUM -> ContextoSaida.sem_emoji"]
    SAIDA --> TXT["validar_saida remove todo emoji (correcao sem_emoji)"]
    VOZ --> GAR["garantir (invariante), resposta direta e mensagem de espera: sem_emoji_se_proibido"]
    LEI2["LeitorPerfilAtivoPorFabrica (ler_voz)"] --> VIG["Vigia: aviso ao cliente sem emoji"]
    LEI2 --> FUP["Follow-up: instrucao sem emoji, texto da LLM e modelo fixo da loja sem emoji"]
```

- O bloco "Voz da loja" (`bloco_voz`) usa **frases fixas por valor de escolha** e só cita, entre aspas e numa linha, os textos do perfil (diferenciais extras, expressões, cumprimento, despedida, frases de exemplo). Nada lido das conversas vira instrução; `tom_observado` e `emoji_observado` (só para divergência) não entram.
- Com perfil, a linha `Tom de voz:` do `perfil_loja` **sai** do bloco da loja (o perfil a substitui). Sem perfil, o texto é o de sempre (a linha `Tom de voz:` só some se o tom salvo estiver vazio).
- O bloco vai no **bloco da loja** (índice 1 de `montar_sistema`), então o prefixo cacheado (índice 0) não muda.
- Falha ao ler o perfil (`_ler_voz`, que agora delega a `ler_voz` de `emoji_saida.py`) é logada e o turno segue no padrão: o estilo nunca derruba a conversa.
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

### O teste do perfil (`--testar`)

1. Estima o custo (roteiro com o perfil mais 2 controles do juiz). Se passar do teto, não chama a LLM e devolve um resultado "interrompido".
2. Roda o **controle negativo** do juiz (a resposta ruim de propósito precisa ser reprovada) e o **controle de voz** (resposta no tom oposto ao do perfil). Se o primeiro falha, os vereditos do juiz são ignorados; se o segundo falha, só os de voz.
3. Roda os 14 casos com o perfil. Caso que reprova roda de novo com o perfil; reprovou de novo, roda no **padrão** (sem perfil): passou no padrão = `quebrado_pelo_perfil` (bloqueia a aprovação); reprovou também = `ja_falhava_no_padrao` (não é culpa do perfil, não bloqueia); sem como comparar por teto de custo = `nao_avaliado` e `completo = false`.
4. A **voz nunca bloqueia**, exceto uma checagem de código: com `emoji = nenhum`, qualquer emoji na saída reprova o caso (`voz_sem_emoji`), porque o código já deveria ter removido. Emoji demais com "poucos" (3 ou mais numa mensagem) e o critério `voz_da_loja` do juiz viram avisos.

O resultado (`ResultadoTestePerfil.para_dict`) vai para `perfis_atendimento.teste` com as chaves `quebrados`, `casos`, `detalhes`, `avisos_voz`, `avisos`, `controle_ok`, `controle_voz_ok`, `completo`, `interrompido`, `custo_us`, `teto_us`. O `aprovar` lê `quebrados`, `completo` e `controle_ok`.

### Roteiro da Power com perfis (CI, grátis)

`python -m evals.roteiro --modo fake` roda os 14 casos no padrão **e** com cada um dos 3 perfis de `roteiro_power/perfis.py` (formal sem emoji, descontraído com emoji e expressões, neutro consultivo com diferenciais). O relatório mostra o padrão no corpo e uma seção "Perfis" (tabela caso x perfil; JSON na chave `perfis`); o código de saída 1 vale também para caso fora do esperado em qualquer perfil. `evals/ambiente.py` ganhou `LeitorPerfilFixo`, `PERFIL_DO_EVAL` e o gerenciador `com_perfil_do_eval`, para ligar o perfil sem mudar os executores próprios dos casos. Ver [agente.md](agente.md).

## Integração com outros módulos

```mermaid
graph LR
    FE["frontend: Configuracoes e aba do onboarding"] -->|"HTTP multipart"| API["perfil-atendimento (este modulo)"]
    API --> DOM["dominio: perfil_atendimento, exportacao_whatsapp"]
    API -->|"enfileira job"| NUC["nucleo: arq, worker, Postgres"]
    NUC -->|"ler_perfil_atendimento"| API
    API -->|"ExtratorVoz"| LLM["agente: LLMPort"]
    AGE["agente: ProcessarConversa"] -->|"LeitorPerfilAtivo"| API
    ATE["atendimento: Vigia e follow-up"] -->|"LeitorPerfilAtivo (sem emoji)"| API
    ONB["onboarding: aba atendimento"] -->|"ConsultaPerfilAtendimento"| API
    EQ["equipe: perfil_atendimento.py"] --> API
    EQ -->|"--testar"| EVAL["evals: roteiro da Power"]
```

## Configuração (variáveis de ambiente)

Nenhuma variável nova. A leitura usa o LLM já configurado (`LLM_PROVIDER`, `LLM_MODEL`, chave do provedor); o teste da equipe usa os modelos de `evals.roteiro` (`ROTEIRO_MODELO_CLIENTE`, `ROTEIRO_MODELO_JUIZ`, ver [agente.md](agente.md)). Limites fixos no código: 5 arquivos de 1 MB, 20 mensagens da loja (só aviso), timeout do job de 120 s.

## Testes (onde estão e o que cobrem)

| Arquivo | Cobre |
|---|---|
| `backend/tests/unit/domain/test_perfil_atendimento.py`, `test_exportacao_whatsapp.py` | Filtros, validação, `combinar`, divergências, transições, `perfil_vigente`; formatos de exportação e anonimização |
| `backend/tests/unit/application/perfil_atendimento/` (`test_casos_dono.py`, `test_casos_leitura.py`, `test_casos_equipe.py`) | Envio, leitura (conversas apagadas em sucesso e erro), aprovação e trava do teste |
| `backend/tests/unit/adapters/test_extrator_voz.py` | Conversão da saída estruturada, itens inválidos, `ErroExtracao` |
| `backend/tests/unit/agente/test_prompt.py`, `test_texto_resposta.py`, `test_processar_conversa_voz.py` | Bloco "Voz da loja", remoção de emoji, perfil no turno e falha da leitura |
| `backend/tests/unit/agente/test_emoji_todas_as_saidas.py` | Regressão #180: com "emojis: nenhum", nenhuma saída ao cliente leva emoji (garantia, espera, resposta direta, vigia, follow-up com texto da LLM e modelo fixo) e sem perfil nada muda |
| `backend/tests/contract/test_repositorio_perfis.py` (suíte em `contrato_repositorio_perfis.py`) | Mesma suíte para o repositório em memória e o SQL |
| `backend/tests/integration/test_repositorio_perfis_sql.py`, `test_perfil_atendimento_api.py`, `test_banco.py` | SQL real, rotas multipart, migration 0012 |
| `backend/tests/unit/application/test_onboarding_atendimento.py`, `domain/test_onboarding.py` | Aba opcional `atendimento` |
| `backend/tests/unit/evals/test_roteiro_perfis.py`, `test_teste_perfil.py`, `_perfil_falsos.py` | Roteiro com 3 perfis e `testar_perfil` com LLM falso |
| `backend/tests/unit/scripts/test_perfil_atendimento_cli.py` | Parser, saídas e textos do comando |
| `frontend/src/features/perfil-atendimento/*.test.ts(x)`, `components/ui/{lista-textos,bloco-leitura}.test.tsx`, `features/onboarding/onboarding.test.tsx` | Telas e componentes |

## Pegadinhas e dívidas técnicas

- **A anonimização não detecta nomes que não são de participantes** (o dono de uma loja concorrente citado numa mensagem, um nome só no corpo do texto). Mitigação: a equipe lê as conversas já lidas (`--ver` mostra a voz extraída) antes de aprovar, e a LLM é instruída a não incluir nome. O texto anonimizado fica no banco até a leitura terminar.
- **Versão presa em `em_leitura`.** O job tem `max_tries=1` e timeout de 120 s; se o processo do worker morrer no meio, a versão fica `em_leitura` com as conversas anonimizadas no banco até o dono reenviar (o envio novo marca a antiga `substituido` e apaga as conversas). Não há cron de limpeza para isso.
- **Aprovar não passa pela situação da loja.** O perfil vale também antes da liberação (no Simulador) e vale em todos os canais; ele não depende de `situacao_agente = liberado` (essa trava é só da resposta ao cliente real).
- **`ativar` não confere se há versão aprovada**: com `perfil_atendimento_ativo = true` (o padrão) e sem versão aprovada, vale o padrão da Power. O botão do painel só aparece quando existe `vigente`.
- **A aba `atendimento` do onboarding conta como preenchida com qualquer versão**, mesmo substituída ou recusada (`ConsultaPerfilSql.tem_versao`), e nunca é pendência de envio.
- **Reenvio durante a leitura.** Dois reforços (#181): o envio trava a loja antes de ler as versões anteriores (`travar_loja`), então dois envios simultâneos não deixam duas versões vivas; e a leitura só grava com `salvar_se_situacao`, então um reenvio no meio da chamada à LLM não ressuscita a versão substituída. **Resíduo aceito:** um reenvio que coincide com o fim de uma leitura marca a versão como `substituido` e o resultado da leitura é descartado (a LLM já foi paga; o dono tem a versão nova em andamento).
- **Versão só com questionário herda a voz da vigente.** Quem refaz só as respostas (sem conversas) mantém o que foi lido das conversas aprovadas (cumprimento, despedida, frases de exemplo, expressões observadas); as respostas novas valem por cima, porque o questionário tem precedência. Para trocar a voz extraída é preciso reenviar conversas. Sem versão vigente a voz fica vazia. Teste: `test_casos_dono.py::test_sem_arquivos_reaproveita_a_voz_da_versao_vigente`.
- **Dívida #190:** o `--testar` segura uma transação aberta durante as chamadas pagas ao LLM.
- **Participantes no navegador x API.** `frontend/src/features/perfil-atendimento/participantes.ts` repete o formato do `exportacao_whatsapp.py` (data com `/` ou `.`, nome de até 80 caracteres) só para montar a lista de quem é a loja; se o formato do backend mudar, os dois têm de mudar juntos. O backend continua sendo a autoridade (relê o arquivo e valida o nome).
- **`respostas` é imutável depois de criada a versão** (`RepositorioPerfisSql.salvar` não as reescreve): mudar o questionário é sempre uma versão nova.
- **A divergência (questionário x conversas) só aparece para a equipe**: não vai ao schema do dono. O questionário vence sempre.
- **O custo do `--testar` é real** (LLM do agente, do cliente simulado e do juiz). O teto vale para a estimativa e para o gasto medido; as repetições e a comparação com o padrão só acontecem quando um caso reprova, e param antes de passar do teto (resultado incompleto, bloqueia `--aprovar`).
- **O perfil muda só a voz, e isso é testado só com LLM falsa no CI.** O comportamento real do modelo com cada perfil só aparece no `--testar` pago (e nos avisos de voz, que não bloqueiam).
- **`tom_de_voz` do `perfil_loja` fica "mudo" com perfil ativo.** O campo continua existindo na configuração da loja ([config-loja.md](config-loja.md)), mas a linha sai do prompt enquanto houver perfil vigente.
- **O tom só é perguntado aqui.** Desde a spec 006 a aba Loja do onboarding não pergunta mais o tom; `tom_de_voz` só existe como legado (lojas que o salvaram antes) e continua valendo sem perfil. Loja nova sem perfil fica com `tom_de_voz = ""` e o prompt não leva a linha `Tom de voz:` (padrão da Power). Não há conversão do tom antigo para o perfil, nem tela que o mostre.

## Specs relacionadas

- [005-perfil-atendimento](../specs/005-perfil-atendimento/prd.md) — voz da loja por cima do método da Power, leitura de conversas do WhatsApp e aprovação pela equipe (milestone M18, issues #178 a #188) ([tech-spec](../specs/005-perfil-atendimento/tech-spec.md)).
- [006-tom-so-no-atendimento](../specs/006-tom-so-no-atendimento/prd.md) — o tom da IA passa a ser perguntado só no Atendimento; a aba Loja não pergunta mais (issue #192) ([tech-spec](../specs/006-tom-so-no-atendimento/tech-spec.md)).
