# Tech-spec 038 — Taxas da maquininha puxadas do ERP (Mercado Phone)

- **Status:** aprovado em 2026-12-15
- **PRD:** [prd.md](prd.md)
- **Formato:** tarefa com subtarefas ([EQ-144](https://otochpower.atlassian.net/browse/EQ-144))
- **Branch:** `task/038-taxas-erp`

## Resumo da solução
Uma função pura do domínio monta a `TabelaTaxas` a partir das formas de pagamento do ERP: o nome define crédito ou débito
e a bandeira, e entre formas duplicadas fica a maior taxa. O adaptador do Mercado Phone lê `list_payment_methods` (já na
allowlist). Um caso de uso novo, `SincronizarTaxasErp`, roda logo depois do estoque em cada sincronização (botão e cron),
com falha isolada: se ele falhar, o estoque não é afetado, e vice-versa. O estado "as taxas vêm do ERP" fica na
`conexao_erp`. A API passa a recusar a edição e a importação das taxas enquanto elas vierem do ERP, e o painel mostra a
grade só para leitura, com o selo, e a opção liga/desliga em Ajustes.

## Arquitetura
| Camada | O que entra | Arquivos |
|---|---|---|
| domain | `FormaPagamentoErp`, `TaxasDoErp`, `montar_taxas_erp` (classificação pelo nome, bandeira, maior taxa, avisos); `ConexaoErp` ganha `usar_taxas_erp`, `taxas_do_erp`, `taxas_sincronizadas_em`, `taxas_avisos` | `backend/app/domain/taxas_erp.py` (novo), `backend/app/domain/conexao_erp.py` |
| application | porta `FonteTaxasErp` e `FontesTaxasPorLoja`; caso de uso `SincronizarTaxasErp`; chamada dele em `SincronizarEstoqueErp`; `TaxasVemDoErp` em `atualizar_taxas` e na importação; desligar a opção libera a grade | `backend/app/application/taxas_erp.py` (novo), `application/estoque_erp.py`, `application/config/{portas,memoria,conexao_erp,casos_de_uso}.py`, `application/importacao/importar.py` |
| adapters / infra | `FonteEstoqueMercadoPhone.ler_formas_pagamento` (paginado) e `mapear_forma_pagamento`; repositório da conexão com os campos novos; rota de taxas com a origem; `PUT config/erp` com `usar_taxas_erp`; 409 `taxas_do_erp`; composição | `adapters/outbound/mercadophone/{fonte,mapear}.py`, `adapters/outbound/db/{conexao_erp,models}.py`, `adapters/inbound/http/{config,schemas_config,conexao_erp,schemas_conexao_erp,erros}.py`, `infra/{composicao,mercadophone}.py` |
| frontend | grade de taxas só para leitura com o selo **Do ERP**, a data e os avisos; opção **Usar as taxas do cartão do ERP** em Ajustes > Conexão com o ERP | `frontend/src/features/onboarding/{grades.ts,passo-grade.tsx}`, `frontend/src/features/configuracoes/erp-config.tsx` (+ `erp.ts`) |
| agente / prompt | nada muda: o agente já lê `obter_taxas` a cada turno | — |

## Contratos
```python
# backend/app/domain/taxas_erp.py
@dataclass(frozen=True, slots=True)
class FormaPagamentoErp:
    nome: str
    ativa: bool
    taxas: tuple[tuple[int, Decimal], ...]   # (parcela, percentual) como veio do ERP

@dataclass(frozen=True, slots=True)
class TaxasDoErp:
    tabela: TabelaTaxas | None       # None = o ERP não tem nenhuma taxa de cartão utilizável
    avisos: tuple[str, ...]          # "O ERP não tem taxa de débito", "Forma 'Crediário' ignorada: ..."

def montar_taxas_erp(formas: Sequence[FormaPagamentoErp]) -> TaxasDoErp: ...
```
Regras de `montar_taxas_erp` (texto sem acento, minúsculo, por palavras):
- inativa → ignorada sem aviso; "debito" no nome → débito (vale a taxa da parcela 1); senão "credito", "cartao" ou um
  nome de bandeira (`Bandeira` e os aliases de `bandeira.py`) → crédito (parcelas 1..21); senão (pix, dinheiro, aparelho,
  boleto…) → ignorada sem aviso;
- bandeira no nome → só aquela bandeira; sem bandeira → genérica;
- por (chave, bandeira): a maior entre as formas específicas; sem específica, a maior entre as genéricas; sem nenhuma, a
  maior entre as bandeiras que vieram para aquela chave (assim as 5 bandeiras ficam sempre preenchidas e a Mastercard,
  que é a referência do checklist e do "igual", nunca falta);
- parcela fora de 1..21 ou percentual negativo → descartado, com aviso; forma de cartão com `taxas` vazia → aviso;
- aviso para o débito ausente e para as parcelas de crédito que faltam entre 1 e a maior que veio.

```python
# backend/app/application/taxas_erp.py
class FonteTaxasErp(Protocol):
    async def ler_formas_pagamento(self, system_unit_id: int) -> list[FormaPagamentoErp]: ...

class FontesTaxasPorLoja(Protocol):
    async def para_loja(self, loja_id: UUID) -> FonteTaxasErp | None: ...

@dataclass(frozen=True, slots=True)
class ResultadoTaxasErp:
    loja_id: UUID
    status: Literal["aplicado", "sem_taxas", "desligado", "erro"]
    avisos: tuple[str, ...]

class SincronizarTaxasErp:
    async def sincronizar(self, conexao: ConexaoErp) -> ResultadoTaxasErp: ...
```
- `desligado` (`usar_taxas_erp = False`): não lê o ERP nem muda nada.
- `aplicado`: `salvar_taxas` com a tabela do ERP + `registrar_taxas(loja, do_erp=True, em, avisos)`, num commit só.
- `sem_taxas`: não toca a tabela; `registrar_taxas(do_erp=False, …)` (se vinha do ERP, a grade volta a ser editável com
  os últimos valores) com o aviso "O ERP não tem taxas de cartão; vale a grade/planilha".
- `erro` (qualquer exceção, chave recusada inclusive): nada muda na tabela nem no `taxas_do_erp`; só
  `taxas_avisos` = ["Não foi possível ler as taxas do ERP: <motivo>"]. Nunca propaga.
- `SincronizarEstoqueErp` recebe `taxas: SincronizarTaxasErp | None` e chama `taxas.sincronizar(conexao)` para cada
  conexão em `sincronizar` e `sincronizar_vencidas`, **depois** do estoque e qualquer que seja o resultado dele.
- `RepositorioConexaoErp.registrar_taxas(loja_id, *, do_erp: bool | None, em: datetime, avisos: Sequence[str])`
  (`do_erp=None` = não mexe na flag). `salvar` da conexão grava `usar_taxas_erp`; ao gravar `False`, também zera `taxas_do_erp`.
- `CasosDeUsoConfig.atualizar_taxas` levanta `TaxasVemDoErp` quando a conexão da loja tem `usar_taxas_erp and taxas_do_erp`.
  A importação `taxas` nesse caso grava só as regras de preço e o relatório avisa "Taxas ignoradas: vêm do ERP".

Endpoints:
- `GET /lojas/{id}/config/taxas` → `TaxasSchema` ganha `origem: "erp" | "planilha"`, `sincronizadas_em: datetime | null`, `avisos: list[str]`.
- `PUT /lojas/{id}/config/taxas` → **409** `{"codigo": "taxas_do_erp", "mensagem": "As taxas vêm do ERP. Para editar, desligue 'Usar as taxas do cartão do ERP' em Ajustes."}`.
- `GET/PUT /lojas/{id}/config/erp` → campo `usar_taxas_erp: bool` (padrão `true`) no corpo e na resposta; a resposta também traz `taxas_do_erp`.
- Resposta de `POST .../config/erp/sincronizar` → o relatório ganha `taxas: {status, avisos}`.

## Dados e migrations
Migration `0027_taxas_erp.py` (ou o próximo número livre na hora da execução: a M46, EQ-229, também planeja uma 0027) em `conexao_erp`: `usar_taxas_erp boolean NOT NULL DEFAULT true`, `taxas_do_erp boolean NOT NULL DEFAULT false`,
`taxas_sincronizadas_em timestamptz NULL`, `taxas_avisos jsonb NOT NULL DEFAULT '[]'`. Sem backfill: a próxima sincronização de cada
loja preenche. `downgrade` remove as 4 colunas. A tabela `taxas` não muda.

## Critério de aceite → teste
| Critério (PRD) | Teste | Tipo |
|---|---|---|
| ERP com crédito genérico 1–12x e débito → tabela igual à do ERP, selo e grade travada | `tests/unit/application/test_sincronizar_taxas_erp.py::test_aplica_tabela_do_erp`, `frontend/.../passo-grade.test.tsx` (selo e sem edição) | unit / componente |
| Bandeira no nome, genérica, duplicadas, só cartão | `tests/unit/domain/test_taxas_erp.py` (uma linha por regra da tabela do PRD) | unit |
| ERP fora ou chave recusada → taxas não mudam e avisa | `test_sincronizar_taxas_erp.py::test_falha_mantem_tabela`, `test_sincronizar_estoque_erp.py::test_falha_das_taxas_nao_derruba_estoque` | unit |
| ERP sem taxas → segue planilha; se vinha do ERP, volta com os últimos valores | `test_sincronizar_taxas_erp.py::test_sem_taxas_*` | unit |
| Opção desligada → nada muda, grade editável | `test_sincronizar_taxas_erp.py::test_desligado`, `test_conexao_erp_api.py::test_desligar_libera_grade`, `erp-config.test.tsx` | unit / componente |
| Salvar grade ou importar planilha com taxas do ERP → recusa | `tests/unit/adapters/test_config_taxas_api.py`, `tests/unit/importacao/test_importar.py` | unit |
| Parcela de 12x da IA bate com a taxa do ERP | `test_sincronizar_taxas_erp.py::test_parcela_12x_usa_taxa_do_erp` (sincroniza no repositório em memória e calcula com `parcela_ate`) | unit |
| Mapeamento de `list_payment_methods` com resposta gravada | `tests/contract/test_mercadophone_formas_pagamento.py` (resposta real da loja do hackathon, sem taxas, + resposta no formato documentado com taxas) | contract |
| Persistência dos campos novos | `tests/integration/test_conexao_erp_sql.py`, `tests/integration/test_migration_0027.py` | integration |

## Plano de tarefas
| T | Título | Onda | Depende de | Arquivos (posse) | Jira |
|---|---|---|---|---|---|
| T1 | Domínio: montar a tabela de taxas a partir das formas do ERP | 1 | — | `backend/app/domain/taxas_erp.py`, `backend/tests/unit/domain/test_taxas_erp.py` | EQ-263 |
| T2 | Schema e persistência: campos de taxas na conexão do ERP | 1 | — | `backend/migrations/versions/0027_taxas_erp.py`, `backend/app/domain/conexao_erp.py`, `backend/app/adapters/outbound/db/{models,conexao_erp}.py`, `backend/app/application/config/{portas,memoria}.py`, testes desses arquivos | EQ-264 |
| T3 | Adaptador Mercado Phone: ler as formas de pagamento | 2 | T1 | `backend/app/adapters/outbound/mercadophone/{fonte,mapear}.py`, `backend/tests/mercadophone_falso.py`, `backend/tests/contract/test_mercadophone_formas_pagamento.py` (+ fixture gravada) | EQ-265 |
| T4 | Sincronização, trava de edição e API | 2 | T1, T2 | `backend/app/application/taxas_erp.py`, `backend/app/application/estoque_erp.py`, `backend/app/application/config/{casos_de_uso,conexao_erp}.py`, `backend/app/application/importacao/importar.py`, `backend/app/adapters/inbound/http/{config,schemas_config,conexao_erp,schemas_conexao_erp,erros}.py`, `backend/app/infra/{composicao,mercadophone}.py`, `backend/openapi.json`, `frontend/src/lib/api/schema.d.ts`, testes desses arquivos | EQ-266 |
| T5 | Painel: grade do ERP só leitura e opção em Ajustes | 3 | T4 | `frontend/src/features/onboarding/{grades.ts,passo-grade.tsx}`, `frontend/src/features/configuracoes/{erp-config.tsx,erp.ts}`, testes desses arquivos | EQ-267 |

**Arquivos compartilhados e dono por onda:** `pyproject.toml`/`uv.lock`: ninguém (sem dependência nova) · migrations: T2 · `openapi.json` + cliente TS: T4.

T4 usa a porta `FonteTaxasErp` com um fake nos testes; a composição (`infra/mercadophone.py`) liga a fonte real de T3 (mesma onda, arquivos separados: T4 só depende do nome do método `ler_formas_pagamento`, fixado no contrato acima).

## Riscos e decisões
- **Formato real com taxas não visto** (a loja do hackathon não tem taxas) → contrato gravado no formato documentado; antes de
  ligar numa loja real, conferir com uma leitura só de `list_payment_methods` na chave de Achei/Laviola (passo manual depois
  do merge; o smoke não muda nesta spec) e ajustar as regras de nome se preciso.
- **Nome que não indica crédito nem débito** (ex.: "Stone 12x") → ignorado sem aviso, pela regra "só cartão". Se as lojas
  usarem nomes assim, ajustamos as palavras na próxima rodada (é uma constante no domínio).
- **Um nome com duas bandeiras** ("Visa/Master") → vale para as duas.
- **Leitura extra por sincronização** → uma chamada `list_payment_methods` (poucas formas, uma página); sem impacto no
  rate limit visto.
- Estado na `conexao_erp`, e não na tabela `taxas` — motivo: a origem é da loja inteira, e só existe com o ERP conectado;
  apagar a conexão apaga a origem e a grade volta a ser editável.
- Desligar a opção não apaga as taxas — motivo: decisão do PRD (a grade volta com os últimos valores).

## Fora do escopo técnico
- Mudar o cálculo de preço/parcela (`pagamento.py`) ou o prompt.
- Ler repasse, "sem juros" e regra do débito do ERP (não existem lá).
- Cron separado para as taxas.

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-15 | Rascunho inicial |
| 2026-12-15 | Implementada: testes nos arquivos reais; resultado das taxas só na resposta do "Sincronizar agora"; `PUT /config/erp` sem `usar_taxas_erp` mantém o valor; a mesma `FontesErpMercadoPhone` serve estoque e taxas (ligação feita na integração) |
