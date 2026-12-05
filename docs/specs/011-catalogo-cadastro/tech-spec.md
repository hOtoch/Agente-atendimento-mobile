# Tech-spec 011 — Catálogo limpo e cadastro que responde

- **Status:** aprovado em 2026-12-05 · implementado em 2026-12-05 (M23)
- **PRD:** [prd.md](prd.md)
- **Formato:** milestone `M23 — Catálogo limpo e cadastro que responde`
- **Branch:** `milestone/m23-catalogo-cadastro`

## Resumo da solução
- **Catálogo (domínio):**
  - `domain/catalogo.py` reconhece a cor curta da paleta ("Desert" → "Desert Titanium") e corrige os níveis (o A21s vira entrada).
  - `equivalentes` passa a sugerir só aparelhos do mesmo nível, de qualquer marca, pelo ano de lançamento.
- **Recomendação:** em `domain/recomendacao.py`, o "um passo acima" só vale para um degrau real.
- **Ferramenta de estoque:**
  - esconde a cor não informada e troca a lista "também tem..." pela contagem ("mais N cores");
  - lista o resto quando o cliente pede;
  - a conferência ao vivo unifica a cor antes de comparar.
- **Item 9:** o filtro de saída pega "indisponível" e afins.
- **Pagamento (domínio):** ganha a regra do débito (normal, com taxa ou desconto).
- **Cadastro:**
  - o perfil ganha nota fiscal, garantia do novo, garantia do seminovo e "outras informações";
  - o pagamento ganha as moedas aceitas e a regra do débito (migration 0015, API, painel).
- **Perguntas laterais:**
  - o FAQ reconhece nota fiscal, juros, débito, moeda e pagamento misto;
  - `consultar_preco` devolve o total no cartão, o débito e o misto, calculados pelo código.

## Arquitetura
| Camada | O que entra | Arquivos |
|---|---|---|
| domain | cor curta da paleta, níveis e `ano_lancamento`, `equivalentes` por nível; passo acima só por degrau; `RegraDebito` e o débito no `calcular_pagamento`, `entrada_do_misto`; tipos novos do FAQ e as respostas | `domain/catalogo.py`, `domain/recomendacao.py`, `domain/pagamento.py`, `domain/intencoes.py` |
| application | campos novos de `PerfilLoja`, `ConfigPagamento` e `ConfigPreco`, validação, montagem; ferramenta de estoque; conferência ao vivo; filtro de saída | `application/config/*`, `application/agente/ferramentas/{estoque,preco,__init__}.py`, `application/estoque_ao_vivo.py`, `application/agente/texto_resposta.py` |
| adapters / infra | migration 0015, modelos e repositórios SQL, schemas e rotas de config, `openapi.json` | `migrations/versions/0015_*.py`, `adapters/outbound/db/*`, `adapters/inbound/http/{config,schemas_config,onboarding,schemas_onboarding}.py` |
| frontend | campos novos no passo Perfil e no passo Pagamento (onboarding e configurações) | `frontend/src/features/onboarding/{passo-perfil,passo-pagamento}.tsx`, cliente TS gerado |
| agente / prompt | gancho do FAQ com os tipos novos, bloco "Outras informações da loja" no prompt (sem valores), parâmetros novos de `consultar_preco` | `application/agente/turno/perguntas.py`, `application/agente/prompt.py`, `templates/sistema_base.md` |

## Contratos
```python
# domain/catalogo.py (T1)
class Faixa(IntEnum): ENTRADA = 0; INTERMEDIARIO = 1; TOPO = 2   # já existe
def faixa_do_modelo(modelo: ModeloAparelho) -> Faixa              # regras corrigidas
def ano_lancamento(modelo: ModeloAparelho) -> int | None          # iPhone N -> 2008+N (16 -> 2024; SE/XR/X/Air por tabela);
                                                                  # Galaxy S/Z NN -> 2000+NN; A/M NN -> 2019+dezena (A55 -> 2024, A21s -> 2020);
                                                                  # Moto G NN/Edge NN, Redmi Note NN, Xiaomi NN por regra; desconhecido -> None
def equivalentes(modelo_pedido, itens, limite=3) -> list[ItemEstoque]
    # só o mesmo nível (faixa igual), de qualquer marca, ano desc (None por último), um por modelo;
    # modelo de nível desconhecido (marca "Outra" sem regra) -> []
def normalizar_cor(texto, modelo=None) -> CorNormalizada
    # nova regra: cor desconhecida cujas palavras estão contidas em UMA única cor da paleta do modelo
    # vira essa cor ("Desert" -> "Desert Titanium"); idempotente como hoje

# domain/recomendacao.py (T2)
# `acima` = o próximo degrau real (mesmo aparelho com mais capacidade, ou modelo mais novo da
# mesma linha) até o teto; sem degrau -> None. `_MOTIVO_ACIMA_GERAL` deixa de existir.

# domain/pagamento.py (T3)
class RegraDebito(StrEnum): NORMAL = "normal"; COM_TAXA = "com_taxa"; DESCONTO = "desconto"
@dataclass(frozen=True, slots=True)
class RegrasPreco:
    max_parcelas: int
    repassa_taxa: bool
    desconto_pix: DescontoPix
    aceita_entrada_mais_cartao: bool
    regra_debito: RegraDebito = RegraDebito.COM_TAXA       # padrão = comportamento de hoje
    desconto_debito_pct: Decimal = Decimal(0)              # só com DESCONTO; 0 < pct < 100
# calcular_pagamento(Debito): NORMAL -> preço sem taxa; COM_TAXA -> como hoje (taxa do débito,
# se repassa_taxa); DESCONTO -> preço * (1 - pct/100), ROUND_HALF_UP
def entrada_do_misto(preco: Dinheiro, *, pct: int | None = None, valor: Dinheiro | None = None) -> Dinheiro
    # "metade" -> pct=50; "R$ 1.000 no Pix" -> valor; resultado limitado a [0, preco]; erro tipado se os dois/nenhum

# application/config/modelos.py (T4)
class Moeda(StrEnum): DOLAR = "dolar"; GUARANI = "guarani"; PESO = "peso"
@dataclass PerfilLoja: ... + nota_fiscal: bool | None = None; nota_fiscal_observacao: str | None = None
                          + garantia_novo: str | None = None; garantia_seminovo: str | None = None
                          + outras_informacoes: str | None = None      # <= 1000 caracteres
@dataclass ConfigPagamento: ... + moedas: tuple[Moeda, ...] = ()      # real sempre; aqui só as extras
# RegrasPreco persistido com regra_debito e desconto_debito_pct

# domain/intencoes.py (T6)
class TipoPergunta(StrEnum): ... + NOTA_FISCAL, JUROS, DEBITO, MOEDA, PAGAMENTO_MISTO
class PerfilFaq(Protocol): ... + nota_fiscal, nota_fiscal_observacao, garantia_novo, garantia_seminovo, moedas
def responder_faq(pergunta, perfil, *, hoje=None, condicao: Condicao | None = None) -> str | None
    # GARANTIA: a do tipo da conversa (sem tipo: as duas); campo novo vazio -> texto antigo `garantia`
    # NOTA_FISCAL: "Sim, emitimos nota fiscal." / "Não emitimos nota fiscal." (+ observação); None -> None
    # MOEDA: "Aceitamos real, dólar e guarani; a cotação é a do dia, na loja." / "Aceitamos só real."
    # JUROS, DEBITO, PAGAMENTO_MISTO: sem texto fixo; a nota manda chamar consultar_preco
```
- **Endpoints** (T4), com o formato atual estendido e campos opcionais. Cliente antigo sem os campos = padrão.
  - `PUT/GET /lojas/{loja_id}/config/perfil`: + `nota_fiscal`, `nota_fiscal_observacao`, `garantia_novo`, `garantia_seminovo`, `outras_informacoes`.
  - `PUT/GET /lojas/{loja_id}/config/pagamento`: + `moedas: ["dolar","guarani"]`.
  - `PUT/GET /lojas/{loja_id}/config/preco`: + `regra_debito`, `desconto_debito_pct`.
- **`consultar_preco`** (T6), com parâmetros novos opcionais:
  - `forma: "debito" | "misto"`;
  - `entrada_pct`, `entrada` (só com `misto`).
  - A saída ganha:
    - `cartao: {parcelas, valor_parcela, total, sem_juros}`; `sem_juros` = loja não repassa a taxa;
    - `debito: {valor}` quando a loja aceita débito;
    - `misto: {entrada_pix, parcelas, valor_parcela}` quando pedido e aceito;
    - senão `misto_recusado: "a loja não divide o pagamento"`.
  - Os valores saem de `calcular_pagamento` e `parcela_ate`; o `texto_pronto` usa esses números.
- **Estado:** nenhuma chave nova no estado da conversa.

## Dados e migrations
Migration `0015_catalogo_cadastro.py` (T4). Todas as colunas são anuláveis ou com padrão, e não há backfill.
- **`perfil_loja`:**
  - `nota_fiscal` boolean null;
  - `nota_fiscal_observacao` varchar(200) null;
  - `garantia_novo` varchar(300) null;
  - `garantia_seminovo` varchar(300) null;
  - `outras_informacoes` varchar(1000) null.
- **`pagamento_loja`:** `moedas` varchar(16)[] not null, padrão `'{}'`.
- **`regras_preco`:**
  - `regra_debito` varchar(16) not null, padrão `'com_taxa'`, CHECK nos 3 valores;
  - `desconto_debito_pct` numeric(5,2) not null, padrão 0, CHECK `0 <= pct < 100`.
- **Downgrade:** remove as colunas.
- **Loja antiga:** o débito continua como hoje e o texto de `garantia` continua valendo (fallback no FAQ e no prompt).

## Critério de aceite → teste
| Critério (PRD) | Teste | Tipo |
|---|---|---|
| "Desert" + "Desert Titanium" = uma cor | `tests/unit/domain/test_catalogo.py::test_cor_curta_da_paleta_unifica`; `tests/unit/agente/ferramentas/test_estoque_cores.py::test_desert_e_desert_titanium_uma_cor` | unit |
| sem cor fora da lista | `test_estoque_cores.py::test_cor_nao_informada_fora_da_lista` | unit |
| só a unidade sem cor | `test_estoque_cores.py::test_so_sem_cor_confirma_com_vendedor` | unit |
| conferência ao vivo não regrava a cor | `tests/unit/application/test_estoque_ao_vivo.py::test_cor_crua_igual_a_unificada_nao_grava` | unit |
| 8 cores → 3 + "mais 5" | `test_estoque_cores.py::test_muitas_cores_mostra_tres_e_conta_o_resto` | unit |
| outras cores a pedido | `test_estoque_cores.py::test_todas_as_cores_a_pedido` | unit |
| S24 fora → só topo, nunca A21s | `test_catalogo.py::test_equivalentes_mesmo_nivel_qualquer_marca` | unit |
| níveis A21s/A55/S24/S24 FE | `test_catalogo.py::test_niveis_samsung` (parametrizado) | unit |
| sem mesmo nível → pergunta orçamento | `test_catalogo.py::test_sem_mesmo_nivel_sem_equivalente`; `test_estoque_cores.py::test_fora_do_estoque_sem_equivalente_pede_orcamento` | unit |
| passo acima nunca geração anterior | `tests/unit/domain/test_recomendacao.py::test_mais_caro_de_geracao_anterior_nao_e_acima` | unit |
| garantia do seminovo / texto antigo | `tests/unit/domain/test_intencoes.py::test_garantia_por_condicao`, `::test_garantia_antiga_vale_para_os_dois` | unit |
| nota fiscal | `test_intencoes.py::test_nota_fiscal` | unit |
| juros 10x / sem juros | `tests/unit/agente/ferramentas/test_preco.py::test_cartao_com_total`, `::test_sem_juros_quando_nao_repassa` | unit |
| débito com 3% | `tests/unit/domain/test_pagamento.py::test_debito_com_desconto`; `test_preco.py::test_forma_debito` | unit |
| moedas sem converter | `test_intencoes.py::test_moedas_aceitas`, `::test_so_real` | unit |
| misto metade no Pix | `test_pagamento.py::test_entrada_do_misto`; `test_preco.py::test_misto_metade_no_pix_sem_desconto`, `::test_misto_recusado` | unit |
| outras informações | `tests/unit/agente/test_prompt.py::test_outras_informacoes_no_prompt`; `tests/unit/agente/turno/test_perguntas.py::test_outra_pergunta_aponta_outras_informacoes` | unit |
| estoque falha sem termo técnico | `tests/unit/agente/test_texto_resposta.py::test_estoque_indisponivel_parafraseado_e_trocado` | unit |
| painel salva os campos | `tests/integration/test_config_api.py::test_campos_novos_ida_e_volta`; `frontend/.../passo-perfil.test.tsx`, `passo-pagamento.test.tsx` | integration / componente |
| roteiro fake passa | `uv run python -m evals.roteiro --modo fake` (CI) | eval fake |

## Plano de tarefas
| T | Título | Onda | Depende de | Arquivos (posse) | Issue |
|---|---|---|---|---|---|
| T1 | Catálogo: cor curta da paleta, níveis corrigidos, ano de lançamento e equivalente por nível | 1 | — | `backend/app/domain/catalogo.py`, `backend/tests/unit/domain/test_catalogo.py` | #248 |
| T2 | Recomendação: "um passo acima" só por degrau real | 1 | — | `backend/app/domain/recomendacao.py`, `backend/tests/unit/domain/test_recomendacao.py`, `backend/tests/unit/agente/ferramentas/test_recomendacao.py` (só ajuste de expectativas) | #249 |
| T3 | Pagamento: regra do débito e entrada do pagamento misto | 1 | — | `backend/app/domain/pagamento.py`, `backend/tests/unit/domain/test_pagamento.py` | #250 |
| T4 | Cadastro: campos novos do perfil, moedas e regra do débito (migration 0015, config, API, OpenAPI) | 2 | T3 | `backend/migrations/versions/0015_catalogo_cadastro.py`, `backend/app/application/config/*`, `backend/app/adapters/outbound/db/{models,config}.py` (e repositórios de config), `backend/app/adapters/inbound/http/{config,schemas_config}.py`, `backend/openapi.json`, `frontend/src/lib/api/*` (gerado), testes de config | #251 |
| T5 | Estoque: cores limpas, "mais N", lista a pedido, conferência ao vivo unificando a cor e item 9 | 2 | T1 | `backend/app/application/agente/ferramentas/estoque.py`, `backend/app/application/estoque_ao_vivo.py`, `backend/app/application/agente/texto_resposta.py`, `backend/app/application/agente/ferramentas/__init__.py`, testes deles (`test_estoque_cores.py` novo) | #252 |
| T6 | Agente: perguntas laterais (nota fiscal, garantia por tipo, juros, débito, moeda, misto, outras informações) | 3 | T3, T4 | `backend/app/domain/intencoes.py`, `backend/app/application/agente/turno/perguntas.py`, `backend/app/application/agente/ferramentas/preco.py`, `backend/app/application/agente/prompt.py`, `backend/app/application/agente/templates/sistema_base.md`, snapshot do prompt, testes deles | #253 |
| T7 | Painel: campos novos no passo Perfil e no passo Pagamento | 3 | T4 | `frontend/src/features/onboarding/{passo-perfil,passo-pagamento,conversores,formulario}.ts(x)` e testes | #254 |

**Arquivos compartilhados e dono por onda:**
- `pyproject.toml`/`uv.lock`: ninguém.
- Migrations: T4 (onda 2).
- `openapi.json` e cliente TS: T4 (onda 2).
- Snapshot do prompt: T6 (onda 3).

**Ondas:**
- onda 1: T1, T2 e T3;
- onda 2: T4 e T5;
- onda 3: T6 e T7.

## Riscos e decisões
- **Níveis por regra de nome** podem errar modelos novos → testes parametrizados com os modelos do estoque da loja demo e da tabela de troca. Modelo sem regra fica sem nível conhecido e sem equivalente, em vez de equivalente errado.
  - Regra Samsung: S, Z e Note = topo; S FE e A5x–A7x = intermediário; A0x–A3x (com sufixo "s"), M e F = entrada.
  - Apple como hoje: Pro e Pro Max = topo; base, Plus e Air = intermediário; SE, mini, "e", 11 e anteriores = entrada.
- **"Mais novos primeiro" entre marcas** — decisão: `ano_lancamento` pelo nome. Motivo: o número da geração não se compara entre linhas (A21 contra S24 foi a causa do erro).
- **"Outras informações" é texto livre** e o LLM lê o texto → o bloco do prompt diz para não usar preço, desconto ou prazo de pagamento dali. O filtro de valores que não vieram de ferramenta continua valendo.
- **Débito com regra NORMAL e loja que repassa a taxa** — decisão: NORMAL ignora a taxa do débito (a loja absorve), por escolha explícita do dono no painel.
- **Pagamento misto** usa `EntradaMaisCredito` com a entrada sem desconto do Pix, como já é hoje (decisão do PRD). A entrada maior ou igual ao preço vira a sugestão de Pix total.
- **Custo:** nenhum caso novo no roteiro real nesta milestone. O teto continua em US$ 0,70.

## Fora do escopo técnico
- Conversão de moeda e cotação.
- Campo próprio de embalagem.
- Nível como coluna no banco (continua calculado pelo nome).

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-05 | Rascunho inicial |
| 2026-12-05 | Aprovada pelo dono; issues #248–#254 |

## Decisões da implementação
- **#248:**
  - **`faixa_do_modelo`:** devolve `Faixa | None`.
    - Marca com regras que não casa continua intermediário.
    - Marca sem regras que não casa nas regras gerais fica com nível desconhecido (`None`), e `equivalentes` devolve `[]`.
  - **Níveis da Samsung:** S FE, A4x e A8x–A9x são intermediário, além de A5x–A7x. Z, Flip, Note e S seguido de número são topo.
  - **`ano_lancamento` (Galaxy A/M):** 2019 + último dígito (A21s = 2020, A55 = 2024). A0x usa 2018 + dígito. S10 e anteriores usam 2009 + N.
  - **Cor curta:** só com a paleta Apple do modelo e só quando o nome está contido numa única cor ("Titanium" sozinho continua desconhecida).
- **#249:**
  - **`acima`:** é o mais barato entre o degrau de capacidade e o de modelo, até orçamento + 15%. Aqui o limite de 25% do upsell não vale (`limitar_upsell=False`).
  - **Motivo:** vem do `Upsell`.
- **#250:**
  - **Validação estrita:** o `RegrasPreco.__post_init__` levanta `DescontoDebitoInvalido` com percentual diferente de 0 fora da regra `desconto`. A #251 zera o percentual ao montar e valida na entrada da config (422).
  - **Base do desconto:** com a regra `desconto`, o percentual incide sobre a base (preço menos desconto, troca e entrada).
- **#251:**
  - **`moedas`:** `Moeda` e `ConfigPagamento.moedas` ficam em `application/config/modelos.py`, e `PagamentoLoja.moedas` volta no GET.
  - **OpenAPI:** fica em `frontend/src/lib/api/openapi.json`.
  - **Regra do débito no painel:** é gravada pelo PUT de **preço**, porque vive em `regras_preco`. Por isso a UI dela vai para o `passo-preco.tsx`, e não para o `passo-pagamento.tsx`; a #254 ganhou esse arquivo. O `passo-preco.tsx` já preserva a regra no salvar.
  - **Perda no PUT:** um PUT de perfil ou de pagamento sem os campos novos os zera. A #254 manda sempre os campos.
- **#252:**
  - **Nome da cor:** é o canônico se algum item da cor já o traz; senão fica como a loja escreve.
  - **Cor ausente:** "não informada" e vazio nunca viram opção. A saída traz `cor_a_confirmar` e `instrucao_cor`.
  - **Contagens:** `outras_cores` e `outras_capacidades`.
  - **Lista completa:** `todas_as_cores` devolve `lista_completa`.
  - **Item 9:**
    - o filtro pega estoque, consulta, sistema ou busca seguidos de "indisponível", "fora do ar" ou "instável";
    - não pega se no meio vem modelo, aparelho, produto, cor etc. "Esse modelo está indisponível" fica;
    - o `erro` do `EstoqueIndisponivel` virou "resposta pendente".
- **#253:**
  - **Moedas no turno:** `ContextoTurno` ganhou `moedas`, preenchido por `processar_conversa` a partir de `obter_pagamento()`. O gancho `perguntas.py` junta perfil e moedas num adaptador `_PerfilDoTurno`.
  - **`consultar_preco`:**
    - mantém `parcelamento` e acrescenta `cartao`, `debito`/`debito_recusado`, `misto`/`misto_recusado` e `sugestao_pix_total`;
    - com `forma` pedida, só o valor dessa forma ganha destaque.
  - **Perguntas:**
    - "desconto no débito" não gera `DESCONTO`;
    - `PRECO` sai quando há `DEBITO`, `JUROS` ou `MISTO` na mesma frase;
    - `NOTA_FISCAL` e `MOEDA` entram em `FAQ`, com a frase acrescentada se o modelo não cobrir.
  - **Garantia por tipo:** a regra fica em `garantias_da_loja` (`intencoes.py`), usada pelo prompt e pelo FAQ.
  - **Tamanho do prompt:** teto com `EXTRA_M23_CARACTERES = 800` e `EXTRA_M23_PALAVRAS = 120` (`test_prompt_metodo.py`).
- **#254:**
  - **Regra do débito:** fica no passo Preço, que busca `GET /config/pagamento` e esconde o cartão Débito com `aceita_debito=false`, preservando os valores no PUT.
  - **Texto antigo de garantia:** continua no PUT do perfil.
