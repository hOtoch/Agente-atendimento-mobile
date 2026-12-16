# Tech-spec 045 — Perfil de atendimento vale na hora, sem teste

- **Status:** aprovado em 2026-12-15
- **PRD:** [prd.md](prd.md)
- **Formato:** tarefa com subtarefas ([EQ-324](https://otochpower.atlassian.net/browse/EQ-324))
- **Branch:** `task/045-perfil-sem-teste`

## Resumo da solução
O envio do formulário cria a versão já **aprovada** (a anterior vira `substituido`), exige o aceite e grava quem enviou. Saem o teste automático inteiro: job, varredura, `TestadorPerfil`, `FilaTestePerfil`, `decidir_teste`, `MOTIVO_POR_CASO`, o limite diário, o `--testar` e `evals/passo/{teste_perfil,voz,perfis}.py`. Também saem as situações `em_teste` e `em_revisao`. A equipe fica só com "derrubar" (recusar a versão em uso, restaurando a anterior). Cada mensagem de saída da IA grava `mensagens.perfil_versao_id`, lido do mesmo perfil que o turno usou. Uma migration promove as versões pendentes e acrescenta as colunas novas.

## Arquitetura
| Camada | O que entra | Arquivos |
|---|---|---|
| domain | `SituacaoPerfil` só com `aprovado`, `recusado`, `substituido`; `NovaVersao` nasce aprovada com `enviado_por`, `aceite_em`, `aceite_texto`; `TEXTO_ACEITE`; `exigir_aceite(aceite: bool)` (erro tipado `AceiteAusente`); `PerfilAtendimento.versao_id: UUID \| None = None`; saem `decidir_teste`, `ResultadoTeste`, `DecisaoTeste`, `MOTIVO_POR_CASO`, `motivo_para_o_dono`, `inicio_do_dia`, `testes_no_dia`, `LIMITE_TESTES_DIA`, `TETO_TESTE_US`, `TENTATIVAS_TESTE_MAX`, `aplicar_decisao` e a transição `aprovar` da equipe | `backend/app/domain/perfil_atendimento.py` |
| application | `CasosPerfilDono.enviar_versao(loja_id, respostas, aceite, enviado_por)` publica na hora; `CasosPerfilEquipe` fica com `ver(loja_id, numero=None)`, `derrubar(loja_id, motivo)` e `versao_da_mensagem(mensagem_id)`; saem `CasosTestePerfil`, `LimiteDeTestesAtingido`, `AprovacaoBloqueada`, `listar_em_revisao`, `registrar_teste`, `aprovar`; portas sem `TestadorPerfil`, `FilaTestePerfil`, `ErroTeste`, `salvar_se_situacao`, `em_teste_desde` | `backend/app/application/perfil_atendimento/{casos_de_uso,portas,memoria,__init__}.py` |
| adapters / infra | SQL sem os métodos do teste, com `enviado_por`/`aceite_*`; `LeitorPerfilAtivo*` preenche `versao_id`; rota de envio com `aceite`; admin: `GET /admin/lojas/{id}/perfil` mostra a versão em uso, `POST .../perfil/recusar` derruba, sai `.../aprovar`; lista de lojas com `perfil_em_uso` no lugar de `perfil_em_analise`; worker sem job e cron do teste; `infra/teste_perfil.py` e a fila saem | `backend/app/adapters/inbound/http/{perfil_atendimento,schemas_perfil_atendimento,admin,admin_operacao}.py`, `backend/app/adapters/outbound/db/{perfil_atendimento,models}.py`, `backend/app/infra/{perfil_atendimento,teste_perfil,worker,composicao,dependencias}.py` |
| registro nas mensagens | `MensagemSaida.perfil_versao_id: UUID \| None = None`; quem monta a saída da IA passa `voz.versao_id`; `registrar_saida` grava a coluna | `backend/app/application/canal.py`, `backend/app/application/agente/processar_conversa.py`, `backend/app/application/{vigia,followup,retorno_ia}.py`, `backend/app/adapters/outbound/db/{processamento,repositorios}.py` |
| frontend | Formulário com o aceite (checkbox obrigatório, texto vindo da API); estado "Em uso desde ... por ..."; versão recusada pela equipe com o motivo; saem os estados de teste, o polling e o 429; tela Lojas: "Derrubar perfil" nas lojas com perfil em uso | `frontend/src/features/perfil-atendimento/*`, `frontend/src/features/onboarding/{aba-atendimento,passo-perfil}.tsx` (+ testes), `frontend/src/app/configuracoes/atendimento/*`, `frontend/src/features/lojas/{perfil-analise,lista-lojas,operacao,rotulos,fixtures}.ts(x)` |
| comando da equipe | `--ver --email x [--versao N]` (com quem enviou e o aceite), `--recusar --email x --motivo` (derruba), `--mensagem <uuid>` (que versão valia naquela resposta, com o formulário e o aceite); saem `--listar`, `--testar` e `--aprovar` | `backend/scripts/perfil_atendimento.py` |
| agente / prompt | Nada muda no prompt nem no bloco "Voz da loja" | — |

## Contratos
```python
# domain/perfil_atendimento.py
TEXTO_ACEITE = (
    "Entendo que as frases e expressões que escrevi serão usadas pela IA com os meus clientes "
    "como estão, e que elas são responsabilidade da loja."
)

class AceiteAusente(Exception): ...           # 422 caminho "aceite"

def exigir_aceite(aceite: bool) -> None: ...   # levanta AceiteAusente se False

class SituacaoPerfil(StrEnum):
    APROVADO = "aprovado"; RECUSADO = "recusado"; SUBSTITUIDO = "substituido"

@dataclass(frozen=True)
class PerfilAtendimento:
    ...                                       # campos atuais
    versao_id: UUID | None = None             # preenchido pelo leitor; fora do formulário

# VersaoPerfil ganha: enviado_por: UUID | None, aceite_em: datetime | None, aceite_texto: str | None
# (None nas versões anteriores a esta spec); perde tentativas_teste e conta_no_limite.

# application/perfil_atendimento/casos_de_uso.py
class CasosPerfilDono:
    async def enviar_versao(self, loja_id: UUID, respostas: RespostasAtendimento,
                            aceite: bool, enviado_por: UUID) -> EstadoPerfil: ...

class CasosPerfilEquipe:
    async def ver(self, loja_id: UUID, numero: int | None = None) -> VersaoPerfil | None: ...
    async def derrubar(self, loja_id: UUID, motivo: str) -> EstadoPerfil: ...   # SemPerfilEmUso
    async def versao_da_mensagem(self, mensagem_id: UUID) -> VersaoPerfil | None: ...

# application/canal.py
@dataclass(frozen=True, slots=True)
class MensagemSaida:
    ...
    perfil_versao_id: UUID | None = None      # só a saída da IA preenche
```
- `POST /lojas/{loja_id}/perfil-atendimento/versoes` — corpo: `RespostasAtendimentoSchema` + `aceite: bool`. 201 `EstadoPerfilSchema` com a versão nova em `vigente`. 422 `{"erros": [{"caminho": "aceite", "mensagem": "Marque o aceite para enviar."}]}` e os 422 atuais. **Sai o 429.** `enviado_por` = usuário logado (dono ou admin).
- `GET /lojas/{loja_id}/perfil-atendimento` — `EstadoPerfilSchema`: `ativo`, `vigente`, `recusada` (a recusada pela equipe mais nova que a vigente, com `motivo_recusa`; substitui `em_andamento`) e `texto_aceite` (o `TEXTO_ACEITE`, para a tela). `VersaoPerfilSchema` ganha `enviado_por_email`, `aceite_em` e `aprovado_em`; o enum `SituacaoPerfil` da API fica com 3 valores.
- `GET /admin/lojas/{id}/perfil` — a versão em uso (número, respostas, texto do prompt, enviado por, aceite em); 404 `sem_perfil_em_uso`.
- `POST /admin/lojas/{id}/perfil/recusar` — `{motivo}` obrigatório (422 sem motivo); derruba a versão em uso e devolve o estado; 404 `sem_perfil_em_uso`. **Sai `.../aprovar`.**
- `GET /admin/lojas` — cada loja com `perfil_em_uso: int | null` (número da versão) no lugar de `perfil_em_analise`.
- Worker: saem `testar_perfil_atendimento` e o cron `varrer_testes_perfil`.

## Dados e migrations
Migration `0030_perfil_sem_teste` (única desta tarefa, dona: T1):
1. `perfis_atendimento`: novas `enviado_por uuid NULL` (FK `usuarios.id` **SET NULL**), `aceite_em timestamptz NULL` e `aceite_texto text NULL`. `tentativas_teste`, `conta_no_limite` e `teste` ficam, sem uso (a migration é só aditiva, para o rollback do CD: o código anterior as lê).
2. **Promoção das pendentes**, por loja: a versão de maior `numero` entre as `em_teste`, as `em_revisao` e as `recusado` **recusadas pelo teste automático** (`aprovado_em IS NULL AND jsonb_array_length(coalesce(teste->'quebrados','[]')) > 0`), desde que seja mais nova que a `aprovado` mais recente, vira `aprovado` (`aprovado_em = decidido_em = now()`, `motivo_recusa = NULL`). A `aprovado` anterior vira `substituido`, e as `em_teste` e `em_revisao` que sobrarem também. As recusas feitas pela equipe (aprovada derrubada, ou `em_revisao` recusada à mão) **não** são promovidas.
3. A CHECK `ck_perfis_atendimento_situacao_valida` continua com as 5 situações (o código anterior ainda grava `em_teste`); o domínio só grava `aprovado`, `recusado` e `substituido`.
4. `mensagens`: nova `perfil_versao_id uuid NULL` (FK `perfis_atendimento.id` **SET NULL**), sem índice (a consulta é por mensagem). NULL = sem perfil, ou mensagem anterior a esta spec (dá para separar pela data da migration).
- `downgrade`: remove as colunas novas. A promoção **não** é desfeita (as versões ficam aprovadas), o que é aceito.
- Dados: em produção são poucas lojas. O teste de migration confere a promoção com 4 lojas: só `em_teste`; `recusado` pelo teste mais nova que a aprovada; aprovada derrubada pela equipe (não volta); e loja sem pendente (não muda).

## Critério de aceite → teste
| Critério (PRD) | Teste | Tipo |
|---|---|---|
| Envio com aceite vale na hora | `tests/unit/application/perfil_atendimento/test_casos_dono.py::test_envio_com_aceite_vira_vigente_e_substitui_a_anterior`; `tests/integration/test_perfil_atendimento_api.py::test_envio_vale_na_hora` | unit / integration |
| Envio sem aceite é recusado | `tests/unit/domain/test_perfil_atendimento.py::test_exigir_aceite`; `test_casos_dono.py::test_envio_sem_aceite_nao_grava`; `test_perfil_atendimento_api.py::test_envio_sem_aceite_422`; `frontend/src/features/perfil-atendimento/formulario-perfil.test.tsx` (botão bloqueado sem o aceite) | unit / integration / componente |
| Nenhum teste nem LLM no envio | `test_casos_dono.py::test_envio_nao_enfileira_nada` (a fábrica não recebe fila nem testador: a assinatura não tem mais essas portas); `tests/unit/infra/test_worker.py::test_worker_sem_job_de_teste_de_perfil` | unit |
| 4º envio do dia é aceito | `test_casos_dono.py::test_sem_limite_diario` | unit |
| Mensagem grava a versão (IA, prontas, vigia, follow-up, retorno) | `tests/unit/agente/test_processar_conversa_voz.py::test_saida_leva_a_versao_do_perfil` e `::test_sem_perfil_saida_sem_versao`; `tests/unit/application/test_vigia.py::test_aviso_leva_a_versao`; `tests/unit/application/test_followup*.py::test_followup_leva_a_versao`; `tests/unit/application/test_retorno_ia*.py::test_retorno_leva_a_versao`; `tests/integration/test_processamento_sql.py::test_registrar_saida_grava_perfil_versao_id` | unit / integration |
| Equipe vê formulário, data e quem aceitou | `tests/unit/scripts/test_perfil_atendimento_cli.py::test_ver_mostra_aceite`, `::test_mensagem_mostra_a_versao`; `tests/unit/adapters/test_admin_operacao_api.py::test_ver_perfil_em_uso` | unit |
| Admin derruba com motivo e restaura a anterior | `test_casos_equipe.py::test_derrubar_restaura_anterior`, `::test_derrubar_sem_anterior_volta_ao_padrao`; `test_admin_operacao_api.py::test_recusar_derruba`; `frontend/src/features/lojas/__tests__/*` (diálogo "Derrubar perfil") | unit / componente |
| Derrubar sem motivo é recusado | `test_casos_equipe.py::test_derrubar_sem_motivo`; `test_admin_operacao_api.py::test_recusar_sem_motivo_422` | unit |
| Pendentes promovidas na publicação | `tests/integration/test_banco.py::test_0030_promove_pendentes_e_reverte` | integration |
| Painel sem "testando", limite e motivo do teste | `frontend/src/features/perfil-atendimento/perfil-atendimento.test.tsx` (estado em uso, recusada pela equipe, sem polling); `onboarding.test.tsx` | componente |
| Worker sem job e varredura | `tests/unit/infra/test_worker.py::test_worker_sem_job_de_teste_de_perfil` | unit |

## Plano de tarefas
| T | Título | Onda | Depende de | Arquivos (posse) | Jira |
|---|---|---|---|---|---|
| T1 | Backend do perfil sem teste: domínio, casos de uso, SQL, migration 0030, rotas do dono e do admin, worker, comando da equipe, remoção do teste e do `evals/passo/{teste_perfil,voz,perfis}.py`, `openapi.json` e cliente TS | 1 | — | `backend/app/domain/perfil_atendimento.py`; `backend/app/application/perfil_atendimento/*`; `backend/app/adapters/inbound/http/{perfil_atendimento,schemas_perfil_atendimento,admin,admin_operacao}.py`; `backend/app/adapters/outbound/db/{perfil_atendimento,models}.py`; `backend/app/infra/{perfil_atendimento,teste_perfil,worker,composicao,dependencias}.py`; `backend/migrations/versions/0030_perfil_sem_teste.py`; `backend/scripts/perfil_atendimento.py`; `backend/evals/passo/{teste_perfil,voz,perfis}.py`; testes desses módulos (`tests/unit/{domain,application/perfil_atendimento,infra,scripts,evals/passo,adapters}`, `tests/contract/*perfis*`, `tests/integration/{test_banco,test_perfil_atendimento_api,test_repositorio_perfis_sql}.py`, `tests/unit/test_rotas_admin.py`); `frontend/src/lib/api/{openapi.json,schema.d.ts}` | EQ-325 |
| T2 | Versão do perfil em cada mensagem da IA | 2 | T1 | `backend/app/application/canal.py`; `backend/app/application/agente/processar_conversa.py`; `backend/app/application/{vigia,followup,retorno_ia}.py`; `backend/app/adapters/outbound/db/{processamento,repositorios}.py`; testes desses módulos | EQ-326 |
| T3 | Painel: aceite, perfil em uso e "Derrubar perfil" no admin | 2 | T1 | `frontend/src/features/perfil-atendimento/*`; `frontend/src/features/onboarding/{aba-atendimento,passo-perfil}.tsx` e os testes delas; `frontend/src/app/configuracoes/atendimento/*`; `frontend/src/features/lojas/*` | EQ-327 |

**Arquivos compartilhados e dono por onda:** `pyproject.toml`/`uv.lock`: ninguém · migrations: T1 · `openapi.json` + cliente TS: T1 (T2 não muda a API).

T1 é grande em linhas, mas a maior parte é remoção. Ela fica numa tarefa só porque tirar o teste e as situações quebra domínio, aplicação, rotas e worker ao mesmo tempo, e cada commit precisa ficar verde.

## Riscos e decisões
- **Jobs `testar_perfil_atendimento` já na fila do Redis no momento do deploy** → o arq loga "função desconhecida" e descarta. A versão dessa loja já foi promovida pela migration. Aceito.
- **Promoção pela migration publica um texto que o teste recusou** (ex.: Demo Celulares) → decisão do dono (PRD). Os filtros de número, valor, promoção e palavrão já valeram no envio.
- **Prova do perfil.** A versão gravada na mensagem vem do **mesmo** `PerfilAtendimento` que montou o prompt (`versao_id` lido junto com o perfil, numa consulta só), e não de uma consulta nova na hora de gravar. Assim, um reenvio no meio do turno não grava a versão errada. As respostas da versão são imutáveis (`salvar` não reescreve `respostas`), então a versão aponta sempre para o texto que valia.
- **Janela aceita no follow-up (EQ-326):** o redator do follow-up lê a voz por conta própria e quem grava a saída lê de novo no mesmo envio; um reenvio do perfil entre as duas leituras gravaria a versão nova com o texto da antiga. No turno da conversa a voz é lida uma vez só. Fechar exigiria passar a voz ao redator (mudar o Protocol). A saída de garantia de um turno que falha antes de ler o perfil e o comando do cliente gravam versão NULL.
- **`aceite_texto` gravado por versão** — motivo: se o texto do aceite mudar, a prova mostra o que o dono aceitou naquele dia.
- **`versao_id` dentro de `PerfilAtendimento`** (e não um tipo novo embrulhando o perfil) — motivo: `ler_voz` e todos os chamadores (turno, vigia, follow-up, retorno) já recebem o perfil. Um campo opcional evita mexer em todas as assinaturas.
- **`--recusar` do comando passa a ser o "derrubar"**: recusa a versão em uso, restaura a anterior (`anterior_a_restaurar`, sem mudança) e exige motivo.
- O `CLAUDE.md` perde a exceção do §1.6 sobre o teste automático do perfil em produção, e a linha do comando no §5 muda. O orquestrador edita o §1.6 e a decisão no `context.md` §10 no PR; o §5 fica com o doc-sync.

## Fora do escopo técnico
- Versão do perfil na tela de conversas do painel.
- O caminho `perfil` do `executar_passo` e a `rubrica_sem_rapport` dos casos de passo ficam como estão (sem uso no CD; servem a um eval com perfil no futuro).
- Remover a coluna `perfis_atendimento.teste` (fica como histórico).

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-15 | Rascunho inicial |
| 2026-12-15 | Migration 0030 só aditiva (mantém `tentativas_teste`, `conta_no_limite` e a CHECK com 5 situações, sem uso), para o rollback do CD do release anterior continuar seguro (apontado pelo doc-sync) |
| 2026-12-15 | Ajustes da EQ-325: `VersaoPerfil` perde `teste` e ganha `enviado_por_email` (só leitura, por LEFT JOIN em `usuarios`); o corpo do envio é `NovaVersaoPerfilSchema` (formulário + `aceite`), a resposta é `EstadoPerfilSchema` e o 422 do aceite vem junto dos erros do formulário; `VersaoPerfilSchema` traz também `aceite_texto`; `GET /admin/lojas/{id}/perfil` devolve a `VersaoPerfilSchema` em uso; portas novas `em_uso()` e `da_mensagem(mensagem_id)` (`MensagemNaoEncontrada`); erro `SemPerfilEmUso`; `perfil_em_uso` = número da aprovada mais recente, mesmo com o perfil desligado pela loja |
| 2026-12-15 | Implementada (EQ-325 a EQ-327); PR aberto |
