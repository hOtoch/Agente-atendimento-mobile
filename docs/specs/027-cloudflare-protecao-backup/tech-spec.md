# Tech-spec 027 — Cloudflare: backup no R2, Turnstile no login e proxy na frente da VPS

- **Status:** aprovado em 2026-12-11
- **PRD:** [prd.md](prd.md)
- **Formato:** milestone `M37 — Cloudflare: backup, Turnstile e proxy`
- **Branch:** `milestone/m37-cloudflare-protecao-backup`

## Resumo da solução
Três frentes independentes, quase todas de infra. O que é decisão vira código Python testado; o resto são scripts bash testados com binários falsos, como os testes do receptor do deploy.

- **Backup:** um timer do systemd (3h, horário de Brasília) roda `infra/prod/backup.sh`.
  - O banco sai por `pg_dump -Fc`, de dentro do container, direto para o `rclone`, num remoto **crypt** em cima do R2. A criptografia acontece na VPS, e a senha do crypt é a chave que só o dono tem.
  - As mídias vão com `rclone sync` incremental. O que foi apagado na VPS vai para `midias-removidas/<data>/` (`--backup-dir`).
  - A retenção (7 diários + 4 semanais + 6 mensais, e 6 meses para as mídias removidas) é uma função pura em Python.
  - O Healthchecks recebe `/start`, sucesso ou `/fail`.
  - `infra/prod/restaurar.sh` restaura num banco de conferência e imprime as contagens. Restaurar por cima da produção exige uma confirmação explícita.
- **Turnstile:** porta `VerificadorHumano` em `application/auth` e adaptador HTTP `TurnstileCloudflare` (siteverify).
  - O `Entrar` confere a verificação depois do limite de tentativas e antes da senha.
  - Resultado recusado conta como falha; serviço indisponível libera o login e grava no log.
  - Sem `TURNSTILE_SECRET` configurado, a verificação fica desligada (dev e testes).
  - O painel mostra o widget quando `NEXT_PUBLIC_TURNSTILE_SITE_KEY` existe no build.
- **Proxy:**
  - O Caddy passa a confiar nos IPs da Cloudflare (`trusted_proxies` + `client_ip_headers CF-Connecting-IP`) e repassa o IP real em `X-Real-IP`, que a API lê quando `CONFIAR_PROXY=true`.
  - O certificado passa a ser o **Origin CA** da Cloudflare (SSL Full (strict)).
  - `infra/prod/cloudflare-ips.sh` (timer semanal) baixa a lista de IPs da Cloudflare, valida, regrava o trecho do Caddy e as regras do `ufw` (80/443 só para a Cloudflare).
  - A configuração no painel da Cloudflare é um passo a passo documentado, feito pelo dono.

## Arquitetura
| Camada | O que entra | Arquivos |
|---|---|---|
| domain | Nada (a regra de retenção fica no script, ver abaixo) | — |
| application | Porta `VerificadorHumano`, enum `ResultadoVerificacao`, erro `VerificacaoHumanaFalhou`; `Entrar` recebe `verificador` opcional | `backend/app/application/auth/{portas,modelos,casos_de_uso,memoria}.py` |
| adapters | `TurnstileCloudflare` (httpx, siteverify); rota de login aceita `turnstile_token`, mapeia o erro para 400; `_ip_cliente` lê `X-Real-IP` | `backend/app/adapters/outbound/auth/turnstile.py` (novo), `backend/app/adapters/inbound/http/{auth,erros}.py` |
| infra | Setting `turnstile_secret`; `get_verificador_humano` | `backend/app/infra/{settings,dependencias}.py` |
| scripts | `backup_retencao.py`: a regra pura `selecionar_para_apagar(datas, hoje)` (retenção GFS) e a CLI que lê nomes no stdin e imprime os que saem | `backend/scripts/backup_retencao.py` (novo) |
| infra/prod | `backup.sh`, `restaurar.sh`, `cloudflare-ips.sh`, units e timers, Caddyfile, deploy instala timers | `infra/prod/*` |
| frontend | Componente `VerificacaoHumana` (script do Turnstile, sem dependência nova) no design system; formulário de login manda o token e reinicia o widget após erro | `frontend/src/components/ui/verificacao-humana.tsx` (novo), `frontend/src/features/auth/login-form.tsx` |
| CD | Build do painel recebe `NEXT_PUBLIC_TURNSTILE_SITE_KEY` (variável do ambiente `producao`) | `.github/workflows/cd.yml` |
| agente / prompt | Nada muda | — |

## Contratos
Criados na onda 1 e consumidos na onda 2.

```python
# application/auth/portas.py e modelos.py (T1)
class ResultadoVerificacao(StrEnum):
    APROVADO = "aprovado"
    RECUSADO = "recusado"          # token ausente, inválido, expirado, reutilizado ou de outro domínio
    INDISPONIVEL = "indisponivel"  # timeout, erro de rede, HTTP 5xx, "internal-error" da Cloudflare

class VerificadorHumano(Protocol):
    async def verificar(self, token: str | None, ip: str | None) -> ResultadoVerificacao: ...

class VerificacaoHumanaFalhou(Exception): ...   # -> HTTP 400 {"detail": "verificacao_humana"}

# Entrar.__call__(email, senha, ip=None, token_humano=None)
# ordem: limite bloqueado? -> verificador (RECUSADO: registra falha nas chaves e levanta) -> senha
# INDISPONIVEL: logger.warning("turnstile_indisponivel") e segue

# backend/scripts/backup_retencao.py (T2; saiu de domain/ na integração, ver histórico)
def selecionar_para_apagar(
    datas: Iterable[date], hoje: date, *, diarios: int = 7, semanais: int = 4, mensais: int = 6
) -> set[date]:
    """Mantém: as cópias dos últimos `diarios` dias; a mais recente de cada uma das últimas `semanais`
    semanas ISO; a mais recente de cada um dos últimos `mensais` meses. Nunca apaga a mais recente
    nem apaga tudo. Datas futuras não são apagadas."""

def mais_antigas_que(datas: Iterable[date], hoje: date, meses: int = 6) -> set[date]:
    """Para `midias-removidas/<data>/`."""
```

- **Endpoint** `POST /auth/login`: o corpo ganha `turnstile_token: str | None` (max 4096). Novo erro **400** `{"detail": "verificacao_humana"}`; o 401 e o 429 seguem como hoje. Muda o `openapi.json` e o cliente TS (dono: T1).
- **IP do cliente** (`_ip_cliente`): com `CONFIAR_PROXY=true`, usa `X-Real-IP` se existir; senão, o último do `X-Forwarded-For` (compatível com o Caddy de hoje). O Caddy **sempre sobrescreve** `X-Real-IP` com `{client_ip}`, então o visitante não consegue forjá-lo.
- **Nomes no R2** (remoto crypt `r2cripto:`, bucket `atendimento-backup`):
  - `banco/AAAA-MM-DD.dump`: o envio vai para `banco/AAAA-MM-DD.dump.parcial` e só vira o nome final (`rclone moveto`) quando o `pg_dump` termina bem;
  - `midias/`: espelho das mídias;
  - `midias-removidas/AAAA-MM-DD/`: o que foi apagado na VPS naquele dia.
- **Arquivos na VPS** (fora do git, fora dos releases):
  - `/opt/atendimento/shared/backup.env` (`BACKUP_HEALTHCHECK_URL`, `RCLONE_CONFIG=/opt/atendimento/shared/rclone.conf`; modelo em `infra/prod/backup.env.example`);
  - `/opt/atendimento/shared/rclone.conf` (chmod 600);
  - `/etc/caddy/origem/tls.caddy` (linha `tls ...`), `/etc/caddy/origem.{pem,key}` (Origin CA);
  - `/etc/caddy/cloudflare/ips.caddy`, gerado pelo `cloudflare-ips.sh`.
- **Caddyfile:** os trechos da Cloudflare entram por `import` com glob (`/etc/caddy/cloudflare/*.caddy` nas opções globais `servers {}` e `/etc/caddy/origem/*.caddy` no site). Glob sem arquivo não quebra o Caddy, então **sem os arquivos o comportamento é exatamente o de hoje** (ACME, sem proxy confiável) e a mudança pode ir para a `main` antes de o dono ligar a Cloudflare.

## Dados e migrations
Nenhuma tabela nova. Nada muda no banco.

## Critério de aceite → teste
| Critério (PRD) | Teste | Tipo |
|---|---|---|
| Backup sobe dump e mídias e bate o ponto | `tests/unit/test_backup_sh.py::test_sucesso_sobe_dump_e_midias_e_bate_ponto` (docker, rclone e curl falsos no PATH) | unit (bash) |
| Retenção 7+4+6 | `tests/unit/scripts/test_retencao_backup.py` (exemplos com datas reais: 200 dias seguidos → 17 cópias; buracos; virada de ano; nunca apaga a mais recente) | unit |
| Falha não bate o ponto e não apaga nada | `test_backup_sh.py::test_pg_dump_falha_manda_fail_e_nao_apaga`, `::test_envio_falha_deixa_parcial_e_nao_promove` | unit (bash) |
| Restauração em banco de conferência; produção só com confirmação | `tests/unit/test_restaurar_sh.py::test_restaura_em_banco_de_conferencia`, `::test_sobre_producao_sem_confirmacao_recusa` | unit (bash) |
| Login com Turnstile aprovado entra | `tests/unit/application/auth/test_entrar_verificacao.py::test_aprovado_entra`; `tests/integration/test_auth_api.py::test_login_com_token_turnstile` (verificador falso) | unit / integration |
| Sem token ou token inválido: recusado antes da senha e conta no limite | `test_entrar_verificacao.py::test_recusado_nao_confere_senha_e_registra_falha` | unit |
| Turnstile fora do ar: libera com o limite e grava no log | `test_entrar_verificacao.py::test_indisponivel_segue_e_loga`; `tests/unit/adapters/test_turnstile.py` (MockTransport: sucesso, `invalid-input-response`, `timeout-or-duplicate`, `internal-error`, 500, timeout) | unit |
| Sem segredo configurado: desligado | `tests/unit/test_dependencias_turnstile.py::test_sem_segredo_nao_verifica` | unit |
| Painel manda o token e reinicia após erro | `frontend/src/features/auth/login-form.test.tsx` (widget falso) | componente |
| IP real atrás da Cloudflare | `tests/unit/test_ip_cliente.py` (`X-Real-IP` vence; sem ele, o último do XFF; `CONFIAR_PROXY=false` ignora os dois) | unit |
| VPS só aceita a Cloudflare em 80/443 | `tests/unit/test_cloudflare_ips_sh.py` (ufw e curl falsos: aplica as regras e remove o `allow 80/443` geral; lista vazia ou inválida mantém tudo; `--abrir` desfaz) | unit (bash) |
| Caddy confia na Cloudflare, Origin CA e `X-Real-IP` | `tests/unit/test_caddyfile.py` (lê o texto: imports com glob, `header_up X-Real-IP {client_ip}`, `flush_interval -1` mantido) | unit |
| Deploy instala e liga os timers | `tests/unit/test_deploy_remoto_timers.py` (lê o script) | unit |
| SSE > 100 s, WhatsApp e CD com o proxy ligado | checklist manual no `docs/deploy-vps.md` (curl com heartbeat de 15 s, mensagem de teste, run do CD) | manual |

## Plano de tarefas
| T | Título | Onda | Depende de | Arquivos (posse) | Issue |
|---|---|---|---|---|---|
| T1 | Turnstile e IP real no backend | 1 | — | `backend/app/application/auth/{portas,modelos,casos_de_uso,memoria}.py`, `backend/app/adapters/outbound/auth/turnstile.py`, `backend/app/adapters/inbound/http/{auth,erros}.py`, `backend/app/infra/{settings,dependencias}.py`, `.env.example`, `frontend/src/lib/api/{openapi.json,schema.d.ts}` (gerados), testes citados | #437 |
| T2 | Backup diário no R2 e restauração | 1 | — | `backend/scripts/backup_retencao.py`, `infra/prod/{backup.sh,restaurar.sh,backup.env.example,atendimento-backup.service,atendimento-backup.timer}`, testes citados | #438 |
| T3 | Caddy atrás da Cloudflare e firewall só para ela | 1 | — | `infra/prod/{Caddyfile,cloudflare-ips.sh,atendimento-cloudflare-ips.service,atendimento-cloudflare-ips.timer,deploy-remoto.sh}`, testes citados | #439 |
| T4 | Widget do Turnstile no login do painel | 2 | T1 | `frontend/src/components/ui/verificacao-humana.tsx`, `frontend/src/features/auth/{login-form.tsx,login-form.test.tsx}`, `.github/workflows/cd.yml`, `backend/tests/unit/test_workflow_cd.py` | #440 |
| T5 | Passo a passo da Cloudflare, do R2 e do Healthchecks | 2 | T2, T3 | `docs/deploy-vps.md` | #441 |

**Arquivos compartilhados e dono por onda:** `pyproject.toml`/`uv.lock`: ninguém (sem dependência nova; o `httpx` já existe) · migrations: nenhuma · `openapi.json` + cliente TS: T1 · `.env.example`: T1 · `deploy-remoto.sh`: T3 (instala `infra/prod/*.timer` de forma genérica e roda `systemctl enable --now` em cada um, o que já cobre o timer do backup da T2).

**O que o T5 documenta** (o dono faz no painel da Cloudflare e na VPS, nesta ordem, sem derrubar nada):
1. Zona na Cloudflare. No .com.br, os nameservers são trocados no Registro.br.
2. Registros DNS **ainda em cinza**.
3. SSL **Full (strict)**, "Always Use HTTPS" e TLS mínimo 1.2. O certificado Let's Encrypt atual já é aceito pelo modo strict.
4. Nuvem **laranja** e o checklist (SSE, WhatsApp, login, CD).
5. Origin CA (15 anos) em `/etc/caddy/origem.*` + `tls.caddy`, **nunca com a nuvem cinza**, porque o navegador não confia nele.
6. Só então `cloudflare-ips.sh`, que fecha o `ufw` para quem não é a Cloudflare, e o checklist de novo.

Também ficam documentados:
- **Bot Fight Mode desligado**: no plano grátis ele não aceita exceção e pode desafiar o webhook da Evolution.
- Regra personalizada de "skip" para `/api/webhooks/` e as regras gerenciadas gratuitas ligadas.
- Turnstile: widget com o domínio e o modo "Managed"; `TURNSTILE_SECRET` no `.env` da VPS e `NEXT_PUBLIC_TURNSTILE_SITE_KEY` como variável do ambiente `producao` no GitHub.
- R2: bucket e token com acesso **só a esse bucket**.
- `rclone config`: o remoto crypt com a senha guardada no cofre.
- Healthchecks: período de 1 dia, tolerância de 2 h, e-mail do dono.
- Teste de restauração mensal.
- Como reverter cada passo, incluindo o `cloudflare-ips.sh --abrir`.

## Riscos e decisões
- **rclone crypt em vez de criptografia própria.** Motivo: criptografa em fluxo, faz o envio incremental das mídias e fala S3/R2 sem dependência Python nova. É um binário instalado na VPS pelo passo a passo.
- **Retenção em Python, não em bash.** Motivo: "o código decide" (CLAUDE.md §1). A regra 7+4+6 tem casos de borda (semana ISO, virada de ano) que precisam de teste. Fica em `backend/scripts/backup_retencao.py`, e não em `app/domain/`, porque o CD trata `app/domain/` como "conversa da IA" e rodaria o roteiro pago a cada mudança (decisão do dono, 2026-12-11).
- **Origin CA em vez de ACME.** Atrás do proxy laranja, o desafio HTTP do Let's Encrypt fica instável ("Always Use HTTPS" redireciona antes) e o TLS-ALPN não passa. O Origin CA vale 15 anos e só a Cloudflare confia nele, o que serve, porque só ela fala com a VPS.
- **Imports com glob no Caddyfile.** Sem os arquivos, o Caddy se comporta como hoje. A milestone pode entrar na `main` e publicar antes de o dono configurar a Cloudflare, sem risco para a produção.
- **`ufw` fechado por último.** Se a lista de IPs vier vazia ou inválida (menos de 10 faixas IPv4, ou linha que não é CIDR), o script não mexe em nada e sai com erro (o timer registra a falha no journal). `--abrir` é a saída de emergência.
- **Webhook da Evolution pelo domínio.** Ele sai da VPS, passa pela Cloudflare e volta. Funciona, mas depende de o Bot Fight Mode estar desligado e da regra de skip. Alternativa (fora do escopo): Caddy num endereço interno só para o webhook.
- **O IP atual já foi exposto** (DNS antigo, sslip.io, histórico de DNS). Com o `ufw` restrito à Cloudflare, conhecer o IP não abre caminho para a web. O SSH (22) continua aberto, com login só por chave. Trocar o IP na Hostinger fica como opção futura.
- **Turnstile indisponível libera o login** (decisão do dono). O limite de tentativas continua sendo a rede de segurança.
- **Token do Turnstile é de uso único.** Depois de qualquer erro de login, o painel reinicia o widget para gerar outro.
- **`NEXT_PUBLIC_TURNSTILE_SITE_KEY` vai no build do CD** (fica embutida no JS do navegador; não é segredo). Sem a variável, o painel não mostra o widget. Se o backend tiver o segredo e o painel não tiver a chave, todo login dá 400, por isso o passo a passo manda configurar o GitHub antes do `.env`.
- **Limite de 100 MB por requisição** no plano grátis: as mídias e as planilhas ficam bem abaixo.

## Fora do escopo técnico
- Authenticated Origin Pulls (mTLS Cloudflare → VPS). O `ufw` já restringe a origem.
- Rate limiting na borda da Cloudflare (o limite da API segue valendo).
- Backup do Redis e do banco da Evolution.
- Mover o armazenamento das mídias para o R2.

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-11 | Rascunho inicial |
| 2026-12-11 | Ordem do passo a passo: Origin CA só depois da nuvem laranja (com a nuvem cinza o navegador recusaria o certificado) |
| 2026-12-11 | Desvios da implementação (onda 1): retenção em três faixas encadeadas por tempo (7 dias; semanas ISO nos 28 dias anteriores; meses nos 6 meses anteriores), para nunca repetir cópia e dar 17 com 200 dias seguidos; banco de conferência `restauracao_AAAA_MM_DD` (com underscores); `ConditionPathIsDirectory` no `.service` do `cloudflare-ips`, não no timer (o timer fica ativo e o serviço é pulado até a pasta existir); `cloudflare-ips.sh` instalado pelo deploy em `/usr/local/sbin/cloudflare-ips`; `restaurar.sh --sobre-producao` deixa API e worker parados se a restauração falhar; o filtro do CI (`mudancas.py`) passa a ligar o job `backend` para todo `infra/prod/` |
| 2026-12-11 | A regra de retenção sai de `app/domain/` e vai para `backend/scripts/backup_retencao.py` (decisão do dono): `app/domain/` conta como "conversa da IA" no CD e o merge da M37 rodaria o roteiro pago sem motivo |
| 2026-12-11 | Revisão rodada 1 (PR #449): `cloudflare-ips --so-caddy` grava só o `trusted_proxies` antes da nuvem laranja; o ufw só fecha no modo completo (marca `ufw-fechado`), o timer usa `--timer` e o `--abrir` tira a marca; o serviço do backup só roda com `backup.env` (`ConditionPathExists`) |
| 2026-12-11 | Implementada (M37, #437–#441) |
