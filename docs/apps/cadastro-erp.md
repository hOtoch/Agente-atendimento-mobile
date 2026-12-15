# Cadastro do ERP do jeito de cada loja

> Código: `backend/app/domain/{cadastro_erp,cadastro_erp_traducao,cadastro_erp_validacao}.py`, `backend/app/application/{cadastro_erp,cadastro_erp_portas,cadastro_erp_memoria,sugerir_cadastro}.py`, `backend/app/adapters/outbound/db/cadastro_erp.py`, `backend/app/adapters/outbound/llm/sugeridor_cadastro.py` (também em [agente.md](agente.md), pela pasta `llm/`), `backend/app/infra/{cadastro_erp,sugestao_cadastro}.py`, `backend/migrations/versions/0029_cadastro_erp.py`, `backend/scripts/cadastro_erp.py`. O lado do Mercado Phone (`mapear.py`, `fonte.py`, `conferencia.py`) e a sincronização (`estoque_erp.py`) ficam em [estoque-erp.md](estoque-erp.md).

## Visão geral (para quem não é técnico)

Cada loja cadastra os produtos no ERP do seu jeito. Uma loja chama o tipo de "CELULAR", outra de "ANDROID" e "IOS". Uma escreve "DISPONÍVEL PARA VENDA", outra só "DISPONÍVEL." (com ponto). Uma põe a capacidade em um campo, outra no meio do nome ("MOTOROLA G6 PLUS 64GB SEMINOVO - IMEI 35..."). Até aqui o sistema só entendia **um** jeito (o da loja demo): o que não batia era **descartado em silêncio**. No caso real da Laviola (2026-12-15) foram **1013 itens descartados**, o estoque ficou vazio e ninguém soube por quê.

Agora o sistema **aprende o jeito de cada loja**, com uma regra de ouro: **na dúvida, pergunta; nunca descarta nem inventa**.

1. A cada sincronização, cada item do ERP é traduzido pelas **regras da loja**. O resultado é um de três: **aparelho** (entra no estoque), **pendente** (o sistema não tem certeza; fica numa fila esperando alguém da loja confirmar) ou **descarte** (acessório, sem quantidade, sem preço, indisponível: não há o que perguntar).
2. Para cada pendente, um job do worker pede a uma **IA barata uma sugestão** (modelo, marca, capacidade, estado, cor). A sugestão é só uma ajuda: o código confere campo a campo, ela nunca mexe em preço, quantidade ou disponibilidade, e **nada vira regra sem a confirmação de uma pessoa**.
3. Quem confirma ensina o sistema. Confirmar "MOTO G6 PLUS" uma vez vale para o mesmo modelo com outro IMEI, outra cor ou outra capacidade. Classificar o tipo "ANDROID" como celular resolve de uma vez todos os pendentes que dependiam dele.
4. Alertas calculados em código avisam quando algo está torto: **nada importado**, **queda de mais da metade** em relação à última leitura boa, **pendentes esperando há mais de 1 dia**.

Analogia: é um **funcionário novo no balcão** que recebe a lista de produtos da loja. O que ele reconhece, já põe na vitrine. O que parece celular mas está escrito de um jeito estranho, ele separa numa caixa de "dúvidas" com um post-it (a sugestão da IA). O dono olha a caixa, diz "isso é um Moto G6 Plus 64 GB seminovo" e o funcionário nunca mais pergunta por aquele modelo.

**Nesta spec (042) só existe o servidor e o comando da equipe.** Não há rota HTTP nem tela: a equipe configura as regras e resolve a fila pelo terminal (`scripts/cadastro_erp.py`, na VPS). As telas do painel (regras, fila, correção de importados, alertas) são a **spec seguinte** (mesmo PRD).

O agente de conversa **não muda**: ele continua lendo o `estoque_local`. Um pendente nunca chega a ele.

## Responsabilidades

| Responsabilidade | Onde |
|---|---|
| Tipos do cadastro (item neutro de ERP, regras da loja, resultados, decisões, sugestão, alertas, vistos) | `domain/cadastro_erp.py` |
| Decidir aparelho, pendente ou descarte (`traduzir`) e transformar uma decisão da loja em regra (`aplicar_decisao`), mais os extratores (estado, capacidade, marca, chave do modelo) | `domain/cadastro_erp_traducao.py` |
| Validar a sugestão da IA, o teto diário e os alertas | `domain/cadastro_erp_validacao.py` |
| Portas `RepositorioCadastroErp` e `SugeridorCadastro` | `application/cadastro_erp_portas.py` |
| Casos de uso: classificar tipo/disponibilidade, confirmar/ignorar pendente, corrigir importado, consultar | `application/cadastro_erp.py` |
| Sugerir os pendentes com teto diário por loja | `application/sugerir_cadastro.py` |
| Repositório em memória (testes) e SQL (jsonb) | `application/cadastro_erp_memoria.py`, `adapters/outbound/db/cadastro_erp.py` |
| Sugeridor por LLM (uma ferramenta de saída estruturada) | `adapters/outbound/llm/sugeridor_cadastro.py` |
| Montagem do cron e do comando | `infra/sugestao_cadastro.py`, `infra/cadastro_erp.py` |
| Comando da equipe | `scripts/cadastro_erp.py` |
| Traduzir o item cru do Mercado Phone em `ItemCadastro`, aplicar as regras na sincronização e na conferência ao vivo | `adapters/outbound/mercadophone/{mapear,fonte,conferencia}.py` (ver [estoque-erp.md](estoque-erp.md)) |

## Arquivos (arquivo → papel)

Caminhos a partir de `backend/app/` (exceto o script e a migration).

| Arquivo | Papel |
|---|---|
| `domain/cadastro_erp.py` | Só tipos e o padrão. `ItemCadastro` (item de ERP sem nome de campo do Mercado Phone), `RegrasCadastroErp` (`tipos_celular`, `tipos_fora`, `disponiveis`, `indisponiveis`, `estados`, `capacidades`, `modelos`, `correcoes`, `ignorados`; textos sempre normalizados) com `padrao()`, `ModeloDaLoja`, `CorrecaoItem`, `AparelhoTraduzido`, `Pendente`, `Descartado`, `Traducao`, as decisões (`Confirmar`, `NaoECelular`, `VoltarParaFila`, `ClassificarTipo`, `ClassificarDisponibilidade`, `Corrigir`), `SugestaoCadastro`, `StatusSugestao`, `MotivoPendencia`, `AlertaErp`, `TextoVisto`, `VistosErp`, `PendenteGuardado` |
| `domain/cadastro_erp_traducao.py` | `traduzir(item, regras)`, `aplicar_decisao(regras, decisao, item)`, `assinatura(item)`, `chave_modelo`, `marca_do_nome`, `modelo_limpo`, `parece_celular`, `capacidade_da_descricao`, `estado_da_descricao`, `normalizar_texto`, `MARCAS_CELULAR` |
| `domain/cadastro_erp_validacao.py` | `validar_sugestao(bruta, marcas)`, `pode_sugerir(feitas_hoje, teto)`, `caiu_mais_da_metade(importados, ultimo_bom)`, `avaliar_alertas(...)`, `CAPACIDADES_CONHECIDAS` |
| `application/cadastro_erp_portas.py` | `RepositorioCadastroErp` e `SugeridorCadastro` (`Protocol`) |
| `application/cadastro_erp.py` | `ClassificarCadastro`, `ResolverPendente`, `CorrigirItemImportado`, `ConsultarCadastro`, `CasosCadastroErp` (pacote montado), `ResultadoCadastro`, `ResumoCadastro`, erros `PendenteJaResolvido`, `ConfirmacaoIncompleta`, `ItemNaoImportado`, `LojaSemConexaoErp`; `_retraduzir_fila` (traduz a fila guardada de novo com as regras novas) |
| `application/sugerir_cadastro.py` | `SugerirPendentes.executar(limite=50)`; `LIMITE_POR_RODADA = 50` |
| `application/cadastro_erp_memoria.py` | `RepositorioCadastroErpEmMemoria`: mesma suíte de contrato do SQL |
| `adapters/outbound/db/cadastro_erp.py` | `RepositorioCadastroErpSql`; serialização jsonb em funções puras (`regras_para_json`/`regras_de_json`, `item_para_json`/`item_de_json`, `vistos_*`, `sugestao_*`, `correcao_*`) |
| `adapters/outbound/llm/sugeridor_cadastro.py` | `SugeridorCadastroLLM`: ferramenta `registrar_sugestao`, cai no JSON do texto se não houver chamada, remove IMEI e números de 8+ dígitos do que envia, `max_tokens=200` |
| `infra/sugestao_cadastro.py` | `criar_sugestao_cadastro_erp(factory, settings=...)`: o `sugerir()` do cron (sessão nova por rodada, rollback em erro) |
| `infra/cadastro_erp.py` | `montar_casos_cadastro_erp(session, relogio=None)`: casos de uso sobre uma sessão (usado pelo comando; a spec das telas montará nas rotas) |
| `infra/llm.py` | `criar_llm_cadastro(settings)`: o mesmo provedor da conversa, com `CADASTRO_ERP_MODELO` no lugar do modelo |
| `migrations/versions/0029_cadastro_erp.py` | Cria `cadastro_erp_regras` e `cadastro_erp_pendentes`; `conexao_erp` ganha `ultimo_bom_importados` e `ultimo_bom_em` |
| `scripts/cadastro_erp.py` | Comando da equipe (seção "O comando da equipe") |

## Entidades e dados

Colunas, índices e FKs em [../database.md](../database.md) (seção 3.26).

| Tabela | O que guarda | Quem escreve |
|---|---|---|
| `cadastro_erp_regras` | Uma linha por loja: as regras (jsonb), o que a última leitura viu (`vistos`, `vistos_em`) e o contador diário da IA (`sugestoes_dia`, `sugestoes_qtd`). **Sem linha = regras padrão** | `SincronizarEstoqueErp` (vistos), os casos de uso (regras), o job de sugestão (contador) |
| `cadastro_erp_pendentes` | A fila: o item cru (jsonb), os motivos, o que já estava certo (`parcial`), a assinatura, a sugestão da IA e o status dela | `registrar_leitura` (a cada sincronização), `gravar_sugestao`, `remover_pendente` |
| `conexao_erp` | `ultimo_bom_importados` e `ultimo_bom_em`: quantos aparelhos a última sincronização **com status ok** importou (base do alerta de queda) | `registrar_sincronizacao` |

**Regras padrão** (`RegrasCadastroErp.padrao()`): tipo `celular` é celular e a disponibilidade `disponivel para venda` é "à venda"; todo o resto vazio. Reproduz o comportamento de antes, então a loja demo continua igual.

**Assinatura do item** (`assinatura(item)`, sha256): resume os campos que a tradução lê (tipo, flags, disponibilidade, textos de modelo/descrição, marca, estado, capacidade, cor, `tem_imei`). **Não inclui preço, quantidade nem bateria**: a variação diária de preço não pode invalidar correções nem sugestões. Se o item mudar no ERP, a assinatura muda e a **sugestão e a correção por item deixam de valer** (as regras gerais continuam).

## Como o sistema decide (`traduzir`)

Ordem de decisão; **o primeiro que casar vale**.

```mermaid
graph TD
    A["ItemCadastro"] --> B{"erp_produto_id em ignorados?"}
    B -- sim --> D1["Descarte nao_e_celular"]
    B -- nao --> C{"acessorio, peca ou servico?"}
    C -- sim --> D1
    C -- nao --> T{"tipo normalizado"}
    T -- "em tipos_celular" --> Q
    T -- "vazio ou em tipos_fora" --> D1
    T -- "desconhecido e parece celular" --> M1["motivo tipo_nao_classificado"] --> Q
    T -- "desconhecido e nao parece" --> D1
    Q{"quantidade <= 0?"} -- sim --> D2["Descarte sem_quantidade"]
    Q -- nao --> P{"preco ausente ou <= R$ 0,01?"}
    P -- sim --> D3["Descarte sem_preco"]
    P -- nao --> V{"disponibilidade"}
    V -- "em disponiveis" --> R
    V -- "vazia ou em indisponiveis" --> D4["Descarte indisponivel"]
    V -- "desconhecida" --> M2["motivo disponibilidade_nao_classificada"] --> R
    R["Modelo, marca, capacidade, estado (cor nunca barra)"] --> F{"algum motivo?"}
    F -- sim --> PEN["Pendente(motivos, parcial, assinatura)"]
    F -- nao --> OK["AparelhoTraduzido"]
```

Detalhes (`domain/cadastro_erp_traducao.py`):

- **"Parece celular"** (`parece_celular`): `tem_imei`, ou marca de celular conhecida no nome (`MARCAS_CELULAR`: motorola/moto, samsung/galaxy, xiaomi/redmi/poco, apple/iphone, lg, realme, asus, nokia, oppo, vivo, infinix, tecno, honor, huawei), ou iPhone conhecido; a palavra de acessório (lista `ACESSORIOS` do `parser_sku`) barra os sinais por nome, mas **IMEI basta**.
- **Modelo e marca**: correção do item → `modelos[chave_modelo(texto)]` (já confirmado) → o que o ERP trouxe. O ERP é **certo** quando o iPhone é conhecido ou quando há marca e o texto é **limpo** (`modelo_limpo`: sem IMEI, número de 8+ dígitos, capacidade, palavra de estado, RAM/ROM). Senão `modelo_incerto`; sem marca nenhuma (nem `marca_do_nome`), `marca_incerta`.
- **Capacidade**: correção → `gbDescricao` válido → `capacidades[gbId]` aprendido → `capacidade_da_descricao` → `capacidade_incerta`. Na descrição só vale quando há **um** armazenamento `\d+ ?(GB|TB)` sem ambiguidade (valor colado a "RAM" é ignorado; "ROM" confirma; zero ou dois valores distintos → incerto).
- **Estado**: correção → `estadoProdutoDescricao` (lacrado/novo → novo; seminovo/"semi novo" → seminovo) → `estados[estadoId]` aprendido → `estado_da_descricao` ("Estado: X" ou uma única palavra de estado) → `estado_incerto`.
- **Cor**: correção → `corDescricao` → cor da descrição → "não informada". **Nunca gera pendência.**
- **`chave_modelo(texto)`** normaliza e tira IMEI, números de 8+ dígitos, capacidades, RAM/ROM, palavras de estado e cores, mantendo o resto na ordem: "MOTOROLA G6 PLUS 64GB SEMINOVO - IMEI 35…" vira `motorola g6 plus`. "MOTO G6" e "MOTO G6 PLUS" continuam **diferentes**.
- **`aplicar_decisao`** (puro, devolve regras novas): `Confirmar` grava `modelos[chave]`, aprende `estados[estadoId]`/`capacidades[gbId]` quando o ERP só manda o id, e grava `correcoes[id]` com a assinatura; `NaoECelular`/`VoltarParaFila` mexem em `ignorados`; `ClassificarTipo`/`ClassificarDisponibilidade` põem o texto no conjunto certo e tiram do oposto; `Corrigir` grava a correção do item e, se vier modelo e marca, atualiza `modelos[chave]` (vale a decisão mais recente para os próximos).

**Mudança de comportamento com as regras padrão** (a loja demo): antes, disponibilidade diferente de "Disponível para venda" e estado ou capacidade não resolvidos eram **descarte**; agora disponibilidade desconhecida, estado e capacidade incertos viram **pendente** (a loja confirma e o item entra). Também entram itens que a **descrição** resolve sem ambiguidade. O que já entrava continua idêntico: com estado e capacidade em campo próprio do ERP e a marca resolvida (pelo `marcaId` ou, sem ele, pelo prefixo IPHONE, como no mapeamento antigo), o texto do modelo vale como antes, mesmo trazendo capacidade ou estado no nome (testes de equivalência em `test_para_loja_regras.py`). Só cadastro sem esses campos (ex.: Laviola) exige nome limpo.

## Fluxos principais

### 1. Sincronização com as regras da loja

```mermaid
sequenceDiagram
    participant UC as SincronizarEstoqueErp
    participant CD as RepositorioCadastroErp
    participant INV as InventarioMercadoPhone
    participant DOM as traduzir (dominio)
    participant ES as estoque_local
    participant CN as conexao_erp

    UC->>CD: obter_regras(loja)  (sem linha: padrao)
    UC->>INV: para_loja(filtro, regras)
    loop cada item da loja
        INV->>DOM: item_cadastro + traduzir
        DOM-->>INV: aparelho / pendente / descarte
        INV->>INV: conta tipos e disponibilidades (vistos)
    end
    INV-->>UC: LeituraErp(linhas, pendentes, vistos, descartes)
    UC->>CD: registrar_leitura(pendentes, vistos)
    alt importou ao menos um aparelho
        UC->>ES: substituir(loja, linhas)
        UC->>CN: status ok + relatorio (pendentes, queda_forte)
    else leitura rejeitada (zero importados)
        UC->>CN: status erro, estoque anterior mantido
        Note over CD: fila e vistos atualizam MESMO assim
    end
```

- **Fila e vistos são gravados também quando a leitura é rejeitada** (zero importados). É o caso da Laviola antes das regras: o estoque fica como estava, mas a loja precisa ver os tipos e disponibilidades do ERP para poder classificar.
- `registrar_leitura` **substitui a fila**: o mesmo `erp_produto_id` com a **mesma assinatura** mantém `criado_em` e a sugestão; assinatura diferente zera a sugestão (mantém `criado_em`); quem não veio sai da fila.
- **Vistos** (`VistosErp`): para cada tipo e cada texto de disponibilidade, `TextoVisto(texto, quantidade, parecem_celular, exemplos)`; até 3 exemplos por texto, **sem IMEI** (números de 8+ dígitos removidos). Contam só itens da loja pelo filtro.
- **Relatório** (`conexao_erp.ultimo_relatorio`) ganha `pendentes`, `pendentes_por_motivo` (um item com dois motivos conta nos dois) e `queda_forte` (`caiu_mais_da_metade(importados, ultimo_bom_importados)`). Campos antigos iguais.

### 2. Conferência ao vivo

A conferência (antes de montar a proposta) traduz o item **com as regras da loja**, lidas numa sessão curta a cada uso (`RegrasCadastroPorFabrica`, `infra/mercadophone.py`). **Só some do estoque** o que o ERP diz estar `indisponivel` ou `sem_quantidade`. Pendente, `sem_preco` ou outro descarte viram "não conferido": o dado local continua valendo. Pendente nunca vira "vendido".

### 3. Sugestão da IA (job do worker)

```mermaid
sequenceDiagram
    participant W as Cron sugerir_cadastro_erp (5 em 5 min)
    participant UC as SugerirPendentes
    participant R as RepositorioCadastroErp
    participant L as SugeridorCadastroLLM
    participant D as validar_sugestao

    W->>UC: executar(limite=50)
    UC->>R: pendentes_para_sugerir(50)  (sem sugestao, ERRO ou TETO; mais antigos primeiro)
    loop cada pendente
        UC->>R: sugestoes_no_dia(loja, hoje em Brasilia)
        alt atingiu o teto
            UC->>R: gravar_sugestao(TETO) sem chamar a IA
        else
            UC->>L: sugerir(item, marcas)
            alt ErroLLM
                UC->>R: gravar_sugestao(ERRO)  (tenta de novo na proxima rodada)
            else
                L-->>UC: sugestao crua ou None
                UC->>D: validar_sugestao(bruta, marcas)
                UC->>R: gravar_sugestao(SUGERIDA ou INVALIDA)
            end
        end
        UC->>UC: commit por item
    end
```

- **Validação** (`validar_sugestao`): modelo vazio, com mais de 80 caracteres ou com número de 8+ dígitos → **inválida** (`None`, não repete); marca fora da lista (sem diferenciar caixa/acento) → `marca=None`; capacidade fora de 8, 16, 32, 64, 128, 256, 512, 1024, 2048 GB → `None` no campo; estado só `novo`/`seminovo`.
- **Teto** (`CADASTRO_ERP_TETO_DIARIO`, padrão 200 por loja por dia, dia de Brasília): só `SUGERIDA` e `INVALIDA` gastam; passou do teto, o pendente fica `TETO` e **tenta de novo quando o dia virar**. Confirmar à mão continua valendo.
- **Marcas enviadas à IA**: `NOMES_MARCAS_CELULAR` + a marca que o ERP trouxe no item.
- **Custo**: ~700 tokens de entrada e ~120 de saída por item; no Haiku 5.5 (US$ 0,10 e 0,50 por milhão) ≈ **US$ 0,00013 por item**; a Laviola inteira (~45 pendentes) fica abaixo de US$ 0,01 e o teto de 200 itens por dia por loja custa ≈ US$ 0,03. Testes usam `FakeLLM`; a chamada real só acontece em produção, como recurso do produto.
- **Texto do ERP indo para a IA**: a descrição pode ter texto estranho. Por isso a saída só vira **sugestão**, validada pelo código e confirmada por uma pessoa; IMEI e números longos não são enviados.

### 4. Resolver a fila (casos de uso)

Todos fecham a transação com o `commit` recebido (regras, fila e estoque entram juntos) e **traduzem a fila guardada de novo** com as regras novas (`_retraduzir_fila`): quem vira aparelho entra no estoque (`atualizar_linha`) e sai da fila; quem vira descarte sai da fila; o resto continua pendente.

| Caso de uso | O que faz | Erros |
|---|---|---|
| `ClassificarCadastro.executar(loja, ClassificarTipo \| ClassificarDisponibilidade)` | Salva a regra e re-traduz a fila inteira (resolve de uma vez todos que dependiam do tipo/texto) | — |
| `ResolverPendente.executar(loja, erp_id, Confirmar \| NaoECelular)` | `Confirmar`: re-traduz com a regra nova; se der aparelho, entra na hora. `NaoECelular`: tira da fila e ignora nas próximas leituras. Depois re-traduz os outros pendentes (a regra nova pode resolver vários) | `PendenteJaResolvido`; `ConfirmacaoIncompleta(motivos)` se ainda faltar dado (**nada é gravado**) |
| `CorrigirItemImportado.executar(loja, sku, CorrecaoItem)` | Corrige modelo, marca, capacidade, cor ou estado de um aparelho **já importado**; corrigir de novo não apaga o que já foi corrigido. **Preço e quantidade não são campos de `CorrecaoItem`**: vêm sempre do ERP | `ItemNaoImportado` (SKU sem `erp_produto_id`) |
| `ConsultarCadastro.executar(loja)` | `ResumoCadastro(regras, vistos, pendentes, alertas)`; alertas por `avaliar_alertas` com o último relatório e `pendente_mais_antigo` | `LojaSemConexaoErp` |

**Alertas** (`avaliar_alertas`): `nada_importado` se `importados` do último relatório é 0; `queda_forte` se o relatório marcou; `pendentes_antigos` se o pendente mais antigo tem **mais de 24 h**. Só o cálculo existe; a exibição no painel e na tela Lojas é da spec das telas.

### 5. O comando da equipe (`scripts/cadastro_erp.py`)

Roda na VPS, como o `liberar_loja.py`. **Não fala com o ERP**: só trabalha com o que a última sincronização guardou (espere o cron ou use o botão do painel para ler de novo).

```bash
cd backend
uv run python scripts/cadastro_erp.py --email dono@loja.com --ver
uv run python scripts/cadastro_erp.py --email dono@loja.com --tipo-celular ANDROID --tipo-celular IOS
uv run python scripts/cadastro_erp.py --email dono@loja.com --disponivel "DISPONIVEL." --indisponivel RESERVADO
uv run python scripts/cadastro_erp.py --email dono@loja.com --pendentes
uv run python scripts/cadastro_erp.py --email dono@loja.com --confirmar-sugestoes        # só lista
uv run python scripts/cadastro_erp.py --email dono@loja.com --confirmar-sugestoes --sim  # confirma
```

| Opção | Efeito |
|---|---|
| `--email` (obrigatório) | E-mail do dono; acha a loja |
| `--ver` | Regras da loja, tipos e disponibilidades **vistos** no ERP (contagem, quantos parecem celular, situação "celular"/"fora"/"NÃO CLASSIFICADO", exemplos), pendentes por motivo e alertas |
| `--tipo-celular TEXTO`, `--tipo-fora TEXTO`, `--disponivel TEXTO`, `--indisponivel TEXTO` | Repetíveis; ensinam um tipo ou um texto de disponibilidade e resolvem toda a fila que dependia dele |
| `--pendentes` | A fila, com a sugestão da IA e a situação dela (sugerida, inválida, erro, teto) |
| `--confirmar ERP_ID` | Repetível. Aceita a sugestão da IA como está; **recusa** se faltar campo (modelo, marca, capacidade ou estado; o que já estava certo no item completa a sugestão) |
| `--confirmar-sugestoes [--sim]` | Confirma todas as sugestões completas, mostrando cada uma antes. Sem `--sim` só lista e não altera nada. Pula quem precisa classificar tipo/disponibilidade antes |
| `--nao-celular ERP_ID` | Repetível. Tira o item da fila e o ignora nas próximas leituras |
| `--database-url` | Banco alternativo (padrão: `DATABASE_URL` das settings) |

Ordem de execução: classificações, `--nao-celular`, `--confirmar`, `--confirmar-sugestoes`, e só depois as listagens (`--pendentes`, `--ver`); cada ação fecha a própria transação. Saída **0** ok; **2** uso errado (nenhuma ação, `--sim` sem `--confirmar-sugestoes`), e-mail sem loja, loja sem conexão com o ERP ou item que não dá para resolver. **Não há opção para corrigir um aparelho já importado** (o caso de uso `CorrigirItemImportado` existe, mas só terá consumidor na spec das telas).

## Integração com outros módulos

```mermaid
graph LR
    subgraph Entradas
        WK1["Cron sincronizar_estoque_erp"]
        WK2["Cron sugerir_cadastro_erp"]
        CLI["scripts/cadastro_erp.py"]
        AG["Agente (conferencia ao vivo)"]
    end
    subgraph Cadastro["Cadastro do ERP"]
        TR["traduzir / aplicar_decisao (dominio)"]
        CU["Casos de uso (classificar, confirmar, corrigir, consultar)"]
        SP["SugerirPendentes"]
    end
    WK1 --> SY["SincronizarEstoqueErp"]
    SY --> MP["InventarioMercadoPhone.para_loja"]
    MP --> TR
    AG --> CF["ConferenciaItemMercadoPhone"]
    CF --> TR
    CLI --> CU
    CU --> TR
    WK2 --> SP
    SP --> LLM["SugeridorCadastroLLM (modelo barato)"]
    SY --> DB[("cadastro_erp_regras, cadastro_erp_pendentes, estoque_local, conexao_erp")]
    CU --> DB
    SP --> DB
```

| Quem | Usa deste módulo | Onde |
|---|---|---|
| [estoque-erp.md](estoque-erp.md) | `RepositorioCadastroErp` na sincronização (regras, fila, vistos, queda forte); `traduzir` no adaptador do Mercado Phone e na conferência | `application/estoque_erp.py`, `adapters/outbound/mercadophone/` |
| [dominio.md](dominio.md) | Os três arquivos `cadastro_erp*` do domínio; reaproveita `parser_sku` (`ACESSORIOS`, `CORES_RE`, agora públicos) e `oferta.MotivoDescarte` | `domain/` |
| [agente.md](agente.md) | `LLMPort` (o sugeridor é um cliente dele) e `criar_llm` | `infra/llm.py` |
| [nucleo-backend.md](nucleo-backend.md) | Cron no `WorkerSettings`, settings, modelos, migration 0029 | `infra/worker.py`, `infra/settings.py` |
| [onboarding.md](onboarding.md) | `SituacaoLojas.por_email` (o comando acha a loja pelo e-mail) | `infra/cadastro_erp.py` |

## Configuração

| Variável (`infra/settings.py`) | Padrão | Efeito |
|---|---|---|
| `CADASTRO_ERP_MODELO` | `claude-haiku-5-5` | Modelo que sugere o cadastro; mesmo provedor de `LLM_PROVIDER`. **Precisa ter preço em `app/domain/precos.py`** (o Haiku 5.5 tem) |
| `CADASTRO_ERP_TETO_DIARIO` | `200` | Sugestões (válidas ou inválidas) por loja por dia |

Constantes no código: `LIMITE_POR_RODADA = 50` (`application/sugerir_cadastro.py`), 80 caracteres no modelo sugerido e 24 h para o alerta de pendentes (`domain/cadastro_erp_validacao.py`), 3 exemplos por texto visto (`adapters/outbound/mercadophone/fonte.py`).

## Testes

| Arquivo (em `backend/tests/`) | Cobre |
|---|---|
| `unit/domain/test_cadastro_erp_tipos.py` | Tipos, `RegrasCadastroErp.padrao()` |
| `unit/domain/test_cadastro_erp_traducao.py` (+ fixture `fixtures/mercadophone/laviola_2026_12_15.json`) | Cada regra da tradução, `chave_modelo`, `aplicar_decisao`, a **regressão do caso real da Laviola (2026-12-15, 1013 descartados)**; fixture anonimizada (sem IMEI, `clienteId` ou fornecedor) |
| `unit/domain/test_cadastro_erp_validacao.py` | `validar_sugestao`, teto, queda, alertas |
| `unit/application/test_cadastro_erp.py` | Classificar, confirmar, corrigir, consultar |
| `unit/application/test_sugerir_cadastro.py` | Sugestão, teto, erro da IA, sugestão não altera preço |
| `unit/application/test_estoque_erp.py`, `test_sincronizar_estoque_erp.py` | Fila e vistos na sincronização (inclusive leitura rejeitada), `queda_forte` no relatório |
| `unit/adapters/mercadophone/test_para_loja_regras.py` | Laviola (iPhones entram, Androids pendentes) e equivalência com o mapeamento antigo na loja demo |
| `unit/adapters/test_mercadophone_{mapear,fonte,conferencia}.py` | `item_cadastro`, `para_loja`, conferência com regras (pendente não é vendido) |
| `unit/adapters/llm/test_sugeridor_cadastro.py` | Ferramenta, JSON no texto, IMEI removido do que se envia (`FakeLLM`) |
| `unit/infra/test_{cadastro_erp_infra,sugestao_cadastro,worker_cadastro_erp,regras_cadastro_por_fabrica,llm_fabrica,composicao}.py` | Montagem, cron registrado, settings |
| `unit/scripts/test_cadastro_erp_cli.py` | `--ver`, classificar, `--confirmar`, `--confirmar-sugestoes`, saídas 0/2 |
| `contract/{contrato_repositorio_cadastro_erp,test_repositorio_cadastro_erp}.py` | Mesma suíte para o repositório em memória e o SQL |
| `integration/test_cadastro_erp_sql.py`, `test_migration_0029.py`, `test_conexao_erp_sql.py`, `test_sincronizacao_erp.py` | Persistência (fila mantém/zera a sugestão pela assinatura, contador do dia), migration e rollback, `ultimo_bom_*` |

## Pegadinhas e dívidas técnicas

- **Sem tela nem rota ainda.** Até a spec das telas, só a equipe (comando na VPS) resolve a fila. O alerta `pendentes_antigos` já é calculado, mas ninguém o vê fora do `--ver`.
- **`pendentes_para_sugerir` não separa lojas**: devolve os 50 mais antigos entre `status None`, `ERRO` e `TETO`. Uma loja que bateu o teto com mais de 50 pendentes antigos (todos `TETO`, repetidos a cada rodada sem chamar a IA) pode ocupar as 50 vagas e **atrasar a sugestão das outras lojas** até virar o dia. Com poucas lojas e teto de 200 não aconteceu, mas é latente.
- **`ERRO` não gasta o teto.** Sem chave do provedor (`LLMNaoConfigurado` é `ErroLLM`) ou com o provedor fora, cada rodada de 5 minutos marca até 50 pendentes como `ERRO` e tenta de novo, sem custo mas com ruído nos logs.
- **O smoke do Mercado Phone usa as regras padrão**, não as da loja (`scripts/mercadophone_smoke.py` passa `RegrasCadastroErp.padrao()`). Para uma loja com regras próprias ele mostra pendentes e descartes como se nada tivesse sido ensinado; a leitura real da loja é a da sincronização.
- **Texto com ponto conta como outro texto.** A normalização só tira acento, caixa e espaços: "DISPONÍVEL." vira `disponivel.` (com ponto) e **não** casa com `disponivel para venda`. É um texto a classificar (`--disponivel "DISPONIVEL."`), não um bug.
- **`motivo_nao_ofertavel` (`domain/oferta.py`) ficou sem uso em produção** (só o teste o chama), e os motivos de descarte `sem_modelo`, `marca_nao_identificada`, `sem_capacidade` e `estado_nao_informado` **não são mais gerados** pelo Mercado Phone: viraram pendência. O enum e a função continuam por compatibilidade (relatórios antigos já gravados têm esses motivos).
- **`aplicar_decisao(Confirmar)` aprende `estados[id]`/`capacidades[id]` só quando o ERP manda o id sem texto.** Se o ERP manda o texto (ex.: "SEMINOVO"), o estado vem do texto e a confirmação vale por item (`correcoes`), sem generalizar.
- **Correção por item presa à assinatura.** Se o ERP mudar o texto do produto, a correção deixa de valer e o item pode voltar a pendente. É de propósito (evita corrigir um cadastro velho).
- **Regras em jsonb numa linha por loja**, lidas inteiras a cada sincronização e a cada conferência ao vivo (uma ida ao banco por uso, em sessão curta). Poucas regras por loja, sem consulta por campo; se crescerem muito, rever.
- **`CorrigirItemImportado` não tem consumidor** além dos testes: o comando não o expõe (só a spec das telas).
- **`confirmar` recusa sugestão incompleta**, mas a sugestão pode estar **errada** e completa. O comando mostra o que vai confirmar (`--confirmar-sugestoes` sem `--sim` lista antes), e confirmar errado ensina o modelo errado para os próximos do mesmo `chave_modelo`, e hoje não há comando para desfazer (só a spec das telas, ou mexer no jsonb de `cadastro_erp_regras`).
- **Migration 0029**: era 0028 no plano; virou 0029 porque a `0028_ia_pausada` (spec 044) entrou antes na `main`.

## Specs relacionadas

- [042-cadastro-erp-por-loja](../specs/042-cadastro-erp-por-loja/prd.md) — o cadastro do ERP do jeito de cada loja (tarefa EQ-296, subtarefas EQ-297 a EQ-305): servidor e comando; as telas, as rotas HTTP e os alertas no painel ficam na spec seguinte ([tech-spec](../specs/042-cadastro-erp-por-loja/tech-spec.md)).
