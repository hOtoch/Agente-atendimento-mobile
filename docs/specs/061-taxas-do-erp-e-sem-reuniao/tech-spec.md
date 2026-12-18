# Tech-spec 061 — Taxas do ERP com botão de puxar e o fim do "Vou ver na reunião"

- **Status:** aprovado em 2026-12-18
- **PRD:** [prd.md](prd.md)
- **Formato:** tarefa com subtarefas (EQ-465), duas ondas: backend (contrato) e depois duas partes do painel em paralelo
- **Branch:** `task/061-taxas-do-erp-e-sem-reuniao`

## Resumo da solução
1. **Backend (T1).** Caso de uso novo `PuxarTaxasErp` em `application/taxas_erp.py`: confere conexão e chave, religa `usar_taxas_erp` se estiver desligado e chama o `SincronizarTaxasErp` que já existe (só as taxas, sem estoque). Rota nova `POST /lojas/{loja_id}/config/taxas/puxar-erp`. O `GET /config/taxas` ganha `erp_conectado` (conexão salva **e** chave colada), que decide se o botão aparece. No mesmo commit sai o "na reunião": `ABAS_ADIAVEIS`, `FatosOnboarding.adiadas`, `EstadoAba.adiada/adiavel`, `salvar_adiadas` e a rota `PUT /onboarding/adiadas`; o repositório para de ler `abas_adiadas` (a coluna fica, sem uso).
2. **Painel, aba Taxas (T2).** Quadro de origem no topo da grade de taxas ("Taxas do ERP, atualizadas em …" ou "Taxas digitadas pela loja", mais os avisos) e o botão "Puxar taxas do ERP agora", com confirmação quando as taxas são da loja, retorno na própria aba e recarga da grade.
3. **Painel, sem reunião (T3).** `AdiarReuniao` vira uma escolha só entre planilha e grade (sem pergunta quando há uma opção só, como no WhatsApp); sai o grupo "Para a reunião" da Revisão e o estado `adiada` da trilha.

## Arquitetura
| Camada | O que entra | Arquivos |
|---|---|---|
| domain | `onboarding.py` sem `ABAS_ADIAVEIS`, sem `adiadas` em `FatosOnboarding` e sem `adiada`/`adiavel` em `EstadoAba`: completa = completa pelos dados (T1) | `backend/app/domain/onboarding.py` |
| application | `PuxarTaxasErp` (`disponivel`, `puxar`) e `ResultadoPuxar` em `taxas_erp.py`; `CasosOnboarding` sem `salvar_adiadas`; `RepositorioOnboarding.obter` devolve só as respostas do negócio e perde `salvar_adiadas` (T1) | `backend/app/application/taxas_erp.py`, `backend/app/application/onboarding/{casos_de_uso,portas,memoria}.py` |
| adapters / infra | rota `POST /config/taxas/puxar-erp` no router da conexão com o ERP (mesma autorização de gerente, `loja_autorizada_admin_altera`); `erp_conectado` no `TaxasSchema`; `get_puxar_taxas_erp` em `dependencias.py`; rota `PUT /onboarding/adiadas` e seu schema removidos; `EstadoAbaSchema` sem `adiada`/`adiavel`; repositório SQL do onboarding sem ler/gravar `abas_adiadas`; `openapi.json` e `schema.d.ts` regerados (T1) | `backend/app/adapters/inbound/http/{conexao_erp,config,schemas_config,onboarding,schemas_onboarding}.py`, `backend/app/adapters/outbound/db/onboarding.py`, `backend/app/infra/dependencias.py`, `frontend/src/lib/api/{openapi.json,schema.d.ts}` |
| frontend | `OrigemDasTaxas` + `PuxarTaxasErp` (botão, `DialogoConfirmacao`, mensagem de retorno) na grade de taxas (T2); fim da opção "reunião" no onboarding e na trilha (T3) | ver plano de tarefas |
| agente / prompt | nada | — |

## Contratos
```python
# backend/app/application/taxas_erp.py (T1)
type StatusPuxar = Literal["aplicado", "sem_taxas", "erro"]

@dataclass(frozen=True, slots=True)
class ResultadoPuxar:
    status: StatusPuxar
    avisos: tuple[str, ...]

class PuxarTaxasErp:
    def __init__(self, conexoes: RepositorioConexaoErp, credenciais: RepositorioCredencialErp,
                 sincronizar: SincronizarTaxasErp, *, commit: Acao | None = None) -> None: ...

    async def disponivel(self, loja_id: UUID) -> bool:
        """Conexão salva e chave colada: o botão aparece."""

    async def puxar(self, loja_id: UUID) -> ResultadoPuxar:
        """Levanta ConexaoErpNaoConfigurada (sem conexão) ou LojaSemChaveErp (sem chave).
        Com usar_taxas_erp=False, liga a opção (salvar + commit) antes de sincronizar.
        Nunca sincroniza o estoque. O status do SincronizarTaxasErp é repassado
        ('desligado' não acontece, porque a opção foi ligada antes)."""
```
- **`POST /lojas/{loja_id}/config/taxas/puxar-erp`** (sem corpo) → 200
  `{"status": "aplicado"|"sem_taxas"|"erro", "avisos": [str], "taxas": TaxasSchema}` (o `taxas` é o mesmo do `GET /config/taxas`, já depois de puxar).
  Erros: 404 loja inexistente; 409 `conexao` (sem conexão salva) e 409 `sem_chave` (sem chave), com os mesmos códigos e mensagens do `POST /config/erp/sincronizar`. ERP fora ou chave recusada **não** é erro HTTP: 200 com `status="erro"` e o motivo em `avisos`.
- **`GET /lojas/{loja_id}/config/taxas`** ganha `erp_conectado: bool` (só leitura; `false` sem conexão ou sem chave). O `PUT` aceita e ignora o campo, como `origem`.
- **`GET /lojas/{loja_id}/onboarding`**: `EstadoAbaSchema` perde `adiada` e `adiavel`. **`PUT /lojas/{loja_id}/onboarding/adiadas`** deixa de existir (404/405).
- Textos do painel (T2), por status: `aplicado` → "Taxas atualizadas do ERP"; `sem_taxas` → "O ERP não tem taxas de cartão cadastradas; vale a grade"; `erro` → "Não foi possível puxar as taxas do ERP" + o motivo (o aviso que veio). Confirmação (só quando `origem = "planilha"`): título "Trocar pelas taxas do ERP?", texto "As taxas da grade serão trocadas pelas do ERP."
- Quadro de origem (T2): `origem = "erp"` → "Taxas do ERP" + "Atualizadas em <formatarData(sincronizadas_em)>" (sem data: só "Taxas do ERP"); `origem = "planilha"` → "Taxas digitadas pela loja". Os avisos aparecem abaixo nos dois casos. Botão só com `erp_conectado`.

## Dados e migrations
Nenhuma migration. A coluna `onboarding.abas_adiadas` fica no banco sem leitura nem escrita (o modelo SQLAlchemy pode manter o campo); como ninguém lê, as marcas antigas deixam de valer na hora e a etapa vazia volta a pendente. Apagar a coluna fica para uma limpeza futura: manter a coluna deixa o rollback automático do CD voltar à versão anterior sem quebrar.

## Critério de aceite → teste
| Critério (PRD) | Teste | Tipo |
|---|---|---|
| Origem ERP com data e grade só leitura | `frontend/src/features/onboarding/origem-taxas.test.tsx::mostra taxas do ERP com a data` | componente |
| Origem loja e grade editável | `origem-taxas.test.tsx::mostra taxas digitadas pela loja` | componente |
| Botão só com o ERP conectado | `origem-taxas.test.tsx::sem erp_conectado não mostra o botão`; `backend/tests/unit/application/test_puxar_taxas_erp.py::test_disponivel_*`; `tests/unit/adapters/test_taxas_api.py::test_get_taxas_erp_conectado` | componente / unit |
| Confirmação, religa a opção e aplica | `origem-taxas.test.tsx::com taxas da loja pede confirmação e puxa`; `test_puxar_taxas_erp.py::test_puxar_religa_opcao_desligada`, `::test_puxar_aplica` | componente / unit |
| ERP sem taxas mantém a grade | `test_puxar_taxas_erp.py::test_puxar_sem_taxas_nao_mexe_na_tabela`; `origem-taxas.test.tsx::sem_taxas mostra o aviso` | unit / componente |
| ERP fora ou chave recusada | `test_puxar_taxas_erp.py::test_puxar_erro_mantem_tudo`; `origem-taxas.test.tsx::erro mostra o motivo` | unit / componente |
| Não sincroniza o estoque | `test_puxar_taxas_erp.py::test_puxar_nao_toca_no_estoque` (a fonte de estoque falsa não é chamada); `test_taxas_api.py::test_puxar_erp_rota` | unit |
| 409 sem conexão / sem chave | `test_puxar_taxas_erp.py::test_puxar_sem_conexao`, `::test_puxar_sem_chave`; `test_taxas_api.py::test_puxar_erp_409` | unit |
| Sem "Vou ver isso na reunião" e sem "Para a reunião" | `escolha-do-modo.test.tsx` (era `adiar-reuniao.test.tsx`) `::não oferece a reunião`; `revisao-envio.test.tsx::não tem grupo Para a reunião`; `trilha-etapas.test.tsx` sem o estado `adiada` | componente |
| WhatsApp sem a pergunta | `onboarding.test.tsx::WhatsApp mostra direto a conexão` | componente |
| Marca antiga não vale mais: etapa vazia pendente | `backend/tests/unit/domain/test_onboarding.py::test_aba_vazia_e_pendente_sem_adiamento`; `tests/integration/test_onboarding_sql.py::test_abas_adiadas_gravadas_sao_ignoradas` | unit / integration |
| Rota `PUT /onboarding/adiadas` não existe | `tests/unit/adapters/test_onboarding_api.py::test_rota_adiadas_removida` | unit |

## Plano de tarefas
| T | Título | Onda | Depende de | Arquivos (posse) | Jira |
|---|---|---|---|---|---|
| T1 | Backend: puxar as taxas do ERP e o fim das abas adiadas | 1 | — | `backend/app/application/taxas_erp.py`, `backend/app/application/onboarding/{casos_de_uso,portas,memoria}.py`, `backend/app/domain/onboarding.py`, `backend/app/adapters/inbound/http/{conexao_erp,config,schemas_config,onboarding,schemas_onboarding}.py`, `backend/app/adapters/outbound/db/onboarding.py`, `backend/app/infra/dependencias.py`, testes de backend correspondentes, `frontend/src/lib/api/{openapi.json,schema.d.ts}` | EQ-466 |
| T2 | Painel: origem das taxas e o botão de puxar do ERP | 2 | T1 | `frontend/src/features/onboarding/{origem-taxas.tsx,origem-taxas.test.tsx,passo-grade.tsx,grades.ts}` (e os testes de `passo-grade`/`grades` que existirem) | EQ-467 |
| T3 | Painel: sem "Vou ver isso na reunião" | 2 | T1 | `frontend/src/features/onboarding/{adiar-reuniao.tsx,adiar-reuniao.test.tsx,onboarding.tsx,onboarding.test.tsx,revisao-envio.tsx,revisao-envio.test.tsx,capitulos.ts,capitulos.test.ts,api-falsa.ts,textos.test.tsx}`, `frontend/src/components/ui/{trilha-etapas.tsx,trilha-etapas.test.tsx}`, `frontend/src/app/design/vitrine.tsx` | EQ-468 |

**Arquivos compartilhados e dono por onda:** `pyproject.toml`/`uv.lock`: ninguém · migrations: ninguém · `openapi.json` + cliente TS: T1.

## Riscos e decisões
- Depois da onda 1 o `schema.d.ts` não tem mais `adiada`, e o painel não passa no `typecheck` até a T3 entrar → o operário da T1 roda só os testes do backend; a bateria do painel roda depois da onda 2, e o CI vale para a branch inteira.
- A T2 usa `api-falsa.ts`? Não: os testes da T2 mockam o cliente direto, para não disputar o arquivo com a T3.
- A sincronização automática pode gravar as taxas enquanto o botão roda → `SincronizarTaxasErp` já fecha cada leitura numa transação; a última escrita vence, com os mesmos dados do ERP.
- Rota no router da conexão com o ERP (não no `config.py`) — motivo: herda a autorização de gerente (`loja_autorizada_admin_altera`) e o tratamento de `ConexaoErpNaoConfigurada`/`LojaSemChaveErp` que já está lá.
- `PuxarTaxasErp` reaproveita o `SincronizarTaxasErp` sem mudar seu comportamento — motivo: o cron e o "Sincronizar agora" continuam iguais.
- `AdiarReuniao` pode ser renomeado (ex.: `EscolhaDoModo`) pela T3; a T2 não importa esse componente.

## Fora do escopo técnico
- Migration para apagar `onboarding.abas_adiadas`.
- Mudar `montar_taxas_erp`, o cron ou o "Sincronizar agora".
- Mexer no quadro da Conexão com o ERP (`erp-config.tsx`).

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-18 | Rascunho inicial |
| 2026-12-18 | Implementada: `AdiarReuniao` virou `EscolhaDoModo` (`escolha-do-modo.tsx`); `PuxarTaxasErp` recebe a porta mínima `CredenciaisDaLoja`; o quadro recarrega a grade também em `sem_taxas` (ela volta a ser editável); a dica "Para editar, desligue…" foi para o "?" do quadro. |
