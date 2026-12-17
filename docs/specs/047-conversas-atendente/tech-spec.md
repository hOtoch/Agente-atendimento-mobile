# Tech-spec 047 — Conversas do jeito do atendente

- **Status:** aprovado em 2026-12-15 · implementado em 2026-12-16
- **PRD:** [prd.md](prd.md)
- **Formato:** tarefa com subtarefas (EQ-332)
- **Branch:** `task/047-conversas-atendente`, criada da `main` **depois do merge da 046** (sem empilhar)

## Resumo da solução
O card da conversa (`GET /leads`) ganha:
- `ultima_mensagem_em`, para a ordem;
- a **pendência humana** de quem está logado: o selo Nova, as mensagens não vistas e "aguardando sem vendedor".

A pendência é calculada por uma função de domínio sobre dois dados novos:
- `leads.vendedor_atribuido_em`, gravado por um gatilho no banco sempre que `vendedor_id` muda;
- `leads_vistos`, que guarda por login a última vez que a pessoa abriu a conversa.

O painel:
- marca a conversa como vista ao abrir;
- mostra o bloco "Precisa de você";
- dá ao gerente o filtro por vendedor.

Um provedor no shell mantém o número de pendências no menu e no título da aba e toca o som e a notificação, em qualquer tela.

No celular, a conversa aberta vira uma tela cheia.

## Arquitetura
| Camada | O que entra | Arquivos |
|---|---|---|
| domain | `Pendencia` e `pendencia_de(...)` (Nova, não vistas e aguardando sem vendedor, para quem pede); `precisa_de_voce(p)`; `ordenar_por_atividade` | `backend/app/domain/pendencia.py` (novo) |
| application | `CasosPainel.listar` monta a pendência por card para o `Solicitante` (046); `marcar_visto`; `contar_pendencias`; porta `VistosLead` | `backend/app/application/painel/{casos_de_uso,portas,memoria}.py` |
| adapters / infra | migration (`leads_vistos`, `leads.vendedor_atribuido_em` e o gatilho); consultas com `max(mensagens.criado_em)` e a contagem de não vistas; rotas `POST .../visto` e `GET .../pendencias` | `backend/migrations/versions/0032_vistos.py`, `backend/app/adapters/outbound/db/{painel,vistos}.py`, `backend/app/adapters/inbound/http/{painel,schemas_painel}.py` |
| frontend | ordem e blocos da Lista, selos (`SeloPendencia` no design system), filtro do gerente, marcar visto; `PendenciasProvider` no shell (número no menu e na aba, som por Web Audio, notificação, botões Ativar avisos e Silenciar); conversa em tela cheia no celular (`TelaCheiaMovel` no design system) | `frontend/src/features/inbox/`, `frontend/src/components/layout/`, `frontend/src/components/ui/{selo-pendencia,tela-cheia-movel}.tsx`, `frontend/src/lib/avisos/` |
| agente / prompt | nada | — |

## Contratos
```python
# domain/pendencia.py
@dataclass(frozen=True)
class Pendencia:
    nova: bool                    # atribuída ao vendedor do login, sem visto dele depois da atribuição
    nao_vistas: int               # mensagens do cliente depois do último visto do login (só nas atribuídas a ele)
    aguardando_sem_vendedor: bool # dono == "vendedor" e vendedor_id nulo
    nova_do_vendedor: bool        # só para o gerente: o vendedor dono (com login) ainda não abriu

def pendencia_de(*, papel, vendedor_do_login, dono, vendedor_do_lead, atribuido_em: datetime | None,
                 visto_do_login: datetime | None, visto_do_dono: datetime | None, dono_tem_login: bool,
                 mensagens_cliente: Sequence[datetime]) -> Pendencia: ...
def precisa_de_voce(p: Pendencia) -> bool:  # nova or nao_vistas > 0 or aguardando_sem_vendedor
```
Regras da função:
- `atribuido_em` nulo (atribuição anterior a esta spec) → `nova = False`, e as não vistas contam só depois do primeiro visto.
- O admin geral recebe sempre a `Pendencia` vazia.

Contrato da API:
- **`CardLead`** ganha `ultima_mensagem_em: datetime | None` e `pendencia: {nova, nao_vistas, aguardando_sem_vendedor, nova_do_vendedor}`. `GET /leads` mantém as colunas por etapa. A Lista ordena por `ultima_mensagem_em ?? criado_em`, decrescente.
- **`POST /lojas/{id}/leads/{lead}/visto`** → 204. Grava `leads_vistos(lead_id, usuario_id, visto_em = now())` com upsert. É no-op para o admin (204 sem gravar). Conversa que o vendedor não vê → 404 (046).
- **`GET /lojas/{id}/leads/pendencias`** → `{total: int, leads: [uuid]}`: as conversas com `precisa_de_voce` do login. É usado pelo shell.
- **SSE**: sem evento novo. Em `DonoMudou` e `MensagemNova` (autor cliente), o provedor busca `pendencias` de novo, com espera de 300 ms para juntar rajadas. A Lista atualiza o card localmente: o contador sobe com a conversa fechada; com ela aberta, chama `visto`.

## Dados e migrations
Migration `0032_vistos` (só aditiva; segue a `0031_papeis` da 046):
- tabela `leads_vistos`:
  - `lead_id` FK `leads` com `ON DELETE CASCADE`;
  - `usuario_id` FK `usuarios` com `ON DELETE CASCADE`;
  - `visto_em timestamptz`;
  - PK `(lead_id, usuario_id)`.
- `leads.vendedor_atribuido_em timestamptz` nulo, sem backfill (o antigo conta como visto).
- gatilho `BEFORE UPDATE OF vendedor_id ON leads`: com `NEW.vendedor_id IS DISTINCT FROM OLD.vendedor_id` e `NEW.vendedor_id IS NOT NULL`, grava `NEW.vendedor_atribuido_em = now()`. O gatilho pega todos os caminhos que atribuem (distribuição, assumir, avisar sem transferir e celular da loja) sem mexer em cada um.
- índice `mensagens (conversa_id, criado_em)` se a consulta da última mensagem pedir (conferir o `EXPLAIN` com a base de teste).

O downgrade remove o gatilho, a coluna e a tabela.

## Critério de aceite → teste
| Critério (PRD) | Teste | Tipo |
|---|---|---|
| Cliente antigo que acabou de escrever vem antes, também ao recarregar | `tests/integration/test_painel_vistos.py::test_card_traz_ultima_mensagem_em`; `regras.test.ts` "ordena pela última mensagem" | integration / unit |
| Gerente com o filtro "Bruno" vê só as do Bruno; em "Todas", todas | `inbox.test.tsx` "filtro do gerente" | componente |
| Atribuída e nunca aberta → "Precisa de você" com Nova | `tests/unit/domain/test_pendencia.py` (tabela); `lista-conversas.test.tsx` "bloco Precisa de você" | unit / componente |
| Aberta e 2 mensagens novas do cliente → contador 2 | `test_pendencia.py::test_conta_mensagens_do_cliente_depois_do_visto`; `inbox.test.tsx` "contador sobe pelo SSE" | unit / componente |
| Abrir no celular apaga o Nova no computador | `test_painel_vistos.py::test_visto_vale_para_o_login` | integration |
| Número no menu e "(2) Conversas · EquAItor" | `pendencias-provider.test.tsx`; `app-shell.test.tsx` "número ao lado de Conversas" | componente |
| Conversa nova para mim → som e notificação | `pendencias-provider.test.tsx` "toca e notifica só no aumento"; `avisos.test.ts` | componente / unit |
| Silenciado → sem som, com destaque | `pendencias-provider.test.tsx` "silenciado não toca" | componente |
| Gerente ou admin abre a Nova da Ana → continua Nova para a Ana | `test_pendencia.py::test_visto_de_outro_login_nao_conta`; `test_painel_vistos.py::test_admin_nao_grava_visto` | unit / integration |
| Celular 375 px: tela cheia, resposta visível, sem rolagem lateral, seta volta | `conversa.test.tsx` "tela cheia no celular"; `tela-cheia-movel.test.tsx`; conferência no navegador na avaliação local | componente / manual |

## Plano de tarefas
| T | Título | Onda | Depende de | Arquivos (posse) | Jira |
|---|---|---|---|---|---|
| T1 | Pendência no servidor: migration, domínio, card com a última mensagem e a pendência, `visto` e `pendencias` | 1 | 046 na `main` | `backend/migrations/versions/0032_vistos.py`, `backend/app/domain/pendencia.py`, `backend/app/application/painel/*`, `backend/app/adapters/outbound/db/{painel,vistos,models}.py`, `backend/app/adapters/inbound/http/{painel,schemas_painel}.py`, `openapi.json` + cliente TS | EQ-338 |
| T2 | Lista do atendente: ordem, "Precisa de você", selos, filtro do gerente, marcar visto | 2 | T1 | `frontend/src/features/inbox/{inbox,lista-conversas,use-inbox,regras}.ts(x)`, `frontend/src/components/ui/selo-pendencia.tsx` | EQ-339 |
| T3 | Avisos no shell: número no menu e na aba, som, notificação, Ativar avisos e Silenciar | 2 | T1 | `frontend/src/components/layout/{app-shell,nav-items}.tsx`, `frontend/src/components/layout/pendencias-provider.tsx` (novo), `frontend/src/lib/avisos/` (novo) | EQ-340 |
| T4 | Conversa em tela cheia no celular | 3 | T2 | `frontend/src/features/inbox/conversa.tsx`, `frontend/src/features/inbox/inbox.tsx` (só o encaixe da grade no celular), `frontend/src/components/ui/tela-cheia-movel.tsx` | EQ-341 |

**Arquivos compartilhados e dono por onda:**
- `pyproject.toml`/`uv.lock`: nenhum.
- Migrations: T1.
- `openapi.json` + cliente TS: T1.
- `inbox.tsx`: T2 na onda 2 e T4 na onda 3.

## Riscos e decisões
- **Gatilho no banco para `vendedor_atribuido_em`** — motivo: há vários caminhos que gravam `vendedor_id` (distribuição, assumir, avisar sem transferir, celular da loja). Um gatilho pega todos, e um teste de integração por caminho garante que a coluna anda.
- **Som por Web Audio (um bipe curto gerado no navegador)** — motivo: sem arquivo de áudio. O navegador bloqueia o som até o primeiro clique; o provedor só toca depois de uma interação e não mostra erro.
- **A notificação só é pedida pelo botão "Ativar avisos"**. Se for negada, o botão some (`Notification.permission === "denied"`).
- **O som toca só no aumento do total** de pendências, ou numa mensagem nova do cliente numa conversa minha que não está aberta. Ao reconectar o SSE, o total é recarregado em silêncio.
- **A consulta da Lista ficou mais pesada** (última mensagem e não vistas por card) → uma consulta agregada por loja, com o índice se o `EXPLAIN` pedir. As lojas hoje têm centenas de leads, não milhares.

## Fora do escopo técnico
- Push com o painel fechado (service worker) e app instalado.
- O Quadro e o Hoje não mudam, além do recorte por papel da 046.

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-15 | Rascunho inicial |
| 2026-12-16 | Implementação da T1 (EQ-338). Desvios aceitos:<br>- migration `0032_vistos`, porque a `0031` é da 046;<br>- o `POST .../visto` fica num `router_visto` com a guarda `loja_autorizada_equipe_admin_altera`: o admin recebe 204 sem gravar;<br>- assumir e responder pelo painel marcam a conversa como vista pelo próprio login;<br>- o marco das não vistas é o maior entre o visto do login e `vendedor_atribuido_em`;<br>- o gatilho só grava quando `vendedor_id` passa a um vendedor não nulo;<br>- o caso de uso se chama `CasosPainel.pendencias` e devolve `ResumoPendencias(total, leads)`;<br>- só o `GET /leads` calcula a `pendencia` do card; os outros cards a trazem vazia. |
