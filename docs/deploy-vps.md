# Deploy na VPS (1 vCPU, um domínio)

Guia para colocar a plataforma no ar numa VPS pequena, no formato usado no primeiro deploy
(Ubuntu 26.04, 1 vCPU, 4 GB, Hostinger). O desenho: **um domínio só**, com o Caddy na frente servindo
o painel em `/` e a API em `/api`. Assim o navegador fala com uma origem única (sem CORS entre sites)
e o cookie de sessão funciona com `Secure`.

```
navegador --HTTPS--> Caddy (443)
                      |-- /api/*  -> API (uvicorn, 127.0.0.1:8000)   (prefixo /api removido)
                      '-- /*      -> painel (next start, 127.0.0.1:3000)
Postgres, Redis e Evolution: Docker, só em 127.0.0.1 (5432, 6379, 8080)
```

Arquivos de produção em [`infra/prod/`](../infra/prod):

| Arquivo | Vai para |
|---|---|
| `docker-compose.prod.yml` | override do `infra/docker-compose.yml` (portas presas em `127.0.0.1`, `restart: unless-stopped`) |
| `Caddyfile` | `/etc/caddy/Caddyfile` (troque `DOMINIO`) |
| `atendimento-api.service`, `atendimento-worker.service`, `atendimento-painel.service` | `/etc/systemd/system/` |

## 1. Recursos

A pilha mede cerca de **1,5 a 2 GB de RAM**: Postgres + Redis ~130 MB, Evolution e seus bancos
~200 a 300 MB, API + 1 worker ~300 a 400 MB, painel (`next start`) ~150 a 250 MB, SO + Docker
~400 MB. Crie **2 GB de swap** como folga para picos.

## 2. Preparar a VPS (uma vez, como root)

- **Acesso por chave SSH** (não por senha): gere uma chave na sua máquina e cole a pública no painel
  da hospedagem (Hostinger: VPS → Gerenciar → Configurações → Chaves SSH).
- **Swap**: `fallocate -l 2G /swapfile && chmod 600 /swapfile && mkswap /swapfile && swapon /swapfile`
  e a linha `/swapfile none swap sw 0 0` no `/etc/fstab`.
- **Firewall**: `ufw allow OpenSSH && ufw allow 80/tcp && ufw allow 443/tcp && ufw --force enable`
  (libere o SSH **antes** de ligar). Atenção: portas publicadas pelo Docker passam por cima do ufw;
  por isso o override de produção prende Postgres, Redis e Evolution em `127.0.0.1`.
- **Usuário de serviço**: `useradd --system --create-home --home-dir /opt/atendimento --shell
  /usr/sbin/nologin atendimento && usermod -aG docker atendimento`.
- **Pacotes** (fontes oficiais): Docker + Compose, Caddy (repositório da Caddy), Node 24 (NodeSource)
  e `uv` (`curl -LsSf https://astral.sh/uv/install.sh | env UV_INSTALL_DIR=/usr/local/bin sh`).

## 3. Variáveis do `.env` de produção

O `.env` fica em `/opt/atendimento/app/.env` (raiz do repo; o backend lê `../.env`), dono
`atendimento`, permissão `600`. Gere os segredos **no servidor** (`openssl rand -hex 24`), nunca
copie os do dev. Troque `dominio.com` pelo seu domínio.

| Variável | Valor em produção | Por quê |
|---|---|---|
| `COOKIE_SECURE` | `true` | O cookie `sessao` só trafega por HTTPS |
| `CONFIAR_PROXY` | `true` | A API está atrás do Caddy: usa o **último** IP do `X-Forwarded-For` no limite de tentativas de login |
| `CORS_ORIGINS` | `https://dominio.com` | Origem exata do painel; o CORS usa credenciais, não aceita `*` |
| `API_PUBLICA_URL` | `https://dominio.com/api` | Base das URLs de mídia (imagens/áudios) que a API devolve |
| `PAINEL_URL` | `https://dominio.com` | Base do link da conversa na mensagem ao vendedor |
| `POSTGRES_PASSWORD`, `DATABASE_URL` | senha forte (a mesma nos dois) | Não deixe `atendimento/atendimento` |
| `EVOLUTION_API_KEY`, `EVOLUTION_WEBHOOK_TOKEN`, `EVOLUTION_DB_PASSWORD` | valores novos e secretos | Os do `.env.example` são só de dev |
| `EVOLUTION_WEBHOOK_URL` | `https://dominio.com/api/webhooks/evolution` | O webhook entra pelo domínio (a API escuta só em `127.0.0.1`) |
| `LLM_PROVIDER`, `LLM_MODEL`, `LLM_FALLBACK_MODEL` | os mesmos do dev | Provedor e modelos |
| `OPENAI_API_KEY` / `ANTHROPIC_API_KEY` | suas chaves | Só no `.env` do servidor; o dono coloca com `nano`, sem passar por histórico de shell |
| `SEED_SENHA_DEMO` | **ausente** | Em produção não rode o seed da loja demo |

`NEXT_PUBLIC_API_URL` não fica no `.env` do servidor: é lida **no build** do painel (abaixo).

## Atualizar a versão no ar (dia a dia)

Depois do preparo (seções 2 e 3) e do primeiro deploy, toda atualização é um comando, no PowerShell do
Windows, na raiz do **clone de deploy** (`D:\Otoch IA Solutions\PS Power`):

```powershell
powershell -ExecutionPolicy Bypass -File infra\prod\deploy.ps1
```

O [`deploy.ps1`](../infra/prod/deploy.ps1) envia um **commit** (padrão `origin/main`; outro com
`-Ref main` ou `-Ref <sha>`), nunca alterações locais soltas, e:

0. **antes de qualquer build**, roda o roteiro de regressão da Power com a **LLM real** (veja
   "Regressão antes do deploy", abaixo);
1. faz o build do painel numa worktree própria (`.worktrees/deploy`) no commit exato, com
   `NEXT_PUBLIC_API_URL=/api` (só refaz o `npm ci` se o `package-lock.json` mudou);
2. recusa o bundle se ele tiver `Program Files` ou `localhost:8000`;
3. envia `git archive` + `.next` por `scp` e roda o [`deploy-remoto.sh`](../infra/prod/deploy-remoto.sh) na VPS, que
   cria um release novo em `/opt/atendimento/releases/<data>-<sha>`, instala dependências, sobe a
   infra, aplica as migrations, atualiza systemd e Caddyfile, aponta `/opt/atendimento/app` para o
   release e reinicia API, worker e painel;
4. **se a API ou o painel não responderem em 2 min, volta sozinho para o release anterior**;
5. guarda os 3 releases mais recentes e confere `https://<dominio>/api/health` e `/login`.

O `.env` de produção e as mídias do chat ficam em `/opt/atendimento/shared` (fora dos releases; cada
release tem links para eles). Rollback manual: `ln -sfn /opt/atendimento/releases/<anterior>
/opt/atendimento/app && systemctl restart atendimento-api atendimento-worker atendimento-painel`.

### Regressão antes do deploy (LLM real)

Para não publicar uma versão que piorou a conversa, o `deploy.ps1` roda, na worktree do commit
(`.worktrees/deploy/backend`), `uv run python -m evals.roteiro --modo real --teto-us <TetoUS> --confirmo-custo`.
Isso **gasta dinheiro de verdade** (LLM paga), por isso há um teto: se a estimativa passar de `-TetoUS`
(padrão US$ 0,70), o roteiro nem começa. A execução com esse teto foi autorizada pelo dono em 2026-11-30; o teto subiu de US$ 0,50 para US$ 0,70 em 2026-12-05 (spec 010: o roteiro passou de 18 para 21 casos).
A chave da LLM vem do `.env` da raiz do repositório (na sua máquina, não o da VPS). Relatório em
`.worktrees/deploy-regressao`; o resultado de cada deploy fica em `infra/prod/deploy.log` (fora do git).

| Parâmetro | Padrão | Para que serve |
|---|---|---|
| `-TetoUS <valor>` | `0.70` | Teto de custo do roteiro, em dólares. |
| `-SemRegressao` | desligado | Pula o roteiro (emergência). O pulo fica registrado no `deploy.log`. |
| `-RegressaoBloqueia` | **desligado** | Ligado, reprovação, falta de chave ou estouro do teto **abortam** o deploy. Desligado, só aparece `AVISO` no console e no `deploy.log`, e o deploy segue. |
| `-ModoSeco` | desligado | Só mostra o plano da regressão e sai: sem SSH, git, build nem custo. Bom para conferir o comando. |

> **De onde rodar.** O desenvolvimento acontece no WSL (`~/projetos/ps-power`), mas o `deploy.ps1` é PowerShell e usa o
> `ssh`/`scp`, o `tar.exe` e o Node do Windows. Por isso ele roda do clone em `D:\Otoch IA Solutions\PS Power`, que serve só
> para isso: ninguém edita código ali e o script faz o `git fetch` sozinho e publica `origin/main` (ou `-Ref`). Então o fluxo é:
> o PR entra na `main` pelo WSL, e o deploy sai do clone do Windows, sem `git pull` manual. Nunca rode `git worktree prune`
> nesse clone a partir do WSL (apagaria o registro da worktree `.worktrees/deploy`).

Exemplo de ensaio sem custo: `powershell -ExecutionPolicy Bypass -File infra\prod\deploy.ps1 -ModoSeco -TetoUS 0.30`.

Códigos do roteiro: 0 ok, 1 reprovou, 2 uso inválido ou sem chave da LLM, 3 faltou confirmar o custo, 4 estimativa ou gasto
acima do teto. **Se o log disser que a regressão nao passou, o deploy já seguiu** (a não ser com `-RegressaoBloqueia`): leia o
`deploy.log` depois de cada deploy.

Pegadinha do `.env`: o `uv` lê o `--env-file` como linha de shell, então caminho com espaço ou contrabarra
(`D:\Otoch IA Solutions\PS Power\.env`) quebra ("No environment file found at: Power.env") e o roteiro não roda. O script passa
o caminho relativo com barra normal, `--env-file ../../../.env`; não troque por um caminho absoluto. Detalhes em
[apps/infra.md](apps/infra.md).

As seções abaixo descrevem o que o script faz, passo a passo (útil para entender ou fazer à mão).

## 4. Enviar o código

O repositório é privado: em vez de clonar na VPS (o que exigiria credencial do GitHub lá), envie um
pacote do `main`.

1. **Build do painel na sua máquina, a partir do clone de deploy** (1 vCPU não aguenta o `next build` com folga), com a API em `/api`.
   No Windows, **rode pelo PowerShell**: o Git Bash converte `/api` num caminho do Windows
   (`C:/Program Files/Git/api`) e esse valor vai parar no bundle.
   ```powershell
   cd frontend; $env:NEXT_PUBLIC_API_URL = '/api'; npm run build
   ```
   Confira: `grep -r "Program Files" .next/static` não pode achar nada.
2. **Pacotes**: `git archive --format=tar.gz -o app.tar.gz HEAD` e
   `tar -czf next.tar.gz --exclude=.next/cache --exclude=.next/dev .next` (em `frontend/`; no Git Bash
   use `tar --force-local` se o destino tiver `C:`).
3. **Na VPS**: extraia `app.tar.gz` em `/opt/atendimento/app` (o `.env` é preservado), substitua
   `frontend/.next` pelo `next.tar.gz`, `chown -R atendimento:atendimento /opt/atendimento` e instale as
   dependências como `atendimento`:
   ```bash
   cd /opt/atendimento/app/backend && UV_CACHE_DIR=/opt/atendimento/.cache/uv uv sync --no-dev --frozen
   cd ../frontend && npm ci --omit=dev
   ```

## 5. Subir

Na raiz do repo na VPS:

```bash
docker compose -f infra/docker-compose.yml -f infra/prod/docker-compose.prod.yml --env-file .env \
  up -d --wait postgres redis evolution-postgres evolution-redis evolution-api
sudo -u atendimento -H bash -c 'cd backend && UV_CACHE_DIR=/opt/atendimento/.cache/uv uv run --no-sync alembic upgrade head'
cp infra/prod/*.service /etc/systemd/system/ && systemctl daemon-reload
systemctl enable --now atendimento-api atendimento-worker atendimento-painel
sed "s/^DOMINIO {/dominio.com {/" infra/prod/Caddyfile > /etc/caddy/Caddyfile && systemctl reload caddy
```

Não suba `postgres-test` (só testes) nem `erp-mock` (só dev/demo). O Caddy emite e renova o
certificado sozinho (o domínio precisa apontar para o IP da VPS e as portas 80/443 estarem abertas).

Sem domínio próprio ainda, `<ip-com-hifens>.sslip.io` (ex.: `189-24-10-237.sslip.io`) resolve para o
IP e recebe certificado de verdade; para trocar depois, mude a linha do domínio no Caddyfile e as três
URLs do `.env` (`CORS_ORIGINS`, `PAINEL_URL`, `API_PUBLICA_URL`, mais `EVOLUTION_WEBHOOK_URL`), recarregue o
Caddy e reinicie API e worker.

Crie a primeira loja e o login do dono (a senha provisória aparece uma única vez):

```bash
cd /opt/atendimento/app/backend && sudo -u atendimento -H env UV_CACHE_DIR=/opt/atendimento/.cache/uv \
  uv run --no-sync python scripts/criar_loja.py --nome "Loja X" --email dono@loja.com
```

A loja nova nasce com a **IA desligada** ("aguardando onboarding"): o dono preenche o onboarding no painel e envia, e a
equipe libera depois da reunião (mesmo padrão do comando acima, com o script `liberar_loja.py`):

```bash
cd /opt/atendimento/app/backend && sudo -u atendimento -H env UV_CACHE_DIR=/opt/atendimento/.cache/uv \
  uv run --no-sync python scripts/liberar_loja.py --listar
```

Troque `--listar` por `--ver --email dono@loja.com` (respostas do onboarding, para a reunião), `--liberar --email
dono@loja.com` (a IA passa a atender; `--forcar` libera sem o envio do onboarding) ou `--suspender --email dono@loja.com`
(pausa). As lojas que já existiam quando a migration 0011 foi aplicada ficam `liberado`. Detalhes em [apps/onboarding.md](apps/onboarding.md).

Quando o dono enviar um **perfil de atendimento** (voz da loja, pela página "Como sua IA atende" ou pela aba opcional do
onboarding), o **worker o testa e aprova ou recusa sozinho** (roteiro da Power com o LLM real do `.env`, até US$ 0,70 por
teste, 3 envios por loja por dia; a equipe não precisa fazer nada). Sobra para a equipe a versão **em análise** (o teste
falhou duas vezes por culpa nossa: sem chave, erro do LLM, modelo sem preço ou teste incompleto) e qualquer correção
manual, pelo mesmo padrão de comando, com o script `perfil_atendimento.py` (o release é um `git archive` do repositório,
então `scripts/` e `evals/` já vão junto; o worker **também** precisa do `evals/` no release, porque importa o roteiro
para testar):

```bash
cd /opt/atendimento/app/backend && sudo -u atendimento -H env UV_CACHE_DIR=/opt/atendimento/.cache/uv \
  uv run --no-sync python scripts/perfil_atendimento.py --listar
```

O `--listar` mostra só as versões em análise, com as tentativas e a falha. Troque por `--ver --email dono@loja.com`
(respostas do formulário, tentativas, o texto que entra no prompt e o último teste), `--testar --email dono@loja.com
--confirmo-custo` (**pago**: roda os 21 casos do roteiro com o perfil usando o LLM do `.env`, teto padrão de US$ 0,70 por
`--teto-us`; só em versão em análise; sem `--confirmo-custo` só mostra a estimativa), `--aprovar --email dono@loja.com`
(aceita a versão em análise ou a recusada pelo teste; recusa versão sem teste, incompleta ou com caso quebrado; `--forcar`
passa por cima) ou `--recusar --email dono@loja.com --motivo "..."` (também vale para a aprovada em uso: volta a anterior).
O worker precisa estar no ar, com `ANTHROPIC_API_KEY` (ou a chave do provedor em `LLM_PROVIDER`) e `LLM_MODEL` com preço em
`app/domain/precos.py`: sem isso todo teste de perfil vira falha nossa e vai para a equipe (job `testar_perfil_atendimento`
e cron `varrer_testes_perfil`, que trata o teste parado há mais de 40 min). A migration 0012 deixou as lojas
existentes com o perfil ligado e **sem versão**, ou seja, no padrão da Power; a 0013 converte as versões que já existiam
para o formato do formulário (e apaga a voz lida das conversas). Detalhes em [apps/perfil-atendimento.md](apps/perfil-atendimento.md).

Depois de mudar o `.env`: `systemctl restart atendimento-api atendimento-worker`. Logs:
`journalctl -u atendimento-api -f` (idem `-worker`, `-painel`, `caddy`).

## 6. Conferir

- `https://dominio.com/api/health` responde `{"status":"ok",...}` e `http://` redireciona para `https://`.
- `https://dominio.com/login` abre; entrar com o e-mail e a senha provisória pede a troca de senha.
- O cookie `sessao` aparece com `Secure` e `HttpOnly` nas ferramentas do navegador.
- O SSE passa pelo Caddy sem travar: `curl -sN --compressed -b "sessao=<cookie de login>" https://dominio.com/api/lojas/<loja>/eventos`
  mostra `: heartbeat` a cada 15 s (a rota exige o cookie de login; o stream do chat do Simulador,
  `/api/lojas/<loja>/simulador/sessoes/<sessao>/stream`, também, e exige sessão registrada). Abrir sessão de chat não cria lead; só a primeira mensagem.
- De fora, só 22, 80 e 443 respondem (5432, 6379, 8080, 8000 e 3000 fechadas).

## 7. Pendências de operação

- **Backup** do Postgres (snapshots da hospedagem ou `pg_dump` diário para fora da VPS).
- Atualizar uma versão: refaça os passos 4 e 5 (o `alembic upgrade head` aplica migrations novas) e
  `systemctl restart atendimento-api atendimento-worker atendimento-painel`.
