# Tech-spec 044 — Ligar e desligar a IA da loja em Ajustes

- **Status:** aprovado em 2026-12-15
- **PRD:** [prd.md](prd.md)
- **Formato:** tarefa com subtarefas (EQ-311)
- **Branch:** `task/044-ia-liga-desliga`

## Resumo da solução
Uma coluna nova `lojas.ia_pausada` (bool, padrão `false`), separada de `situacao_agente`. A regra fica no domínio: a IA atende só com a loja `liberado` **e** sem a pausa do dono. O `GuardaLiberacao`, que já é a trava única do turno, do vigia, da varredura, do retorno e do follow-up, passa a considerar a pausa, então todos ficam calados sem mexer em cada um. O simulador continua ignorando as duas coisas. Há uma rota de loja para ler e gravar a pausa, com o dono e o admin autorizados, e o `GET /admin/lojas` ganha `ia_pausada`. No painel, o interruptor fica no topo de Ajustes e o selo aparece na tela Lojas.

## Arquitetura
| Camada | O que entra | Arquivos |
|---|---|---|
| domain | `ia_pode_responder(situacao, *, e_simulador, pausada=False)`: com `pausada`, só o simulador responde | `backend/app/domain/onboarding.py` |
| application | `SituacaoLojas.atual` devolve também a pausa; `GuardaLiberacao` usa; casos de uso `ler_ia`/`definir_pausa` | `backend/app/application/onboarding/{portas,guarda}.py`, `backend/app/application/onboarding/ia_loja.py` (novo) |
| adapters / infra | coluna + migration; repositório lê/grava; rota `GET/PUT /lojas/{loja_id}/ia`; `ia_pausada` no `GET /admin/lojas` | `backend/migrations/versions/0028_ia_pausada.py`, `backend/app/adapters/outbound/db/{modelos,onboarding}.py`, `backend/app/adapters/inbound/http/ia_loja.py` (novo), `admin_operacao.py`, `schemas_painel.py`, `main.py` (router) |
| frontend | interruptor no topo de Ajustes com confirmação e estados travados; selo na tela Lojas | `frontend/src/features/configuracoes/ia-loja.tsx` (novo), `configuracoes.tsx`, `frontend/src/features/lojas/*` |

## Contratos
```python
# domain/onboarding.py
def ia_pode_responder(situacao: SituacaoAgente, *, e_simulador: bool, pausada: bool = False) -> bool
#   simulador → True; pausada → False; senão situacao is LIBERADO

# application/onboarding/portas.py — SituacaoLojas.atual passa a devolver (situacao, enviado_em, pausada)
# (ou um NamedTuple `SituacaoAtual`); todos os chamadores atualizados na T1.
```
- `GET /lojas/{loja_id}/ia` → `200 {situacao: SituacaoAgente, pausada: bool, ligada: bool}`; 404 loja inexistente. `ligada` = `situacao == liberado and not pausada`.
- `PUT /lojas/{loja_id}/ia` corpo `{pausada: bool}` → `200` com o mesmo corpo do GET. Grava em qualquer situação (a pausa vale quando a loja estiver liberada). Router com `dependencies=[Depends(loja_autorizada)]` (dono e admin).
- `GET /admin/lojas` → cada item ganha `ia_pausada: bool`.
- `openapi.json` e o cliente TS regenerados (dono: T1).

## Dados e migrations
`0028_ia_pausada`: `ALTER TABLE lojas ADD COLUMN ia_pausada boolean NOT NULL DEFAULT false`. O downgrade remove a coluna. As lojas existentes ficam `false`, então nada muda para elas.

## Critério de aceite → teste
| Critério (PRD) | Teste | Tipo |
|---|---|---|
| Desligada: a IA não responde e o follow-up não sai | `tests/unit/domain/test_onboarding.py` (`ia_pode_responder` com `pausada`); `tests/unit/application/test_guarda*.py` (`situacao_ia` → `nao_liberada`, `loja_liberada` falso, `ia_liberada` falso) | unit |
| Religada: responde a próxima | mesmos, com `pausada=False` | unit |
| Simulador responde com a pausa | `test_onboarding.py` / guarda com `e_simulador` | unit |
| Suspensa/aguardando: travado com o motivo | `ia-loja.test.tsx` | componente |
| Dono e admin usam a rota | `tests/integration/test_ia_loja_api.py` (+ `test_migration_0028.py`) (GET/PUT, 404) + varredura `test_rotas_protegidas.py` | integração |
| Selo na tela Lojas | `GET /admin/lojas` com `ia_pausada` (integração) + teste da tela Lojas | integração + componente |
| Suspender e liberar não apagam a pausa | `test_ia_loja.py` / repositório: `definir(situacao)` não toca `ia_pausada` | integração |
| Confirmação ao desligar; reverte em falha | `ia-loja.test.tsx` | componente |

## Plano de tarefas
| T | Título | Onda | Depende de | Arquivos (posse) | Jira |
|---|---|---|---|---|---|
| T1 | Pausa da IA pelo dono no servidor (domínio, guarda, coluna, rota, admin) | 1 | — | `backend/app/domain/onboarding.py`, `backend/app/application/onboarding/{portas,guarda,ia_loja}.py`, `backend/migrations/versions/0028_ia_pausada.py`, `backend/app/adapters/outbound/db/{modelos,onboarding}.py`, `backend/app/infra/situacao_lojas.py`, `backend/app/adapters/inbound/http/{ia_loja,admin_operacao,schemas_painel}.py`, `backend/app/main.py`, testes correspondentes, `backend/openapi.json`, `frontend/src/lib/api/schema.d.ts` | EQ-312 |
| T2 | Interruptor em Ajustes e selo na tela Lojas | 2 | T1 | `frontend/src/features/configuracoes/ia-loja.tsx` (+ teste), `configuracoes.tsx`, `configuracoes.test.tsx`, `frontend/src/features/lojas/*` (lista e teste) | EQ-313 |

**Arquivos compartilhados e dono por onda:** migration e `openapi.json` + cliente TS: T1.

## Riscos e decisões
- **Ao religar, a varredura não responde o que chegou calado** (revisão do PR #482): o turno grava o evento `ia_calada` (`{"mensagem_id"}` da última entrada consumida) sempre que a situação é `nao_liberada`, e a consulta da varredura exclui essa entrada. Vale para as três situações (pausa, suspensão e aguardando liberação): uma mensagem que chegou com a loja suspensa também deixa de ser respondida depois de liberar (antes, se tivesse menos de 2 h, era). Janela conhecida: se o job do turno de uma mensagem da pausa só rodar depois de religar (fila atrasada), ela é respondida.
- Desvios da execução (EQ-312, aceitos): a porta tem `obter` (não `atual`) e passa a devolver `SituacaoAtual(situacao, enviado_em, pausada)`; o router usa `loja_autorizada_admin_altera` (o admin também grava; `PUT /lojas/{id}/ia` entrou em `ESCRITAS_DO_ADMIN`); `GET /admin/lojas` mora em `admin.py`; o modelo é `models.py`; o OpenAPI fica em `frontend/src/lib/api/openapi.json`; `ResumoLoja` ganhou `ia_pausada`.
- **Migration 0028 em paralelo com a spec 042** (outra sessão, `0028_cadastro_erp`, ainda sem PR). Quem entrar na `main` depois ajusta o `down_revision` e o número (ex.: `0029`) no rebase, como em CLAUDE.md §5 ("duas heads").
- **`SituacaoLojas.atual` muda de forma** → todos os chamadores (guarda, comandos do cliente, simulador) são atualizados na T1; os testes de contrato do repositório cobrem a pausa.
- **Comandos do cliente (`/ia`)** usam `ia_liberada`: com a pausa, a IA fica calada, como na suspensão (decisão do PRD: "igual à suspensão").
- A pausa **não** entra no `situacao_agente`, para a equipe continuar liberando e suspendendo sem apagar a escolha do dono.

## Fora do escopo técnico
- Aviso ao vendedor e retomada das mensagens ao religar.

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-15 | Rascunho inicial |
| 2026-12-15 | Desvios da EQ-312 registrados em Riscos e decisões |
| 2026-12-15 | Implementada (EQ-312 e EQ-313); o interruptor do design system mostra "Ligado/Desligado" |
| 2026-12-15 | Revisão do PR #482: evento `ia_calada` e a exclusão na varredura |
