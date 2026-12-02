# Infra (Docker local, produção na VPS, teste de carga e CI)

> Código: `infra/` (`docker-compose.yml`, `dev.sh`, `smoke.sh`, `README.md`, `k6/`, `prod/`), `.github/workflows/ci.yml` e `backend/scripts/precisa_regressao.py` (decisão do roteiro real no deploy)

## Visão geral (para quem não é técnico)

O sistema precisa de várias "peças de apoio" para funcionar: um banco de dados (guarda conversas, leads, estoque), uma
memória rápida para a fila de trabalho (Redis) e o programa que fala com o WhatsApp (Evolution API). Esta pasta é a
**caixa de ferramentas que monta e liga tudo isso**:

- **No computador do desenvolvedor**: um comando (`dev.sh up`) liga todas as peças de apoio em contêineres Docker. É como
  ligar a bancada de trabalho inteira com um único interruptor. Outro comando (`smoke.sh`) confere se tudo está de pé.
- **Na produção (a VPS, o servidor alugado)**: um único comando no Windows (`deploy.ps1`) empacota o código, envia ao
  servidor e troca a versão no ar. Cada envio vira uma "pasta de versão" (release); se a nova versão não subir, o
  servidor **volta sozinho para a anterior**. Um proxy (Caddy) cuida do endereço https e do certificado. Antes de publicar,
  o mesmo comando roda o **ensaio de conversas da Power com a IA de verdade** (custo limitado a US$ 0,50 por rodada): é o
  "teste de direção" antes de entregar o carro. Como custa dinheiro, ele só roda quando a IA mudou (prompt, ferramentas,
  regras de negócio, LLM ou o próprio ensaio); deploy só de painel, canal ou infra pula. Por enquanto, se o ensaio reprovar,
  o deploy só avisa e segue.
- **Teste de carga**: um ensaio geral que simula 10 vezes o movimento de uma Black Friday, numa cópia isolada do sistema, sem
  gastar nada com IA e sem mandar mensagem a ninguém.
- **CI (integração contínua)**: um robô do GitHub que, a cada envio de código, roda lint, tipos, testes e build.

Fluxo típico: o dev liga a infra local, programa e testa; o CI valida no GitHub; depois do merge, o dono roda o deploy.

## Responsabilidades

| Responsabilidade | Onde |
|---|---|
| Subir Postgres, Redis, Evolution e ERP simulado para desenvolvimento | `infra/docker-compose.yml`, `infra/dev.sh` |
| Verificar se a infra local está saudável | `infra/smoke.sh` |
| Prender as portas de produção em `127.0.0.1` e reiniciar sempre | `infra/prod/docker-compose.prod.yml` |
| HTTPS, roteamento `/api` x painel, SSE sem buffer | `infra/prod/Caddyfile` |
| Manter API, worker e painel vivos na VPS | `infra/prod/atendimento-*.service` (systemd) |
| Publicar uma versão (build, envio, migrations, troca, rollback) | `infra/prod/deploy.ps1` + `infra/prod/deploy-remoto.sh` |
| Teste de carga ponta a ponta sem custo | `infra/k6/` |
| Validar lint/tipos/testes/build e a segurança das portas de produção | `.github/workflows/ci.yml` |

## Arquivos (tabela: arquivo → papel)

| Arquivo | Papel |
|---|---|
| `infra/docker-compose.yml` | Projeto compose `atendimento`: Postgres dev e de teste, Redis, Evolution (com Postgres/Redis próprios) e ERP simulado. |
| `infra/dev.sh` | Wrapper do compose (`up`, `down`, `logs`, `ps`, `reset`); descobre `API_HOST_IP` no WSL. |
| `infra/smoke.sh` | Smoke da infra local: healthchecks, portas TCP, Evolution e ERP simulado. |
| `infra/README.md` | Resumo curto da infra local e do uso via WSL. |
| `infra/k6/rodar_carga.sh` | Orquestra a pilha isolada do teste de carga e a limpeza. |
| `infra/k6/carga-webhook.js` | Cenário k6 (taxa constante de chegada de webhooks da Evolution). |
| `infra/k6/stub_evolution.py` | Evolution falsa (só biblioteca padrão) que registra os envios. |
| `infra/k6/README.md`, `infra/k6/.gitignore` | Instruções; `saida/` fica fora do git. |
| `infra/prod/docker-compose.prod.yml` | Override de produção do compose. |
| `infra/prod/Caddyfile` | Proxy reverso (modelo; `DOMINIO` é substituído no deploy). |
| `infra/prod/atendimento-api.service`, `-worker.service`, `-painel.service` | Units systemd. |
| `infra/prod/deploy.ps1` | Lado Windows do deploy (build do painel, pacotes, scp/ssh). |
| `infra/prod/deploy-remoto.sh` | Lado VPS do deploy (releases, dependências, migrations, systemd, rollback). |
| `.github/workflows/ci.yml` | Pipeline do GitHub Actions. |

## Entidades e dados

Esta camada não define tabelas. Os dados persistem em volumes Docker nomeados (tabela abaixo); o schema do banco da
aplicação está em [../database.md](../database.md) e é criado pelas migrations do Alembic (ver [nucleo-backend.md](nucleo-backend.md)).

### Serviços do docker-compose (`infra/docker-compose.yml`)

| Serviço | Imagem | Porta (host:contêiner) | Volume | Para quê |
|---|---|---|---|---|
| `postgres` | `postgres:16` | 5432:5432 | `pgdata` | Banco de desenvolvimento (`atendimento`/`atendimento`, sobrescrevível por `POSTGRES_*`). |
| `postgres-test` | `postgres:16` | 5433:5432 | `tmpfs` (some ao parar) | Banco dos testes de integração (`teste`/`teste`, banco `teste`). |
| `redis` | `redis:7` | 6379:6379 | `redisdata` | Fila arq, barramento, locks de conversa, debounce. |
| `evolution-postgres` | `postgres:16` | nenhuma (rede interna) | `evolution_pgdata` | Banco próprio da Evolution. |
| `evolution-redis` | `redis:7` | nenhuma (rede interna) | `evolution_redis` | Cache próprio da Evolution (DB 6). |
| `evolution-api` | `${EVOLUTION_IMAGE:-evoapicloud/evolution-api:v2.3.7}` | 8080:8080 | `evolution_instances` | Gateway do WhatsApp (canal). Webhook global desligado: cada instância recebe o seu ao ser criada. |
| `erp-mock` | build de `../services/erp-mock` | 8090:8090 | nenhum | ERP simulado (ver [erp-mock.md](erp-mock.md)). |

Todos têm `healthcheck`; `dev.sh up` usa `up -d --wait`, que só retorna quando todos estão saudáveis. Os valores vêm de
`.env` (ver `.env.example`) e todos têm default de dev. A Evolution usa `extra_hosts: host.docker.internal:${API_HOST_IP:-host-gateway}`
para alcançar a API que roda no host. Backend, worker e frontend aparecem no compose só como **placeholders comentados**
(não são contêineres hoje; rodam no host em dev e como systemd em produção).

## Interfaces

### `infra/dev.sh`

| Subcomando | O que faz |
|---|---|
| `up` | `docker compose ... up -d --wait` (sobe e espera os healthchecks). |
| `down` | `docker compose ... down` (mantém volumes). |
| `logs [serviço]` | `logs -f --tail=100`, opcionalmente de um serviço. |
| `ps` | Lista os contêineres. |
| `reset` | `down --volumes && up -d --wait` (**apaga os dados dev**). |
| (outro) | Imprime o uso e sai com código 2. |

Detalhes: o script faz `cd` para a raiz do repo e passa `--env-file .env` se o arquivo existir. **`API_HOST_IP`**: se não
estiver definida e `/proc/version` indicar WSL (`microsoft`), ele lê o gateway padrão (`ip route | awk '/^default/ ...'`),
que no WSL em modo NAT é o IP do Windows, e exporta. Sem isso, `host-gateway` aponta para a VM do WSL (não para o Windows) e o
webhook da Evolution leva `ECONNREFUSED 172.17.0.1:8000`, porque a API roda no Windows. O IP muda a cada boot, por isso é
descoberto a cada execução. Por isso **sempre suba/recrie a Evolution pelo `dev.sh`** (regra do CLAUDE.md §5). Fora do WSL o
valor fica `host-gateway`.

### `infra/smoke.sh`

Para `postgres`, `postgres-test`, `redis`, `evolution-postgres`, `evolution-redis`, `evolution-api` e `erp-mock`: lê o status
do healthcheck via `docker inspect` do contêiner `${COMPOSE_PROJECT_NAME:-atendimento}-<svc>-1`. Depois testa portas TCP
5432, 5433, 6379, 8080 e 8090 (`/dev/tcp`), `GET http://127.0.0.1:8080/` = 200 (Evolution) e três chamadas ao ERP simulado:
`/health` = 200, `/produtos` sem token = 401, `/produtos?tamanho=1` com `Bearer` = 200 (o token vem de `ERP_MOCK_TOKEN`, de
`.env` ou `token-dev`). Imprime `[OK]`/`[FAIL]` por verificação e sai com 1 se algo falhar (`SMOKE: FALHOU`).

### Teste de carga (`infra/k6/`)

`bash infra/k6/rodar_carga.sh` mede se o sistema aguenta **10x o pico esperado** (400 msg/min). Resultados e plano:
[../black-friday.md](../black-friday.md). Instruções também em `infra/k6/README.md`.

Pré-requisitos: infra local no ar (Postgres de teste 5433, Redis 6379), Docker (imagem `grafana/k6`, sem instalar k6) e `uv`.

| Variável | Default | Efeito |
|---|---|---|
| `WORKERS` | 1 | Quantidade de workers arq. |
| `RATE_POR_MIN` | 400 | Mensagens por minuto (10x o pico). |
| `DURACAO_S` | 300 | Duração da carga. |
| `LEADS` | 250 | Quantidade de leads simulados. |
| `REENTREGA_A_CADA` | 20 | A cada N mensagens, reenvia o mesmo id em paralelo (testa idempotência). |
| `LLM_FAKE_LATENCIA_MS` / `LLM_FAKE_JITTER_MS` | 2750 / 1250 | LLM simulado: 1,5 a 4 s por chamada. |
| `API_PORTA` / `STUB_PORTA` | 8100 / 8199 | Portas da API isolada e da Evolution falsa. |
| `REDIS_DB` | 5 | DB do Redis usado e **apagado (`flushdb`)** no fim. |
| `CONTAINER_PG` / `CONTAINER_REDIS` | `atendimento-postgres-test-1` / `atendimento-redis-1` | Nomes dos contêineres usados via `docker exec`. |
| `ESVAZIAR_TIMEOUT_S` | 900 | Tempo máximo esperando a fila esvaziar. |

Sequência do script:

1. Gera `RUN_ID` (epoch), banco `carga_<run>` e pasta `infra/k6/saida/<run>/` (ignorada pelo git).
2. **Guardas antes do trap**: aborta (exit 2) se `REDIS_DB=0` ou se o DB escolhido não estiver vazio, pois a limpeza faz `flushdb`.
3. `trap limpar EXIT`: mata os processos, `flushdb` do DB do Redis e `DROP DATABASE ... WITH (FORCE)`.
4. Remove `ANTHROPIC_API_KEY`/`OPENAI_API_KEY` do ambiente (nada pago) e exporta `DATABASE_URL`, `REDIS_URL`, `EVOLUTION_API_URL` (stub), `EVOLUTION_WEBHOOK_TOKEN=token-carga`, `MIDIA_DIR`, `LLM_FAKE_*`.
5. Cria o banco no Postgres de teste, roda `alembic upgrade head` e o seed (loja demo `00000000-0000-4000-8000-00000000de30`).
6. Sobe o stub da Evolution, a API (`uvicorn`, direto do `.venv` para o PID ser do processo real), N workers (`arq app.infra.worker.WorkerSettings`) e o amostrador de fila (`backend/scripts/amostrar_fila.py`, CSV a cada 1 s); espera `/health` (até 60 s).
7. Roda o k6 via Docker (`--network host`) com `carga-webhook.js` (saída JSON + resumo).
8. Espera a fila esvaziar (zcard=0 e nada em execução por 10 amostras seguidas, ou timeout).
9. Roda `backend/scripts/analisar_carga.py` (latência de ingestão, fila, throughput, latência até a resposta) e `backend/scripts/checar_contagem.py` (ids que o k6 enviou x `mensagens.id_externo` no banco: perdidas, duplicadas, inesperadas). O código de saída do script é o da checagem: **diferente de 0 se perdeu ou duplicou mensagem**. Relatório em `saida/<run>/relatorio.txt`.

`stub_evolution.py` é um `ThreadingHTTPServer` (só stdlib) em `127.0.0.1`: todo `POST` vira uma linha JSONL
`{t, rota, numero}` e responde `{"key": {"id": "STUB<hex>"}}` como a Evolution; `GET` responde `{"status": 200, "stub": true}`.
Serve para medir quando a resposta ao cliente "saiu". `carga-webhook.js` usa o executor `constant-arrival-rate` (até 400 VUs),
leads em rajadas de 1 a 4 mensagens, reentrega simultânea do mesmo id e emite a métrica `msg_enviada` com tags
`id_wa/status/resultado/numero`. O LLM simulado (`LLM_FAKE_LATENCIA_MS`, em `backend/app/infra/settings.py`) nunca liga por padrão.

### Produção (`infra/prod/`)

**`docker-compose.prod.yml`** (usado como segundo `-f`): sobrescreve (`!override`) as portas de `postgres`, `redis` e
`evolution-api` para `127.0.0.1:<porta>` e põe `restart: unless-stopped` em todos os cinco serviços de infra. Motivo: portas
publicadas pelo Docker passam por cima do `ufw`; `"5432:5432"` deixaria o Postgres aberto na internet. **Não sobem em produção:
`postgres-test` e `erp-mock`** (o deploy nomeia explicitamente os 5 serviços que sobem).

**`Caddyfile`** (modelo; a linha `DOMINIO {` é trocada por `sed` no deploy):

| Caminho | Destino |
|---|---|
| `/api/*` | `handle_path` remove o prefixo e faz proxy para `127.0.0.1:8000` (API), com `flush_interval -1` (SSE do painel e do chat sem buffer). |
| qualquer outro | `127.0.0.1:3000` (painel `next start`). |

Também `encode zstd gzip`. O Caddy emite e renova o certificado sozinho (o domínio precisa apontar para a VPS, com as portas 80/443 abertas).

**Units systemd** (rodam como usuário `atendimento`, `Restart=always`, `RestartSec=3`, `SuccessExitStatus=143` porque `uv`/`npm` saem com 143 no SIGTERM):

| Unit | Comando | Observação |
|---|---|---|
| `atendimento-api` | `uv run --no-sync uvicorn app.main:app --host 127.0.0.1 --port 8000 --proxy-headers --forwarded-allow-ips 127.0.0.1 --timeout-graceful-shutdown 3` | WorkingDirectory `/opt/atendimento/app/backend`. |
| `atendimento-worker` | `uv run --no-sync arq app.infra.worker.WorkerSettings` | Mesmo diretório; `After=docker.service`. |
| `atendimento-painel` | `npm run start -- -H 127.0.0.1 -p 3000` | WorkingDirectory `.../app/frontend`, `NODE_ENV=production`. |

`/opt/atendimento/app` é um link simbólico para o release ativo, então as units não mudam a cada deploy.

**Layout na VPS** (descrito no cabeçalho de `deploy-remoto.sh`):

| Caminho | Conteúdo |
|---|---|
| `/opt/atendimento/releases/<data>-<sha>/` | Um diretório por deploy; os 3 mais recentes ficam. |
| `/opt/atendimento/app` | Link para o release atual (usado pelo systemd). |
| `/opt/atendimento/shared/.env` | `.env` de produção (fora dos releases, `chmod 600`; linkado em cada release). |
| `/opt/atendimento/shared/midias/` | Mídias do chat (`backend/.midias` de cada release aponta para cá). |

**`deploy.ps1`** (PowerShell no Windows). Parâmetros:

| Parâmetro | Padrão | Efeito |
|---|---|---|
| `-Ref` | `origin/main` | Commit a enviar. |
| `-Servidor`, `-Chave`, `-Dominio` | IP da VPS (`root@...`), `%USERPROFILE%\.ssh\id_ed25519_vps`, domínio `*.sslip.io` | Destino e chave SSH. |
| `-SemConfirmar` | desligado | Não pergunta `s/N` antes de enviar. |
| `-TetoUS` | `0.50` | Teto de custo (US$) do roteiro real, repassado como `--teto-us`. Se a estimativa passar dele, o roteiro nem começa (código 4). |
| `-SemRegressao` | desligado | Pula o roteiro (emergência). Grava `ATENCAO: -SemRegressao: roteiro de regressao PULADO ...` em `infra/prod/deploy.log`. |
| `-ForcarRegressao` | desligado | Roda o roteiro mesmo sem mudança no agente (ex.: troca de modelo no `.env`, que não aparece no git). Com `-SemRegressao` junto, o roteiro é pulado e `-ForcarRegressao` é ignorado. |
| `-RegressaoBloqueia` | **desligado** | Ligado, qualquer código de saída diferente de 0 do roteiro aborta o deploy (`throw`). Desligado, só registra `AVISO` no log e o deploy segue. |
| `-ModoSeco` | desligado | Imprime o plano da regressão (parâmetros, comando `uv ...` e códigos) e sai com 0, **sem SSH, git, build nem custo**. |

Passos:

1. Confere a chave SSH e testa a conexão **antes** do build (falha em segundos).
2. `git fetch` e resolve o commit; avisa se ainda não está no origin; pede confirmação (`s/N`) salvo `-SemConfirmar`.
3. Cria/atualiza a worktree `.worktrees/deploy` no commit exato (envia sempre um commit, nunca alterações locais soltas).
4. **Regressão do roteiro da Power com a LLM real** (antes do `npm ci` e do build, depois da worktree existir). Primeiro **decide se roda**
   (salvo `-SemRegressao` ou `-ForcarRegressao`): `Get-CommitNoAr` faz `ssh ... readlink -f /opt/atendimento/app` e extrai o `<sha7>` do final do nome do release;
   em `.worktrees/deploy/backend` roda `uv run --no-project python scripts/precisa_regressao.py --repo .. "--de=<no ar>" --para <sha>`.
   Código 0 = RODAR (log `regressao vai rodar ...: <motivo>`), 10 = PULAR (log `regressao PULADA no deploy de <sha> (commit no ar: <sha>): PULAR: <motivo>` e segue para o build),
   outro = `AVISO: nao deu para decidir a regressao (codigo N); roda por seguranca`. Se rodar, entra em
   `.worktrees/deploy/backend` e roda `uv run [--env-file ../../../.env] python -m evals.roteiro --modo real --teto-us <TetoUS> --confirmo-custo --saida <raiz>\.worktrees\deploy-regressao`.
   O `--confirmo-custo` é passado pelo próprio script porque o dono autorizou essa execução com esse teto (decisão de 2026-11-30;
   ver `CLAUDE.md` §1.6). O relatório vai para `.worktrees/deploy-regressao`. O `.env` só entra no comando se existir na raiz do repo.
   Cada resultado é escrito no `infra/prod/deploy.log` (ignorado pelo git, regra `*.log`), junto com o commit e o domínio:

   | Código do roteiro | Significado (texto do log) |
   |---|---|
   | 0 | `regressao OK` (log com o caminho do relatório) |
   | 1 | o roteiro reprovou |
   | 2 | uso inválido ou sem chave da LLM (`.env`) |
   | 3 | faltou confirmar o custo |
   | 4 | estimativa ou gasto acima do teto |
   | outro | falha inesperada |

   Código diferente de 0: com `-RegressaoBloqueia` o deploy aborta (`regressao BLOQUEOU o deploy`); sem ele registra `AVISO: regressao nao passou (...)` e segue.
5. `npm ci` só se o hash do `package-lock.json` mudou (marca em `node_modules/.deploy-lock-hash`).
6. Build do painel com `NEXT_PUBLIC_API_URL=/api` definido no PowerShell (o Git Bash converteria `/api` num caminho do Windows).
7. **Conferência do bundle**: falha se o JS do navegador contém `Program Files` ou `localhost:8000`.
8. Empacota (`git archive` do commit + `.next` sem cache) e envia por `scp`; extrai em `releases/<yyyyMMdd-HHmmss>-<sha7>` e chama `deploy-remoto.sh`.
9. Confere `https://<dominio>/api/health` e `/login`.

**`deploy-remoto.sh`** (roda como root na VPS, de dentro do release):

```mermaid
flowchart TD
    A["Release extraido"] --> B["Valida backend/ e frontend/.next/BUILD_ID"]
    B --> C["Layout compartilhado: .env e midias em shared/"]
    C --> D["uv sync --no-dev --frozen e npm ci --omit=dev"]
    D --> E["docker compose up -d --wait dos 5 servicos de infra"]
    E --> F["alembic upgrade head"]
    F --> G["Instala units systemd e atualiza Caddyfile se mudou"]
    G --> H["Troca o link app para o release novo e reinicia api, worker, painel"]
    H --> I{"API e painel respondem em ate 2 min?"}
    I -- sim --> J["Confere worker ativo e remove releases antigos"]
    I -- nao --> K["ROLLBACK: aponta app para o release anterior e reinicia"]
    K --> L["Sai com erro"]
```

Detalhes: na primeira execução, se `app` era um diretório comum, move `.env` e mídias para `shared/` e guarda o antigo em
`releases/legado-<data>`. A saúde é `GET 127.0.0.1:8000/health` e `GET 127.0.0.1:3000/login` (40 tentativas de 3 s). A troca do
link é atômica (`ln -sfn` para `app.novo` e `mv -T`). A limpeza mantém os 3 releases mais recentes, nunca removendo o atual nem
o anterior. As migrations rodam **antes** da troca: se o release novo falhar e voltar, o banco já está no schema novo (ver pegadinhas).
Preparo da VPS, firewall, domínio sslip.io e operação: [../deploy-vps.md](../deploy-vps.md).

### CI (`.github/workflows/ci.yml`)

Dispara em todo `push` e em `pull_request` para `main`; `concurrency` cancela execuções antigas da mesma ref; permissão só de leitura.

| Job | Timeout | Passos |
|---|---|---|
| `backend` | 15 min | Services `postgres:16` (porta 5433, `teste/teste`) e `redis:7`; `uv sync --frozen`; `ruff check`; `ruff format --check`; `mypy app evals`; `lint-imports` (Import Linter, regras de camada); `pytest` **com integração** (`EXIGIR_INTEGRACAO=1`: banco fora quebra em vez de pular). |
| `frontend` | 15 min | Node 24; `npm ci`; `npm run lint`; `npm run typecheck`; `npm test -- --run`; `npm run build`. |
| `erp-mock` | 10 min | `uv sync --frozen`; ruff check e format; `mypy app tests`; `pytest`. |
| `infra` | 5 min | Copia `.env.example` para `.env`; `docker compose config -q` (dev e dev+prod); verifica que **nenhuma porta dos serviços de produção sai de `127.0.0.1`**; `shellcheck infra/prod/*.sh`. |

## Fluxos principais

### Ambiente local (Windows + WSL/Docker)

```mermaid
graph TD
    subgraph Windows["Windows (host de desenvolvimento)"]
        API["API uvicorn :8000"]
        WRK["Worker arq"]
        PAINEL["Painel Next.js :3000"]
        PS["PowerShell / Git Bash"]
    end
    subgraph WSL["WSL Ubuntu com Docker"]
        DEVSH["infra/dev.sh up"]
        subgraph Compose["docker compose projeto atendimento"]
            PG["postgres :5432"]
            PGT["postgres-test :5433 tmpfs"]
            RD["redis :6379"]
            EV["evolution-api :8080"]
            EVPG["evolution-postgres"]
            EVRD["evolution-redis"]
            ERP["erp-mock :8090"]
        end
    end
    PS -->|"wsl -e sh -c ... dev.sh"| DEVSH
    DEVSH -->|"API_HOST_IP = gateway do WSL = IP do Windows"| EV
    DEVSH --> Compose
    EV --> EVPG
    EV --> EVRD
    API -->|"localhost:5432 / 6379"| PG
    API --> RD
    WRK --> RD
    WRK --> PG
    EV -.->|"webhook host.docker.internal:8000"| API
    API -->|"envio de mensagens"| EV
    PAINEL -->|"NEXT_PUBLIC_API_URL"| API
```

No Windows não existe `docker` no Git Bash/PowerShell: o daemon roda no WSL (ligue com `wsl -u root service docker start` uma vez por boot) e as portas
publicadas ficam acessíveis em `localhost`. Comandos prontos estão no CLAUDE.md §5.

### Produção (VPS)

```mermaid
graph TD
    NAV["Navegador / cliente"] -->|"https :443"| CADDY["Caddy (certificado automatico)"]
    EVWA["WhatsApp via Evolution"] -.->|"webhook"| CADDY
    CADDY -->|"/api/* sem o prefixo, SSE sem buffer"| API["atendimento-api uvicorn 127.0.0.1:8000"]
    CADDY -->|"demais caminhos"| PAINEL["atendimento-painel next start 127.0.0.1:3000"]
    WRK["atendimento-worker arq"]
    subgraph Docker["Docker compose (somente 127.0.0.1)"]
        PG["postgres 5432"]
        RD["redis 6379"]
        EV["evolution-api 8080"]
        EVPG["evolution-postgres"]
        EVRD["evolution-redis"]
    end
    API --> PG
    API --> RD
    WRK --> PG
    WRK --> RD
    API --> EV
    EV --> EVPG
    EV --> EVRD
    LINK["/opt/atendimento/app (link) -> releases/data-sha"] --- API
    LINK --- WRK
    LINK --- PAINEL
    SHARED["shared/.env e shared/midias"] --- LINK
```

### Deploy (visão de sequência)

```mermaid
sequenceDiagram
    participant Dev as Dev (PowerShell)
    participant Git as git (worktree deploy)
    participant VPS as VPS (root)
    participant SD as systemd
    Dev->>VPS: ssh true (testa a conexao)
    Dev->>Git: checkout do commit na worktree deploy
    Dev->>Dev: uv run evals.roteiro --modo real (LLM real, teto US$ 0,50; resultado no deploy.log)
    Dev->>Git: npm run build com /api
    Dev->>Dev: confere bundle sem Program Files e localhost:8000
    Dev->>VPS: scp app.tar.gz e next.tar.gz
    Dev->>VPS: ssh deploy-remoto.sh release dominio
    VPS->>VPS: uv sync, npm ci, compose up, alembic upgrade head
    VPS->>SD: troca link app e restart api, worker, painel
    alt API e painel saudaveis
        VPS-->>Dev: OK release no ar
        Dev->>Dev: confere https dominio /api/health e /login
    else falhou
        VPS->>SD: rollback para o release anterior
        VPS-->>Dev: erro
    end
```

## Integração com outros módulos

```mermaid
graph LR
    INFRA["infra/"] -->|"sobe Postgres e Redis"| NUC["nucleo-backend"]
    INFRA -->|"sobe Evolution"| CAN["canais"]
    INFRA -->|"sobe erp-mock"| ERP["erp-mock"]
    ERP --> EST["estoque-erp"]
    K6["infra/k6"] -->|"usa scripts amostrar_fila, analisar_carga, checar_contagem"| NUC
    K6 -->|"POST /webhooks/evolution"| CAN
    CI["ci.yml"] -->|"testa"| NUC
    CI -->|"testa"| FE["frontend"]
    CI -->|"testa"| ERP
    DEPLOY["infra/prod"] -->|"alembic, systemd, build"| NUC
    DEPLOY --> FE
```

Documentos relacionados: [nucleo-backend.md](nucleo-backend.md) (settings, worker, migrations, scripts de carga), [canais.md](canais.md) (webhook da Evolution),
[estoque-erp.md](estoque-erp.md), [erp-mock.md](erp-mock.md), [frontend.md](frontend.md), [../architecture.md](../architecture.md), [../deploy-vps.md](../deploy-vps.md),
[../black-friday.md](../black-friday.md).

## Configuração

Variáveis lidas pelo compose (todas com default de dev; valores reais em `.env`, nunca commitado; modelo em `.env.example`):

| Variável | Default | Usada em |
|---|---|---|
| `POSTGRES_USER` / `POSTGRES_PASSWORD` / `POSTGRES_DB` | `atendimento` | `postgres` |
| `POSTGRES_TEST_USER` / `POSTGRES_TEST_PASSWORD` | `teste` | `postgres-test` (banco fixo `teste`) |
| `EVOLUTION_DB_PASSWORD` | `evolution` | `evolution-postgres` e a URI da Evolution |
| `EVOLUTION_API_KEY` | `troque-esta-chave` | `AUTHENTICATION_API_KEY` da Evolution (header `apikey`) |
| `EVOLUTION_IMAGE` | `evoapicloud/evolution-api:v2.3.7` | Imagem da Evolution |
| `API_HOST_IP` | `host-gateway` (no WSL o `dev.sh` define) | `extra_hosts` da Evolution |
| `ERP_MOCK_TOKEN` / `ERP_MOCK_LATENCIA_MS` / `ERP_MOCK_ERRO_PCT` | `token-dev` / `0` / `0` | `erp-mock` |
| `COMPOSE_PROJECT_NAME` | `atendimento` | prefixo dos contêineres no `smoke.sh` |

Em produção, `deploy.ps1` tem como padrão o IP da VPS atual em `-Servidor` (usuário `root`), um domínio `*.sslip.io`
derivado desse IP em `-Dominio` e `-Chave %USERPROFILE%\.ssh\id_ed25519_vps` (valores fixos no script; trocar de VPS exige passar os parâmetros). A Evolution roda com `SERVER_URL: http://localhost:8080` fixo no compose.

## Testes

| O quê | Onde | Cobre |
|---|---|---|
| Smoke da infra | `infra/smoke.sh` (manual) | Healthchecks, portas, Evolution e ERP simulado. |
| Carga | `infra/k6/rodar_carga.sh` (manual, sem custo) | Perda/duplicação de mensagens, fila, latência. A lógica de `checar_contagem.py` tem testes em `backend/tests/unit/infra`. |
| Validação de compose, portas de produção e shellcheck | job `infra` do CI | Compose válido e nenhuma porta de produção fora de `127.0.0.1`. |
| Deploy | `backend/tests/unit/test_deploy_ps1.py` (CI) | Só o `deploy.ps1` e só até o `-ModoSeco` (lê o texto do script e roda o plano numa cópia, com servidor e chave inexistentes; pula se não houver `powershell`/`pwsh`). Cobre parâmetros e padrões, script só ASCII, regressão antes do build, registro do `-SemRegressao` no log, o `--env-file` relativo e a decisão "só roda se o agente mudou" (`-ForcarRegressao`, `readlink`, `precisa_regressao.py`, log de pulo). A lógica de decisão tem testes próprios em `backend/tests/unit/scripts/test_precisa_regressao.py`. O resto do `deploy.ps1` e o `deploy-remoto.sh` só são exercitados em deploys reais (no CI, apenas `shellcheck` do `.sh`). |

## Pegadinhas e dívidas técnicas

- **Migrations antes da troca de release**: `alembic upgrade head` roda antes do restart. Se o release novo falhar a checagem de saúde e o rollback voltar o código, o banco **continua no schema novo**. Migrations precisam ser compatíveis com o release anterior (expandir antes de contrair); o rollback não desfaz migration.
- **Dados do deploy fixos no script**: IP da VPS, usuário `root` e domínio `sslip.io` são defaults em `infra/prod/deploy.ps1` (não são segredo, mas acoplam o script a um servidor). A chave SSH fica fora do repo.
- **`SERVER_URL` da Evolution é `http://localhost:8080`** também em produção (compose base, sem override). Funciona porque o webhook é definido por instância, mas qualquer URL absoluta gerada pela Evolution (ex.: mídia) sai com `localhost`.
- **`EVOLUTION_API_KEY` default `troque-esta-chave`**: em dev fica aberto de propósito; em produção o `.env` precisa trocar (o compose não falha se esquecerem).
- **Portas publicadas furam o ufw**: por isso o override de produção e o guarda no CI. Todo serviço novo do compose que publique porta e suba na VPS precisa entrar no override **e** na lista `prod` do passo do CI (que lista os 5 serviços pelo nome).
- **Modo seco roda no `pwsh` do Linux no CI**: nada que só exista no Windows (`$env:SystemRoot`, caminho do `tar.exe`) pode ser avaliado antes do `exit 0` do `-ModoSeco`; por isso `$Tar` é montado só depois dele, logo antes de empacotar o `.next`. O teste `test_nada_so_do_windows_e_avaliado_antes_do_modo_seco` quebra se alguém voltar isso para o topo do script.
- **`--env-file` do `uv` é lido como linha de shell (#104)**: contrabarra vira escape e espaço separa argumentos. Com o projeto em `D:\Otoch IA Solutions\PS Power`, o caminho absoluto virava `Power.env` e o `uv` falhava com `No environment file found at: Power.env`; como o `-RegressaoBloqueia` é desligado, o roteiro **nunca rodava e o deploy só avisava**. Por isso o `deploy.ps1` passa `--env-file ../../../.env`: relativo ao diretório de trabalho do roteiro (`.worktrees/deploy/backend`), com barra normal, sem espaço. Nunca passe o caminho absoluto do `.env`; mover a worktree de deploy de lugar exige ajustar `$EnvRegressao`. Os testes `test_env_file_vai_relativo_para_o_uv_nao_quebrar_o_caminho_no_espaco` e `test_modo_seco_mostra_o_env_file_relativo` guardam isso. Dica: o `-ModoSeco` mostra o comando `uv` exato.
- **Regressão do deploy não bloqueia ainda**: `-RegressaoBloqueia` vem desligado (decisão: até o M13 terminar a reprovação só avisa). Reprovação, falta de chave e estouro de teto ficam apenas no `infra/prod/deploy.log` e no console; quem não ler o log publica mesmo assim. Cada rodada paga LLM real (até `-TetoUS`), e só ocorre quando o agente mudou (ver a pegadinha acima).
- **Regressão pulada quando só o `.env` mudou**: `scripts/precisa_regressao.py` compara arquivos do git (`backend/app/application/agente/`, `backend/app/domain/`, `backend/app/adapters/outbound/llm/`, `backend/app/application/llm.py`, `backend/evals/`). Modelo da LLM e demais variáveis ficam no `.env`, fora do git: trocou o modelo, use `-ForcarRegressao` ou o deploy pula o roteiro. Mudar a lista `CAMINHOS_DO_AGENTE` quando surgir outro módulo que influencie a IA (ex.: um adaptador novo fora desses caminhos). Sem saber o commit no ar (primeiro deploy, release sem `-<sha>` no nome, SSH falhou, commit desconhecido localmente) o script manda rodar; o `Get-CommitNoAr` depende do formato `releases/<data>-<sha7>`. O `--de=` vai colado porque o PowerShell 5.1 descarta argumento vazio. Cada pulo fica só no `deploy.log`.
- **Build do painel só pelo PowerShell**: o Git Bash converte `/api` em caminho do Windows; o deploy confere o bundle (`Program Files`, `localhost:8000`) justamente por isso.
- **`rodar_carga.sh` presume nomes de contêiner** (`atendimento-postgres-test-1`, `atendimento-redis-1`) e o `.venv` em `backend/.venv/bin`; mudar o nome do projeto compose quebra o script (há as variáveis `CONTAINER_*`). Ele usa o Redis de dev (DB 5): o guarda impede apagar um DB com dados, mas o servidor é **compartilhado** com o desenvolvimento.
- **Placeholders no compose**: `backend`, `worker` e `frontend` comentados não refletem a realidade (rodam fora do Docker); `infra/README.md` também diz que ainda são placeholders.
- **Sem teste do deploy**: troca de release e rollback nunca são exercitados no CI; só `shellcheck`.
- **`ERP_MOCK_URL` do `.env.example` não é lida pelo `app`** (ver [erp-mock.md](erp-mock.md)).
- **Teste de carga só local**: roda em Linux/WSL (usa `docker exec`, `ip route` etc.) e não está no CI.

## Specs relacionadas

(nenhuma ainda — a partir de agora o agente doc-sync-onboarding acrescenta as specs de docs/specs/ que tocarem este módulo)
