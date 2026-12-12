# Tech-spec 033 — Erros apontados pela loja e regras da equipe

- **Status:** implementado em 2026-12-12 (M43)
- **PRD:** [prd.md](prd.md)
- **Formato:** milestone `M43 — Erros apontados e regras da equipe` (épico SCRUM-193 no Jira; SCRUM-142 é filha do épico e fecha no merge)
- **Branch:** `milestone/m43-erros-apontados`

## Resumo da solução
Duas entidades novas: **apontamento** (a loja marca uma mensagem da IA com a correção; a equipe decide) e **regra da equipe** (texto por loja, só o admin edita, até 30 de até 300 caracteres). O domínio guarda as regras de validação e de transição de situação. A API tem rotas de loja (apontar, editar ou retirar enquanto pendente, listar, ler regras) e de admin (fila anonimizada, contador, decidir com nota e regra opcional, CRUD das regras). As regras entram no bloco da loja do prompt (fora do prefixo cacheado), lidas a cada turno, como a config. No painel: botão, formulário e selo nas mensagens da IA (Conversas e simulador), lista "Erros apontados" e regras só para leitura em Configurações. No admin: fila com filtros, decisão, contador no menu e editor de regras por loja.

## Arquitetura
| Camada | O que entra | Arquivos |
|---|---|---|
| domain | `SituacaoApontamento`, `OrigemApontamento`, validação de correção/motivo, `pode_editar`, `decidir` (transição só a partir de pendente); `validar_regra`, `LIMITE_REGRAS = 30`, `TAMANHO_MAX_REGRA = 300` | `domain/apontamentos.py` |
| application | portas `RepositorioApontamentos`, `RepositorioRegrasEquipe`; casos `CasosApontamentosLoja` (apontar, editar, retirar, listar) e `CasosApontamentosAdmin` (fila anonimizada, contar pendentes, decidir); `CasosRegrasEquipe` (listar para a loja, criar, editar, apagar) | `application/apontamentos.py`, `application/regras_equipe.py` |
| adapters | tabelas, repositórios SQL; routers de loja e de admin; schemas | `adapters/outbound/db/{models,apontamentos,regras_equipe}.py`, `adapters/inbound/http/{apontamentos,apontamentos_admin,schemas_apontamentos}.py`, `infra/dependencias.py`, `main.py` (registro) |
| agente / prompt | `montar_sistema(..., regras_equipe=())` com o bloco "# Regras da equipe para esta loja"; o turno e o redator do follow-up leem as regras | `application/agente/prompt.py`, `application/agente/processar_conversa.py`, `application/followup.py` (só a chamada do `montar_sistema`), montagem em `infra/` |
| frontend loja | `BotaoApontarErro` + formulário, `SeloApontamento`, lista `/erros-apontados`, seção "Regras da equipe" (só leitura) em Configurações | `features/apontamentos/*`, `features/inbox/conversa.tsx`, `features/simulador/chat-web.tsx`, `app/erros-apontados/*`, `features/configuracoes/regras-equipe.tsx` |
| frontend admin | fila `/apontamentos` (filtros loja e situação, decisão com nota e regra), contador no menu, editor de regras por loja | `features/apontamentos-admin/*`, `app/apontamentos/*`, `components/layout/nav-items.ts` |

## Contratos
```python
# domain/apontamentos.py
class SituacaoApontamento(StrEnum):
    PENDENTE = "pendente"; VIROU_REGRA = "virou_regra"; NAO_E_ERRO = "nao_e_erro"; RESOLVIDO = "resolvido"
class OrigemApontamento(StrEnum):
    CONVERSA = "conversa"; SIMULADOR = "simulador"
TAMANHO_MAX_CORRECAO = 2000; TAMANHO_MAX_MOTIVO = 1000; TAMANHO_MAX_NOTA = 1000
LIMITE_REGRAS = 30; TAMANHO_MAX_REGRA = 300
class ApontamentoInvalido(Exception): campo: str; mensagem: str
class ApontamentoTravado(Exception): ...          # editar/retirar/decidir fora de pendente
class LimiteDeRegras(Exception): ...
def validar_apontamento(correcao: str, motivo: str | None) -> tuple[str, str | None]: ...
def validar_regra(texto: str) -> str: ...
def conferir_limite_regras(quantidade_atual: int) -> None: ...
def pode_editar(situacao: SituacaoApontamento) -> bool: ...
```
Endpoints (JSON; erros 422 com `campo`, 409 para travado ou limite, 404 para inexistente ou de outra loja):
- Loja (`dependencies=[Depends(loja_autorizada)]`):
  - `POST /lojas/{loja_id}/apontamentos` `{mensagem_id, correcao, motivo?}` → 201 `Apontamento`. A mensagem precisa ser da loja, com `autor = ia`. A origem (conversa ou simulador) é deduzida da conversa.
  - `GET /lojas/{loja_id}/apontamentos?situacao=&conversa_id=&pagina=` → lista (texto original sem anonimizar, nota da equipe).
  - `PATCH /lojas/{loja_id}/apontamentos/{id}` `{correcao, motivo?}` → só pendente (409).
  - `DELETE /lojas/{loja_id}/apontamentos/{id}` → só pendente (409).
  - `GET /lojas/{loja_id}/regras-equipe` → lista só para leitura.
- Admin (`dependencies=[Depends(admin_autorizada)]`):
  - `GET /admin/apontamentos?loja_id=&situacao=&pagina=` → fila com o texto original, a correção e o motivo **anonimizados** (`domain/anonimizar.py`, com os nomes do lead).
  - `GET /admin/apontamentos/pendentes` → `{total}`.
  - `POST /admin/apontamentos/{id}/decisao` `{situacao, nota?, regra?}` → só a partir de pendente. Com `situacao = virou_regra` e `regra`, cria a regra da loja (limite e tamanho validados), ligada ao apontamento.
  - `GET/POST /admin/lojas/{loja_id}/regras-equipe`, `PUT/DELETE /admin/lojas/{loja_id}/regras-equipe/{id}`.
- Prompt: `montar_sistema(perfil, config, marcas, formas, voz=None, regras_equipe: Sequence[str] = ())`. Com regras, o fim do bloco da loja ganha "# Regras da equipe para esta loja" com uma regra por linha. O prefixo cacheado não muda.

## Dados e migrations
- `0024_apontamentos_regras_equipe`:
  - `apontamentos`: `id`, `loja_id` (FK lojas, cascade), `conversa_id` (FK conversas, **SET NULL**), `mensagem_id` (FK mensagens, SET NULL), `usuario_id` (FK usuarios, SET NULL), `origem`, `texto_original` (cópia), `correcao`, `motivo`, `situacao` (CHECK), `nota_equipe`, `decidido_por` (FK usuarios, SET NULL), `decidido_em`, `criado_em`, `atualizado_em`. Índices `(loja_id, situacao, criado_em)` e `(situacao, criado_em)`.
  - `regras_equipe`: `id`, `loja_id` (FK lojas, cascade), `texto` (CHECK de tamanho entre 1 e 300), `apontamento_id` (FK apontamentos, SET NULL), `criado_por` (FK usuarios, SET NULL), `criado_em`, `atualizado_em`. Índice `loja_id`. O limite de 30 por loja fica no domínio.
  - O `downgrade` apaga as duas tabelas.
- **Atenção:** `tests/integration/test_migration_conversa_unica.py::test_fks_para_conversas_conhecidas` lista as FKs para `conversas`. A FK nova entra nessa lista (a T1 atualiza o teste). A 0022 já rodou, então nada muda nela.

## Critério de aceite → teste
| Critério (PRD) | Teste | Tipo |
|---|---|---|
| Apontar salva pendente com tudo; selo | `tests/unit/domain/test_apontamentos.py`, `tests/integration/test_apontamentos_api.py::test_apontar_mensagem_da_ia`, `features/apontamentos/botao-apontar.test.tsx` | unit + integration + componente |
| Correção vazia não salva | `test_apontamentos.py::test_correcao_obrigatoria`, `test_apontamentos_api.py::test_correcao_vazia_422`, teste do formulário | unit + integration + componente |
| Editar/retirar só pendente | `test_apontamentos.py::test_pode_editar`, `test_apontamentos_api.py::test_editar_decidido_409` | unit + integration |
| Fila filtra, anonimiza, contador | `tests/integration/test_apontamentos_admin_api.py::test_fila_filtra_e_anonimiza`, `::test_contador_pendentes`, `features/apontamentos-admin/fila.test.tsx`, teste do menu | integration + componente |
| Decisão com nota visível à loja | `test_apontamentos_admin_api.py::test_decidir_com_nota`, `test_apontamentos_api.py::test_loja_ve_decisao_e_nota` | integration |
| Regra vale na próxima mensagem, só na loja | `tests/unit/application/agente/test_prompt.py::test_regras_da_equipe_no_bloco_da_loja`, `tests/unit/application/agente/test_processar_regras_equipe.py` (duas lojas) | unit |
| Limite de 30 e de 300 caracteres | `test_apontamentos.py::test_limite_regras`, `::test_regra_longa`, `tests/integration/test_regras_equipe_api.py` | unit + integration |
| Loja vê as regras sem editar | `test_regras_equipe_api.py::test_loja_le_regras`, `features/configuracoes/regras-equipe.test.tsx` | integration + componente |
| Autorização | `tests/unit/test_rotas_protegidas.py` (varredura existente) e testes 403 de admin | unit + integration |

## Plano de tarefas
| T | Título | Onda | Depende de | Arquivos (posse) | Jira |
|---|---|---|---|---|---|
| T1 | Domínio, tabelas e repositórios | 1 | — | `domain/apontamentos.py`, `adapters/outbound/db/models.py`, `adapters/outbound/db/{apontamentos,regras_equipe}.py`, portas em `application/apontamentos.py` e `application/regras_equipe.py` (só os Protocols e os tipos), `migrations/versions/0024_*.py`, `tests/integration/test_migration_conversa_unica.py` (a lista de FKs), testes de domínio e de repositório | SCRUM-194 |
| T2 | Casos de uso e API de loja e de admin | 2 | T1 | `application/apontamentos.py`, `application/regras_equipe.py` (casos), `adapters/inbound/http/{apontamentos,apontamentos_admin,schemas_apontamentos}.py`, `infra/dependencias.py`, `main.py`, `openapi.json` + cliente TS, testes de API | SCRUM-195 |
| T3 | Regras da equipe no prompt | 2 | T1 | `application/agente/prompt.py`, `application/agente/processar_conversa.py`, `application/followup.py` (só a chamada do `montar_sistema`), `infra/composicao.py` (montagem da leitura das regras), testes de prompt e de turno | SCRUM-196 |
| T4 | Painel da loja: apontar, selo, lista e regras | 3 | T2 | `features/apontamentos/*`, `features/inbox/conversa.tsx`, `features/simulador/chat-web.tsx`, `app/erros-apontados/*`, `features/configuracoes/regras-equipe.tsx` (+ onde a seção entra em Configurações), item de menu da loja, testes | SCRUM-197 |
| T5 | Painel do admin: fila, decisão, contador e editor de regras | 3 | T2 | `features/apontamentos-admin/*`, `app/apontamentos/*`, `components/layout/nav-items.ts` (e o teste), `app/titulos*` se preciso, testes | SCRUM-198 |

**Arquivos compartilhados e dono por onda:** migration e `models.py`: T1 (onda 1) · `openapi.json` + cliente TS e `infra/dependencias.py`: T2 (onda 2) · `application/apontamentos.py`/`regras_equipe.py`: T1 (só portas e tipos, onda 1), T2 (onda 2) · `nav-items.ts`: T5; o item de menu da loja vai para a T4 só se não estiver em `nav-items.ts`; se estiver, a T5 inclui os dois itens · `pyproject.toml`/`uv.lock`: nenhuma.

## Riscos e decisões
- **Regras no prompt da loja sem teste pago** (decisão do dono). Mitigação: a regra é só conversa (o código continua decidindo preço, troca e etapas). O bloco diz que a regra não muda preço, desconto nem disponibilidade. O roteiro fake roda no CI.
- **Texto original com dado pessoal** → a fila do admin anonimiza na leitura, sem perder o original, que a loja vê.
- **Bloco da loja maior** → no máximo 30 × 300 caracteres (~9 KB). Fica fora do prefixo cacheado, como o "Outras informações".
- **FK nova para `conversas`** → o teste de FKs da 0022 é atualizado na T1.
- **Rotas de loja**: `loja_autorizada` em todo o router (varredura `test_rotas_protegidas.py`).

## Fora do escopo técnico
- Aprendizado automático, embeddings ou busca de correções parecidas.
- Notificação por e-mail.

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-12 | Rascunho inicial |
| 2026-12-12 | Onda 2: rotas de admin das regras com `{id}` no caminho (`/admin/lojas/{id}/regras-equipe`) para a varredura de rotas de loja; `regra` com situação diferente de `virou_regra` → 422; `virou_regra` sem regra só decide; origem `simulador` = canal webchat ou telefone `demo:`; leitura das regras no turno por porta própria do agente (`LeitorRegrasEquipe`) e vale também no redator do follow-up e na retomada do retorno da IA; apontar só com login da loja |
| 2026-12-12 | Onda 3: o admin não vê o item de menu da loja (só o dele, com contador); no simulador o botão aparece quando a depuração casa a resposta com a mensagem gravada. Nomes de arquivos de teste finais em `docs/apps/apontamentos.md`. Implementada |
