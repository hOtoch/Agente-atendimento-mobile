# Tech-spec 012 — CI enxuto + CD

- **Status:** aprovado em 2026-12-06
- **PRD:** [prd.md](prd.md)
- **Formato:** milestone `M24 — CI enxuto e deploy automático`
- **Branch:** `milestone/m24-ci-enxuto-cd`

## Resumo da solução
Um script Python só com a biblioteca padrão (`backend/scripts/mudancas.py`) decide, a partir da lista de arquivos alterados,
quais jobs do CI rodam, se há algo implantável e se o roteiro real roda. O `ci.yml` passa a disparar só em `push` e usa esse
script num job inicial `mudancas`, com `if:` em cada job. Um workflow novo, `cd.yml`, dispara quando o CI termina verde na
`main` (ou pelo botão manual). Ele lê na VPS o commit publicado, decide com o mesmo script, roda o roteiro real se for o caso
(só avisa), monta o painel e envia os pacotes por SSH para um **receptor** com comando forçado (`infra/prod/receber-deploy.sh`).
O receptor extrai o release e chama o `deploy-remoto.sh` de hoje (inalterado, salvo gravar o commit no release). O `deploy.ps1`
sai na última onda.

## Arquitetura
| Camada | O que entra | Arquivos |
|---|---|---|
| domain / application / adapters | nada muda no app | — |
| scripts (decisão testada) | classificação de caminhos, decisão de jobs/deploy/roteiro, CLI | `backend/scripts/mudancas.py` |
| CI | disparo só em `push`, job `mudancas`, `if:` por job | `.github/workflows/ci.yml` |
| CD | workflow novo: gatilhos, decisão, roteiro, build, envio, conferência, resumo | `.github/workflows/cd.yml` |
| VPS | receptor do deploy (comando forçado da chave do CD); gravar `REVISION` | `infra/prod/receber-deploy.sh`, `infra/prod/deploy-remoto.sh` |
| frontend / agente / prompt | nada muda | — |

"O código decide": as decisões do CD (rodar ou não o roteiro, publicar ou não) ficam no `mudancas.py`, com testes de unidade;
os workflows só chamam o script e leem a saída.

## Contratos

### `backend/scripts/mudancas.py` (T1)
Só biblioteca padrão (roda com `python3` do runner antes do `uv sync`). Funções puras + CLI.
```python
JOBS = ("backend", "frontend", "erp-mock", "infra")

# Prefixos por job (pasta inteira). Mudança em .github/workflows/ci.yml ou no próprio mudancas.py → todos os jobs.
CAMINHOS_JOB: dict[str, tuple[str, ...]] = {
    "backend": ("backend/", "infra/prod/receber-deploy.sh", "infra/prod/deploy-remoto.sh",
                ".github/workflows/cd.yml", "frontend/src/lib/api/openapi.json",
                "services/erp-mock/app/dados/"),  # arquivos de fora que só os testes do backend conferem
    "frontend": ("frontend/",),
    "erp-mock": ("services/erp-mock/",),
    "infra": ("infra/", ".env.example", ".github/workflows/"),
}

# "Conversa da IA" (lista versionada; pastas inteiras):
CAMINHOS_CONVERSA: tuple[str, ...] = (
    "backend/app/application/agente/",
    "backend/app/application/perfil_atendimento/",
    "backend/app/application/llm.py",
    "backend/app/adapters/outbound/llm/",
    "backend/app/domain/",
    "backend/evals/",
    "backend/pyproject.toml",
    "backend/uv.lock",
)

# Não implantável: o deploy é pulado se TODOS os arquivos casarem com isto.
NAO_IMPLANTAVEL: tuple[str, ...] = ("docs/", ".claude/", ".github/", "*.md")  # *.md = qualquer .md em qualquer pasta...
CODIGO_COM_MD: tuple[str, ...] = ("backend/app/",)  # ...menos aqui: o prompt do agente é .md (templates/sistema_base.md)

def jobs_ci(arquivos: list[str] | None) -> set[str]: ...
    # None (base desconhecida) → todos os JOBS
def implantavel(arquivos: list[str] | None) -> bool: ...          # None → True
def conversa_mudou(arquivos: list[str] | None) -> bool: ...       # None → True

class ModoRoteiro(StrEnum): AUTOMATICO = "automatico"; FORCAR = "forcar"; PULAR = "pular"

@dataclass(frozen=True)
class DecisaoCD:
    implantar: bool
    roteiro: bool
    motivo: str          # texto curto em português para o resumo do run

def decidir_cd(arquivos: list[str] | None, modo: ModoRoteiro, manual: bool) -> DecisaoCD: ...
    # manual=True (botão) sempre implanta, mesmo só com docs; modo FORCAR/PULAR passa por cima de conversa_mudou
```
CLI (escreve `chave=valor` em `$GITHUB_OUTPUT` quando a variável existe, senão no stdout):
- `python3 backend/scripts/mudancas.py ci --base <sha|vazio> --head <sha>` → `backend=true|false`, `frontend=…`, `erp-mock=…`, `infra=…`.
- `python3 backend/scripts/mudancas.py cd --publicado <sha|vazio> --novo <sha> --roteiro automatico|forcar|pular [--manual]`
  → `implantar=true|false`, `roteiro=true|false`, `motivo=<texto>`.
- Base vazia, `0000000…` ou que o git não resolve (`git cat-file -e <sha>^{commit}` falha) → `arquivos=None` (tudo mudou).
- Os arquivos vêm de `git diff --name-only <base> <head>` (o script chama o git; a função pura recebe a lista).

### Receptor na VPS (T2)
`infra/prod/receber-deploy.sh`, instalado em `/usr/local/sbin/receber-deploy` e amarrado à chave do CD em
`/root/.ssh/authorized_keys`:
```
command="/usr/local/sbin/receber-deploy",no-pty,no-port-forwarding,no-agent-forwarding,no-X11-forwarding ssh-ed25519 AAAA… cd-github
```
Lê o pedido de `$SSH_ORIGINAL_COMMAND`; qualquer outra coisa → sai com erro, sem executar nada.
- `versao` → imprime o SHA completo do release atual (`/opt/atendimento/app/REVISION`); sem o arquivo, o sufixo `-<sha7>`
  do nome do release; release `legado-*` ou sem link → linha vazia. Código 0.
- `implantar <sha40> <dominio>` → valida `^[0-9a-f]{40}$` e o domínio (`^[a-z0-9.-]+$`), lê do stdin um `tar` com
  `app.tar.gz` e `next.tar.gz`, extrai em `/opt/atendimento/releases/<yyyyMMdd-HHmmss>-<sha7>`, grava `REVISION` com o SHA e
  roda `bash <release>/infra/prod/deploy-remoto.sh <release> <dominio>`. O código de saída do deploy volta para o CD.
- A base (padrão `/opt/atendimento`) pode ser trocada pela variável `RECEPTOR_BASE`, usada só nos testes (o `sshd` não
  repassa variáveis do cliente, então em produção vale sempre o padrão).
- O `deploy-remoto.sh`, depois do health check verde, copia o `receber-deploy.sh` do release para `/usr/local/sbin/` (o receptor
  se atualiza junto com o código). Instalação inicial: passo único do dono, em `docs/deploy-vps.md`.

Observação honesta de segurança: o receptor impede shell livre e comandos arbitrários com a chave do CD, mas o pacote enviado
roda `deploy-remoto.sh` como root; quem tem a chave consegue publicar código. A chave fica só no ambiente `producao` do GitHub.

### Workflows
**`ci.yml` (T3)**
- `on: push` (sem `pull_request`). `concurrency: ci-${{ github.ref }}`, `cancel-in-progress` só fora da `main` (na `main` cada merge roda inteiro, para não ficar sem CD).
- Job `mudancas` (ubuntu, `fetch-depth: 0`): base = `github.event.before` na `main`; nas outras branches,
  `git merge-base origin/main HEAD` (o PR inteiro, não só o último push: um push só de docs não esconde um backend vermelho
  de um push anterior). Saídas = as do `mudancas.py ci`.
- Cada job pesado: `needs: mudancas` e `if: needs.mudancas.outputs.<job> == 'true'`. Job pulado fica "skipped" (o
  `workflow_run` e o `gh pr checks` tratam como sucesso).

**`cd.yml` (T4)**
- Gatilhos: `workflow_run: {workflows: [CI], types: [completed], branches: [main]}` com
  `if: github.event.workflow_run.conclusion == 'success'`; `workflow_dispatch` com inputs `ref` (string, padrão `main`) e
  `roteiro` (choice `automatico|forcar|pular`, padrão `automatico`).
- `concurrency: {group: cd-producao, cancel-in-progress: false}` (fila). `environment: producao`. `permissions: contents: read`.
- Passos: checkout do SHA exato (`workflow_run.head_sha` ou o `ref` resolvido), `fetch-depth: 0` → chave SSH e `known_hosts`
  dos segredos → `ssh … versao` → `mudancas.py cd` **do commit do workflow** (`git show $GITHUB_SHA:backend/scripts/mudancas.py`; o alvo pode ser anterior à M24) → (pula tudo se `implantar=false`, com resumo) → se `roteiro=true`:
  `uv sync --frozen` e `uv run python -m evals.roteiro --modo real --teto-us 0.70 --confirmo-custo --saida <tmp>` com
  `continue-on-error`; código ≠ 0 → aviso (`::warning::` + bloco no resumo) com o motivo pela tabela de códigos (0–4) →
  Node 24, `npm ci`, `NEXT_PUBLIC_API_URL=/api npm run build` → conferência do bundle (sem `localhost:8000` no
  `.next/static/**/*.js`) → `git archive` + `tar` do `.next` (sem `cache`/`dev`) → `tar` dos dois para o stdin de
  `ssh … "implantar <sha> <dominio>"` → `curl -fsS https://<dominio>/api/health` e `/login` → resumo em `$GITHUB_STEP_SUMMARY`
  (commit, publicado antes, roteiro rodou/pulou e o motivo, resultado, custo lido do relatório JSON do roteiro).
- **Segredos do ambiente `producao`**: `DEPLOY_SSH_KEY`, `DEPLOY_KNOWN_HOSTS`, `DEPLOY_HOST` (`root@<ip>`), `DEPLOY_DOMINIO`,
  `ROTEIRO_ANTHROPIC_API_KEY` (vira `ANTHROPIC_API_KEY` só no passo do roteiro). **Variáveis**: `LLM_PROVIDER`, `LLM_MODEL`,
  `LLM_FALLBACK_MODEL`. Regra de proteção do ambiente: só a branch `main`.
- Sem chave da LLM → o roteiro sai com 2 → aviso e segue (como o PRD pede).

## Dados e migrations
Nenhuma. Arquivo novo na VPS: `<release>/REVISION` (SHA completo). Releases antigos sem ele continuam válidos.

## Critério de aceite → teste
| Critério (PRD) | Teste | Tipo |
|---|---|---|
| Push com PR aberto roda uma vez | `tests/unit/test_workflow_ci.py::test_dispara_so_em_push` | unit (YAML) |
| Só `frontend/` → só o job do painel | `tests/unit/test_mudancas.py::test_so_frontend_roda_so_o_painel` + `test_workflow_ci.py::test_cada_job_depende_da_saida_de_mudancas` | unit |
| Só `.md` de docs → nenhum job pesado | `test_mudancas.py::test_so_docs_nao_roda_job` | unit |
| Mexeu no `ci.yml` → todos | `test_mudancas.py::test_ci_yml_ou_o_proprio_script_roda_tudo` | unit |
| Base da branch é o merge-base com a `main` | `test_workflow_ci.py::test_base_da_branch_e_o_merge_base` | unit (YAML) |
| Pulado conta como sucesso na `/executar` e na `/revisar` | conferência manual no PR da M24 (o próprio PR tem jobs pulados nos commits de docs) + texto nas skills (T5) | manual |
| Decisor do roteiro com exemplos reais | `test_mudancas.py::test_conversa_mudou_*` (prompt do agente, ferramenta, domínio, `uv.lock`, adaptador da LLM → sim; tela do painel, `infra/`, importação, métricas, auth → não) | unit |
| Só docs → CD não publica | `test_mudancas.py::test_cd_so_docs_nao_implanta` (e `test_cd_manual_implanta_mesmo_so_docs`) | unit |
| Publicado ilegível → roteiro e publica | `test_mudancas.py::test_cd_publicado_desconhecido_roda_roteiro`, `test_cli_base_inexistente_vira_tudo` (repo git temporário) | unit |
| Forçar/pular | `test_mudancas.py::test_cd_forcar_e_pular` | unit |
| CI verde na main → publica sozinho | `test_workflow_cd.py::test_gatilho_workflow_run_so_com_sucesso_na_main`, `test_fila_sem_cancelar`; deploy real acompanhado no fim da M24 | unit (YAML) + manual |
| Roteiro reprovado → segue com aviso | `test_workflow_cd.py::test_roteiro_nao_bloqueia_e_avisa` | unit (YAML) |
| Botão manual volta de versão | `test_workflow_cd.py::test_dispatch_tem_ref_e_roteiro`; teste real feito pelo dono antes de remover o `deploy.ps1` | unit + manual |
| Chave do CD sem shell livre | `tests/unit/test_receber_deploy.py::test_comando_desconhecido_recusa`, `test_sha_invalido_recusa`, `test_dominio_invalido_recusa`, `test_versao_*`, `test_implantar_extrai_grava_revision_e_chama_o_deploy` (bash com `RECEPTOR_BASE` temporário e `deploy-remoto.sh` falso) | unit (bash) |
| `deploy.ps1` removido; docs e CLAUDE.md descrevem o CD | `test_workflow_cd.py::test_deploy_ps1_nao_existe` (T5) + revisão | unit + revisão |

## Plano de tarefas
| T | Título | Onda | Depende de | Arquivos (posse) | Issue |
|---|---|---|---|---|---|
| T1 | Decisor de mudanças (`mudancas.py`) com a lista da conversa | 1 | — | `backend/scripts/mudancas.py`, `backend/tests/unit/test_mudancas.py`, `backend/pyproject.toml`, `backend/uv.lock` (`pyyaml` no grupo dev, para os testes de workflow) | #261 |
| T2 | Receptor SSH do deploy e `REVISION` no release | 1 | — | `infra/prod/receber-deploy.sh`, `infra/prod/deploy-remoto.sh`, `backend/tests/unit/test_receber_deploy.py` | #262 |
| T3 | CI enxuto: só `push`, job `mudancas` e filtro por pasta | 2 | T1 | `.github/workflows/ci.yml`, `backend/tests/unit/test_workflow_ci.py` | #263 |
| T4 | CD: `cd.yml` (merge e botão manual) | 2 | T1, T2 | `.github/workflows/cd.yml`, `backend/tests/unit/test_workflow_cd.py` | #264 |
| T5 | Aposentar o `deploy.ps1`; docs e regras do fluxo | 3 | T3, T4 | `infra/prod/deploy.ps1` (remove), `backend/tests/unit/test_deploy_ps1.py` (remove), `backend/tests/unit/test_workflow_cd.py` (só o teste `test_deploy_ps1_nao_existe`), `docs/deploy-vps.md`, `CLAUDE.md` (§1.6, §2, §5), `.claude/skills/executar/SKILL.md`, `.claude/skills/revisar/SKILL.md`, `.claude/agents/revisor.md`, `.gitignore` (`deploy.log`, se houver) | #265 |

**Arquivos compartilhados e dono por onda:** `pyproject.toml`/`uv.lock`: T1 (onda 1) · migrations: nenhuma · `openapi.json` + cliente TS: nenhum.

**Passo único do dono na VPS, antes do merge** (exceção ao merge automático da `/executar`, só nesta milestone):
o `cd.yml` só dispara da `main`, então não dá para testar o CD antes do merge. O PR da M24 traz no corpo o passo a passo
(o mesmo que a T5 grava em `docs/deploy-vps.md`): criar a chave do CD, instalar o `receber-deploy.sh` da branch em
`/usr/local/sbin/`, cadastrar a chave com `command=` no `authorized_keys`, criar o ambiente `producao` com os segredos e as
variáveis. Com veredito APROVADO e CI verde, o orquestrador **pergunta ao dono** se o passo foi feito e só então faz o merge.
O merge é o primeiro deploy pelo CD, acompanhado pelo dono. Se falhar, o `deploy.ps1` continua no histórico do git
(`git show <sha>:infra/prod/deploy.ps1`) como reserva até a correção.

## Riscos e decisões
- Lista da conversa defasada deixa mudança passar sem roteiro → pastas inteiras, `uv.lock` incluído, botão "forçar".
- `workflow_run` e o botão manual só existem com o `cd.yml` na `main` → não dá para testar antes do merge; o merge espera
  o OK do dono sobre o passo único na VPS e o primeiro deploy é acompanhado (ver acima).
- Rollback não desfaz migration → regra mantida: migrations só aditivas.
- Primeiro deploy pelo CD leva junto M22, M23 e a migration 0015 → acompanhado pelo dono.
- Um push só de docs numa branch não esconde falha anterior → base da branch = merge-base com a `main`.
- Receptor dá "publicar código como root" a quem tiver a chave → chave só no ambiente `producao`, restrito à `main`.
- Decisão: script próprio em vez de `dorny/paths-filter` — motivo: a mesma lista serve CI e CD, fica testada e sem ação de terceiros.
- Decisão: o roteiro roda no runner com a chave da LLM como segredo — motivo: decisão do dono; o roteiro não usa banco.
- Decisão: o roteiro reprovado não bloqueia (como hoje, sem `-RegressaoBloqueia`).

## Fora do escopo técnico
- Imagens Docker/GHCR, staging, rollback de migration, notificações fora do GitHub, rodada semanal do roteiro.
- Cache do `npm`/`uv` entre o CI e o CD (cada um usa o seu).

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-06 | Rascunho inicial |
| 2026-12-06 | #261: `.md` dentro de `backend/app/` é código (prompt do agente), não documentação (`CODIGO_COM_MD`) |
| 2026-12-06 | Implementada na M24 (#261–#265) |
| 2026-12-06 | Revisão do PR #266: arquivos de fora do `backend/` que só os testes do backend conferem ligam o job Backend; o CD roda o decisor do commit do workflow, não do alvo; CI da `main` não cancela |
