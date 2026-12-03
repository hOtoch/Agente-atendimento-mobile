<#
.SYNOPSIS
  Deploy na VPS com um comando: build do painel, conferencia do bundle, envio, migrations e restart.

.DESCRIPTION
  Envia sempre um COMMIT (padrao: origin/main), nunca alteracoes locais soltas. O build do painel roda
  numa worktree propria (.worktrees/deploy) no commit exato, com NEXT_PUBLIC_API_URL=/api definido
  aqui no PowerShell (o Git Bash converteria /api num caminho do Windows). Na VPS, cada deploy vira um
  release novo; se a API ou o painel nao subirem, o deploy anterior volta sozinho.

  Antes de publicar, roda o roteiro de regressao da Power com a LLM REAL (backend, `python -m
  evals.roteiro --modo real`), com teto de custo por rodada (-TetoUS, padrao US$ 0,50): se a estimativa
  passar do teto, o roteiro nem comeca. Enquanto o M13 nao termina, o resultado so AVISA; a ultima issue
  liga o bloqueio (-RegressaoBloqueia). -SemRegressao pula o roteiro (emergencia) e fica registrado no
  log do deploy (infra\prod\deploy.log, fora do git). Decisao do dono (2026-11-30): a execucao no deploy
  com esse teto ja esta autorizada, por isso o script passa --confirmo-custo.

  O roteiro real so roda quando o agente mudou: o deploy le o commit no ar (link /opt/atendimento/app
  na VPS) e `backend/scripts/precisa_regressao.py` compara com o novo (prompt, ferramentas, dominio,
  LLM ou o proprio roteiro). Deploy so de painel, canal ou infra pula e registra o motivo no log. Sem
  saber o commit no ar, roda. Trocou o modelo no .env (fora do git)? Use -ForcarRegressao.

.PARAMETER TetoUS
  Teto de custo do roteiro real, em dolares (padrao 0.50).

.PARAMETER SemRegressao
  Pula o roteiro de regressao (emergencia). Registrado no log do deploy.

.PARAMETER ForcarRegressao
  Roda o roteiro real mesmo que o agente nao tenha mudado (ex.: troca de modelo no .env).

.PARAMETER RegressaoBloqueia
  Se o roteiro reprovar (ou a estimativa passar do teto), aborta o deploy. Desligado por padrao.

.PARAMETER ModoSeco
  Mostra o plano da regressao e sai, sem SSH, git, build nem custo.

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File infra\prod\deploy.ps1
  powershell -ExecutionPolicy Bypass -File infra\prod\deploy.ps1 -Ref main -SemConfirmar
  powershell -ExecutionPolicy Bypass -File infra\prod\deploy.ps1 -ModoSeco -TetoUS 0.30
#>
param(
  [string]$Ref = 'origin/main',
  [string]$Servidor = 'root@189.24.10.237',
  [string]$Chave = (Join-Path $env:USERPROFILE '.ssh\id_ed25519_vps'),
  [string]$Dominio = '189-24-10-237.sslip.io',
  [switch]$SemConfirmar,
  [decimal]$TetoUS = 0.50,
  [switch]$SemRegressao,
  [switch]$ForcarRegressao,
  [switch]$RegressaoBloqueia,
  [switch]$ModoSeco
)

$ErrorActionPreference = 'Stop'
$Raiz = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$SshOpts = @('-i', $Chave, '-o', 'BatchMode=yes', '-o', 'ConnectTimeout=20')

function Write-Passo([string]$Texto) { Write-Host "`n== $Texto" -ForegroundColor Cyan }

# O codigo de saida decide se um programa falhou. Em PowerShell 5.1, texto no stderr (progresso do git,
# avisos do npm) nao pode virar erro: por isso 'Continue' dentro destas funcoes.
function Invoke-Nativo {
  param([string]$Exe, [string[]]$Argumentos)
  $ErrorActionPreference = 'Continue'
  & $Exe @Argumentos
  if ($LASTEXITCODE -ne 0) { throw "falhou ($LASTEXITCODE): $Exe $($Argumentos -join ' ')" }
}

function Get-Saida {
  param([string]$Exe, [string[]]$Argumentos)
  $ErrorActionPreference = 'Continue'
  $saida = & $Exe @Argumentos
  if ($LASTEXITCODE -ne 0) { throw "falhou ($LASTEXITCODE): $Exe $($Argumentos -join ' ')" }
  return $saida
}

# Log do deploy (infra\prod\deploy.log, ignorado pelo git): o que foi pulado ou avisado fica registrado.
$LogDeploy = Join-Path $PSScriptRoot 'deploy.log'
function Write-LogDeploy([string]$Texto) {
  Write-Host $Texto
  $linha = "{0} {1}" -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'), $Texto
  Add-Content -Path $LogDeploy -Value $linha -Encoding ascii
}

function ConvertTo-TetoTexto([decimal]$Valor) {
  return $Valor.ToString([Globalization.CultureInfo]::InvariantCulture)
}

# Argumentos do roteiro real (uv run ... python -m evals.roteiro). O teto vai junto: a estimativa
# acima dele para antes de gastar (codigo 4). A autorizacao de custo vem da decisao do dono.
# O uv le o --env-file como uma linha de shell: a contrabarra vira escape e o espaco separa
# ("D:\Otoch IA Solutions\PS Power\.env" vira "Power.env"). O roteiro roda em $Wt\backend
# ($Raiz\.worktrees\deploy\backend) e recebe o .env da raiz pelo caminho relativo com barra normal.
$EnvRaiz = Join-Path $Raiz '.env'
$EnvRegressao = '../../../.env'
function Get-ArgumentosRegressao([string]$Saida) {
  $a = @('run')
  if (Test-Path $EnvRaiz) { $a += @('--env-file', $EnvRegressao) }
  $a += @('python', '-m', 'evals.roteiro', '--modo', 'real', '--teto-us', (ConvertTo-TetoTexto $TetoUS), '--confirmo-custo')
  if ($Saida) { $a += @('--saida', $Saida) }
  return $a
}

# Commit no ar: o link /opt/atendimento/app aponta para releases/<data>-<sha7>. Vazio se nao der.
function Get-CommitNoAr {
  $ErrorActionPreference = 'Continue'
  $alvo = & ssh @SshOpts $Servidor 'readlink -f /opt/atendimento/app 2>/dev/null || true'
  if ($LASTEXITCODE -ne 0 -or -not $alvo) { return '' }
  $m = [regex]::Match((@($alvo) | Select-Object -Last 1).ToString().Trim(), '-([0-9a-f]{7,40})$')
  if ($m.Success) { return $m.Groups[1].Value }
  return ''
}

if ($ModoSeco) {
  Write-Passo 'modo seco: plano da regressao (nada e executado)'
  Write-Host "Ref: $Ref"
  Write-Host ("TetoUS: " + (ConvertTo-TetoTexto $TetoUS))
  Write-Host ("SemRegressao: " + $(if ($SemRegressao) { 'sim' } else { 'nao' }))
  Write-Host ("RegressaoBloqueia: " + $(if ($RegressaoBloqueia) { 'ligado' } else { 'desligado' }))
  Write-Host ("ForcarRegressao: " + $(if ($ForcarRegressao) { 'sim' } else { 'nao' }))
  if ($SemRegressao) {
    Write-Host 'Regressao PULADA (-SemRegressao): o log do deploy registraria o pulo.'
  } else {
    if ($ForcarRegressao) {
      Write-Host 'Regressao FORCADA (-ForcarRegressao): roda mesmo sem mudanca no agente.'
    } else {
      Write-Host ('Decisao no deploy: uv run --no-project python scripts/precisa_regressao.py --repo .. ' +
        '--de=<commit no ar> --para <commit novo> (roda so se o agente mudou).')
    }
    Write-Host ('uv ' + ((Get-ArgumentosRegressao $null) -join ' '))
    Write-Host 'Codigos do roteiro: 0 ok, 1 reprovou, 2 uso/sem chave, 3 falta confirmar, 4 acima do teto.'
    if ($RegressaoBloqueia) { Write-Host 'Se reprovar ou passar do teto: o deploy e abortado.' }
    else { Write-Host 'Se reprovar ou passar do teto: so avisa e o deploy segue.' }
  }
  exit 0
}

if (-not (Test-Path $Chave)) { throw "chave SSH nao encontrada: $Chave" }

Write-Passo "conexao com $Servidor"
# Antes do build: falha em segundos se a chave ou o servidor tiverem problema.
$ErrorActionPreference = 'Continue'
& ssh @SshOpts $Servidor 'true'
$codigo = $LASTEXITCODE
$ErrorActionPreference = 'Stop'
if ($codigo -ne 0) {
  throw ("sem acesso SSH a $Servidor (codigo $codigo). Se aparecer 'bad permissions', a chave privada " +
    "precisa ser lida so pelo seu usuario: icacls `"$Chave`" /inheritance:r /grant:r `"$($env:USERNAME):(R,W)`"")
}
Write-Host 'ok'

Write-Passo "commit a enviar"
Invoke-Nativo git @('-C', $Raiz, 'fetch', 'origin', '--quiet')
$Sha = (Get-Saida git @('-C', $Raiz, 'rev-parse', '--verify', "$Ref^{commit}")).Trim()
$Curto = $Sha.Substring(0, 7)
Invoke-Nativo git @('-C', $Raiz, 'log', '-1', '--format=%h %s (%an, %ar)', $Sha)
$NoOrigin = Get-Saida git @('-C', $Raiz, 'branch', '-r', '--contains', $Sha)
if (-not $NoOrigin) {
  Write-Host "ATENCAO: $Curto ainda nao esta no GitHub (origin). Vai para a VPS mesmo assim." -ForegroundColor Yellow
}
if (-not $SemConfirmar) {
  $resposta = Read-Host "Enviar $Curto para $Dominio? (s/N)"
  if ($resposta -notmatch '^[sS]') { Write-Host 'cancelado'; exit 1 }
}

Write-Passo "worktree de build ($Curto)"
$Wt = Join-Path $Raiz '.worktrees\deploy'
if (-not (Test-Path (Join-Path $Wt '.git'))) {
  Invoke-Nativo git @('-C', $Raiz, 'worktree', 'add', '--detach', $Wt, $Sha)
} else {
  Invoke-Nativo git @('-C', $Wt, 'checkout', '--detach', '--force', '--quiet', $Sha)
  Invoke-Nativo git @('-C', $Wt, 'clean', '-fdq')
}
$Front = Join-Path $Wt 'frontend'

Write-Passo "regressao do roteiro da Power (LLM real, teto US$ $(ConvertTo-TetoTexto $TetoUS))"
Write-LogDeploy "deploy de $Curto ($Ref) para $Dominio"
$RodaRegressao = $true
$MotivoPulo = ''
if (-not $SemRegressao) {
  if ($ForcarRegressao) {
    Write-LogDeploy "regressao forcada (-ForcarRegressao) no deploy de $Curto"
  } else {
    $NoAr = Get-CommitNoAr
    Push-Location (Join-Path $Wt 'backend')
    try {
      $ErrorActionPreference = 'Continue'
      $SaidaDecisao = & uv run --no-project python scripts/precisa_regressao.py --repo .. "--de=$NoAr" --para $Sha 2>&1
      $CodigoDecisao = $LASTEXITCODE
    } finally {
      $ErrorActionPreference = 'Stop'
      Pop-Location
    }
    $LinhaDecisao = @($SaidaDecisao | ForEach-Object { "$_" } | Where-Object { $_ -match '^(RODAR|PULAR):' }) | Select-Object -Last 1
    if ($CodigoDecisao -eq 10) {
      $RodaRegressao = $false
      $MotivoPulo = $LinhaDecisao
    } elseif ($CodigoDecisao -eq 0) {
      Write-LogDeploy "regressao vai rodar no deploy de ${Curto}: $LinhaDecisao"
    } else {
      Write-LogDeploy "AVISO: nao deu para decidir a regressao (codigo $CodigoDecisao); roda por seguranca"
    }
  }
}
if ($SemRegressao) {
  Write-LogDeploy "ATENCAO: -SemRegressao: roteiro de regressao PULADO no deploy de $Curto (emergencia)"
} elseif (-not $RodaRegressao) {
  Write-LogDeploy "regressao PULADA no deploy de ${Curto} (commit no ar: $NoAr): $MotivoPulo"
} else {
  $SaidaRegressao = Join-Path $Raiz '.worktrees\deploy-regressao'
  $ArgsRegressao = Get-ArgumentosRegressao $SaidaRegressao
  Push-Location (Join-Path $Wt 'backend')
  try {
    $ErrorActionPreference = 'Continue'
    & uv @ArgsRegressao | Out-Host
    $CodigoRegressao = $LASTEXITCODE
  } finally {
    $ErrorActionPreference = 'Stop'
    Pop-Location
  }
  if ($CodigoRegressao -eq 0) {
    Write-LogDeploy "regressao OK ($Curto); relatorio em $SaidaRegressao"
  } else {
    $Motivo = switch ($CodigoRegressao) {
      1 { 'o roteiro reprovou' }
      2 { 'uso invalido ou sem chave da LLM (.env)' }
      3 { 'faltou confirmar o custo' }
      4 { "estimativa ou gasto acima do teto (US$ $(ConvertTo-TetoTexto $TetoUS))" }
      default { "falha inesperada (codigo $CodigoRegressao)" }
    }
    if ($RegressaoBloqueia) {
      Write-LogDeploy "regressao BLOQUEOU o deploy de ${Curto}: $Motivo"
      throw "deploy bloqueado pela regressao: $Motivo"
    }
    Write-LogDeploy "AVISO: regressao nao passou ($Motivo); o deploy de $Curto segue (-RegressaoBloqueia desligado)"
  }
}

$HashLock = (Get-FileHash (Join-Path $Front 'package-lock.json')).Hash
$MarcaLock = Join-Path $Front 'node_modules\.deploy-lock-hash'
if (-not (Test-Path $MarcaLock) -or (Get-Content $MarcaLock -Raw).Trim() -ne $HashLock) {
  Write-Passo "npm ci (package-lock mudou)"
  Push-Location $Front
  try { Invoke-Nativo npm.cmd @('ci', '--no-audit', '--no-fund', '--loglevel=error') } finally { Pop-Location }
  Set-Content -Path $MarcaLock -Value $HashLock -Encoding ascii
}

Write-Passo "build do painel (NEXT_PUBLIC_API_URL=/api)"
$Next = Join-Path $Front '.next'
if (Test-Path $Next) { Remove-Item -Recurse -Force $Next }
$antes = $env:NEXT_PUBLIC_API_URL
$env:NEXT_PUBLIC_API_URL = '/api'
Push-Location $Front
try { Invoke-Nativo npm.cmd @('run', 'build') } finally { Pop-Location; $env:NEXT_PUBLIC_API_URL = $antes }

Write-Passo "conferencia do bundle"
$Estaticos = Get-ChildItem -Path (Join-Path $Next 'static') -Recurse -File -Include *.js
foreach ($proibido in @('Program Files', 'localhost:8000')) {
  $achou = $Estaticos | Select-String -SimpleMatch $proibido -List | Select-Object -First 1
  if ($achou) { throw "bundle invalido: '$proibido' em $($achou.Path)" }
}
Write-Host "ok: sem 'Program Files' nem 'localhost:8000' no JS do navegador"

Write-Passo "pacotes"
$Tmp = Join-Path $env:TEMP "deploy-atendimento-$Curto"
if (Test-Path $Tmp) { Remove-Item -Recurse -Force $Tmp }
New-Item -ItemType Directory -Path $Tmp | Out-Null
$PacoteApp = Join-Path $Tmp 'app.tar.gz'
$PacoteNext = Join-Path $Tmp 'next.tar.gz'
Invoke-Nativo git @('-C', $Raiz, 'archive', '--format=tar.gz', '-o', $PacoteApp, $Sha)
# tar.exe do Windows (montado aqui, depois do modo seco, que tambem roda no pwsh do Linux no CI)
$Tar = Join-Path $env:SystemRoot 'System32\tar.exe'
Invoke-Nativo $Tar @('-czf', $PacoteNext, '-C', $Front, '--exclude', '.next/cache', '--exclude', '.next/dev', '.next')
Get-ChildItem $Tmp | ForEach-Object { Write-Host ("{0}  {1:N1} MB" -f $_.Name, ($_.Length / 1MB)) }

Write-Passo "envio para $Servidor"
Invoke-Nativo scp ($SshOpts + @($PacoteApp, $PacoteNext, "${Servidor}:/tmp/"))

$Release = "/opt/atendimento/releases/$(Get-Date -Format 'yyyyMMdd-HHmmss')-$Curto"
$Remoto = "set -e; mkdir -p '$Release/frontend'; " +
  "tar -xzf /tmp/app.tar.gz -C '$Release'; tar -xzf /tmp/next.tar.gz -C '$Release/frontend'; " +
  "rm -f /tmp/app.tar.gz /tmp/next.tar.gz; " +
  "bash '$Release/infra/prod/deploy-remoto.sh' '$Release' '$Dominio'"
Write-Passo "na VPS"
Invoke-Nativo ssh ($SshOpts + @($Servidor, $Remoto))
Remove-Item -Recurse -Force $Tmp

Write-Passo "conferencia pelo dominio"
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
$saude = Invoke-WebRequest -UseBasicParsing -TimeoutSec 20 "https://$Dominio/api/health"
$login = Invoke-WebRequest -UseBasicParsing -TimeoutSec 20 "https://$Dominio/login"
Write-Host "api/health: $($saude.StatusCode) $($saude.Content)"
Write-Host "login: $($login.StatusCode)"
Write-Host "`nDeploy de $Curto concluido em https://$Dominio" -ForegroundColor Green
Write-LogDeploy "deploy de $Curto concluido em https://$Dominio"
