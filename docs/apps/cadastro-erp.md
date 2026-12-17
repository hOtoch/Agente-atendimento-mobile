# Cadastro do ERP do jeito de cada loja

> Código: `backend/app/domain/{cadastro_erp,cadastro_erp_traducao,cadastro_erp_validacao}.py`, `backend/app/application/{cadastro_erp,cadastro_erp_portas,cadastro_erp_memoria,sugerir_cadastro}.py`, `backend/app/adapters/outbound/db/cadastro_erp.py`, `backend/app/adapters/inbound/http/{cadastro_erp,schemas_cadastro_erp}.py`, `backend/app/adapters/outbound/llm/sugeridor_cadastro.py` (também em [agente.md](agente.md), pela pasta `llm/`), `backend/app/infra/{cadastro_erp,sugestao_cadastro}.py`, `backend/migrations/versions/0029_cadastro_erp.py`, `backend/scripts/cadastro_erp.py`, no painel `frontend/src/features/estoque-erp/` e `frontend/src/app/estoque-erp/`. O lado do Mercado Phone (`mapear.py`, `fonte.py`, `conferencia.py`) e a sincronização (`estoque_erp.py`) ficam em [estoque-erp.md](estoque-erp.md).

## Visão geral (para quem não é técnico)

Cada loja cadastra os produtos no ERP do seu jeito. Uma loja chama o tipo de "CELULAR", outra de "ANDROID" e "IOS". Uma escreve "DISPONÍVEL PARA VENDA", outra só "DISPONÍVEL." (com ponto). Uma põe a capacidade em um campo, outra no meio do nome ("MOTOROLA G6 PLUS 64GB SEMINOVO - IMEI 35..."). Até aqui o sistema só entendia **um** jeito (o da loja demo): o que não batia era **descartado em silêncio**. No caso real da Laviola (2026-12-15) foram **1013 itens descartados**, o estoque ficou vazio e ninguém soube por quê.

Agora o sistema **aprende o jeito de cada loja**, com uma regra de ouro: **na dúvida, pergunta; nunca descarta nem inventa**.

1. A cada sincronização, cada item do ERP é traduzido pelas **regras da loja**. O resultado é um de três: **aparelho** (entra no estoque), **pendente** (o sistema não tem certeza; fica numa fila esperando alguém da loja confirmar) ou **descarte** (acessório, sem quantidade, sem preço, indisponível: não há o que perguntar).
2. Para cada pendente, um job do worker pede a uma **IA barata uma sugestão** (modelo, marca, capacidade, estado, cor). A sugestão é só uma ajuda: o código confere campo a campo, ela nunca mexe em preço, quantidade ou disponibilidade, e **nada vira regra sem a confirmação de uma pessoa**.
3. Quem confirma ensina o sistema. Confirmar "MOTO G6 PLUS" uma vez vale para o mesmo modelo com outro IMEI, outra cor ou outra capacidade. Classificar o tipo "ANDROID" como celular resolve de uma vez todos os pendentes que dependiam dele.
4. Alertas calculados em código avisam quando algo está torto: **nada importado**, **queda de mais da metade** em relação à última leitura boa, **pendentes esperando há mais de 1 dia**.

Analogia: é um **funcionário novo no balcão** que recebe a lista de produtos da loja. O que ele reconhece, já põe na vitrine. O que parece celular mas está escrito de um jeito estranho, ele separa numa caixa de "dúvidas" com um post-it (a sugestão da IA). O dono olha a caixa, diz "isso é um Moto G6 Plus 64 GB seminovo" e o funcionário nunca mais pergunta por aquele modelo.

**Quem resolve a fila.** Desde a spec 049 a loja resolve tudo pela tela **Estoque** do painel (menu "Estoque", rota `/estoque-erp`, chamada "Estoque do ERP" até a spec 055; três abas: **Pendentes**, **Regras** e **Importados**; ver [../painel.md](../painel.md)). O comando da equipe (`scripts/cadastro_erp.py`, na VPS) continua existindo para a equipe, lado a lado com a tela: os dois chamam os mesmos casos de uso.

Na tela o dono vê, em linguagem simples, o que fazer com cada aparelho que o sistema não entendeu (confirmar a sugestão da IA, editar ou dizer "não é celular"), ensina como a loja escreve os tipos e as disponibilidades, desfaz um "não é celular" e corrige um aparelho que já entrou no estoque. Uma **faixa no topo do painel** avisa quando algo está torto (os alertas) e a tela **Lojas** (admin) ganha o selo "ERP pede atenção".

O agente de conversa **não muda**: ele continua lendo o `estoque_local`. Um pendente nunca chega a ele.

## Responsabilidades

| Responsabilidade | Onde |
|---|---|
| Tipos do cadastro (item neutro de ERP, regras da loja, resultados, decisões, sugestão, alertas, vistos) | `domain/cadastro_erp.py` |
| Decidir aparelho, pendente ou descarte (`traduzir`) e transformar uma decisão da loja em regra (`aplicar_decisao`), mais os extratores (estado, capacidade, marca, chave do modelo) | `domain/cadastro_erp_traducao.py` |
| Validar a sugestão da IA, o teto diário e os alertas | `domain/cadastro_erp_validacao.py` |
| Portas `RepositorioCadastroErp` e `SugeridorCadastro` | `application/cadastro_erp_portas.py` |
| Casos de uso: classificar tipo/disponibilidade, confirmar/ignorar pendente, voltar da lista de ignorados, confirmar sugestões em lote, corrigir importado, listar importados, consultar, alertas | `application/cadastro_erp.py` |
| Sugerir os pendentes com teto diário por loja | `application/sugerir_cadastro.py` |
| Repositório em memória (testes) e SQL (jsonb) | `application/cadastro_erp_memoria.py`, `adapters/outbound/db/cadastro_erp.py` |
| Sugeridor por LLM (uma ferramenta de saída estruturada) | `adapters/outbound/llm/sugeridor_cadastro.py` |
| Montagem do cron, do comando e das rotas | `infra/sugestao_cadastro.py`, `infra/cadastro_erp.py` (e `get_casos_cadastro_erp`/`get_alertas_cadastro` em `infra/dependencias.py`) |
| Rotas REST `/lojas/{loja_id}/cadastro-erp/...` e os schemas (spec 049) | `adapters/inbound/http/cadastro_erp.py`, `adapters/inbound/http/schemas_cadastro_erp.py`; erros de domínio em `http/erros.py` |
| Telas, hooks e rótulos do painel (spec 049) | `frontend/src/features/estoque-erp/`, `frontend/src/app/estoque-erp/` |
| Comando da equipe | `scripts/cadastro_erp.py` |
| Traduzir o item cru do Mercado Phone em `ItemCadastro`, aplicar as regras na sincronização e na conferência ao vivo | `adapters/outbound/mercadophone/{mapear,fonte,conferencia}.py` (ver [estoque-erp.md](estoque-erp.md)) |

## Arquivos (arquivo → papel)

Caminhos a partir de `backend/app/` (exceto o script e a migration).

| Arquivo | Papel |
|---|---|
| `domain/cadastro_erp.py` | Só tipos e o padrão. `ItemCadastro` (item de ERP sem nome de campo do Mercado Phone), `RegrasCadastroErp` (`tipos_celular`, `tipos_fora`, `disponiveis`, `indisponiveis`, `estados`, `capacidades`, `modelos`, `correcoes`, `ignorados`, `nomes_ignorados`; textos sempre normalizados) com `padrao()`, `ModeloDaLoja`, `CorrecaoItem`, `AparelhoTraduzido`, `Pendente`, `Descartado`, `Traducao`, as decisões (`Confirmar`, `NaoECelular`, `VoltarParaFila`, `ClassificarTipo`, `ClassificarDisponibilidade`, `Corrigir`), `SugestaoCadastro`, `StatusSugestao`, `MotivoPendencia`, `AlertaErp`, `TextoVisto`, `ImportadoVisto`, `VistosErp` (agora com `importados`), `PendenteGuardado` |
| `domain/cadastro_erp_traducao.py` | `traduzir(item, regras)`, `aplicar_decisao(regras, decisao, item)`, `assinatura(item)`, `chave_modelo`, `chave_modelo_do_item`, `tem_identificador`, `sem_marca_no_inicio` (spec 055), `descricao_sem_numeros`, `marca_do_nome`, `modelo_limpo`, `parece_celular`, `capacidade_da_descricao`, `estado_da_descricao`, `normalizar_texto`, `MARCAS_CELULAR` |
| `domain/cadastro_erp_validacao.py` | `validar_sugestao(bruta, marcas)` (tira a marca do começo do modelo sugerido, spec 055), `pode_sugerir(feitas_hoje, teto)`, `sugestao_completa(sugestao)` (modelo, marca, capacidade e condição presentes; a cor é opcional), `caiu_mais_da_metade(importados, ultimo_bom)`, `avaliar_alertas(...)`, `CAPACIDADES_CONHECIDAS` |
| `application/cadastro_erp_portas.py` | `RepositorioCadastroErp` e `SugeridorCadastro` (`Protocol`) |
| `application/cadastro_erp.py` | `ClassificarCadastro`, `ResolverPendente`, `CorrigirItemImportado`, `ConsultarCadastro`, e, da spec 049, `VoltarParaFila`, `ConfirmarSugestoes`, `ListarImportados`, `AlertasCadastro`; `CasosCadastroErp` (pacote montado), `ResultadoCadastro`, `ResultadoLote`, `ImportadoView`, `AlertasView`, `ResumoCadastro`, erros `PendenteJaResolvido`, `ConfirmacaoIncompleta`, `ItemNaoImportado`, `NaoEstavaIgnorado`, `LojaSemConexaoErp`; `_retraduzir_fila` (traduz a fila guardada de novo com as regras novas) |
| `application/sugerir_cadastro.py` | `SugerirPendentes.executar(limite=50)`; `LIMITE_POR_RODADA = 50`; loga a falha da IA e passa `hoje` e o teto para a fila (spec 055) |
| `application/cadastro_erp_memoria.py` | `RepositorioCadastroErpMemoria`: mesma suíte de contrato do SQL |
| `adapters/outbound/db/cadastro_erp.py` | `RepositorioCadastroErpSql`; serialização jsonb em funções puras (agora também `nomes_ignorados` nas regras e `importados` nos vistos, com leitura tolerante a jsonb antigo; `regras_para_json`/`regras_de_json`, `item_para_json`/`item_de_json`, `vistos_*`, `sugestao_*`, `correcao_*`) |
| `adapters/outbound/llm/sugeridor_cadastro.py` | `SugeridorCadastroLLM`: ferramenta `registrar_sugestao`, cai no JSON do texto se não houver chamada, remove IMEI e números de 8+ dígitos do que envia, `max_tokens=200` |
| `infra/sugestao_cadastro.py` | `criar_sugestao_cadastro_erp(factory, settings=...)`: o `sugerir()` do cron (sessão nova por rodada, rollback em erro) |
| `infra/cadastro_erp.py` | `montar_casos_cadastro_erp(session, relogio=None)`: casos de uso sobre uma sessão (usado pelo comando e, via `get_casos_cadastro_erp`, pelas rotas) |
| `adapters/inbound/http/cadastro_erp.py` | `router` com as 9 rotas (seção "A API e as telas"); só traduz o resultado do caso de uso, sem decisão de negócio |
| `adapters/inbound/http/schemas_cadastro_erp.py` | Schemas de entrada e saída; motivos, alertas e situações vão como **códigos** (o texto em português fica no painel); a correção de importado recusa campo extra |
| `infra/llm.py` | `criar_llm_cadastro(settings)`: o mesmo provedor da conversa; o modelo é `CADASTRO_ERP_MODELO` ou, com a variável vazia (padrão), o `LLM_MODEL` da conversa |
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

**Campos novos nos jsonb (spec 049, sem migration).** Os dois ficam dentro de colunas jsonb que já existiam, então não há migration; o jsonb antigo não os tem e é lido como vazio (`d.get(..., {})`):

| Campo | Onde | O que guarda | Quem escreve |
|---|---|---|---|
| `regras.nomes_ignorados` | `cadastro_erp_regras.regras` | `erp_produto_id` → descrição (sem números de 8+ dígitos) de cada item "não é celular", para a loja reconhecê-lo na lista da aba Regras | `aplicar_decisao(NaoECelular, item)` grava; `VoltarParaFila` apaga |
| `vistos.importados` | `cadastro_erp_regras.vistos` | `erp_produto_id` → `ImportadoVisto(assinatura, chave_modelo)` de cada aparelho **que entrou no estoque** na última leitura | `InventarioMercadoPhone.para_loja` (a cada sincronização) |

`vistos.importados` existe por causa do **EQ-315**: corrigir um aparelho que já está no estoque não tem mais o item cru do ERP à mão. Com a assinatura e a chave do modelo guardadas na leitura, `CorrigirItemImportado` consegue prender a correção à assinatura e ensinar a regra do modelo (`modelos[chave]`) aos iguais, como já fazia a confirmação de um pendente.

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
  - **IMEI no nome nunca é modelo certo** (spec 055). Se o texto do ERP `tem_identificador` (IMEI, "SN", serial/série ou número de 8+ dígitos), o modelo é incerto mesmo no caminho do cadastro estruturado e do iPhone conhecido, e o motivo `modelo_com_imei` entra **junto** com `modelo_incerto` (a tela e o "confirmar" tratam igual). Correção da loja e regra já aprendida continuam primeiro e não passam por essa trava. Caso real: aparelho 4331237 da Laviola (G6 Plus com IMEI no nome) entrava no estoque com o IMEI no modelo.
  - **A marca sai do começo do nome** (spec 055): se o texto aceito do ERP começa com a marca resolvida, `sem_marca_no_inicio` a tira ("Samsung A17" com marca Samsung vira "A17"). Palavra inteira, sem caixa nem acento; nunca esvazia o nome; "Moto G9" com marca Motorola fica como está. Vale só para o texto do ERP: correção da loja e regra aprendida mantêm o que foi digitado.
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
    UC->>R: pendentes_para_sugerir(50, hoje, teto)  (sem sugestao, TETO ou ERRO de dia anterior; fora lojas no teto; mais antigos primeiro)
    loop cada pendente
        UC->>R: sugestoes_no_dia(loja, hoje em Brasilia)
        alt atingiu o teto
            UC->>R: gravar_sugestao(TETO) sem chamar a IA
        else
            UC->>L: sugerir(item, marcas)
            alt ErroLLM
                UC->>UC: logger.warning(loja, item, status, motivo)
                UC->>R: gravar_sugestao(ERRO)  (so tenta de novo no dia seguinte)
            else
                L-->>UC: sugestao crua ou None
                UC->>D: validar_sugestao(bruta, marcas)
                UC->>R: gravar_sugestao(SUGERIDA ou INVALIDA)
            end
        end
        UC->>UC: commit por item
    end
```

- **Validação** (`validar_sugestao`): a marca no começo do modelo sugerido sai (spec 055: "Motorola G6 Plus" com marca Motorola vira "G6 Plus"); modelo vazio, com mais de 80 caracteres ou com número de 8+ dígitos → **inválida** (`None`, não repete); marca fora da lista (sem diferenciar caixa/acento) → `marca=None`; capacidade fora de 8, 16, 32, 64, 128, 256, 512, 1024, 2048 GB → `None` no campo; estado só `novo`/`seminovo`.
- **Teto** (`CADASTRO_ERP_TETO_DIARIO`, padrão 200 por loja por dia, dia de Brasília): só `SUGERIDA` e `INVALIDA` gastam; passou do teto, o pendente fica `TETO` e **tenta de novo quando o dia virar**. Confirmar à mão continua valendo.
- **Marcas enviadas à IA**: `NOMES_MARCAS_CELULAR` + a marca que o ERP trouxe no item.
- **Modelo e falha** (spec 055): `CADASTRO_ERP_MODELO` vazio usa o `LLM_MODEL` da conversa (o padrão antigo `claude-haiku-5-5` não servia com `LLM_PROVIDER=openai`, e todo item ia para `ERRO` sem aviso). Cada `ErroLLM` vai para o log (`logger.warning("sugestao do cadastro falhou")` com `loja_id`, `erp_produto_id`, `status`, `modelo`, `motivo`; sem a chave nem o texto do item). Item em `ERRO` só volta à fila no **dia seguinte** (`sugerido_em` antes de hoje, fuso de Brasília), e a fila **pula as lojas que já gastaram o teto de hoje**.
- **Custo**: ~700 tokens de entrada e ~120 de saída por item; no Haiku 5.5 (o padrão deixou de ser o Haiku: com a variável vazia vale o preço do modelo da conversa) (US$ 0,10 e 0,50 por milhão) ≈ **US$ 0,00013 por item**; a Laviola inteira (~45 pendentes) fica abaixo de US$ 0,01 e o teto de 200 itens por dia por loja custa ≈ US$ 0,03. Testes usam `FakeLLM`; a chamada real só acontece em produção, como recurso do produto.
- **Texto do ERP indo para a IA**: a descrição pode ter texto estranho. Por isso a saída só vira **sugestão**, validada pelo código e confirmada por uma pessoa; IMEI e números longos não são enviados.

### 4. Resolver a fila (casos de uso)

Todos fecham a transação com o `commit` recebido (regras, fila e estoque entram juntos) e **traduzem a fila guardada de novo** com as regras novas (`_retraduzir_fila`): quem vira aparelho entra no estoque (`atualizar_linha`) e sai da fila; quem vira descarte sai da fila; o resto continua pendente.

| Caso de uso | O que faz | Erros |
|---|---|---|
| `ClassificarCadastro.executar(loja, ClassificarTipo \| ClassificarDisponibilidade)` | Salva a regra e re-traduz a fila inteira (resolve de uma vez todos que dependiam do tipo/texto) | — |
| `ResolverPendente.executar(loja, erp_id, Confirmar \| NaoECelular)` | `Confirmar`: re-traduz com a regra nova; se der aparelho, entra na hora. `NaoECelular`: tira da fila e ignora nas próximas leituras. Depois re-traduz os outros pendentes (a regra nova pode resolver vários) | `PendenteJaResolvido`; `ConfirmacaoIncompleta(motivos)` se ainda faltar dado (**nada é gravado**) |
| `CorrigirItemImportado.executar(loja, sku, CorrecaoItem)` | Corrige modelo, marca, capacidade, cor ou estado de um aparelho **já importado**; corrigir de novo não apaga o que já foi corrigido. **Preço e quantidade não são campos de `CorrecaoItem`**: vêm sempre do ERP | `ItemNaoImportado` (SKU sem `erp_produto_id`) |
| `ConsultarCadastro.executar(loja)` | `ResumoCadastro(regras, vistos, pendentes, alertas)`; alertas por `avaliar_alertas` com o último relatório e `pendente_mais_antigo` | `LojaSemConexaoErp` |
| `VoltarParaFila.executar(loja, erp_id)` (spec 049) | Tira o item de `regras.ignorados` (e de `nomes_ignorados`). Ele **não entra na fila na hora**: volta na próxima sincronização | `NaoEstavaIgnorado` |
| `ConfirmarSugestoes.executar(loja, erp_ids)` (spec 049) | Para cada id (sem repetir), se o pendente tem sugestão `SUGERIDA` e `sugestao_completa`, roda o `ResolverPendente` com ela (**um commit por item**). Quem não passa (fora da fila, sem sugestão completa, `PendenteJaResolvido`, `ConfirmacaoIncompleta`) volta em `ResultadoLote.ignorados`; `entraram` conta tudo que entrou no estoque, inclusive quem entrou pela regra que um item anterior do lote ensinou (esse some da fila e não vai para `ignorados`) | — |
| `ListarImportados.executar(loja, busca)` (spec 049) | As linhas de `estoque_local` com `erp_produto_id` (planilha e painel não entram), filtradas por **todas** as palavras da busca (normalizadas) em "marca modelo", ordenadas por marca, modelo, capacidade e SKU, como `ImportadoView`; `corrigido` = há correção da loja para o item | — |
| `AlertasCadastro.da_loja(loja)` / `.das_lojas(ids)` (spec 049) | `AlertasView(alertas, pendentes)` de uma loja (faixa do painel) e `erp_atencao` de várias (selo da tela Lojas). **Loja sem conexão com o ERP**: sem alerta e 0 pendentes (não há erro) | — |

**Alertas** (`avaliar_alertas`): `nada_importado` se `importados` do último relatório é 0; `queda_forte` se o relatório marcou; `pendentes_antigos` se o pendente mais antigo tem **mais de 24 h**. O cálculo é um só (`_alertas_da_conexao`), usado pela consulta, pela faixa do painel e pelo selo da tela Lojas.

**Correção de importado com assinatura (EQ-315).** `CorrigirItemImportado` primeiro procura o item na fila; se não está (é um aparelho já importado), lê `vistos.importados[erp_id]` e usa a `assinatura` (a correção passa a expirar se o item mudar no ERP) e a `chave_modelo` (`Corrigir.chave_modelo`), e `aplicar_decisao` grava `modelos[chave]`. Como o painel manda só o que mudou, `CorrigirItemImportado` completa o modelo ou a marca que não veio com o valor atual da linha (corrigir só o modelo já ensina a regra). Valem a decisão mais recente para os próximos aparelhos do mesmo modelo.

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

Ordem de execução: classificações, `--nao-celular`, `--confirmar`, `--confirmar-sugestoes`, e só depois as listagens (`--pendentes`, `--ver`); cada ação fecha a própria transação. Saída **0** ok; **2** uso errado (nenhuma ação, `--sim` sem `--confirmar-sugestoes`), e-mail sem loja, loja sem conexão com o ERP ou item que não dá para resolver. **Não há opção para corrigir um aparelho já importado**: isso só se faz na aba Importados do painel (spec 049). O comando também não tem "voltar para a fila".

### 6. A API e as telas (spec 049)

Nada de regra nova mora aqui: as rotas e as telas só chamam os casos de uso acima. **Visão leiga:** a tela **Estoque** é a "caixa de dúvidas" do funcionário novo, aberta ao dono. Ele vê cada aparelho que o sistema não entendeu, com o motivo em português e o palpite da IA; aceita, corrige ou descarta, e o que decidiu vale para os parecidos.

Todas as rotas ficam em `/lojas/{loja_id}/cadastro-erp` e usam `loja_autorizada_admin_altera` (o dono e o admin geral leem e alteram; ver [auth.md](auth.md)); o router está em `main.py` logo depois do `conexao_erp_router`.

| Rota | Caso de uso | Resposta |
|---|---|---|
| `GET /cadastro-erp` | `consultar` (+ `conexoes`, `importados`) | `ResumoCadastroSaida`: última sincronização e status, regras, vistos (com a `situacao` de cada texto: `celular`, `fora`, `a_venda`, `fora_de_venda`, `nao_classificado`), pendentes, alertas e as listas para o formulário (`marcas`, `capacidades_gb`, `modelos_conhecidos`). 409 `sem_conexao_erp` sem ERP |
| `GET /cadastro-erp/alertas` | `alertas.da_loja` | `{alertas, pendentes}`, leve (a faixa do painel); sem conexão devolve lista vazia e 0, **não** 409 |
| `POST /cadastro-erp/classificar` | `classificar` | Corpo `{campo: tipo\|disponibilidade, texto, valor}` → `{entraram, descartados, pendentes}`. A rota confere a conexão antes (409 `sem_conexao_erp`) |
| `POST /cadastro-erp/pendentes/confirmar-sugestoes` | `confirmar_sugestoes` | Corpo `{erp_ids}` (máx. 500) → `{entraram, ignorados}` |
| `POST /cadastro-erp/pendentes/{erp_id}/confirmar` | `resolver` com `Confirmar` | Corpo `{modelo, marca, capacidade_gb, condicao, cor?}`; 409 `ja_resolvido`; 422 `confirmacao_incompleta` |
| `POST /cadastro-erp/pendentes/{erp_id}/nao-celular` | `resolver` com `NaoECelular` | `{entraram, descartados, pendentes}`; 409 `ja_resolvido` |
| `POST /cadastro-erp/ignorados/{erp_id}/voltar` | `voltar` | 204; 404 `nao_ignorado` |
| `GET /cadastro-erp/importados?busca=` | `importados` | Lista de `ImportadoSaida` (`busca` até 100 caracteres) |
| `PUT /cadastro-erp/importados/{sku}` | `corrigir` | Corpo com ao menos um de `modelo`, `marca`, `capacidade_gb`, `cor`, `condicao`; devolve o item já corrigido; 404 `item_nao_importado` |

Erros de domínio viram HTTP em `adapters/inbound/http/erros.py`, todos com o `codigo` estável que a tela lê (`ja_resolvido` 409, `confirmacao_incompleta` 422 com a lista `motivos`, `sem_conexao_erp` 409, `item_nao_importado` 404, `nao_ignorado` 404). Corpo desconhecido é 422 (`extra="forbid"`): **preço e quantidade não são campos da correção**, vêm sempre do ERP. Além destas, `GET /admin/lojas` ganhou o booleano `erp_atencao` (há algum alerta do cadastro; ver [auth.md](auth.md)).

```mermaid
sequenceDiagram
    participant T as Tela Pendentes
    participant H as useCadastroErp
    participant R as Rotas cadastro-erp
    participant UC as ResolverPendente
    participant DOM as aplicar_decisao + traduzir
    participant DB as regras, fila, estoque_local

    T->>H: Confirmar (sugestao completa) ou Editar
    H->>R: POST /pendentes/{erp_id}/confirmar
    R->>UC: executar(loja, erp_id, Confirmar)
    UC->>DOM: regras novas e traduzir de novo
    alt ainda faltaria dado
        UC-->>R: ConfirmacaoIncompleta(motivos)
        R-->>H: 422 confirmacao_incompleta + motivos
        H-->>T: marca no formulario os campos que faltam
    else vira aparelho
        UC->>DB: salva regras, atualiza_linha, tira da fila (commit)
        R-->>H: 200 {entraram, descartados, pendentes}
    end
    H->>R: GET /cadastro-erp (recarrega o resumo)
```

**Painel** (`frontend/src/features/estoque-erp/`; telas descritas em [../painel.md](../painel.md), detalhes de componentes em [frontend.md](frontend.md)):

| Peça | Papel |
|---|---|
| `use-cadastro-erp.ts` | `useCadastroErp` (resumo + ações `classificar`, `confirmar`, `naoCelular`, `confirmarSugestoes`, `voltar`; **cada ação recarrega o resumo**, dê certo ou não, e devolve `ResultadoAcao` com `codigo` e `motivos`), `useImportados` (lista com busca e `corrigir`) e `useAlertasCadastro` (alertas e contagem, para a faixa e para Ajustes) |
| `pendentes.tsx` | Aba Pendentes (`/estoque-erp`): um cartão por aparelho com motivos, sugestão da IA e as ações; "Confirmar todas as sugestões completas" abre um diálogo com a lista antes de enviar |
| `regras.tsx` | Aba Regras (`/estoque-erp/regras`): tipos e disponibilidades vistos, cada um com a escolha Sim/Não, e a lista "Marcados como não celular" com "Voltar para a fila" |
| `importados.tsx` | Aba Importados (`/estoque-erp/importados`): busca por modelo ou marca e correção de um aparelho |
| `formulario-aparelho.tsx` | Formulário compartilhado (confirmar um pendente exige tudo; corrigir um importado salva só o que mudou) |
| `cabecalho-estoque-erp.tsx` | Título, abas (uma rota cada), "Sincronizar agora" e a hora da última sincronização |
| `rotulos.ts` | Português simples para os códigos de motivo, alerta e situação (a API manda só o código) |

A faixa de alerta (`AvisoCadastro` em `components/layout/aviso-situacao.tsx`), a linha "N aparelhos esperando revisão" em Ajustes > ERP (`LinhaPendentes` em `features/configuracoes/erp-config.tsx`) e o selo "ERP pede atenção" na tela Lojas (`features/lojas/lista-lojas.tsx`) usam os alertas.

## Integração com outros módulos

```mermaid
graph LR
    subgraph Entradas
        WK1["Cron sincronizar_estoque_erp"]
        WK2["Cron sugerir_cadastro_erp"]
        CLI["scripts/cadastro_erp.py"]
        PNL["Painel: tela Estoque, faixa e Lojas"]
        AG["Agente (conferencia ao vivo)"]
    end
    subgraph Cadastro["Cadastro do ERP"]
        TR["traduzir / aplicar_decisao (dominio)"]
        CU["Casos de uso (classificar, confirmar, voltar, lote, corrigir, importados, consultar, alertas)"]
        SP["SugerirPendentes"]
    end
    WK1 --> SY["SincronizarEstoqueErp"]
    SY --> MP["InventarioMercadoPhone.para_loja"]
    MP --> TR
    AG --> CF["ConferenciaItemMercadoPhone"]
    CF --> TR
    CLI --> CU
    PNL -->|"HTTP /lojas/{id}/cadastro-erp"| CU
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
| [auth.md](auth.md) | `loja_autorizada_admin_altera` protege as rotas; `GET /admin/lojas` usa `AlertasCadastro.das_lojas` (`erp_atencao`) | `adapters/inbound/http/{cadastro_erp,admin}.py` |
| [frontend.md](frontend.md) | As telas, os hooks e a faixa de alerta consomem as rotas | `frontend/src/features/estoque-erp/` |

## Configuração

| Variável (`infra/settings.py`) | Padrão | Efeito |
|---|---|---|
| `CADASTRO_ERP_MODELO` | vazio (usa `LLM_MODEL`) | Modelo que sugere o cadastro. Vazio = o modelo da conversa, sempre do provedor certo. Se definido, tem de ser do mesmo provedor de `LLM_PROVIDER` e **ter preço em `app/domain/precos.py`** (o Haiku 5.5 tem) |
| `CADASTRO_ERP_TETO_DIARIO` | `200` | Sugestões (válidas ou inválidas) por loja por dia |

Constantes no código: `LIMITE_POR_RODADA = 50` (`application/sugerir_cadastro.py`), 80 caracteres no modelo sugerido e 24 h para o alerta de pendentes (`domain/cadastro_erp_validacao.py`), 3 exemplos por texto visto (`adapters/outbound/mercadophone/fonte.py`).

## Testes

| Arquivo (em `backend/tests/`) | Cobre |
|---|---|
| `unit/domain/test_cadastro_erp_tipos.py` | Tipos, `RegrasCadastroErp.padrao()` |
| `unit/domain/test_cadastro_erp_traducao.py` (+ fixture `fixtures/mercadophone/laviola_2026_12_15.json`) | Cada regra da tradução, `chave_modelo`, `aplicar_decisao`, a **regressão do caso real da Laviola (2026-12-15, 1013 descartados)**; fixture anonimizada (sem IMEI, `clienteId` ou fornecedor) |
| `unit/domain/test_cadastro_erp_validacao.py` | `validar_sugestao`, `sugestao_completa`, teto, queda, alertas |
| `unit/application/test_cadastro_erp.py` | Classificar, confirmar, corrigir (inclusive importado com assinatura, EQ-315), consultar, voltar para a fila, confirmar em lote, listar importados, alertas |
| `unit/adapters/test_cadastro_erp_api.py`, `test_admin_lojas_api.py` | As 9 rotas (status, códigos de erro, `motivos`, corpo com campo extra), `erp_atencao` em `/admin/lojas` |
| `unit/test_rotas_protegidas.py`, `unit/test_rotas_admin.py` | Varredura: as 6 escritas de `cadastro-erp` entram em `ESCRITAS_DO_ADMIN` (o admin geral altera); `GET /admin/lojas` com o override de `get_alertas_cadastro` |
| `unit/application/test_sugerir_cadastro.py` | Sugestão, teto, erro da IA (vai para o log; só volta no dia seguinte), sugestão não altera preço |
| `unit/application/test_estoque_erp.py`, `test_sincronizar_estoque_erp.py` | Fila e vistos na sincronização (inclusive leitura rejeitada), `queda_forte` no relatório |
| `unit/adapters/mercadophone/test_para_loja_regras.py` | Laviola (iPhones entram, Androids pendentes) e equivalência com o mapeamento antigo na loja demo |
| `unit/adapters/test_mercadophone_{mapear,fonte,conferencia}.py` | `item_cadastro`, `para_loja`, conferência com regras (pendente não é vendido) |
| `unit/adapters/llm/test_sugeridor_cadastro.py` | Ferramenta, JSON no texto, IMEI removido do que se envia (`FakeLLM`) |
| `unit/infra/test_{cadastro_erp_infra,sugestao_cadastro,worker_cadastro_erp,regras_cadastro_por_fabrica,llm_fabrica,composicao}.py` | Montagem, cron registrado, settings |
| `unit/scripts/test_cadastro_erp_cli.py` | `--ver`, classificar, `--confirmar`, `--confirmar-sugestoes`, saídas 0/2 |
| `contract/{contrato_repositorio_cadastro_erp,test_repositorio_cadastro_erp}.py` | Mesma suíte para o repositório em memória e o SQL (inclui `nomes_ignorados` e `vistos.importados`) |
| `frontend/src/features/estoque-erp/__tests__/` e `use-cadastro-erp.test.tsx` | As três abas, o formulário, o cabeçalho, os rótulos e os hooks (erro tipado, recarga depois de cada ação); a faixa em `components/layout/aviso-situacao.test.tsx`, a linha de Ajustes em `erp-config.test.tsx` e o selo em `lojas/__tests__/lista.test.tsx` |
| `integration/test_cadastro_erp_sql.py` (inclui ler o jsonb **anterior** à spec 049, sem `nomes_ignorados` nem `importados`), `test_migration_0029.py`, `test_conexao_erp_sql.py`, `test_sincronizacao_erp.py` | Persistência (fila mantém/zera a sugestão pela assinatura, contador do dia), migration e rollback, `ultimo_bom_*` |

## Pegadinhas e dívidas técnicas

- **A fila tem dois caminhos de resolução** (a tela do painel e o comando da equipe, spec 049). Os dois usam os mesmos casos de uso, então o resultado é igual; o comando continua útil na VPS. O alerta `pendentes_antigos` agora aparece na faixa do painel e no selo da tela Lojas.
- **`pendentes_para_sugerir` pula as lojas no teto** (spec 055; antes uma loja que bateu o teto com mais de 50 pendentes `TETO` ocupava as 50 vagas e atrasava as outras até virar o dia). A fila ainda não separa lojas no resto: os 50 mais antigos entre as lojas com folga, então uma loja com muita fila e folga de teto ainda pode dominar a rodada.
- **`ERRO` não gasta o teto, mas só repete no dia seguinte** (spec 055; antes repetia a cada 5 min sem aviso). Sem chave do provedor (`LLMNaoConfigurado` é `ErroLLM`) ou com o provedor fora, o pendente fica `ERRO` e a falha aparece no log (`sugestao do cadastro falhou`); a nova tentativa é só depois da meia-noite de Brasília. Se o dono corrigir a causa (chave, modelo) no meio do dia, os itens em `ERRO` esperam o dia virar.
- **O smoke do Mercado Phone usa as regras padrão**, não as da loja (`scripts/mercadophone_smoke.py` passa `RegrasCadastroErp.padrao()`). Para uma loja com regras próprias ele mostra pendentes e descartes como se nada tivesse sido ensinado; a leitura real da loja é a da sincronização.
- **Texto com ponto conta como outro texto.** A normalização só tira acento, caixa e espaços: "DISPONÍVEL." vira `disponivel.` (com ponto) e **não** casa com `disponivel para venda`. É um texto a classificar (`--disponivel "DISPONIVEL."`), não um bug.
- **`motivo_nao_ofertavel` (`domain/oferta.py`) ficou sem uso em produção** (só o teste o chama), e os motivos de descarte `sem_modelo`, `marca_nao_identificada`, `sem_capacidade` e `estado_nao_informado` **não são mais gerados** pelo Mercado Phone: viraram pendência. O enum e a função continuam por compatibilidade (relatórios antigos já gravados têm esses motivos).
- **`aplicar_decisao(Confirmar)` aprende `estados[id]`/`capacidades[id]` só quando o ERP manda o id sem texto.** Se o ERP manda o texto (ex.: "SEMINOVO"), o estado vem do texto e a confirmação vale por item (`correcoes`), sem generalizar.
- **Correção por item presa à assinatura.** Se o ERP mudar o texto do produto, a correção deixa de valer e o item pode voltar a pendente. É de propósito (evita corrigir um cadastro velho).
- **Regras em jsonb numa linha por loja**, lidas inteiras a cada sincronização e a cada conferência ao vivo (uma ida ao banco por uso, em sessão curta). Poucas regras por loja, sem consulta por campo; se crescerem muito, rever.
- **`CorrigirItemImportado` só tem consumidor na tela** (aba Importados, `PUT /cadastro-erp/importados/{sku}`): o comando não o expõe.
- **`confirmar` recusa sugestão incompleta**, mas a sugestão pode estar **errada** e completa. O comando mostra o que vai confirmar (`--confirmar-sugestoes` sem `--sim` lista antes), e confirmar errado ensina o modelo errado para os próximos do mesmo `chave_modelo`, e o jeito de desfazer é **corrigir o aparelho na aba Importados** (a decisão mais recente vale para os próximos do mesmo modelo); não há comando para isso.
- **Migration 0029**: era 0028 no plano; virou 0029 porque a `0028_ia_pausada` (spec 044) entrou antes na `main`.
- **`vistos.importados` só existe depois da primeira sincronização que roda o código da spec 049** (EQ-315). Corrigir um importado antes disso grava a correção **sem assinatura** (vale para sempre, mesmo que o item mude no ERP) e **não ensina o modelo aos iguais**; a próxima sincronização preenche o mapa e as correções seguintes já saem certas.
- **`nomes_ignorados` é vazio nos itens marcados antes da spec 049.** A aba Regras mostra a linha do item **sem texto** (`regras.tsx` não tem texto de reserva) e só o botão "Voltar para a fila". Só `NaoECelular` com o item em mãos grava o nome.
- **"Voltar para a fila" não devolve o item na hora.** Só tira o id de `ignorados`; o aparelho reaparece na próxima sincronização (a tela avisa "Voltam na próxima sincronização"). O 404 `nao_ignorado` cobre o clique duplo.
- **A faixa do painel mostra só um alerta** (`alertas[0]`) e a lista vem **em ordem alfabética do código** (`sorted`): com mais de um alerta a ordem é `nada_importado`, `pendentes_antigos`, `queda_forte`, por acidente, não por prioridade. O selo "ERP pede atenção" conta qualquer um.
- **`GET /admin/lojas` faz duas leituras por loja** (conexão e pendente mais antigo) em `AlertasCadastro.das_lojas`, um laço sem agrupar: com muitas lojas a tela Lojas fica mais lenta. Hoje são poucas. O `get_alertas_cadastro` monta o pacote inteiro de casos só para pegar o `alertas`.
- **`GET /cadastro-erp` lê o estoque inteiro** (`ListarImportados.executar(loja, None)`) só para montar `marcas` e `modelos_conhecidos` do formulário, e a lista de importados (`GET /importados`) também não pagina: o filtro da busca é em memória. Uma loja com milhares de aparelhos paga isso a cada abertura da tela e a cada ação (o hook recarrega o resumo depois de **toda** ação).
- **Só a rota `classificar` confere a conexão com o ERP** antes de agir. As demais confiam na fila: sem conexão não há fila, então `confirmar` e `nao-celular` devolvem 409 `ja_resolvido`, e `voltar` devolve 404 `nao_ignorado`.
- **Confirmar em lote não é atômico**: cada item faz o seu commit. Se a conexão cair no meio, os primeiros já entraram no estoque e o resto some em `ignorados`/continua na fila. O teto de 500 ids é da rota.
- **Motivo novo em `MotivoPendencia` pede mudança em dois lugares do painel**: `rotulos.ts` (`CODIGOS_MOTIVO`, `ROTULO_MOTIVO`) e `CAMPO_DO_CODIGO` em `formulario-aparelho.tsx` (aponta qual campo do formulário marcar quando o servidor recusa por esse motivo). Sem isso a tela mostra o código cru e não marca campo nenhum.
- **Corrigir um importado ensina o modelo quando a correção mexe no modelo ou na marca.** O formulário de importados manda só os campos que mudaram; `CorrigirItemImportado` completa o modelo ou a marca que faltar com o valor atual da linha (revisão do PR #484). Mudar só a cor, a capacidade ou o estado continua valendo só para aquele aparelho.
- **`CADASTRO_ERP_MODELO` com modelo de outro provedor derruba a sugestão** (spec 055). O padrão agora é vazio (usa o `LLM_MODEL`); quem definir a variável com um modelo que não é do `LLM_PROVIDER` (ex.: `claude-haiku-5-5` com `LLM_PROVIDER=openai`) volta a ter todo item em `ERRO`, agora com o motivo no log.
- **`modelo_com_imei` não tem entrada em `CAMPO_DO_CODIGO`** (`formulario-aparelho.tsx`): não precisa, porque o motivo vem sempre junto com `modelo_incerto`, que já aponta o campo `modelo`. Se um dia ele vier sozinho, a tela mostra o rótulo mas não marca campo nenhum.
- **Tirar a marca do começo do nome muda o nome de aparelhos já no estoque** (spec 055, "Samsung A51" vira "A51" na próxima sincronização) e o item com IMEI no nome já importado volta a **pendente** (sai do `estoque_local` até alguém confirmar). A busca do agente (`resolver_modelo`) casa com e sem a marca; leads com o nome antigo na ficha continuam casando.
- **`tem_identificador` olha só o texto do nome**, não o campo `tem_imei` do ERP (IMEI preenchido em celular é normal). Qualquer número de 8+ dígitos no nome (ex.: um código de produto) também aciona `modelo_com_imei`.

## Specs relacionadas

- [042-cadastro-erp-por-loja](../specs/042-cadastro-erp-por-loja/prd.md) — o cadastro do ERP do jeito de cada loja (tarefa EQ-296, subtarefas EQ-297 a EQ-305): servidor e comando; as telas, as rotas HTTP e os alertas no painel vieram na spec 049 ([tech-spec](../specs/042-cadastro-erp-por-loja/tech-spec.md)).
- [049-telas-cadastro-erp](../specs/049-telas-cadastro-erp/prd.md) — as telas do cadastro do ERP (tarefa EQ-346, subtarefas EQ-347 a EQ-353): casos de uso `VoltarParaFila`, `ConfirmarSugestoes`, `ListarImportados` e `AlertasCadastro`, as 9 rotas `/lojas/{loja_id}/cadastro-erp`, `erp_atencao` em `GET /admin/lojas`, o menu "Estoque do ERP" (Pendentes, Regras, Importados), a faixa de alerta, a linha em Ajustes > ERP e a correção de importado com assinatura (EQ-315) ([tech-spec](../specs/049-telas-cadastro-erp/tech-spec.md)).
- [055-correcoes-cadastro-erp](../specs/055-correcoes-cadastro-erp/prd.md) — correções do cadastro do ERP vistas em produção (tarefa EQ-424, subtarefas EQ-425 a EQ-427): `modelo_com_imei`, marca fora do começo do nome, sugestão da IA com o modelo da conversa, log da falha, erro só no dia seguinte, loja no teto fora da rodada e o menu "Estoque" ([tech-spec](../specs/055-correcoes-cadastro-erp/tech-spec.md)).
