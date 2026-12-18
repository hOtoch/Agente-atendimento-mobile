# Tech-spec 058 — Etapa "Estoque e fotos" de Minha loja para lojas com ERP

- **Status:** aprovado em 2026-12-17
- **PRD:** [prd.md](prd.md)
- **Formato:** tarefa com subtarefas ([EQ-446](https://otochpower.atlassian.net/browse/EQ-446))
- **Branch:** `task/058-estoque-e-fotos-com-erp`

## Resumo da solução
"Loja com ERP" passa a ser uma regra só: **há conexão com o ERP salva** (`conexao_erp` existe). O backend usa essa regra em
três lugares: o checklist da etapa (pronta com 1+ aparelho; com 0, pendência que manda para a tela Estoque), a trava de
escrita do estoque (grade e planilha recusam com `EstoqueVemDoErp`, 409, no molde do `TaxasVemDoErp` da spec 038) e um campo
novo `origem` em `GET /config/estoque`. O mapeamento de SKU deixa de contar para a aba `estoque`. No painel, a etapa vira
"Estoque e fotos", o mapeamento sai da tela, e com `origem = "erp"` a etapa troca a grade e a planilha pelo quadro "Seu
estoque vem do ERP" (lê `GET /config/estoque` e `GET /cadastro-erp`), mantendo as fotos.

## Arquitetura
| Camada | O que entra | Arquivos |
|---|---|---|
| domain | aba `estoque` exige só o item `estoque` do checklist (sai `mapeamento_sku` de `_POR_CHECKLIST`); texto de pendência do modo ERP | `backend/app/domain/onboarding.py` |
| application | `CasosDeUsoConfig.estoque_vem_do_erp(loja)`; `EstoqueVemDoErp`; `atualizar_estoque` recusa; `checklist` usa a regra nova em `_item_estoque`; `obter_estoque` devolve também a origem; importação da planilha de estoque recusa | `backend/app/application/config/casos_de_uso.py`, `backend/app/application/importacao/importar.py` |
| adapters / infra | `origem` em `EstoqueSchema` (só saída); handler 409 `estoque_do_erp`; OpenAPI e cliente TS regenerados | `backend/app/adapters/inbound/http/{config.py,schemas_config.py,erros.py}`, `frontend/src/lib/api/{openapi.json,schema.d.ts}` |
| frontend | rótulo "Estoque e fotos"; sem `GRADE_MAPEAMENTO` na etapa; modo ERP com `QuadroEstoqueErp` + `FotosEstoque`; recusa 409 mostrada na grade | `frontend/src/features/onboarding/{onboarding.tsx,passos.ts,quadro-estoque-erp.tsx}` |

## Contratos
```python
# backend/app/application/config/casos_de_uso.py
class EstoqueVemDoErp(Exception):
    """A loja tem conexao com o ERP salva: o estoque e regravado pela sincronizacao."""
    # str(exc) == "O estoque desta loja vem do ERP. Para mudar um aparelho, use a tela Estoque."

class CasosDeUsoConfig:
    async def estoque_vem_do_erp(self, loja_id: UUID) -> bool:
        """Ha conexao com o ERP salva (conexoes_erp.obter(loja) is not None), ativa ou nao."""

    async def obter_estoque(self, loja_id: UUID) -> list[LinhaEstoqueLocal]  # sem mudanca (o agente le a cada turno)
    async def obter_estoque_da_loja(self, loja_id: UUID) -> EstoqueDaLoja  # NamedTuple(linhas, origem: Literal["erp", "loja"]), usado pela rota
    async def atualizar_estoque(...)  # levanta EstoqueVemDoErp antes de validar/gravar
```
- `GET /lojas/{loja_id}/config/estoque` → `EstoqueSchema` ganha `origem: Literal["erp", "loja"]` (só na saída; o
  `PUT` ignora o campo se vier). Clientes antigos continuam lendo `estoque`.
- `PUT /lojas/{loja_id}/config/estoque` com ERP → **409** `{"codigo": "estoque_do_erp", "mensagem": "<texto>", "erros":
  [{"campo": "estoque", ...}]}` (mesmo formato do `taxas_do_erp`). Nada é gravado.
- Importação `tipo=estoque` com ERP → relatório com o erro `estoque` e o mesmo texto, sem gravar (o caminho de relatório da
  importação, como os outros erros de validação; o 409 não se aplica aqui).
- Checklist (`_item_estoque(itens, erp)`):
  - sem ERP: como hoje;
  - com ERP e `itens >= 1`: ok, detalhe `"{n} aparelho(s) vindos do ERP."`;
  - com ERP e `itens == 0`: pendente, detalhe `"confirme os aparelhos pendentes na tela Estoque"` (vira a pendência da aba
    pelo `f.detalhes`).
  O item `mapeamento_sku` continua na lista do checklist (rota antiga `GET /onboarding/checklist`), mas não entra em
  `_POR_CHECKLIST[Aba.ESTOQUE]`.
- `IntegracaoEstoque.erp_configurado` deixa de ser lido pelo checklist (a regra é a conexão salva); a porta fica para o
  `skus_externos_sem_mapeamento` do ERP simulado.

## Dados e migrations
Nenhuma. A regra lê `conexao_erp`; `mapeamento_sku` fica como está.

## Tela (T2)
- `passos.ts`: o passo `estoque` passa a `rotulo: "Estoque e fotos"`, `titulo: "Estoque e fotos"`, descrição "Os aparelhos à
  venda e as fotos que a IA manda." (a Revisão e a trilha leem daqui).
- `onboarding.tsx`, `case "estoque"`: carrega a origem (`GET /config/estoque`):
  - `loja`: `AdiarReuniao` com a planilha, a grade `GRADE_ESTOQUE` e `FotosEstoque` (sem `GRADE_MAPEAMENTO`);
  - `erp`: `AdiarReuniao` sem `planilha`, `rotuloPreencher="Ver o estoque do ERP"`, `preencher` = `QuadroEstoqueErp` +
    `FotosEstoque`;
  - carregando: `Skeleton`; erro: aviso "Não foi possível carregar o estoque" com "Tentar de novo".
- `quadro-estoque-erp.tsx` (`QuadroEstoqueErp`, só componentes de `components/ui` e tokens):
  - "{n} aparelho(s) no estoque" (linhas do `GET /config/estoque`);
  - última sincronização de `GET /cadastro-erp` (`ultima_sincronizacao_em`, `ultimo_status`): "hoje às 19h10" no fuso de
    Brasília com o formatador de datas que o painel já usa; `ultimo_status` de falha → "A última sincronização falhou" e link
    "Ver a conexão com o ERP" (`/configuracoes?ajuste=erp`); sem data → "Ainda não sincronizou";
  - pendentes (`pendentes.length`): "{n} aparelho(s) esperam você", só se > 0;
  - botão "Abrir o Estoque" → `/estoque-erp` (a tela abre em Pendentes);
  - falha só do `GET /cadastro-erp` → o quadro mostra a contagem e esconde sincronização e pendentes.
- `GRADE_MAPEAMENTO` deixa de ser importada pela etapa (a definição pode ficar em `grades.ts` se outro lugar usar; se não,
  sai com os testes dela).
- Recusa 409 ao salvar a grade (tela antiga aberta numa loja que acabou de conectar): a grade mostra a `mensagem` do erro,
  como já faz com os erros da API.

## Critério de aceite → teste
| Critério (PRD) | Teste | Tipo |
|---|---|---|
| Loja com ERP vê o quadro (54 aparelhos, sincronização, pendentes, botão) e as fotos, sem grade, planilha nem mapeamento | `frontend/src/features/onboarding/onboarding.test.tsx` (modo ERP) e `quadro-estoque-erp.test.tsx` | componente |
| "Abrir o Estoque" leva a `/estoque-erp` | `quadro-estoque-erp.test.tsx` | componente |
| ERP com 0 aparelhos → pendente com o texto; 1+ → pronta | `backend/tests/unit/config/test_casos_de_uso.py` e `tests/unit/domain/test_onboarding.py` | unit |
| PUT do estoque e planilha recusados com ERP, estoque intacto | `tests/unit/config/test_casos_de_uso.py`, `tests/unit/importacao/test_importar.py`, `tests/unit/adapters/test_config_estoque_api.py` (409 `estoque_do_erp`) | unit |
| Loja sem ERP: grade, planilha e fotos, sem mapeamento; salvar e importar como hoje | `onboarding.test.tsx` (modo loja) e os testes atuais de estoque | componente / unit |
| Mapeamento não deixa a etapa pendente | `tests/unit/domain/test_onboarding.py` | unit |
| "Estoque e fotos" na trilha, título e Revisão | `passos.test.ts` / `onboarding.test.tsx` | componente |
| Última sincronização com falha mostra a falha e o link da conexão | `quadro-estoque-erp.test.tsx` | componente |
| `GET /config/estoque` devolve `origem` | `tests/unit/adapters/test_config_estoque_api.py` e `test_openapi.py` | unit |

(Os nomes exatos seguem os arquivos de teste que já existem para cada área; o operário ajusta e a spec é corrigida no PR.)

## Plano de tarefas
| T | Título | Onda | Depende de | Arquivos (posse) | Jira |
|---|---|---|---|---|---|
| T1 | Backend: estoque vem do ERP (checklist, trava, `origem`) | 1 | — | `backend/app/domain/onboarding.py`, `backend/app/application/config/casos_de_uso.py`, `backend/app/application/config/memoria.py`, `backend/app/application/importacao/importar.py`, `backend/app/adapters/inbound/http/{config.py,schemas_config.py,erros.py}`, testes do backend, `frontend/src/lib/api/{openapi.json,schema.d.ts}` | EQ-447 |
| T2 | Painel: etapa "Estoque e fotos" com o quadro do ERP | 2 | T1 | `frontend/src/features/onboarding/{onboarding.tsx,passos.ts,quadro-estoque-erp.tsx,grades.ts}` e testes deles | EQ-448 |

**Arquivos compartilhados e dono por onda:** `pyproject.toml`/`uv.lock`: ninguém · migrations: ninguém · `openapi.json` +
cliente TS: T1.

## Riscos e decisões
- **Loja que conecta o ERP perde a edição manual na hora**, mesmo antes da primeira sincronização → é o comportamento
  aprovado (a primeira sincronização apagaria tudo de qualquer jeito); o quadro mostra "Ainda não sincronizou".
- **ERP simulado (desenvolvimento)** também tem `conexao_erp` → entra no modo ERP; a loja demo sem conexão continua no modo
  loja. O mapeamento continua gravado para o simulado.
- **Contagem pelo `GET /config/estoque` inteiro** (até mais de mil linhas) → a etapa e as fotos já leem essa rota hoje; um
  resumo próprio fica para quando pesar.
- Decisão: a regra é a **conexão salva**, não a sincronização ativa — motivo: qualquer sincronização (manual ou automática)
  regrava o estoque.
- Decisão: a trava fica no caso de uso (`atualizar_estoque`) e na importação, como a das taxas — motivo: um só lugar decide,
  e a rota e a planilha herdam.

## Fora do escopo técnico
- Remover a tabela `mapeamento_sku`, suas rotas ou o `IntegracaoEstoque`.
- Endpoint de resumo do estoque.
- Mudanças na tela `/estoque-erp`.

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-17 | Rascunho inicial |
| 2026-12-17 | Aprovada pelo dono |
| 2026-12-17 | EQ-447: `obter_estoque` fica como estava (o agente lê a cada turno) e a origem vem de `obter_estoque_da_loja`; nomes reais dos arquivos de teste |
