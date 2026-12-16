# Autenticação (login e sessão)

> Código: `backend/app/application/auth/`, `backend/app/adapters/outbound/auth/`, `backend/app/adapters/inbound/http/auth.py`, `backend/scripts/criar_loja.py`, `backend/scripts/redefinir_senha.py`, `backend/app/application/auth/admin.py`, `backend/app/domain/acesso.py`, `backend/app/adapters/inbound/http/admin.py`, `backend/app/adapters/inbound/http/admin_operacao.py` (a operação das lojas, ver [onboarding.md](onboarding.md)), `backend/scripts/admin.py`. Dependências FastAPI em `backend/app/infra/dependencias.py` (seção "autenticação": `sessao_atual`, `loja_autorizada`, `loja_autorizada_admin_altera`, `admin_autorizada`).

## Visão geral (para quem não é técnico)

O painel do lojista só abre para quem tem **e-mail e senha**. Não existe cadastro público: quem cria a conta é a equipe, por um comando no servidor (`criar_loja`), que cria a loja e o login do dono com uma **senha provisória** (impressa uma única vez). No primeiro acesso o painel obriga a trocar essa senha. Se o dono esquecer a senha, a equipe roda outro comando (`redefinir_senha`) que gera uma nova provisória e desconecta todos os aparelhos dele. Não há "esqueci minha senha" por e-mail.

Analogia: o login é o **crachá de um prédio com várias lojas**. Na portaria (`/auth/login`) a pessoa mostra e-mail e senha e recebe um crachá (um "cookie" no navegador). Cada porta do painel confere o crachá **e** se ele é da loja daquela porta: o crachá da Loja A nunca abre a Loja B. O crachá vence depois de 7 dias sem uso (cada uso renova). Quem erra a senha muitas vezes fica barrado por 15 minutos, para impedir quem tenta adivinhar.

Desde a spec 014 (M26) existe um segundo tipo de crachá: o do **admin geral**, a pessoa que opera a plataforma inteira (hoje o dono e a equipe). O login dele **não pertence a nenhuma loja**. Na portaria ele entra do mesmo jeito, mas o crachá vem "sem loja" e abre a porta de **qualquer** loja para **olhar**, e só abre para **mexer** em algumas coisas (configuração, perfil de atendimento, estoque, simulador...): conversas, kanban e WhatsApp ficam só para quem é da loja. Ele também tem portas só dele (`/admin/*`: a lista de lojas, liberar/suspender a IA, criar loja, redefinir senha, a tela "Qualidade da IA"). Quem cria esse login é um comando na VPS (`scripts/admin.py`); não há tela para isso. Foi isso que **substituiu a marca `equipe`** da M25: antes a equipe era um login de loja com uma marca; agora é um login sem loja.

Pontos de segurança em linguagem simples:

- A senha nunca é guardada: guarda-se só uma "impressão digital" irreversível dela (argon2id).
- O crachá é um número aleatório longo; o servidor guarda só a impressão digital dele (se o Redis vazar, ninguém consegue usar os crachás).
- O navegador não deixa nenhum script da página ler o crachá (cookie `httpOnly`).
- Mensagem de erro de login é sempre a mesma ("E-mail ou senha inválidos"), exista ou não o e-mail, e leva o mesmo tempo para responder.
- Em produção, antes de conferir a senha, o servidor confirma com a Cloudflare que quem está digitando é uma **pessoa** (o quadradinho "Turnstile" da tela de login; spec 027, M37). É o porteiro que pede para olhar para a câmera antes de pegar o crachá: um robô tentando senhas em série não passa. Se a Cloudflare estiver fora do ar, o porteiro deixa passar (decisão do dono) e só o limite de tentativas protege.

## Responsabilidades

- Autenticar por e-mail e senha e abrir a sessão (cookie).
- Manter a sessão (Redis, TTL deslizante) e encerrá-la (logout, troca de senha, redefinição).
- Limitar tentativas de login por e-mail e por IP e, quando `TURNSTILE_SECRET` está configurado, exigir a verificação de humano (Turnstile) antes de conferir a senha.
- Garantir que **toda rota de loja** só responda à sessão da própria loja (`loja_autorizada`) ou ao admin geral ativo, com um teste de varredura que impede rota nova de nascer aberta (e de nascer com escrita aberta ao admin).
- Prover os comandos de operação: criar loja + login e redefinir senha.
- Distinguir o **admin geral** (quem opera a plataforma) dos logins de loja: `usuarios.admin` (login sem `loja_id`, CHECK admin ⇔ sem loja), dependência `admin_autorizada` para as rotas `/admin/*`, regra de acesso às rotas de loja (`domain/acesso.py`) e comando `scripts/admin.py` (spec 014; substituiu a marca `equipe` da spec 013).
- **Não** faz: cadastro público, recuperação por e-mail, perfis/papéis dentro da loja (todo usuário de uma loja tem o mesmo acesso; a única distinção é ser admin geral, que vale para a plataforma e não para uma loja), auditoria do que o admin faz nas lojas (decisão do dono), 2FA.

## Arquivos (tabela: arquivo → papel)

| Arquivo | Papel |
|---|---|
| `backend/app/application/auth/modelos.py` | `Usuario` e `Identidade` (o que o painel pode saber, sem segredos; `loja_id`, `loja_nome` e `situacao_agente` aceitam `None` para o admin e ambos têm `admin: bool`), `DadosSessao` e `SessaoAtual` (com `loja_id: UUID | None`), `ResultadoEntrar`, `ChaveLimite`; `ResultadoVerificacao` (`aprovado`, `recusado`, `indisponivel`); exceções `MuitasTentativas`, `VerificacaoHumanaFalhou`, `CredenciaisInvalidas`, `LojaNaoAutorizada`, `AdminNaoAutorizado`, `SessaoInvalida`, `TrocaSenhaInvalida` (+ `MotivoTrocaSenha`); `SENHA_MIN_CARACTERES = 10`; `normalizar_email` |
| `backend/app/application/auth/portas.py` | Portas (`Protocol`): `RepositorioUsuarios` (com `criar_admin`, `listar_admins` e `definir_ativo`), `HasherSenha`, `Sessoes`, `LimiteTentativas`, `VerificadorHumano` (`verificar(token, ip) -> ResultadoVerificacao`) |
| `backend/app/application/auth/casos_de_uso.py` | `Entrar` (recebe `verificador` opcional e `token_humano` na chamada), `Sair`, `QuemSouEu`, `TrocarSenha`, `identidade_de` |
| `backend/app/application/auth/contas.py` | `CriarLojaComLogin`, `RedefinirSenha`, `gerar_senha_aleatoria`, `EmailJaCadastrado`, `UsuarioNaoEncontrado`, `ContaCriada` |
| `backend/app/application/auth/admin.py` | `ConferirAdmin` (usuário existe, está ativo e é admin; senão `AdminNaoAutorizado`) e `GerirAdmins` (`criar`, `listar`, `desativar` — encerra as sessões —, `reativar`; recusa login de loja com `UsuarioNaoEncontrado`; o chamador faz o commit); `ContaAdmin` |
| `backend/app/domain/acesso.py` | Regra pura `decidir_acesso_loja(...)` e o enum `Escrita` (`SO_LOJA`, `ADMIN_ALTERA`): quem passa numa rota de loja (ver "Acesso às rotas de loja") |
| `backend/app/application/auth/memoria.py` | Implementações em memória (usuários, hasher, sessões, limite e `VerificadorHumanoMemoria`, que devolve o resultado combinado e guarda as chamadas) para testes unitários |
| `backend/app/adapters/outbound/auth/hasher.py` | `HasherSenhaArgon2`: argon2id (`argon2-cffi`, parâmetros padrão) rodando em thread (`anyio.to_thread`) |
| `backend/app/adapters/outbound/auth/sessoes.py` | `SessoesRedis`: sessões com token opaco; no Redis só o SHA-256 do token |
| `backend/app/adapters/outbound/auth/limite.py` | `LimiteTentativasRedis`: contador de falhas com TTL = janela |
| `backend/app/adapters/outbound/auth/turnstile.py` | `TurnstileCloudflare`: chama o `siteverify` da Cloudflare (`https://challenges.cloudflare.com/turnstile/v0/siteverify`, `httpx`, timeout de 5 s) com `secret`, `response` (o token) e `remoteip`. Token vazio: `recusado` sem gastar a chamada; `success: true`: `aprovado`; erro de rede, HTTP 5xx, corpo que não é JSON objeto ou `internal-error`: `indisponivel`; qualquer outro `success: false`: `recusado` |
| `backend/app/adapters/outbound/auth/usuarios.py` | `RepositorioUsuariosSql`: consulta `usuarios` com **join externo** em `lojas` (nome e `situacao_agente`; o admin não tem loja); `criar_admin`, `listar_admins` (por e-mail) e `definir_ativo` |
| `backend/app/adapters/inbound/http/admin.py` | Router `/admin` (`dependencies=[Depends(admin_autorizada)]`): `GET /admin/lojas` (substitui `GET /equipe/lojas`; usa `SituacaoLojas.listar()` + `CasosPerfilEquipe.listar_em_uso()`: devolve `perfil_em_uso`, o número da versão do perfil em uso) |
| `backend/app/adapters/inbound/http/admin_operacao.py` | Router `/admin/lojas/...` (criar loja, liberar, suspender, redefinir senha, ver e derrubar o perfil em uso): ver [onboarding.md](onboarding.md) |
| `backend/app/adapters/inbound/http/auth.py` | Router `/auth/*`: `login`, `logout`, `eu`, `trocar_senha`; cookie; extração do IP do cliente (`_ip_cliente`: `X-Real-IP` antes de `X-Forwarded-For`, só com `CONFIAR_PROXY=true`); `LoginEntrada` aceita `turnstile_token` |
| `backend/app/infra/dependencias.py` | `COOKIE_SESSAO = "sessao"`, `sessao_atual`, `loja_autorizada`, `loja_autorizada_admin_altera`, `admin_autorizada`, `get_usuarios_da_autorizacao`, `get_sessoes`, `get_limite_tentativas`, `get_verificador_humano`, `get_hasher_senha`, `get_repositorio_usuarios`, `get_situacao_lojas`, `get_casos_perfil_equipe` |
| `backend/app/adapters/inbound/http/erros.py` | Converte as exceções de auth em 401/403/429/400 com corpo `{"erros": [...]}`; a exceção é `VerificacaoHumanaFalhou`, que devolve **400 `{"detail": "verificacao_humana"}`** (fora do padrão `erros`, de propósito: o painel reconhece esse código para reiniciar o widget) |
| `backend/scripts/criar_loja.py` | CLI: cria loja + login do dono (senha provisória) |
| `backend/scripts/redefinir_senha.py` | CLI: nova senha provisória + derruba sessões |
| `backend/scripts/admin.py` | CLI: cria, lista, desativa e reativa admins gerais |
| `frontend/src/lib/sessao/sessao.tsx`, `frontend/src/features/auth/*` | Consumidores no painel: guarda de sessão (`GET /auth/eu`), loja escolhida do admin, formulários de login e troca de senha ([frontend.md](frontend.md)) |

## Entidades e dados (resumo + link para ../database.md quando houver tabela)

**Tabela `usuarios`** (`UsuarioRow`, `backend/app/adapters/outbound/db/models.py:434`; detalhes em [../database.md](../database.md)):

| Coluna | Tipo | Observação |
|---|---|---|
| `id` | UUID PK | |
| `loja_id` | UUID FK -> `lojas.id` (`ON DELETE CASCADE`), indexada, **nulo** (migration 0017) | Nulo só no admin geral. **Sem unicidade**: o modelo aceita vários usuários por loja, mas os scripts só criam um |
| `email` | `String(320)` único | CHECK `email = lower(email)` (sempre minúsculo) |
| `senha_hash` | texto | Hash argon2id (formato `$argon2id$...`) |
| `senha_provisoria` | bool (default false) | `true` após criação/redefinição; vira `false` na troca de senha |
| `ativo` | bool (default true) | Usuário inativo não entra (mesma resposta de credencial inválida) |
| `admin` | bool (default false) | Migration 0017. Admin geral da plataforma (vê Lojas e "Qualidade da IA", abre qualquer loja). CHECK `ck_usuarios_admin_sem_loja`: admin ⇔ `loja_id` nulo. Lido do banco a cada requisição do admin (não vai para a sessão) |
| `equipe` | bool (default false) | Migration 0016, **sem uso desde a 0017**: o modelo ainda a mapeia para bater com o banco e a migration 0017 é só aditiva (o rollback do CD roda o código antigo, que a lê). Sai numa limpeza futura |
| `criado_em`, `ultimo_login_em` | timestamptz | `ultimo_login_em` atualizado a cada login bem-sucedido |

**Chaves no Redis** (prefixo opcional `prefixo` do adaptador; hoje vazio):

| Chave | Tipo | Conteúdo | TTL |
|---|---|---|---|
| `sessao:<sha256(token)>` | string JSON | `{"usuario_id", "loja_id"}` (`loja_id` é `null` no admin) | `SESSAO_TTL_HORAS` (renovado a cada requisição autenticada) |
| `sessoes_usuario:<usuario_id>` | set | hashes das sessões abertas do usuário (para derrubar todas) | mesmo TTL |
| `login_falhas:email:<email>` | contador | falhas de login desse e-mail | `LOGIN_JANELA_MIN` minutos a partir da **primeira** falha |
| `login_falhas:ip:<ip>` | contador | falhas de login desse IP | idem |

Esquemas HTTP (definidos em `auth.py`): `LoginEntrada {email (<=320), senha (<=1024), turnstile_token (opcional, <=4096)}`, `TrocaSenhaEntrada {senha_atual, senha_nova}`, `IdentidadeSchema {loja_id: uuid|null, loja_nome: str|null, email, senha_provisoria, situacao_agente: enum|null, admin: bool}` (o campo `equipe` saiu; o admin vem com os três primeiros nulos). `situacao_agente` (`SituacaoAgente`: `aguardando_onboarding`, `aguardando_liberacao`, `liberado`, `suspenso`) vem de `lojas.situacao_agente` por join em `RepositorioUsuariosSql` (`Usuario` e `Identidade` ganharam o campo, padrão `liberado` nas implementações em memória). O painel usa para decidir se abre no onboarding e mostrar o aviso do topo; é só informação, **não** autoriza nem bloqueia nada no backend (a trava da IA é `GuardaLiberacao`, ver [onboarding.md](onboarding.md)).

## Interfaces (rotas: método/rota → handler → o que faz; portas: Protocol → adaptadores)

### Rotas

| Método e rota | Handler | Autenticação | O que faz |
|---|---|---|---|
| `POST /auth/login` | `login` | pública | `Entrar`: confere limite, senha, cria sessão, grava `ultimo_login_em`, `commit`, seta cookie; devolve `IdentidadeSchema`. Erros: 401 credenciais, 429 (`Retry-After`), 400 `verificacao_humana` (Turnstile recusou ou o token não veio; só com `TURNSTILE_SECRET`), 422 corpo inválido |
| `POST /auth/logout` | `logout` | cookie opcional | Encerra a sessão do cookie (se houver), apaga o cookie; sempre 204 (idempotente) |
| `GET /auth/eu` | `eu` | cookie (`sessao_atual`) | Devolve a identidade (com `admin: bool`); **reescreve o cookie** com novo `max_age` (validade acompanha a sessão). 401 se usuário sumiu ou ficou inativo |
| `PUT /auth/senha` | `trocar_senha` | cookie | `TrocarSenha`: confere a atual, valida a nova, grava com `senha_provisoria=false`, derruba as **outras** sessões. 204; 400 com `motivo` |
| qualquer `/lojas/{loja_id}/...` | `loja_autorizada` ou `loja_autorizada_admin_altera` | cookie + loja da URL (ou admin ativo) | 401 sem sessão/expirada; 403 se a sessão é de outra loja, ou se é admin tentando uma escrita não liberada |
| qualquer `/admin/...` | `admin_autorizada` | cookie + `usuarios.admin` ativo | 401 sem sessão; 403 se o usuário não é admin ou está inativo (login de loja, inclusive com a marca `equipe` antiga, leva 403) |
| `GET /admin/lojas` | `listar_lojas` (`admin.py`) | admin | `[{id, nome, email_dono, situacao, enviado_em, perfil_em_uso, ia_pausada}]` por nome: seletor de loja, tela Lojas e filtro da "Qualidade da IA" |
| `/admin/lojas/...` (POST/GET) | `admin_operacao.py` | admin | Criar loja, liberar, suspender, redefinir senha e ver/derrubar o perfil em uso ([onboarding.md](onboarding.md)) |

Cookie (`_gravar_cookie`, `auth.py:52`): nome `sessao`, `httponly`, `samesite="lax"`, `secure = COOKIE_SECURE`, `path="/"`, `max_age = SESSAO_TTL_HORAS * 3600`.

### Erros (`erros.py`)

| Exceção | HTTP | Corpo (`erros[].caminho`) | Observação |
|---|---|---|---|
| `CredenciaisInvalidas` | 401 | `credenciais` | Mesma mensagem para e-mail inexistente, senha errada e usuário inativo |
| `MuitasTentativas` | 429 | `login` + header `Retry-After: <segundos>` | Corpo genérico, igual para e-mail existente ou não |
| `VerificacaoHumanaFalhou` | 400 | `{"detail": "verificacao_humana"}` (sem a lista `erros`) | Token do Turnstile ausente, inválido, expirado ou reutilizado. Conta como falha do e-mail e do IP e **não confere a senha** |
| `SessaoInvalida` | 401 | `sessao` | Sem cookie, token desconhecido/expirado |
| `LojaNaoAutorizada` | 403 | `loja_id` | Sessão válida, loja diferente (ou admin tentando escrever onde só a loja escreve) |
| `AdminNaoAutorizado` | 403 | `admin` | Sessão válida, mas o usuário não é admin ativo (ou foi desativado): rota `/admin/*` |
| `TrocaSenhaInvalida` | 400 | `senha_atual` ou `senha_nova` + `motivo` | Motivos: `senha_atual_incorreta`, `senha_nova_curta` (< 10), `senha_nova_igual` |

### Portas -> adaptadores

| Porta (`portas.py`) | Adaptador real | Adaptador de teste |
|---|---|---|
| `RepositorioUsuarios` | `RepositorioUsuariosSql` | `MemoriaUsuarios` |
| `HasherSenha` | `HasherSenhaArgon2` | `SenhaSemHash` (sem custo de CPU) |
| `Sessoes` | `SessoesRedis` | `MemoriaSessoes` |
| `LimiteTentativas` | `LimiteTentativasRedis` | `LimiteTentativasMemoria` |
| `VerificadorHumano` | `TurnstileCloudflare` (só com `TURNSTILE_SECRET`; sem segredo a dependência devolve `None` e o login não verifica) | `VerificadorHumanoMemoria` |

### Dependências FastAPI (`backend/app/infra/dependencias.py`)

| Dependência | Faz |
|---|---|
| `sessao_atual` | Lê o cookie `sessao` (parâmetro `token` com `Cookie(alias="sessao")`: o nome `sessao` colidiria com o `{sessao}` do caminho das rotas do chat do Simulador); sem ele ou sem sessão no Redis -> `SessaoInvalida` (401); **renova o TTL** (`sessoes.renovar`); devolve `SessaoAtual(usuario_id, loja_id, token)` |
| `loja_autorizada(loja_id, atual, usuarios, request)` | Escrita `SO_LOJA`. Sessão **com** loja: compara com a loja da URL (sem ida ao banco, como antes). Sessão **sem** loja: chama `ConferirAdmin` no banco e entrega à regra pura `decidir_acesso_loja`; recusa -> `LojaNaoAutorizada` (403) |
| `loja_autorizada_admin_altera(...)` | Igual, com escrita `ADMIN_ALTERA`: o admin também altera |
| `admin_autorizada(atual, usuarios)` | Depende de `sessao_atual` (sem sessão -> 401) e chama `ConferirAdmin` no banco **a cada requisição**: usuário inexistente, inativo ou não admin -> `AdminNaoAutorizado` (403). Desativar tira o acesso na hora; diferente do cookie, que só vive no Redis |
| `get_usuarios_da_autorizacao` | `RepositorioUsuariosSql` com sessão de banco de **escopo de função** (`Depends(get_session, scope="function")`): a conexão volta ao pool quando a rota retorna, antes de um stream SSE começar (mesmo motivo de `get_lojas_antes_do_stream`) |
| `get_situacao_lojas`, `get_casos_perfil_equipe` | `SituacaoLojasSql` e `CasosPerfilEquipe` para `GET /admin/lojas` (reaproveitados por `admin_operacao.py`) |
| `get_limite_tentativas` | `LimiteTentativasRedis(janela_s = LOGIN_JANELA_MIN * 60)` |
| `get_verificador_humano` | `TurnstileCloudflare(settings.turnstile_secret)` se o segredo existir; senão `None` (dev e testes: o login não verifica) |

Regra do projeto (CLAUDE.md §6): todo `APIRouter` com `/lojas/{loja_id}` declara `dependencies=[Depends(loja_autorizada)]` **ou** `loja_autorizada_admin_altera`. Os routers atuais:

| Dependência | Routers | O admin geral... |
|---|---|---|
| `loja_autorizada` (`SO_LOJA`) | `painel` (conversas e kanban), `whatsapp` (`router_loja`), `metricas` | só lê (GET/HEAD) |
| `loja_autorizada_admin_altera` (`ADMIN_ALTERA`) | `config`, `conexao_erp`, `followup`, `onboarding`, `ia_loja` (o interruptor da IA, spec 044), `fotos`, `importacao` (`router_loja`), `perfil_atendimento`, `simulador`, `webchat` (o chat do Simulador, sob `/lojas/{loja_id}/simulador`), `vendedores_erp` | lê e altera |

 Desde o M17 **não há mais exceção pública**: o chat web deixou de ser aberto (`/webchat/{loja_id}/...` foi removido).

## Fluxos principais (com diagramas)

### Login

```mermaid
sequenceDiagram
    autonumber
    participant B as Navegador (painel)
    participant R as POST /auth/login
    participant E as Entrar
    participant L as LimiteTentativasRedis
    participant V as TurnstileCloudflare (só com TURNSTILE_SECRET)
    participant U as RepositorioUsuariosSql
    participant H as HasherSenhaArgon2 (thread)
    participant S as SessoesRedis
    B->>R: {email, senha, turnstile_token?}
    R->>R: ip = _ip_cliente(request, settings)
    R->>E: entrar(email, senha, ip, token_humano)
    E->>E: email = trim + minusculas
    E->>L: bloqueado([email:x (max 5), ip:y (max 20)])
    alt alguma chave no maximo
        L-->>B: segundos restantes -> 429 + Retry-After (sem gastar argon2)
    end
    E->>V: verificar(token, ip)  [Cloudflare siteverify]
    alt recusado (sem token, invalido, expirado, reutilizado)
        E->>L: registrar_falha(email, ip)
        E-->>B: 400 {detail: verificacao_humana} (a senha nem e conferida)
    else indisponivel (timeout, 5xx, internal-error)
        E->>E: log turnstile_indisponivel e segue so com o limite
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

### Acesso às rotas de loja (lojista x admin geral)

A decisão é uma função pura (`decidir_acesso_loja` em `backend/app/domain/acesso.py`); a dependência do FastAPI só busca os dados e a chama.

| Quem | Rota `SO_LOJA` | Rota `ADMIN_ALTERA` |
|---|---|---|
| Lojista, loja da URL = a dele | passa (leitura e escrita) | passa |
| Lojista, outra loja | 403 | 403 |
| Admin ativo (sessão sem loja) | só GET/HEAD | GET/HEAD e escrita |
| Sessão sem loja que não é admin ativo (desativado, ou conta de loja adulterada) | 403 | 403 |

```mermaid
flowchart TD
    A[Requisição a /lojas/loja_id/...] --> B{sessão tem loja?}
    B -->|sim| C{loja da sessão = loja da URL?}
    C -->|sim| OK[passa]
    C -->|não| X[403 LojaNaoAutorizada]
    B -->|não: admin?| D[ConferirAdmin no banco]
    D -->|não é admin ativo| X
    D -->|admin ativo| E{método GET ou HEAD?}
    E -->|sim| OK
    E -->|não| F{rota é ADMIN_ALTERA?}
    F -->|sim| OK
    F -->|não| X
```

A sessão do lojista **não** vai ao banco (só ao Redis); só a do admin paga a consulta extra.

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
- IP do cliente (`_ip_cliente`, `auth.py:100`): por padrão `request.client.host`. Com `CONFIAR_PROXY=true`, usa primeiro o `X-Real-IP` (spec 027: o Caddy o **sobrescreve sempre** com o IP que a Cloudflare viu, via `header_up X-Real-IP {client_ip}`, então o cliente não consegue forjá-lo); sem ele (ou vazio), cai no **último** elemento do `X-Forwarded-For` (o que o proxy confiável acrescentou; os anteriores podem ser forjados) e, por fim, no IP da conexão. Só ligue atrás de proxy. Atrás da Cloudflare, sem o `X-Real-IP` todo visitante pareceria ter o IP da própria Cloudflare e o limite por IP bloquearia todo mundo junto.

### Trocar senha

`TrocarSenha` exige sessão válida, confere a senha atual (`senha_atual_incorreta`), exige nova com >= 10 caracteres (`senha_nova_curta`) e diferente da atual (`senha_nova_igual`). Grava com `senha_provisoria=false` e chama `encerrar_do_usuario(usuario_id, manter=token_atual)`: o aparelho que trocou continua logado, os outros caem. O frontend leva o usuário com `senha_provisoria = true` para `/conta/senha` (`frontend/src/lib/sessao/sessao.tsx:122`).

### Operação: criar loja e redefinir senha

| Script | Comando | Efeito | Saída/códigos |
|---|---|---|---|
| `criar_loja.py` | `cd backend && uv run python scripts/criar_loja.py --nome "Loja X" --email dono@loja.com [--senha-provisoria ...] [--database-url ...]` | Numa transação só: cria `lojas` + `usuarios` (`senha_provisoria=true`). Sem `--senha-provisoria`, gera 20 caracteres aleatórios (`secrets`, alfabeto sem 0/O/1/l/I) | Imprime loja, login e a senha **uma vez**, e avisa que a IA fica desligada até a liberação (a loja nasce `aguardando_onboarding`; liberar é `scripts/liberar_loja.py`, ver [onboarding.md](onboarding.md)). Exit 1 se o e-mail já existe (nada é criado); 2 para dados inválidos (senha < 10 ou nome vazio) |
| `redefinir_senha.py` | `cd backend && uv run python scripts/redefinir_senha.py --email dono@loja.com` | Nova senha provisória (`senha_provisoria=true`) e `encerrar_do_usuario` no Redis (usa `REDIS_URL` e `SESSAO_TTL_HORAS` do `.env`) | Imprime a senha uma vez. Exit 1 se o e-mail não existe |

Ambos usam o banco de `DATABASE_URL` (ou `--database-url`). O seed (`python -m app.infra.seed`) também cria o login `demo@atendimento.local` se `SEED_SENHA_DEMO` estiver definida ([nucleo-backend.md](nucleo-backend.md)).

### Operação: admin geral

Não existe tela para criar admin: é comando, na VPS, como o `liberar_loja.py`. O acesso às telas Lojas, "Qualidade da IA" ([qualidade-ia.md](qualidade-ia.md)) e "Eval da IA" ([curadoria-eval.md](curadoria-eval.md)) e às rotas `/admin/*` depende só de `usuarios.admin`.

| Comando (a partir de `backend/`) | Efeito |
|---|---|
| `uv run python scripts/admin.py --criar --email voce@empresa.com` | Cria o login de admin (sem loja) com senha provisória, impressa **uma única vez**; o primeiro acesso exige trocá-la |
| `uv run python scripts/admin.py --listar` | Lista os admins (e-mail e `ativo`/`desativado`) |
| `uv run python scripts/admin.py --desativar --email voce@empresa.com` | Desativa: perde o acesso na próxima requisição e as sessões abertas são encerradas |
| `uv run python scripts/admin.py --reativar --email voce@empresa.com` | Devolve o acesso |

`--email` é obrigatório com `--criar`, `--desativar` e `--reativar`. Saída 0 ok; 2 e-mail já cadastrado, e-mail que não é de admin (login de loja não se mexe por aqui) ou erro de uso. Usa `DATABASE_URL`/`--database-url` e o Redis das settings (para derrubar as sessões); commita só quando deu certo. Para o primeiro admin, rode `--criar` na VPS (o painel não cria admin).

## Integração com outros módulos (diagrama: quem chama quem)

```mermaid
graph LR
    FE["Frontend<br/>(login-form, sessao.tsx)"] -->|"/auth/*  (cookie, credentials: include)"| AuthR["http/auth.py"]
    FE -->|"/lojas/{id}/* + cookie"| Rotas["Routers de loja<br/>config, painel, metricas,<br/>followup, erp, importacao, whatsapp"]
    FE -->|"/admin/* (só admin)"| AdminR["http/admin.py<br/>http/admin_operacao.py<br/>http/qualidade.py<br/>http/eval_admin.py"]
    Rotas -->|"Depends(loja_autorizada / _admin_altera)"| Dep["infra/dependencias.py<br/>sessao_atual"]
    AdminR -->|"admin_autorizada"| Dep
    Dep --> Acesso["domain/acesso.py<br/>decidir_acesso_loja"]
    AuthR --> Casos["application/auth<br/>Entrar, TrocarSenha, ..."]
    Dep --> Sess["SessoesRedis"]
    Casos --> Sess
    Casos --> Lim["LimiteTentativasRedis"]
    Casos --> Hash["HasherSenhaArgon2"]
    Casos --> Usu["RepositorioUsuariosSql"]
    Usu --> PG[("Postgres: usuarios, lojas")]
    Sess --> RD[("Redis")]
    Lim --> RD
    Scripts["scripts/criar_loja.py<br/>scripts/redefinir_senha.py<br/>scripts/admin.py"] --> Casos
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
| `CONFIAR_PROXY` | `false` | Usa o `X-Real-IP` (e, sem ele, o último IP do `X-Forwarded-For`). **Ligar só atrás do Caddy** (produção) |
| `TURNSTILE_SECRET` | vazio (desligado) | Segredo do Turnstile (Cloudflare) conferido no servidor a cada login. Vazio: o login não verifica (dev e testes). **Só ligar depois de o painel publicado ter `NEXT_PUBLIC_TURNSTILE_SITE_KEY`**, senão todo login dá 400 (ordem em [../deploy-vps.md](../deploy-vps.md), seção 8) |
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
| `backend/tests/unit/adapters/test_auth_api.py` | API de auth com ASGI e memória: cookie (`Secure` opcional), 401 igual, logout idempotente, troca de senha (400 com motivo), 429 + `Retry-After`, limite por IP, `X-Forwarded-For` ignorado/usado, `turnstile_token` repassado ao verificador e 400 `verificacao_humana` |
| `backend/tests/unit/adapters/test_turnstile.py`, `backend/tests/unit/application/auth/test_entrar_verificacao.py`, `backend/tests/unit/test_ip_cliente.py`, `backend/tests/unit/test_dependencias_turnstile.py` | Adaptador do Turnstile com transporte HTTP simulado (aprovado, recusado, indisponível), a ordem no `Entrar` (limite, depois verificação, depois senha; recusa conta falha, indisponível libera), `X-Real-IP` antes do `X-Forwarded-For` e a dependência que só cria o verificador com segredo |
| `backend/tests/unit/adapters/test_loja_autorizada.py`, `backend/tests/unit/domain/test_acesso.py` | `loja_autorizada`/`loja_autorizada_admin_altera` isoladas e a regra pura `decidir_acesso_loja` |
| `backend/tests/unit/application/auth/test_admin.py`, `backend/tests/unit/scripts/test_admin.py`, `backend/tests/integration/test_admin_sql.py` | `ConferirAdmin`/`GerirAdmins` em memória, o comando `admin.py` e o repositório SQL (`criar_admin`, `listar_admins`, `definir_ativo`) |
| `backend/tests/integration/test_migration_0017.py`, `backend/tests/integration/test_acesso_admin_loja.py` | Migration 0017 (upgrade/downgrade, CHECK, login de loja com `equipe` antiga barrado) e o acesso do admin às rotas de loja com Postgres/Redis reais |
| `backend/tests/unit/test_rotas_admin.py` | **Varredura do admin**: toda rota `/admin/*` do OpenAPI responde 401 sem cookie e 403 a login de loja (inclusive com `equipe` antiga) e a admin desativado |
| `backend/tests/unit/test_rotas_protegidas.py` | **Varredura**: lê o OpenAPI, e para **toda** rota com `{loja_id}` (sem exceção desde o M17) exige 401 sem cookie e 403 com sessão de outra loja; com sessão de admin, todo GET passa da autorização e toda escrita fora da lista fechada `ESCRITAS_DO_ADMIN` (30 rotas; `PUT /lojas/{loja_id}/ia` entrou na spec 044) responde 403 (`ESCRITAS_SO_DA_LOJA` tem as 9 que ficam só da loja, entre elas, desde a spec 033, apontar, editar e retirar um erro da IA ([apontamentos.md](apontamentos.md)): rota nova de escrita nasce **fechada** para o admin); confirma rotas públicas e que `POST /lojas` não existe; marcado `autenticacao_real` (desliga a fixture autouse que libera `loja_autorizada`) |
| `backend/tests/integration/test_auth_api.py`, `test_usuarios_sql.py` | API e repositório com Postgres/Redis reais |
| `backend/tests/integration/test_sessoes_redis.py`, `test_limite_tentativas_redis.py` | Sessões (inclusive `loja_id` nulo do admin) e limite no Redis real |
| `backend/tests/integration/test_contas_scripts.py` | `criar_loja` e `redefinir_senha` de ponta a ponta |
| `backend/tests/unit/test_cors_credenciais.py` | CORS com credenciais |

## Pegadinhas e dívidas técnicas

- **Esta varredura só cobre caminhos com `{loja_id}`.** Uma rota nova fora de `/lojas/{loja_id}` (ex.: `/midias`, `/modelos`) não é verificada: quem a cria precisa pensar na autenticação sozinho. Rotas intencionalmente públicas estão listadas em `test_rotas_publicas_continuam_abertas`.
- **O cookie só é validado no Redis, não no banco.** `sessao_atual` não confere `usuarios.ativo` a cada requisição (só `GET /auth/eu`/`QuemSouEu` e `TrocarSenha` conferem). Desativar um **lojista** (`ativo=false`) **não** derruba a sessão aberta; não há script para isso, só SQL manual (e `redefinir_senha.py` derruba sessões). Para o **admin** o problema não existe: `admin_autorizada` e a autorização de loja conferem o banco, e `admin.py --desativar` ainda encerra as sessões.
- **Limite de tentativas não é atômico** (checa e só depois incrementa): requisições paralelas podem passar do máximo por uma pequena margem. E o contador do IP **não** é limpo em login bem-sucedido (só o do e-mail); lojas atrás de um mesmo IP (NAT) dividem o limite de 20 falhas.
- **`registrar_falha` não é totalmente atômica**: `INCR`+`TTL` numa transação, depois `EXPIRE` separado; se o processo cair no meio, a chave fica sem TTL até a próxima falha (que corrige). Janela é **fixa**, não deslizante.
- **A chave de limite contém o e-mail em claro** (`login_falhas:email:<email>`) no Redis (dado pessoal em chave); também vale para e-mails inexistentes (não vaza no HTTP, mas entra no Redis).
- **`CONFIAR_PROXY=true` sem proxy na frente permite forjar o IP** (o cliente controlaria o último elemento do `X-Forwarded-For`) e fugir do limite por IP. Em produção o Caddy está na frente; em dev, deixe `false`.
- **O backend não impõe a troca da senha provisória** (vale também para a senha do admin criada por `admin.py`). `senha_provisoria` é só uma informação em `/auth/eu`; quem força a ida a `/conta/senha` é o frontend. Um cliente de API pode usar a provisória indefinidamente.
- **`COOKIE_SECURE` vem `false` por padrão** (e nenhum arquivo de `infra/prod` o define: o valor vem do `.env` do servidor, ver `docs/deploy-vps.md`). Esquecer de ligar em produção deixa o cookie trafegar em HTTP.
- **SSE e TTL deslizante.** O stream de eventos autentica só ao abrir; uma conexão longa não renova a sessão (renovação acontece nas requisições REST) nem é derrubada ao expirar/encerrar a sessão.
- **`Entrar._hashes_falsos`** é um cache de classe, por tipo de hasher, do hash usado para igualar o tempo de e-mails inexistentes. Se alguém trocar os parâmetros do argon2, o hash falso só muda ao reiniciar o processo (sem efeito prático, mas é estado global).
- **Sem papéis**: qualquer usuário da loja pode tudo (inclusive ver a chave Pix, resetar conversas, mudar regras de preço). `usuarios.loja_id` sem unicidade permite mais de um, mas os scripts só criam o dono.
- **`redefinir_senha.py` precisa alcançar o Redis** de produção (mesmo `REDIS_URL` da API); se rodar com Redis diferente, a senha muda mas as sessões antigas continuam vivas.
- **O admin é uma coluna do login, sem papéis nem auditoria (decisão do dono).** Ele lê os dados de **todas** as lojas, inclusive conversas de clientes, e altera configuração, perfil, estoque e simulador de qualquer loja; nada registra o que ele fez (só quem marcou "não é erro"). A varredura `test_rotas_admin.py` só cobre caminhos `/admin/*`: uma rota do admin criada fora desse prefixo não é verificada.
- **`admin_autorizada` e a sessão sem loja conferem o banco a cada chamada** (uma consulta extra por requisição), ao contrário da sessão do lojista, que só olha o Redis. É de propósito: desativar vale na hora. No frontend, o 403 da API é tratado como sessão inválida pelo cliente (`lib/api/cliente.ts` avisa o handler em 401 e 403), então as telas do admin nem chamam a API para quem não é admin (`useSessao().admin`).
- **O parâmetro do caminho das rotas de operação é `{id}`, não `{loja_id}`** (`/admin/lojas/{id}/...`): a varredura trata todo `{loja_id}` como rota de lojista. Renomear para `{loja_id}` faria a varredura exigir `loja_autorizada` em rotas que são do admin.
- **A coluna `usuarios.equipe` ficou no banco sem uso** (e mapeada em `UsuarioRow`): migration só aditiva, por causa do rollback do CD (o código antigo a lê e usa join interno, então um admin só não entra após o rollback; sessão de admin aberta dá 401). Dívida: remover depois que nenhum release antigo precisar dela. Um login de loja que tinha `equipe=true` perdeu o acesso à "Qualidade da IA" (agora só `admin` vale); o dono precisa de um login `admin` novo.
- **A sessão do admin guarda `loja_id = null`**; qualquer código que leia `SessaoAtual.loja_id` precisa tratar o `None` (o tipo é `UUID | None`). A "loja escolhida" do admin é só do painel (`localStorage`, `admin.loja`): o servidor sempre confere pela URL.
- **Admin enviando perfil de atendimento vale na hora e grava o admin como autor** (spec 045): `perfil_atendimento` aceita escrita do admin (`loja_autorizada_admin_altera`); o envio exige o aceite e `perfis_atendimento.enviado_por` é o usuário admin (não o dono). Não há mais teste pago nem limite por dia.
- **O Turnstile libera o login quando a Cloudflare falha (decisão do dono, spec 027).** `ResultadoVerificacao.INDISPONIVEL` (timeout de 5 s, erro de rede, HTTP 5xx, `internal-error`) só grava `turnstile_indisponivel` no log e segue para a senha, protegida apenas pelo limite de tentativas. Quem quiser endurecer troca esse ramo em `Entrar._verificar_humano`.
- **Ligar `TURNSTILE_SECRET` antes de o painel ter a chave pública derruba todo login.** O servidor passa a exigir o token e o painel antigo não o envia (400 `verificacao_humana` em tudo). Por isso a ordem é primeiro o build do painel com `NEXT_PUBLIC_TURNSTILE_SITE_KEY` (variável do ambiente `producao`), depois o segredo no `.env` e `systemctl restart atendimento-api`. Desfazer: `TURNSTILE_SECRET=` vazio.
- **Token recusado conta falha do e-mail e do IP.** Quem manda tentativas sem token (um robô) esgota o limite de 20 do próprio IP, mas também soma falhas no e-mail alvo (5 bloqueiam o e-mail por 15 min); é o mesmo efeito de errar a senha, só que mais barato para o atacante.
- **O 400 do Turnstile foge do padrão `{"erros": [...]}`** (vem `{"detail": "verificacao_humana"}`): `erros.py` o escreve à mão e o painel confere esse texto (`falhouVerificacao` em `login-form.tsx`). Mudar o corpo exige mudar os dois lados.
- **`X-Real-IP` só é confiável porque o Caddy o sobrescreve.** `header_up X-Real-IP {client_ip}` roda em toda requisição `/api/*`; se a API ficar alcançável sem o Caddy (porta 8000 exposta) com `CONFIAR_PROXY=true`, o cliente forja o IP e foge do limite por IP. A API escuta só em `127.0.0.1` e o `ufw` fecha o resto; não afrouxe isso.
- **O `TurnstileCloudflare` é criado a cada requisição de login** (`get_verificador_humano`) e abre um `httpx.AsyncClient` por chamada, sem reaproveitar conexão: aceitável pelo volume de logins, mas não serve de modelo para caminho quente.

## Specs relacionadas

- [003-onboarding-guiado](../specs/003-onboarding-guiado/prd.md) — `situacao_agente` na identidade (`GET /auth/eu`), loja nova com a IA desligada e redirecionamento ao onboarding após a troca de senha (#148, #151) ([tech-spec](../specs/003-onboarding-guiado/tech-spec.md)).
- [004-simulador-depuracao](../specs/004-simulador-depuracao/prd.md) — fim da única exceção pública (`/webchat/{loja_id}/...`): o chat do Simulador passa a exigir `loja_autorizada`; o parâmetro do cookie em `sessao_atual` virou `token` (#159) ([tech-spec](../specs/004-simulador-depuracao/tech-spec.md)).
- [013-raio-x-producao](../specs/013-raio-x-producao/prd.md) — `usuarios.equipe`, `equipe_autorizada`, `GET /equipe/lojas`, `equipe` em `GET /auth/eu` e o comando `scripts/equipe.py` (#274) ([tech-spec](../specs/013-raio-x-producao/tech-spec.md)).
- [014-admin-geral](../specs/014-admin-geral/prd.md) — `usuarios.admin` e `loja_id` nulo (migration 0017), `admin_autorizada`, `loja_autorizada_admin_altera`, `domain/acesso.py`, rotas `/admin/*`, `scripts/admin.py` no lugar de `equipe.py`, `admin` em `GET /auth/eu` (#285, #286, #287) ([tech-spec](../specs/014-admin-geral/tech-spec.md)).
- [027-cloudflare-protecao-backup](../specs/027-cloudflare-protecao-backup/prd.md) — Turnstile no login: porta `VerificadorHumano`, `TurnstileCloudflare`, `TURNSTILE_SECRET`, 400 `verificacao_humana`, `X-Real-IP` no `_ip_cliente` (#437) ([tech-spec](../specs/027-cloudflare-protecao-backup/tech-spec.md)).
- [036-curadoria-eval](../specs/036-curadoria-eval/prd.md): o router `/admin/eval` (`eval_admin.py`) também usa `admin_autorizada`; a tela `/eval` é só do admin ([curadoria-eval.md](curadoria-eval.md)).
- [044-ia-liga-desliga](../specs/044-ia-liga-desliga/prd.md) — o router `ia_loja` usa `loja_autorizada_admin_altera` e `PUT /lojas/{loja_id}/ia` entra em `ESCRITAS_DO_ADMIN`; `GET /admin/lojas` ganha `ia_pausada` ([tech-spec](../specs/044-ia-liga-desliga/tech-spec.md)).
- [045-perfil-sem-teste](../specs/045-perfil-sem-teste/prd.md) — `perfil_em_uso` no lugar de `perfil_em_analise` em `GET /admin/lojas`; o admin que envia perfil grava `enviado_por` ([tech-spec](../specs/045-perfil-sem-teste/tech-spec.md)).
