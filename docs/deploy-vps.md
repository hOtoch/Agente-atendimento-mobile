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
| `deploy-remoto.sh` | roda na VPS a cada deploy (chamado pelo receptor): release, migrations, systemd, Caddy, rollback |
| `receber-deploy.sh` | `/usr/local/sbin/receber-deploy`: receptor SSH da chave do CD (instalação inicial manual; depois o `deploy-remoto.sh` o atualiza) |

O CD fica em [`.github/workflows/cd.yml`](../.github/workflows/cd.yml) e a decisão do que publicar em
[`backend/scripts/mudancas.py`](../backend/scripts/mudancas.py).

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
| `CHAVE_MESTRA_SEGREDOS` | chave Fernet gerada no servidor (**antes do merge do M36**) | Cifra as chaves do Mercado Phone de cada loja no banco. Gere com `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`. **Perdê-la = todos os donos colarem a chave de novo**: guarde no mesmo cofre/backup das outras chaves do `.env` (não junto do dump do banco). Sem ela o ERP de todas as lojas fica desligado |
| `MERCADOPHONE_API_KEY` | **só durante a transição** | Chave única antiga; só o `migrar_chave_erp.py` a lê. Depois da transição, apague a linha |

`NEXT_PUBLIC_API_URL` não fica no `.env` do servidor: é lida **no build** do painel (abaixo).

### Chave do Mercado Phone por loja (M36, spec 025)

O deploy do M36 tira a chave do ERP do `.env` e passa a guardá-la **por loja, cifrada no banco**. Como o CD publica
sozinho no merge, a ordem importa (o `.env` tem de estar pronto **antes**):

1. **Antes do merge**: gere a `CHAVE_MESTRA_SEGREDOS` (comando na tabela acima) e ponha no `.env` da VPS
   (`/opt/atendimento/app/.env`). Guarde uma cópia no mesmo backup das outras chaves.
2. **Merge na `main`**: o CD publica e aplica a migration `0020` (cria `credencial_erp`; ela **não** copia nada do `.env`).
   A partir daqui, até o passo 3, o ERP da Power **não sincroniza** (loja sem chave é pulada; o estoque salvo é mantido).
3. **Rode a transição** na VPS (mesmo padrão dos outros comandos da equipe, ver seção 5; `--simular` antes, se quiser):

   ```
   cd /opt/atendimento/app/backend && sudo -u atendimento -H env UV_CACHE_DIR=/opt/atendimento/.cache/uv \
     uv run --no-sync python scripts/migrar_chave_erp.py --simular
   cd /opt/atendimento/app/backend && sudo -u atendimento -H env UV_CACHE_DIR=/opt/atendimento/.cache/uv \
     uv run --no-sync python scripts/migrar_chave_erp.py
   ```

   Ele copia a `MERCADOPHONE_API_KEY` (cifrada) para toda loja que já tem conexão com o ERP e ainda não tem chave
   própria; rodar de novo é seguro (quem já tem não é tocado). Sai com código 2, sem gravar nada, se faltar a
   `MERCADOPHONE_API_KEY`, se ela não for um link MCP, `mpl_...` ou `mpk_...`, ou se a chave mestra faltar.
4. **Apague `MERCADOPHONE_API_KEY` do `.env`** (nada em `app/` a lê mais) e confira com o smoke de uma loja
   (`scripts/mercadophone_smoke.py --email dono@loja.com`, só leitura; ver [mercadophone.md](mercadophone.md)).

Depois disso cada dono pode trocar a chave em Ajustes (**Trocar chave**); vale na chamada seguinte, sem reiniciar. Se
a chave mestra se perder, todas as lojas aparecem como "chave recusada" até colarem a chave de novo.

## Atualizar a versão no ar (o CD)

Depois do preparo (seções 2 e 3), do primeiro deploy e do passo único do CD (abaixo), **toda atualização é o merge na
`main`**: o workflow [`cd.yml`](../.github/workflows/cd.yml) dispara quando o CI da `main` termina verde e publica sozinho.
Não existe mais script na máquina do dono (o `deploy.ps1` e o clone em `D:\` saíram).

O que o CD faz, em ordem (a decisão de cada passo vem de [`backend/scripts/mudancas.py`](../backend/scripts/mudancas.py), com testes):

1. pergunta à VPS qual commit está no ar (`ssh … versao`) e compara com o novo (`git diff --name-only`);
2. **só docs, `.claude/`, `.github/` ou `.md` fora de `backend/app/` mudaram** → não publica nada (o resumo do run diz isso). O prompt
   do agente é `.md` dentro de `backend/app/`, então conta como código;
3. se a **conversa da IA mudou** (agente, perfil de atendimento, adaptadores da LLM, `domain/`, `evals/`, `pyproject.toml`/`uv.lock`),
   roda o roteiro da Power com a **LLM real** (veja "Roteiro real no CD", abaixo). Reprovou, sem chave ou acima do teto: só **avisa**, o deploy segue;
4. faz o build do painel no runner (`NEXT_PUBLIC_API_URL=/api`) e recusa o bundle se tiver `localhost:8000`;
5. envia `git archive` do commit + `.next` por SSH para o receptor da VPS (`ssh … "implantar <sha> <dominio>"`). O receptor extrai o
   release em `/opt/atendimento/releases/<data>-<sha7>`, grava `REVISION` e roda o [`deploy-remoto.sh`](../infra/prod/deploy-remoto.sh), que
   instala dependências, sobe a infra, aplica as migrations, atualiza systemd e Caddyfile, aponta `/opt/atendimento/app` para o
   release e reinicia API, worker e painel;
6. **se a API ou o painel não responderem em 2 min, a VPS volta sozinha para o release anterior** (o run fica vermelho);
7. guarda os 3 releases mais recentes, confere `https://<dominio>/api/health` e `/login` e escreve o resumo do run (commit novo,
   publicado antes, se o roteiro rodou e por quê, resultado e custo do roteiro).

Os deploys entram numa **fila** (`concurrency: cd-producao`, sem cancelar): dois merges seguidos publicam um depois do outro.
O `.env` de produção e as mídias do chat ficam em `/opt/atendimento/shared` (fora dos releases; cada release tem links para eles).
Migrations só aditivas: o rollback volta o código, não desfaz migration.

### Botão manual (refazer, voltar de versão, forçar ou pular o roteiro)

GitHub > **Actions** > **CD** > **Run workflow**. Dois campos:

| Campo | Valores | Para que serve |
|---|---|---|
| `ref` | commit, branch ou tag (padrão `main`) | O que publicar. Para **voltar de versão**, informe o SHA de um commit antigo bom. |
| `roteiro` | `automatico` (padrão), `forcar`, `pular` | `automatico`: roda só se a conversa mudou em relação ao que está no ar. `forcar`: roda sempre. `pular`: nunca roda (emergência; o resumo registra o pulo). |

O botão **sempre publica**, mesmo quando só docs mudaram (serve para refazer um deploy que falhou ou reaplicar o mesmo commit).
Deixe "Use workflow from" em `main` (o ambiente `producao` só aceita a `main`); o commit a publicar é o campo `ref`.

### Roteiro real no CD (LLM paga)

O CD roda `uv run python -m evals.roteiro --modo real --teto-us 0.70 --confirmo-custo` no runner. Isso **gasta dinheiro de verdade**
(cerca de US$ 0,61 por rodada com os 22 casos do M27), por isso há um teto: se a estimativa passar de US$ 0,70, o roteiro nem começa. Exceção de
custo autorizada pelo dono em 2026-12-06 (spec 012; o teto subiu de US$ 0,50 para US$ 0,70 em 2026-12-05, spec 010, porque o
roteiro tinha 21 casos; tem 22 desde o M27). A chave é **separada** da chave de produção, vive só no segredo `ROTEIRO_ANTHROPIC_API_KEY` do ambiente
`producao` e deve ter **limite de gasto no provedor** (crie uma chave só para isso, com teto mensal baixo).

Códigos do roteiro: 0 ok, 1 reprovou, 2 uso inválido ou sem chave da LLM, 3 faltou confirmar o custo, 4 estimativa ou gasto
acima do teto. Código diferente de 0 vira `::warning::` e um bloco **AVISO** no resumo do run: **o deploy já seguiu**, então
leia o resumo depois de cada deploy que mexeu na conversa e corrija a regressão num commit novo.

### Passo único do dono (antes do primeiro deploy pelo CD)

Faça uma vez; nada disso é refeito a cada deploy. O primeiro deploy pelo CD só funciona com o receptor já instalado na VPS.

1. **Gerar a chave dedicada do CD** (na sua máquina, sem senha, só para isso; nunca reaproveite a chave pessoal):
   ```bash
   ssh-keygen -t ed25519 -N "" -C cd-github -f ./cd-github
   ```
   Saem `cd-github` (privada, vai para o GitHub) e `cd-github.pub` (pública, vai para a VPS). Apague os dois arquivos da máquina
   depois de cadastrar.
2. **Instalar o receptor na VPS** (com a chave que você já usa como root; o `deploy-remoto.sh` o mantém atualizado nos deploys seguintes):
   ```bash
   scp infra/prod/receber-deploy.sh root@<ip>:/usr/local/sbin/receber-deploy
   ssh root@<ip> 'chmod 755 /usr/local/sbin/receber-deploy'
   ```
3. **Cadastrar a chave do CD com comando forçado** no `/root/.ssh/authorized_keys` da VPS (uma linha, com o conteúdo de `cd-github.pub` no fim):
   ```
   command="/usr/local/sbin/receber-deploy",no-pty,no-port-forwarding,no-agent-forwarding,no-X11-forwarding ssh-ed25519 AAAA… cd-github
   ```
   Assim a chave não abre shell: só entende `versao` e `implantar <sha> <dominio>`; qualquer outro pedido sai com erro sem executar nada.
   Limite honesto: o pacote enviado roda o `deploy-remoto.sh` como root, então **quem tem essa chave consegue publicar código**.
   Por isso ela fica só no ambiente `producao` do GitHub.
4. **Impressão digital do servidor** para o `DEPLOY_KNOWN_HOSTS` (o CD usa `StrictHostKeyChecking=yes`):
   ```bash
   ssh-keyscan -H <ip-ou-host>
   ```
   **Confira a impressão digital** antes de colar (`ssh-keygen -lf <(ssh-keyscan <ip-ou-host> 2>/dev/null)` deve bater com a que o
   painel da hospedagem ou um `ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub` na VPS mostra); sem isso o `known_hosts`
   pode ter sido forjado na rede.
5. **Ambiente `producao` no GitHub** (Settings > Environments > New environment), com a regra **"Deployment branches": só `main`**:

   | Tipo | Nome | Valor |
   |---|---|---|
   | Segredo | `DEPLOY_SSH_KEY` | conteúdo inteiro da chave privada `cd-github` |
   | Segredo | `DEPLOY_KNOWN_HOSTS` | saída do `ssh-keyscan -H` conferida |
   | Segredo | `DEPLOY_HOST` | `root@<ip>` |
   | Segredo | `DEPLOY_DOMINIO` | o domínio sem `https://` (ex.: `dominio.com`) |
   | Segredo | `ROTEIRO_ANTHROPIC_API_KEY` | chave da LLM só do roteiro, com limite de gasto no provedor |
   | Variável | `LLM_PROVIDER`, `LLM_MODEL`, `LLM_FALLBACK_MODEL` | os mesmos do `.env` de produção (o modelo precisa ter preço em `app/domain/precos.py`) |

6. **Teste**: Actions > CD > Run workflow com `roteiro = pular`. O resumo do run mostra o commit novo e o publicado antes.

O `cd.yml` só dispara da `main`, então não dá para testar o CD antes do primeiro merge com ele. O primeiro deploy pelo CD
(M24) leva junto tudo que ficou sem publicar; acompanhe o run.

### Se o CD falhar

- **Vermelho antes de enviar** (SSH, build, bundle com `localhost:8000`): nada foi publicado. Corrija e rode de novo pelo botão (`ref` = o mesmo commit).
  Erro de SSH: confira `DEPLOY_HOST`, `DEPLOY_KNOWN_HOSTS` (se o IP ou a chave do servidor mudou, gere de novo com `ssh-keyscan -H`), a linha
  do `authorized_keys` e se `/usr/local/sbin/receber-deploy` existe e é executável.
- **Vermelho no envio** (health check da VPS): a VPS já voltou para o release anterior sozinha. Veja o log do run e `journalctl -u atendimento-api -u atendimento-worker -u atendimento-painel` na VPS; corrija num commit novo.
- **Vermelho só na conferência pelo domínio** (`/api/health` ou `/login`): o release está no ar mas algo na frente (Caddy, DNS, certificado) falhou. Veja `journalctl -u caddy`.
- **Deploy publicou uma versão ruim**: botão manual com `ref` = o SHA do commit anterior bom (e `roteiro = pular` se for urgente). Migrations não voltam: elas são só aditivas.
- **Rollback direto na VPS**, se o GitHub estiver fora: `ln -sfn /opt/atendimento/releases/<anterior> /opt/atendimento/app && systemctl restart atendimento-api atendimento-worker atendimento-painel`.
- **Roteiro com AVISO**: o deploy seguiu; veja o bloco no resumo. Código 2 = sem chave ou chave inválida; 4 = acima do teto. Se for preciso publicar sem esperar, use `roteiro = pular` no botão.
- Emergência com o CD quebrado: as seções 4 e 5 abaixo descrevem o passo a passo à mão. O script antigo (`deploy.ps1`) ficou só no histórico do git (`git log --diff-filter=D -- infra/prod/deploy.ps1`) e **não** deve ser usado.

As seções abaixo descrevem o que o CD faz por baixo, passo a passo (útil para entender ou fazer à mão).

## 4. Enviar o código

O repositório é privado: em vez de clonar na VPS (o que exigiria credencial do GitHub lá), envie um
pacote do `main`.

1. **Build do painel fora da VPS** (1 vCPU não aguenta o `next build` com folga; o CD faz no runner), com a API em `/api`:
   ```bash
   cd frontend && NEXT_PUBLIC_API_URL=/api npm run build
   ```
   Confira: `grep -r "localhost:8000" .next/static` não pode achar nada. (No Windows, rode pelo PowerShell: o Git Bash converte `/api`
   num caminho do Windows e esse valor vai parar no bundle.)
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

Desde a M26 (spec 014) existe o **admin geral** da plataforma: um login **sem loja** que libera/suspende a IA, cria lojas,
redefine senhas e decide perfis pela tela **Lojas** do painel (os comandos acima continuam valendo). Não há tela para criar
o admin: o primeiro (e os seguintes) é criado na VPS, e a senha provisória aparece uma única vez:

```bash
cd /opt/atendimento/app/backend && sudo -u atendimento -H env UV_CACHE_DIR=/opt/atendimento/.cache/uv \
  uv run --no-sync python scripts/admin.py --criar --email voce@empresa.com
```

`--listar`, `--desativar` (tira o acesso na hora e derruba as sessões) e `--reativar` completam o comando. A migration 0017
é só aditiva (a coluna antiga `usuarios.equipe` fica sem uso), então o rollback do CD para um release anterior não quebra
as lojas; só o admin deixa de entrar até a versão nova voltar. Detalhes em [apps/auth.md](apps/auth.md).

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
--confirmo-custo` (**pago**: roda os 22 casos do roteiro com o perfil usando o LLM do `.env`, teto padrão de US$ 0,70 por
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
- Atualizar uma versão: o CD faz tudo (merge na `main` ou botão manual). À mão, só em emergência: refaça os passos 4 e 5
  (o `alembic upgrade head` aplica migrations novas) e `systemctl restart atendimento-api atendimento-worker atendimento-painel`.
