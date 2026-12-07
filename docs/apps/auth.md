# Autenticação (login e sessão)

> Código: `backend/app/application/auth/`, `backend/app/adapters/outbound/auth/`, `backend/app/adapters/inbound/http/auth.py`, `backend/scripts/criar_loja.py`, `backend/scripts/redefinir_senha.py`, `backend/app/application/auth/equipe.py`, `backend/app/adapters/outbound/auth/equipe.py`, `backend/app/adapters/inbound/http/equipe.py`, `backend/scripts/equipe.py`. Dependências FastAPI em `backend/app/infra/dependencias.py` (seção "autenticação", linhas ~265-312).

## Visão geral (para quem não é técnico)

O painel do lojista só abre para quem tem **e-mail e senha**. Não existe cadastro público: quem cria a conta é a equipe, por um comando no servidor (`criar_loja`), que cria a loja e o login do dono com uma **senha provisória** (impressa uma única vez). No primeiro acesso o painel obriga a trocar essa senha. Se o dono esquecer a senha, a equipe roda outro comando (`redefinir_senha`) que gera uma nova provisória e desconecta todos os aparelhos dele. Não há "esqueci minha senha" por e-mail.

Analogia: o login é o **crachá de um prédio com várias lojas**. Na portaria (`/auth/login`) a pessoa mostra e-mail e senha e recebe um crachá (um "cookie" no navegador). Cada porta do painel confere o crachá **e** se ele é da loja daquela porta: o crachá da Loja A nunca abre a Loja B. O crachá vence depois de 7 dias sem uso (cada uso renova). Quem erra a senha muitas vezes fica barrado por 15 minutos, para impedir quem tenta adivinhar.

Pontos de segurança em linguagem simples:

- A senha nunca é guardada: guarda-se só uma "impressão digital" irreversível dela (argon2id).
- O crachá é um número aleatório longo; o servidor guarda só a impressão digital dele (se o Redis vazar, ninguém consegue usar os crachás).
- O navegador não deixa nenhum script da página ler o crachá (cookie `httpOnly`).
- Mensagem de erro de login é sempre a mesma ("E-mail ou senha inválidos"), exista ou não o e-mail, e leva o mesmo tempo para responder.

## Responsabilidades

- Autenticar por e-mail e senha e abrir a sessão (cookie).
- Manter a sessão (Redis, TTL deslizante) e encerrá-la (logout, troca de senha, redefinição).
- Limitar tentativas de login por e-mail e por IP.
- Garantir que **toda rota de loja** só responda à sessão da própria loja (`loja_autorizada`), com um teste de varredura que impede rota nova de nascer aberta.
- Prover os comandos de operação: criar loja + login e redefinir senha.
- Distinguir a **equipe** (quem opera a plataforma) dos logins de loja: marca `usuarios.equipe`, dependência `equipe_autorizada` para as rotas `/equipe/*` e comando `scripts/equipe.py` (spec 013).
- **Não** faz: cadastro público, recuperação por e-mail, perfis/papéis dentro da loja (todo usuário de uma loja tem o mesmo acesso; a única distinção é a marca `equipe`, que vale para a plataforma e não para a loja), 2FA.

## Arquivos (tabela: arquivo → papel)

| Arquivo | Papel |
|---|---|
| `backend/app/application/auth/modelos.py` | `Usuario` e `Identidade` (o que o painel pode saber, sem segredos; ambos com `equipe: bool`), `DadosSessao`, `SessaoAtual`, `ResultadoEntrar`, `ChaveLimite`; exceções `MuitasTentativas`, `CredenciaisInvalidas`, `LojaNaoAutorizada`, `EquipeNaoAutorizada`, `SessaoInvalida`, `TrocaSenhaInvalida` (+ `MotivoTrocaSenha`); `LojaResumo` (id e nome, filtro da tela da equipe); `SENHA_MIN_CARACTERES = 10`; `normalizar_email` |
| `backend/app/application/auth/portas.py` | Portas (`Protocol`): `RepositorioUsuarios` (com `definir_equipe` e `listar_equipe`), `LeitorLojas`, `HasherSenha`, `Sessoes`, `LimiteTentativas` |
| `backend/app/application/auth/casos_de_uso.py` | `Entrar`, `Sair`, `QuemSouEu`, `TrocarSenha`, `identidade_de` |
| `backend/app/application/auth/contas.py` | `CriarLojaComLogin`, `RedefinirSenha`, `gerar_senha_aleatoria`, `EmailJaCadastrado`, `UsuarioNaoEncontrado`, `ContaCriada` |
| `backend/app/application/auth/equipe.py` | `ConferirEquipe` (usuário existe, está ativo e é da equipe; senão `EquipeNaoAutorizada`) e `GerirEquipe` (listar, marcar, desmarcar; o chamador faz o commit) |
| `backend/app/application/auth/memoria.py` | Implementações em memória (usuários, hasher, sessões, limite) para testes unitários |
| `backend/app/adapters/outbound/auth/hasher.py` | `HasherSenhaArgon2`: argon2id (`argon2-cffi`, parâmetros padrão) rodando em thread (`anyio.to_thread`) |
| `backend/app/adapters/outbound/auth/sessoes.py` | `SessoesRedis`: sessões com token opaco; no Redis só o SHA-256 do token |
| `backend/app/adapters/outbound/auth/limite.py` | `LimiteTentativasRedis`: contador de falhas com TTL = janela |
| `backend/app/adapters/outbound/auth/usuarios.py` | `RepositorioUsuariosSql`: consulta `usuarios` + `lojas` (nome da loja e `situacao_agente`); `definir_equipe` e `listar_equipe` |
| `backend/app/adapters/outbound/auth/equipe.py` | `LeitorLojasSql`: id e nome de todas as lojas (ordem por nome) |
| `backend/app/adapters/inbound/http/equipe.py` | Router `/equipe` (`dependencies=[Depends(equipe_autorizada)]`): `GET /equipe/lojas` |
| `backend/app/adapters/inbound/http/auth.py` | Router `/auth/*`: `login`, `logout`, `eu`, `trocar_senha`; cookie; extração do IP do cliente |
| `backend/app/infra/dependencias.py` | `COOKIE_SESSAO = "sessao"`, `sessao_atual`, `loja_autorizada`, `get_sessoes`, `get_limite_tentativas`, `get_hasher_senha`, `get_repositorio_usuarios`, `equipe_autorizada`, `get_leitor_lojas` |
| `backend/app/adapters/inbound/http/erros.py` | Converte as exceções de auth em 401/403/429/400 com corpo `{"erros": [...]}` |
| `backend/scripts/criar_loja.py` | CLI: cria loja + login do dono (senha provisória) |
| `backend/scripts/redefinir_senha.py` | CLI: nova senha provisória + derruba sessões |
| `backend/scripts/equipe.py` | CLI: lista, marca e desmarca quem é da equipe |
| `frontend/src/lib/sessao/sessao.tsx`, `frontend/src/features/auth/*` | Consumidores no painel: guarda de sessão (`GET /auth/eu`), formulários de login e troca de senha ([frontend.md](frontend.md)) |

## Entidades e dados (resumo + link para ../database.md quando houver tabela)

**Tabela `usuarios`** (`UsuarioRow`, `backend/app/adapters/outbound/db/models.py:434`; detalhes em [../database.md](../database.md)):

| Coluna | Tipo | Observação |
|---|---|---|
| `id` | UUID PK | |
| `loja_id` | UUID FK -> `lojas.id` (`ON DELETE CASCADE`), indexada | **Sem unicidade**: o modelo aceita vários usuários por loja, mas os scripts só criam um |
| `email` | `String(320)` único | CHECK `email = lower(email)` (sempre minúsculo) |
| `senha_hash` | texto | Hash argon2id (formato `$argon2id$...`) |
| `senha_provisoria` | bool (default false) | `true` após criação/redefinição; vira `false` na troca de senha |
| `ativo` | bool (default true) | Usuário inativo não entra (mesma resposta de credencial inválida) |
| `equipe` | bool (default false) | Migration 0016. Marca quem opera a plataforma e vê a tela "Qualidade da IA". Lida do banco a cada requisição da equipe (não vai para a sessão) |
| `equipe` | bool (default false) | Migration 0016. Marca quem opera a plataforma e vê a tela "Qualidade da IA". Lida do banco a cada requisição da equipe (não vai para a sessão) |
| `criado_em`, `ultimo_login_em` | timestamptz | `ultimo_login_em` atualizado a cada login bem-sucedido |

**Chaves no Redis** (prefixo opcional `prefixo` do adaptador; hoje vazio):

| Chave | Tipo | Conteúdo | TTL |
|---|---|---|---|
| `sessao:<sha256(token)>` | string JSON | `{"usuario_id", "loja_id"}` | `SESSAO_TTL_HORAS` (renovado a cada requisição autenticada) |
| `sessoes_usuario:<usuario_id>` | set | hashes das sessões abertas do usuário (para derrubar todas) | mesmo TTL |
| `login_falhas:email:<email>` | contador | falhas de login desse e-mail | `LOGIN_JANELA_MIN` minutos a partir da **primeira** falha |
| `login_falhas:ip:<ip>` | contador | falhas de login desse IP | idem |

Esquemas HTTP (definidos em `auth.py`): `LoginEntrada {email (<=320), senha (<=1024)}`, `TrocaSenhaEntrada {senha_atual, senha_nova}`, `IdentidadeSchema {loja_id, loja_nome, email, senha_provisoria, situacao_agente}`. `situacao_agente` (`SituacaoAgente`: `aguardando_onboarding`, `aguardando_liberacao`, `liberado`, `suspenso`) vem de `lojas.situacao_agente` por join em `RepositorioUsuariosSql` (`Usuario` e `Identidade` ganharam o campo, padrão `liberado` nas implementações em memória). O painel usa para decidir se abre no onboarding e mostrar o aviso do topo; é só informação, **não** autoriza nem bloqueia nada no backend (a trava da IA é `GuardaLiberacao`, ver [onboarding.md](onboarding.md)).

## Interfaces (rotas: método/rota → handler → o que faz; portas: Protocol → adaptadores)

### Rotas

| Método e rota | Handler | Autenticação | O que faz |
|---|---|---|---|
| `POST /auth/login` | `login` | pública | `Entrar`: confere limite, senha, cria sessão, grava `ultimo_login_em`, `commit`, seta cookie; devolve `IdentidadeSchema`. Erros: 401 credenciais, 429 (`Retry-After`), 422 corpo inválido |
| `POST /auth/logout` | `logout` | cookie opcional | Encerra a sessão do cookie (se houver), apaga o cookie; sempre 204 (idempotente) |
| `GET /auth/eu` | `eu` | cookie (`sessao_atual`) | Devolve a identidade (agora com `equipe: bool`); **reescreve o cookie** com novo `max_age` (validade acompanha a sessão). 401 se usuário sumiu ou ficou inativo |
| `PUT /auth/senha` | `trocar_senha` | cookie | `TrocarSenha`: confere a atual, valida a nova, grava com `senha_provisoria=false`, derruba as **outras** sessões. 204; 400 com `motivo` |
| qualquer `/lojas/{loja_id}/...` | `loja_autorizada` | cookie + loja da URL | 401 sem sessão/expirada; 403 se a sessão é de outra loja |
| qualquer `/equipe/...` | `equipe_autorizada` | cookie + `usuarios.equipe` | 401 sem sessão; 403 se o usuário não é da equipe ou está inativo |
| `GET /equipe/lojas` | `listar_lojas` | equipe | `[{id, nome}]` de todas as lojas: filtro da tela "Qualidade da IA" |

Cookie (`_gravar_cookie`, `auth.py:52`): nome `sessao`, `httponly`, `samesite="lax"`, `secure = COOKIE_SECURE`, `path="/"`, `max_age = SESSAO_TTL_HORAS * 3600`.

### Erros (`erros.py`)

| Exceção | HTTP | Corpo (`erros[].caminho`) | Observação |
|---|---|---|---|
| `CredenciaisInvalidas` | 401 | `credenciais` | Mesma mensagem para e-mail inexistente, senha errada e usuário inativo |
| `MuitasTentativas` | 429 | `login` + header `Retry-After: <segundos>` | Corpo genérico, igual para e-mail existente ou não |
| `SessaoInvalida` | 401 | `sessao` | Sem cookie, token desconhecido/expirado |
| `LojaNaoAutorizada` | 403 | `loja_id` | Sessão válida, loja diferente |
| `EquipeNaoAutorizada` | 403 | `equipe` | Sessão válida, mas o usuário não é da equipe (ou foi desativado): rota `/equipe/*` |
| `TrocaSenhaInvalida` | 400 | `senha_atual` ou `senha_nova` + `motivo` | Motivos: `senha_atual_incorreta`, `senha_nova_curta` (< 10), `senha_nova_igual` |

### Portas -> adaptadores

| Porta (`portas.py`) | Adaptador real | Adaptador de teste |
|---|---|---|
| `RepositorioUsuarios` | `RepositorioUsuariosSql` | `MemoriaUsuarios` |
| `HasherSenha` | `HasherSenhaArgon2` | `SenhaSemHash` (sem custo de CPU) |
| `Sessoes` | `SessoesRedis` | `MemoriaSessoes` |
| `LimiteTentativas` | `LimiteTentativasRedis` | `LimiteTentativasMemoria` |

### Dependências FastAPI (`backend/app/infra/dependencias.py`)

| Dependência | Faz |
|---|---|
| `sessao_atual` | Lê o cookie `sessao` (parâmetro `token` com `Cookie(alias="sessao")`: o nome `sessao` colidiria com o `{sessao}` do caminho das rotas do chat do Simulador); sem ele ou sem sessão no Redis -> `SessaoInvalida` (401); **renova o TTL** (`sessoes.renovar`); devolve `SessaoAtual(usuario_id, loja_id, token)` |
| `loja_autorizada(loja_id, atual)` | Compara `atual.loja_id` com o `loja_id` da URL; diferente -> `LojaNaoAutorizada` (403) |
| `equipe_autorizada(atual, usuarios)` | Depende de `sessao_atual` (sem sessão -> 401) e chama `ConferirEquipe` no banco **a cada requisição**: usuário inexistente, inativo ou sem `equipe` -> `EquipeNaoAutorizada` (403). Desmarcar tira o acesso na hora; diferente do cookie, que só vive no Redis |
| `get_leitor_lojas` | `LeitorLojasSql` (porta `LeitorLojas`) |
| `get_limite_tentativas` | `LimiteTentativasRedis(janela_s = LOGIN_JANELA_MIN * 60)` |

Regra do projeto (CLAUDE.md §6): todo `APIRouter` com `/lojas/{loja_id}` declara `dependencies=[Depends(loja_autorizada)]`. Os routers atuais que o fazem: `config`, `followup`, `conexao_erp`, `vendedores_erp`, `importacao` (`router_loja`), `metricas`, `painel`, `whatsapp` (`router_loja`), `onboarding`, `simulador` e `webchat` (o chat do Simulador, sob `/lojas/{loja_id}/simulador`). Desde o M17 **não há mais exceção pública**: o chat web deixou de ser aberto (`/webchat/{loja_id}/...` foi removido).

## Fluxos principais (com diagramas)

### Login

```mermaid
sequenceDiagram
    autonumber
    participant B as Navegador (painel)
    participant R as POST /auth/login
    participant E as Entrar
    participant L as LimiteTentativasRedis
    participant U as RepositorioUsuariosSql
    participant H as HasherSenhaArgon2 (thread)
    participant S as SessoesRedis
    B->>R: {email, senha}
    R->>R: ip = _ip_cliente(request, settings)
    R->>E: entrar(email, senha, ip)
    E->>E: email = trim + minusculas
    E->>L: bloqueado([email:x (max 5), ip:y (max 20)])
    alt alguma chave no maximo
        L-->>B: segundos restantes -> 429 + Retry-After (sem gastar argon2)
    end
    E->>U: obter_por_email(email)
    alt e-mail inexistente
        E->>H: conferir(senha, hash_falso)  (mesmo custo de tempo)
        E->>L: registrar_falha(email, ip)
        E-->>B: 401 "E-mail ou senha invalidos."
    else existe
        E->>H: conferir(senha, usuario.senha_hash)
        alt senha errada OU usuario inativo
            E->>L: registrar_falha(email, ip)
            E-->>B: 401 (mesma resposta)
        else ok
            E->>S: criar(usuario_id, loja_id) -> token
            E->>U: registrar_login(usuario_id, agora)
            E->>L: limpar([email])  (o IP nao e limpo)
            R->>R: db.commit()
            R-->>B: 200 Identidade + Set-Cookie sessao=token (httpOnly, lax)
        end
    end
```

### Requisição autenticada a uma rota de loja

```mermaid
sequenceDiagram
    autonumber
    participant B as Navegador
    participant D as sessao_atual
    participant S as SessoesRedis
    participant A as loja_autorizada
    participant H as Handler da rota
    B->>D: GET /lojas/{loja_id}/... + Cookie sessao=token
    alt sem cookie
        D-->>B: 401 SessaoInvalida
    end
    D->>S: obter(token)  [GET sessao:sha256(token)]
    alt nao existe / expirou
        D-->>B: 401
    end
    D->>S: renovar(token)  [EXPIRE sessao e sessoes_usuario]
    D-->>A: SessaoAtual(usuario_id, loja_id, token)
    alt sessao.loja_id != loja_id da URL
        A-->>B: 403 LojaNaoAutorizada
    end
    A-->>H: segue para o handler
    H-->>B: resposta
```

### Estados da sessão

```mermaid
stateDiagram-v2
    [*] --> Aberta: login ok (token novo)
    Aberta --> Aberta: qualquer requisicao autenticada (TTL renovado)
    Aberta --> Encerrada: POST /auth/logout
    Aberta --> Encerrada: PUT /auth/senha (as OUTRAS sessoes caem)
    Aberta --> Encerrada: redefinir_senha.py (todas caem)
    Aberta --> Expirada: SESSAO_TTL_HORAS sem uso
    Encerrada --> [*]
    Expirada --> [*]
```

### Limite de tentativas

- Duas chaves por tentativa: `email:<email>` (padrão **5** falhas) e `ip:<ip>` (padrão **20** falhas). Se **qualquer** uma atingiu o máximo, o login é negado com 429 **antes** de qualquer hash: nem a senha certa entra durante o bloqueio.
- Janela **fixa** (`LOGIN_JANELA_MIN`, padrão 15 min) contada a partir da primeira falha: `registrar_falha` faz `INCR` e, se a chave não tem TTL, `EXPIRE`. O `Retry-After` é o maior TTL restante entre as chaves estouradas.
- Login bem-sucedido limpa **só** o contador do e-mail.
- IP do cliente (`_ip_cliente`, `auth.py:82`): por padrão `request.client.host`. Com `CONFIAR_PROXY=true`, usa o **último** elemento do `X-Forwarded-For` (o que o proxy confiável, Caddy, acrescentou; os anteriores podem ser forjados pelo cliente). Só ligue atrás de proxy.

### Trocar senha

`TrocarSenha` exige sessão válida, confere a senha atual (`senha_atual_incorreta`), exige nova com >= 10 caracteres (`senha_nova_curta`) e diferente da atual (`senha_nova_igual`). Grava com `senha_provisoria=false` e chama `encerrar_do_usuario(usuario_id, manter=token_atual)`: o aparelho que trocou continua logado, os outros caem. O frontend leva o usuário com `senha_provisoria = true` para `/conta/senha` (`frontend/src/lib/sessao/sessao.tsx:122`).

### Operação: criar loja e redefinir senha

| Script | Comando | Efeito | Saída/códigos |
|---|---|---|---|
| `criar_loja.py` | `cd backend && uv run python scripts/criar_loja.py --nome "Loja X" --email dono@loja.com [--senha-provisoria ...] [--database-url ...]` | Numa transação só: cria `lojas` + `usuarios` (`senha_provisoria=true`). Sem `--senha-provisoria`, gera 20 caracteres aleatórios (`secrets`, alfabeto sem 0/O/1/l/I) | Imprime loja, login e a senha **uma vez**, e avisa que a IA fica desligada até a liberação (a loja nasce `aguardando_onboarding`; liberar é `scripts/liberar_loja.py`, ver [onboarding.md](onboarding.md)). Exit 1 se o e-mail já existe (nada é criado); 2 para dados inválidos (senha < 10 ou nome vazio) |
| `redefinir_senha.py` | `cd backend && uv run python scripts/redefinir_senha.py --email dono@loja.com` | Nova senha provisória (`senha_provisoria=true`) e `encerrar_do_usuario` no Redis (usa `REDIS_URL` e `SESSAO_TTL_HORAS` do `.env`) | Imprime a senha uma vez. Exit 1 se o e-mail não existe |

Ambos usam o banco de `DATABASE_URL` (ou `--database-url`). O seed (`python -m app.infra.seed`) também cria o login `demo@atendimento.local` se `SEED_SENHA_DEMO` estiver definida ([nucleo-backend.md](nucleo-backend.md)).

### Operação: marcar a equipe

Não existe tela para isso: quem opera a plataforma é marcado por comando, na VPS, como o `liberar_loja.py`. O acesso à tela "Qualidade da IA" ([qualidade-ia.md](qualidade-ia.md)) depende só desta marca.

| Comando (a partir de `backend/`) | Efeito |
|---|---|
| `uv run python scripts/equipe.py --listar` | Lista os logins marcados (e-mail e loja de cada um) |
| `uv run python scripts/equipe.py --marcar --email voce@empresa.com` | O login passa a ser da equipe |
| `uv run python scripts/equipe.py --desmarcar --email voce@empresa.com` | Tira a marca; vale já na próxima requisição |

`--email` é obrigatório com `--marcar` e `--desmarcar`. Saída 0 ok; 2 e-mail inexistente ou erro de uso. Usa `DATABASE_URL` ou `--database-url`; commita só quando deu certo.

## Integração com outros módulos (diagrama: quem chama quem)

```mermaid
graph LR
    FE["Frontend<br/>(login-form, sessao.tsx)"] -->|"/auth/*  (cookie, credentials: include)"| AuthR["http/auth.py"]
    FE -->|"/lojas/{id}/* + cookie"| Rotas["Routers de loja<br/>config, painel, metricas,<br/>followup, erp, importacao, whatsapp"]
    Rotas -->|"Depends(loja_autorizada)"| Dep["infra/dependencias.py<br/>sessao_atual"]
    AuthR --> Casos["application/auth<br/>Entrar, TrocarSenha, ..."]
    Dep --> Sess["SessoesRedis"]
    Casos --> Sess
    Casos --> Lim["LimiteTentativasRedis"]
    Casos --> Hash["HasherSenhaArgon2"]
    Casos --> Usu["RepositorioUsuariosSql"]
    Usu --> PG[("Postgres: usuarios, lojas")]
    Sess --> RD[("Redis")]
    Lim --> RD
    Scripts["scripts/criar_loja.py<br/>scripts/redefinir_senha.py<br/>scripts/equipe.py"] --> Casos
    Scripts --> Cfg["CasosDeUsoConfig.criar_loja<br/>(config-loja)"]
    Seed["infra/seed.py"] --> Usu
```

- CORS (`backend/app/main.py:26`): `allow_credentials=True` com origens explícitas (`CORS_ORIGINS`), nunca `*`. Teste: `backend/tests/unit/test_cors_credenciais.py`.
- O SSE do painel (`/lojas/{id}/eventos`) usa o mesmo cookie: o `EventSource` é aberto com `withCredentials: true` ([painel-api.md](painel-api.md)).
- Webhooks (`/webhooks/evolution`, Instagram), `/health` e `/modelos/*` **não** usam sessão (cada um tem seu mecanismo; ver [canais.md](canais.md)).

## Configuração (variáveis de ambiente / config da loja que afetam o módulo)

Em `backend/app/infra/settings.py` e `.env.example`:

| Variável | Padrão | Efeito |
|---|---|---|
| `SESSAO_TTL_HORAS` | `168` (7 dias) | Validade da sessão no Redis e do cookie; renovada a cada uso |
| `COOKIE_SECURE` | `false` | Marca o cookie como `Secure` (só HTTPS). **Ligar em produção** (`docs/deploy-vps.md` manda `true`) |
| `LOGIN_MAX_FALHAS_EMAIL` | `5` | Falhas por e-mail antes de bloquear |
| `LOGIN_MAX_FALHAS_IP` | `20` | Falhas por IP antes de bloquear |
| `LOGIN_JANELA_MIN` | `15` | Janela (minutos) do limite, a partir da primeira falha |
| `CONFIAR_PROXY` | `false` | Usa o último IP do `X-Forwarded-For`. **Ligar só atrás do Caddy** (produção) |
| `REDIS_URL` | — | Onde ficam sessões e contadores (também lido por `redefinir_senha.py`) |
| `DATABASE_URL` | — | Banco dos usuários |
| `SEED_SENHA_DEMO` | vazio | Senha do `demo@atendimento.local` no seed; sem valor, o seed não cria o usuário |
| `CORS_ORIGINS` | `http://localhost:3000` | Origens do painel liberadas com credenciais |

Constantes de código: `SENHA_MIN_CARACTERES = 10` (`modelos.py:10`), `TAMANHO_SENHA_GERADA = 20` (mínimo efetivo 16) e `ALFABETO_SENHA` (`contas.py`).

Ver também [../deploy-vps.md](../deploy-vps.md) (valores de produção) e [nucleo-backend.md](nucleo-backend.md) (settings).

## Testes (onde estão e o que cobrem)

| Arquivo | Cobre |
|---|---|
| `backend/tests/unit/application/auth/test_casos_de_uso.py`, `test_contas.py` | Casos de uso em memória: login, hash falso, limite, troca de senha, criar/redefinir |
| `backend/tests/unit/adapters/test_hasher_argon2.py` | Hash argon2id |
| `backend/tests/unit/adapters/test_auth_api.py` | API de auth com ASGI e memória: cookie (`Secure` opcional), 401 igual, logout idempotente, troca de senha (400 com motivo), 429 + `Retry-After`, limite por IP, `X-Forwarded-For` ignorado/usado |
| `backend/tests/unit/adapters/test_loja_autorizada.py` | `loja_autorizada` isolada |
| `backend/tests/unit/application/auth/test_equipe.py`, `backend/tests/unit/scripts/test_equipe.py`, `backend/tests/integration/test_equipe_sql.py` | `ConferirEquipe`/`GerirEquipe` em memória, o comando `equipe.py` e o repositório SQL (`definir_equipe`, `listar_equipe`) |
| `backend/tests/unit/test_rotas_equipe.py` | **Varredura da equipe**: toda rota `/equipe/*` do OpenAPI responde 401 sem cookie e 403 sem a marca |
| `backend/tests/unit/test_rotas_protegidas.py` | **Varredura**: lê o OpenAPI, e para **toda** rota com `{loja_id}` (sem exceção desde o M17) exige 401 sem cookie e 403 com sessão de outra loja; confirma rotas públicas e que `POST /lojas` não existe; marcado `autenticacao_real` (desliga a fixture autouse que libera `loja_autorizada`) |
| `backend/tests/integration/test_auth_api.py`, `test_usuarios_sql.py` | API e repositório com Postgres/Redis reais |
| `backend/tests/integration/test_sessoes_redis.py`, `test_limite_tentativas_redis.py` | Sessões e limite no Redis real |
| `backend/tests/integration/test_contas_scripts.py` | `criar_loja` e `redefinir_senha` de ponta a ponta |
| `backend/tests/unit/test_cors_credenciais.py` | CORS com credenciais |

## Pegadinhas e dívidas técnicas

- **Esta varredura só cobre caminhos com `{loja_id}`.** Uma rota nova fora de `/lojas/{loja_id}` (ex.: `/midias`, `/modelos`) não é verificada: quem a cria precisa pensar na autenticação sozinho. Rotas intencionalmente públicas estão listadas em `test_rotas_publicas_continuam_abertas`.
- **O cookie só é validado no Redis, não no banco.** `sessao_atual` não confere `usuarios.ativo` a cada requisição (só `GET /auth/eu`/`QuemSouEu` e `TrocarSenha` conferem). Desativar um usuário (`ativo=false`) **não** derruba a sessão aberta; hoje não há script para desativar usuário, só SQL manual (e `redefinir_senha.py` derruba sessões).
- **Limite de tentativas não é atômico** (checa e só depois incrementa): requisições paralelas podem passar do máximo por uma pequena margem. E o contador do IP **não** é limpo em login bem-sucedido (só o do e-mail); lojas atrás de um mesmo IP (NAT) dividem o limite de 20 falhas.
- **`registrar_falha` não é totalmente atômica**: `INCR`+`TTL` numa transação, depois `EXPIRE` separado; se o processo cair no meio, a chave fica sem TTL até a próxima falha (que corrige). Janela é **fixa**, não deslizante.
- **A chave de limite contém o e-mail em claro** (`login_falhas:email:<email>`) no Redis (dado pessoal em chave); também vale para e-mails inexistentes (não vaza no HTTP, mas entra no Redis).
- **`CONFIAR_PROXY=true` sem proxy na frente permite forjar o IP** (o cliente controlaria o último elemento do `X-Forwarded-For`) e fugir do limite por IP. Em produção o Caddy está na frente; em dev, deixe `false`.
- **O backend não impõe a troca da senha provisória.** `senha_provisoria` é só uma informação em `/auth/eu`; quem força a ida a `/conta/senha` é o frontend. Um cliente de API pode usar a provisória indefinidamente.
- **`COOKIE_SECURE` vem `false` por padrão** (e nenhum arquivo de `infra/prod` o define: o valor vem do `.env` do servidor, ver `docs/deploy-vps.md`). Esquecer de ligar em produção deixa o cookie trafegar em HTTP.
- **SSE e TTL deslizante.** O stream de eventos autentica só ao abrir; uma conexão longa não renova a sessão (renovação acontece nas requisições REST) nem é derrubada ao expirar/encerrar a sessão.
- **`Entrar._hashes_falsos`** é um cache de classe, por tipo de hasher, do hash usado para igualar o tempo de e-mails inexistentes. Se alguém trocar os parâmetros do argon2, o hash falso só muda ao reiniciar o processo (sem efeito prático, mas é estado global).
- **Sem papéis**: qualquer usuário da loja pode tudo (inclusive ver a chave Pix, resetar conversas, mudar regras de preço). `usuarios.loja_id` sem unicidade permite mais de um, mas os scripts só criam o dono.
- **`redefinir_senha.py` precisa alcançar o Redis** de produção (mesmo `REDIS_URL` da API); se rodar com Redis diferente, a senha muda mas as sessões antigas continuam vivas.
- **A equipe é uma coluna do login, sem papéis nem auditoria.** Quem é marcado vê os dados anonimizados de **todas** as lojas na tela "Qualidade da IA"; o único registro é quem marcou "não é erro" em cada violação. A varredura `test_rotas_equipe.py` só cobre caminhos `/equipe/*`: uma rota da equipe criada fora desse prefixo não é verificada.
- **`equipe_autorizada` confere o banco a cada chamada** (uma consulta extra por requisição da tela), ao contrário de `loja_autorizada`, que só olha o Redis. É de propósito: desmarcar ou desativar vale na hora. No frontend, o 403 da API da equipe é tratado como sessão inválida pelo cliente (`lib/api/cliente.ts` avisa o handler em 401 e 403), então a tela nem chama a API para quem não é da equipe (`useSessao().equipe`).

## Specs relacionadas

- [003-onboarding-guiado](../specs/003-onboarding-guiado/prd.md) — `situacao_agente` na identidade (`GET /auth/eu`), loja nova com a IA desligada e redirecionamento ao onboarding após a troca de senha (#148, #151) ([tech-spec](../specs/003-onboarding-guiado/tech-spec.md)).
- [004-simulador-depuracao](../specs/004-simulador-depuracao/prd.md) — fim da única exceção pública (`/webchat/{loja_id}/...`): o chat do Simulador passa a exigir `loja_autorizada`; o parâmetro do cookie em `sessao_atual` virou `token` (#159) ([tech-spec](../specs/004-simulador-depuracao/tech-spec.md)).
- [013-raio-x-producao](../specs/013-raio-x-producao/prd.md) — `usuarios.equipe`, `equipe_autorizada`, `GET /equipe/lojas`, `equipe` em `GET /auth/eu` e o comando `scripts/equipe.py` (#274) ([tech-spec](../specs/013-raio-x-producao/tech-spec.md)).
