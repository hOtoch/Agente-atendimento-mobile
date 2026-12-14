# Tech-spec 035 — Eval de próximo turno: uma régua só, offline e online

- **Status:** aprovado em 2026-12-14
- **PRD:** [prd.md](prd.md)
- **Jira:** tarefas EQ-228 (M45, subtarefas EQ-217 a EQ-222) e EQ-229 (M46, subtarefas EQ-224 a EQ-227); eram os épicos EQ-216 e EQ-223 antes da reorganização do Jira de 2026-12-14
- **Formato:** duas milestones (a segunda só começa depois do merge da primeira):
  - `M45 — Eval de próximo turno` (formato do caso, executor, runner, migração, teste de perfil, aposentadoria do roteiro e do eval geral)
  - `M46 — Eval antes do merge e caso a partir do apontamento` (portão no PR, decisão "Corrigir no agente", rascunho do caso)
- **Branch:** `milestone/m45-eval-proximo-turno` e depois `milestone/m46-eval-no-pr`

## Resumo da solução
- **Pacote novo `backend/evals/passo/`**, com o caso de próximo turno (`CasoPasso`).
  - Cada caso é um arquivo JSON em `backend/evals/passo/casos/`, com:
    - o histórico do LLM (mesmo JSON do `eventos.llm_mensagem` de produção);
    - o `EstadoAtendimento` (`para_dict`);
    - o ambiente da loja (sobreposições da loja demo, estoque, data e hora);
    - a fala do cliente no turno;
    - as checagens de código (declarativas, por nome);
    - a rubrica do juiz;
    - a gravidade (`critico`/`desejavel`);
    - as respostas do `FakeLLM` para o modo falso.
- **O executor** usa o `montar_ambiente` de hoje: semeia a transcrição e o estado, põe a fala do cliente e roda **um** `ProcessarConversa`. Captura as ferramentas e o texto enviado, com o mesmo `Transcricao` que as checagens usam.
- **O runner** é a CLI `python -m evals.passo`. Ele:
  - roda cada caso k vezes (padrão 3), mais a fumaça (3 conversas simuladas, com o `evals/conversa.py` atual);
  - aplica a regra "crítico falhou em 2 de 3 = reprova";
  - compara os desejáveis com a linha de base da `main`;
  - respeita o teto (US$ 1,00).
- **A migração** é feita por um **gravador**: roda o roteiro falso de um caso antigo até o turno N e grava o JSON. Os 22 casos do roteiro e os cenários com roteiro falso viram casos de passo. O roteiro da Power e o `evals.rodar` são removidos. O teste do perfil passa a rodar sobre os casos de passo.
- **M46**:
  - Workflow `eval.yml` (botão, `workflow_dispatch` com `ref`), que a `/executar` dispara antes do merge quando a conversa mudou.
  - Saída 1 (crítico reprovado) vira correção; falha nossa só avisa.
  - O CD deixa de rodar eval.
  - O apontamento ganha a situação `corrigir_no_agente` e a rota do admin que baixa o rascunho do caso.

## Arquitetura
| Camada | O que entra | Arquivos |
|---|---|---|
| evals (fora do `app`, já na lista "conversa mudou") | `CasoPasso`, carregador/validador, executor de um turno, checagens de turno, gravador, decisão (2 de 3, linha de base), runner CLI, relatório, fumaça, teste de perfil | `backend/evals/passo/` |
| domain | `SituacaoApontamento.CORRIGIR_NO_AGENTE` (M46) | `backend/app/domain/apontamentos.py` |
| application | `GerarRascunhoCaso` e a porta `FonteRascunhoCaso` (M46). O rascunho é um `dict` no formato `CasoPasso` (o `app` **não importa** `evals`: o formato é duplicado como `TypedDict` no `app` e um teste de contrato confere que o `evals` carrega o que o `app` gera) | `backend/app/application/rascunho_caso.py` |
| adapters / infra | `FonteRascunhoCasoSql` (transcrição até o turno, ficha da época, config atual, itens de estoque citados); rota `GET /admin/apontamentos/{id}/rascunho-caso`; `TestadorPerfilRoteiro` aponta para o teste novo | `backend/app/adapters/outbound/db/rascunho_caso.py`, `backend/app/adapters/inbound/http/apontamentos_admin.py`, `backend/app/infra/teste_perfil.py` |
| frontend | Opção "Corrigir no agente" na decisão; botão "Gerar caso" (download); rótulo da situação nova para a loja | `frontend/src/features/apontamentos-admin/`, `frontend/src/features/apontamentos/tipos.ts` |
| CI/CD e fluxo | CI troca `evals.rodar`/`evals.roteiro` fake por `evals.passo --modo fake`; CD troca o roteiro pelo `evals.passo` (M45) e depois o remove (M46); `eval.yml` novo; `/executar` dispara o eval antes do merge; `CLAUDE.md` §1.6 e §5 | `.github/workflows/`, `backend/scripts/mudancas.py`, `.claude/skills/executar/SKILL.md`, `CLAUDE.md` |
| agente / prompt | Nada muda no agente | — |

## Contratos

### O caso (`backend/evals/passo/caso.py`)
```python
class Gravidade(StrEnum):
    CRITICO = "critico"      # falhou em >= 2 de 3 tentativas -> reprova (bloqueia)
    DESEJAVEL = "desejavel"  # nunca bloqueia; comparado com a linha de base

@dataclass(frozen=True, slots=True)
class ChecagemTurno:
    nome: str                        # chave do REGISTRO de checagens de turno
    params: Mapping[str, Any] = {}   # ex.: {"valores": ["4800.00"]}

@dataclass(frozen=True, slots=True)
class AmbientePasso:
    hoje: date = HOJE
    hora: time = HORA_DO_EVAL
    canal: Canal = Canal.WEBCHAT
    perfil_loja: Mapping[str, Any] | None = None   # sobreposições ao seed da loja demo
    config: Mapping[str, Any] | None = None        # preco/pagamento/troca (mesmas chaves de aplicar_dados)
    estoque: Sequence[Mapping[str, Any]] | None = None  # None = estoque da loja demo
    perfil_atendimento: Mapping[str, Any] | None = None

@dataclass(frozen=True, slots=True)
class CasoPasso:
    id: str
    titulo: str
    origem: str                      # "roteiro:desconto_degraus#3", "cenario:x#2", "apontamento:2026-12-20"
    gravidade: Gravidade
    ambiente: AmbientePasso
    historico: tuple[Mapping[str, Any], ...]   # MensagemLLM serializadas (serializar_mensagem)
    estado: Mapping[str, Any]                  # EstadoAtendimento.para_dict()
    entrada: tuple[str, ...]                   # fala(s) do cliente no turno
    checagens: tuple[ChecagemTurno, ...]
    rubrica: tuple[Criterio, ...]              # vazia = só código, sem juiz
    roteiro_fake: tuple[Mapping[str, Any], ...] # respostas do FakeLLM serializadas
    xfail: str | None = None
    rubrica_sem_rapport: tuple[Criterio, ...] = ()

def carregar_casos(pasta: Path = PASTA_CASOS) -> tuple[CasoPasso, ...]  # valida; erro claro por arquivo
def carregar_caso(dados: Mapping[str, Any]) -> CasoPasso                 # usado pelo teste de contrato (M46)
```

### Executor e checagens de turno
```python
@dataclass(slots=True)
class ResultadoTurno:
    caso_id: str
    tentativa: int
    transcricao: Transcricao   # historico ja formatado + MensagemCliente + ferramentas + MensagemAgente do turno
    turno: Transcricao         # so os eventos do turno (o que as checagens de turno leem)
    checagens: list[Checagem]
    veredito: Veredito | None
    uso_agente: UsoTokens
    erro: str | None

async def executar_passo(caso: CasoPasso, llm: LLMPort, *, perfil: PerfilAtendimento | None = None) -> ResultadoTurno
REGISTRO: Mapping[str, Callable[[Transcricao, Transcricao, Mapping[str, Any]], Checagem]]
# (historico+turno, turno, params): as checagens de evals/checagens.py e metodo_vendas.py que valem num turno
```

### Decisão (pura) e runner
```python
class Situacao(StrEnum): APROVADO = ...; REPROVADO = ...; FALHA_ESPERADA = ...; XPASS = ...; NAO_EXECUTADO = ...
def decidir_caso(caso: CasoPasso, tentativas: Sequence[bool | None]) -> Situacao   # None = não executou
def comparar_linha_de_base(atual: Mapping[str, float], base: Mapping[str, float] | None) -> list[Queda]
```
- CLI `python -m evals.passo --modo fake|real [--repeticoes 3] [--teto-us 1.00] [--confirmo-custo] [--casos id,...] [--linha-de-base arquivo.json] [--sem-fumaca] [--modelo ...] [--modelo-juiz ...] --saida DIR`.
- **Códigos de saída** (os mesmos de hoje, para o CD e a `/executar`):
  - 0: ok;
  - 1: algum crítico reprovado, XPASS ou controle negativo aprovado;
  - 2: uso inválido ou sem chave;
  - 3: falta `--confirmo-custo`;
  - 4: estimativa ou gasto acima do teto.
- **Relatório**: o JSON mantém as chaves que o `scripts/custos.py` lê (`data`, `modelo`, `total_cenarios`, `aprovados`, `cenarios[]` com `uso_agente` e `checagens`, `custo.total_rodada_usd`). Acrescenta `casos[]` com `gravidade`, `tentativas`, `situacao` e `taxa`, e `quedas[]`. O markdown sai junto.
- **Linha de base**: `backend/evals/passo/linha_de_base.json`, com `{caso_id: taxa}`. A `/executar` a atualiza no PR depois de um eval aprovado (M46). Sem o arquivo, não há comparação.

### Gravador
```python
async def gravar(caso_antigo: Caso | Cenario, ate_turno: int, *, saida: Path) -> Path
# roda o roteiro fake até antes do turno N e grava historico, estado e ambiente;
# o turno N vira `entrada` e `roteiro_fake`. Os critérios são escritos à mão.
```
- CLI `python -m evals.passo.gravar --roteiro desconto_degraus --turno 3` (só modo falso, grátis).

### M46: rascunho do caso
- `GET /admin/apontamentos/{apontamento_id}/rascunho-caso` (`admin_autorizada`): devolve 200 com o JSON do caso e `Content-Disposition: attachment; filename=caso-<data>-<id8>.json`. Os campos `gravidade`, `checagens` e `rubrica` vêm vazios, e `referencia` traz `{texto_original, correcao, motivo, avisos[]}`.
- Erros:
  - 404: apontamento inexistente;
  - 409 `apontamento_nao_e_do_agente`: situação diferente de `corrigir_no_agente`;
  - 422 `conversa_indisponivel`: conversa ou mensagem apagada.
- **Corte**:
  - `entrada` = falas do cliente consumidas no turno que gerou a mensagem (eventos `llm_mensagem` entre o último `assistant` final antes da mensagem e a mensagem);
  - `historico` = tudo antes disso;
  - `estado` = última versão de `fichas` com `criado_em` <= início do turno;
  - `config` e `perfil_loja` = os atuais, com o aviso `"config atual, não a da época"`;
  - `estoque` = só os itens citados nos `ResultadoFerramenta` do histórico e do turno (`consultar_estoque`, `consultar_preco`, `confirmar_item`).
  - Todo texto passa pelo `anonimizar` com o nome do lead; o telefone vira `demo:anonimo`.
- `POST /admin/apontamentos/{id}/decisao` aceita `situacao: "corrigir_no_agente"` (sem regra).

## Dados e migrations
- **M45**: nenhuma.
- **M46**: a migration `0027_apontamento_corrigir_no_agente` troca o `CHECK ck_apontamentos_situacao_valida` para incluir `corrigir_no_agente` (a coluna é `String(16)`, e o valor tem 18 caracteres, então ela também vira `String(20)`). O downgrade volta o CHECK e o tamanho e **recusa** se existir linha com o valor novo. Nada muda nos dados existentes.

## Critério de aceite → teste
| Critério (PRD) | Teste | Tipo |
|---|---|---|
| Só a próxima resposta é gerada e avaliada | `tests/unit/evals/passo/test_executor.py::test_semeia_historico_e_roda_um_turno` e `::test_turno_so_tem_eventos_novos` | unit (FakeLLM) |
| Crítico 2/3 reprova; saída 1 | `tests/unit/evals/passo/test_decisao.py::test_critico_duas_de_tres_reprova`, `test_cli.py::test_saida_1_com_critico_reprovado` | unit |
| Crítico 1/3 passa e aparece no relatório | `test_decisao.py::test_critico_uma_de_tres_passa`, `test_relatorio.py::test_falha_isolada_listada` | unit |
| Desejável com queda contra a `main` só avisa | `test_decisao.py::test_desejavel_queda_nao_reprova`, `::test_sem_linha_de_base_sem_comparacao` | unit |
| Teto, sem chave, provedor fora: nada gasto ou para no teto, não bloqueia | `test_cli.py::test_estimativa_acima_do_teto_sai_4`, `::test_sem_chave_sai_2`, `::test_gasto_chega_ao_teto_nao_executado` | unit |
| Modo falso verde sem chamada paga | `test_cli.py::test_modo_fake_todos_os_casos`; CI roda `python -m evals.passo --modo fake` | unit + CI |
| Migração cobre os 22 casos e os cenários; antigos removidos | `test_cobertura.py::test_todo_caso_antigo_tem_origem` (lista fixa dos ids antigos e a fumaça) e `::test_todos_os_casos_carregam` | unit |
| `/executar` roda o eval antes do merge | `tests/unit/test_workflow_eval.py` (dispatch, `ref`, segredo, códigos) e a etapa 5 da `SKILL.md` (revisada na revisão) | unit (lê o YAML) |
| CD publica sem eval | `tests/unit/test_workflow_cd.py::test_cd_nao_roda_eval` | unit |
| Teste do perfil usa os casos novos | `tests/unit/evals/passo/test_teste_perfil.py` (quebrado pelo perfil, já falhava, falha nossa, teto) e `tests/unit/infra/test_teste_perfil.py` | unit |
| Decisão "Corrigir no agente" e a loja vê | `tests/unit/domain/test_apontamentos.py::test_decidir_corrigir_no_agente`, `tests/integration/test_apontamentos_admin_api.py::test_decisao_corrigir_no_agente`, `frontend/.../detalhe-apontamento.test.tsx`, `selo-apontamento.test.tsx` | unit, integration, componente |
| "Gerar caso" baixa o rascunho anonimizado | `tests/unit/application/test_rascunho_caso.py` (corte, anonimização, avisos), `tests/integration/test_rascunho_caso_sql.py`, `tests/contract/test_rascunho_carrega_no_eval.py` (o `evals` carrega o que o `app` gera), `frontend/.../detalhe-apontamento.test.tsx::gera caso` | unit, integration, contract, componente |

## Plano de tarefas

### M45 — Eval de próximo turno
| T | Título | Onda | Depende de | Arquivos (posse) | Jira |
|---|---|---|---|---|---|
| T1 | Formato do caso, carregador, executor de um turno, checagens de turno e gravador | 1 | — | `backend/evals/passo/{__init__,caso,executor,checagens_turno,gravar}.py`, `backend/evals/passo/casos/` (2 casos de exemplo), `backend/tests/unit/evals/passo/{test_caso,test_executor,test_checagens_turno,test_gravar}.py` | EQ-217 |
| T2 | Runner: repetições, juiz do turno, decisão, linha de base, teto, relatório e fumaça | 2 | T1 | `backend/evals/passo/{__main__,decisao,runner,relatorio,fumaca,estimativa}.py`, `backend/evals/juiz.py` (modo "avalie só a última resposta"), `backend/tests/unit/evals/passo/{test_decisao,test_cli,test_relatorio,test_fumaca}.py`, `backend/tests/unit/evals/test_juiz.py` | EQ-218 |
| T3 | Migração: casos 1 a 11 do roteiro viram casos de passo | 2 | T1 | `backend/evals/passo/casos/roteiro_01_*.json` … `roteiro_11_*.json`, `backend/tests/unit/evals/passo/test_casos_roteiro_a.py` | EQ-219 |
| T4 | Migração: casos 12 a 22 do roteiro e os cenários do eval geral viram casos de passo | 2 | T1 | `backend/evals/passo/casos/roteiro_12_*.json` … `roteiro_22_*.json`, `backend/evals/passo/casos/cenario_*.json`, `backend/evals/passo/cobertura.py`, `backend/tests/unit/evals/passo/test_casos_roteiro_b.py` | EQ-220 |
| T5 | Teste do perfil sobre os casos de passo | 3 | T2, T3, T4 | `backend/evals/passo/{teste_perfil,voz,perfis}.py` (movidos de `roteiro_power/`), `backend/app/infra/teste_perfil.py`, `backend/scripts/perfil_atendimento.py`, `backend/tests/unit/evals/passo/test_teste_perfil.py`, `backend/tests/unit/infra/test_teste_perfil.py`, `backend/tests/unit/scripts/test_perfil_atendimento_cli.py`, `backend/tests/unit/evals/_perfil_falsos.py` | EQ-221 |
| T6 | Aposentar o roteiro da Power e o eval geral; CI e CD com o `evals.passo` | 3 | T2, T3, T4 | `backend/evals/{roteiro,rodar,roteiros,relatorio}.py`, `backend/evals/passo/gravar.py` e `backend/tests/unit/evals/passo/test_gravar.py` (remoção), `backend/evals/{ambiente,conversa}.py`, `backend/evals/passo/executor.py`, `backend/evals/passo/fumaca.py` e `backend/tests/unit/evals/passo/test_fumaca.py`, `backend/evals/roteiro_power/` (exceto o que T5 move), `backend/evals/cenarios/` (fica só o que a fumaça usa), `backend/tests/unit/evals/` (testes antigos), `backend/tests/unit/evals/passo/test_cobertura.py`, `backend/scripts/custos.py`, `backend/tests/unit/scripts/test_custos.py`, `.github/workflows/{ci,cd}.yml`, `backend/tests/unit/test_workflow_{ci,cd}.py`, `CLAUDE.md` (§1.6, §5) | EQ-222 |

**Arquivos compartilhados e dono por onda:** `pyproject.toml`/`uv.lock`: nenhum (sem dependência nova). Migrations: nenhuma. `openapi.json` e cliente TS: nenhum. `CLAUDE.md`: T6.

Notas da M45:
- **T3 e T4** escolhem, para cada caso antigo, os turnos em que ele testava algo: em geral 1 a 3 casos de passo por caso antigo. Cada um recebe a origem, a gravidade (crítico se a checagem antiga era de regra de negócio; desejável se era só do juiz) e o critério reescrito para um turno. A meta da M45 é ficar entre 40 e 60 casos. O cenário que não tem roteiro falso entra na fumaça ou ganha um roteiro falso escrito à mão.
- **O gravador** (EQ-217) importa `evals.roteiro_power`, `evals.cenarios` e `evals.roteiros`. A **T6** o remove junto com os módulos antigos, porque depois da migração os casos novos nascem do rascunho do apontamento (M46) ou à mão. Os testes do gravador saem também.
- **O executor** (EQ-217) lê atributos privados que o `evals/ambiente.py` e o `evals/conversa.py` não expõem (`Sessao._vistas`, `caso._config`, `caso._parede`, `_uso_do_agente`). A **T6** os expõe como parâmetros públicos do `montar_ambiente` e da `Sessao`, se a mudança couber nela; senão, vira dívida `pos-revisao`.
- **Fumaça** (conciliação da onda 2): `FUMACA` passa a ser `fecha_acordo_pix`, `preco_tres_vezes`, `bateria_omitida_depois_80`, `mente_tela_perfeita` e `camera_quebrada` (5 conversas). `exemplo_oficial` e `desconto_escada` saem, porque já viraram casos de passo e estão na cobertura. Os 4 novos não têm roteiro falso: no modo falso a fumaça roda só as que têm, e no real roda todas. A **T6** faz a troca em `evals/passo/fumaca.py`, mantém esses cenários (e o `fecha_acordo_pix`) quando aposentar o resto de `evals/cenarios/` e confere que a estimativa com o modelo do CD continua abaixo de US$ 1,00 (com `gpt-4.1-mini` e a fumaça antiga, US$ 0,60).
- **T6** deixa o CD rodando o `evals.passo --modo real --teto-us 1.00 --confirmo-custo` no lugar do roteiro, ainda **só avisando**. Assim não há janela sem eval entre a M45 e a M46.

### M46 — Eval antes do merge e caso a partir do apontamento
| T | Título | Onda | Depende de | Arquivos (posse) | Jira |
|---|---|---|---|---|---|
| T7 | Workflow `eval.yml`, `/executar` roda o eval antes do merge, CD sem eval | 1 | — | `.github/workflows/{eval,cd}.yml`, `backend/scripts/mudancas.py` (subcomando `pr --base --head` → `conversa`), `backend/tests/unit/{test_workflow_eval,test_workflow_cd,test_mudancas}.py`, `.claude/skills/executar/SKILL.md`, `CLAUDE.md` (§1.6, §2, §5), `docs/deploy-vps.md` (o segredo do eval) | EQ-224 |
| T8 | Situação "Corrigir no agente": domínio, migration e decisão na API | 1 | — | `backend/app/domain/apontamentos.py`, `backend/migrations/versions/0027_apontamento_corrigir_no_agente.py`, `backend/app/adapters/inbound/http/schemas_apontamentos.py`, `backend/tests/unit/domain/test_apontamentos.py`, `backend/tests/integration/test_apontamentos_admin_api.py`, `frontend/src/lib/api/{openapi.json,schema.d.ts}` | EQ-225 |
| T9 | Rascunho do caso a partir do apontamento (caso de uso, SQL, rota) | 2 | T8 | `backend/app/application/rascunho_caso.py`, `backend/app/adapters/outbound/db/rascunho_caso.py`, `backend/app/adapters/inbound/http/apontamentos_admin.py`, `backend/app/infra/dependencias.py`, `backend/tests/unit/application/test_rascunho_caso.py`, `backend/tests/integration/test_rascunho_caso_sql.py`, `backend/tests/contract/test_rascunho_carrega_no_eval.py`, `frontend/src/lib/api/{openapi.json,schema.d.ts}` | EQ-226 |
| T10 | Painel: "Corrigir no agente" e "Gerar caso" | 3 | T8, T9 | `frontend/src/features/apontamentos-admin/{detalhe-apontamento,use-apontamentos-admin,formatar}.ts(x)` e testes, `frontend/src/features/apontamentos/{tipos.ts,selo-apontamento.tsx}` e testes | EQ-227 |

**Arquivos compartilhados e dono por onda:** migration: T8 (onda 1). `openapi.json` e cliente TS: T8 (onda 1) e T9 (onda 2). `CLAUDE.md`: T7.

Notas da M46:
- **`eval.yml`**:
  - Usa `workflow_dispatch` com os inputs `ref` e `forcar`.
  - Fica num ambiente novo do GitHub, `eval`, com a chave do provedor e liberado para qualquer branch. O segredo é um passo único do dono, descrito em `docs/deploy-vps.md`.
  - Roda `mudancas.py pr` contra o merge-base com a `main` e só roda o eval se a conversa mudou (ou com `forcar`).
  - Publica o relatório como artefato e o resumo no job. A saída 1 deixa o job vermelho; 2, 3 e 4 ficam verdes com `::warning::`.
- **`/executar`, etapa 5**, depois do `VEREDITO: APROVADO` e do CI verde, quando a conversa mudou:
  1. `gh workflow run eval.yml -f ref=<branch>` e espera.
  2. **Vermelho** (crítico reprovado): a tarefa volta a `PR reprovado` e os casos reprovados viram correção. Depois da correção, o eval roda de novo.
  3. **Verde**: baixa o artefato, commita `backend/evals/passo/linha_de_base.json` (`chore(eval): linha de base`), espera o CI e faz o merge.
  4. **Aviso** (falha nossa): comenta no PR e faz o merge.
- A regra "o orquestrador pode disparar o eval pago antes do merge, até US$ 1,00 por rodada" entra no `CLAUDE.md` §1.6 e substitui a exceção do CD (spec 012). Operário e revisor continuam sem disparar.

## Riscos e decisões
- **Histórico gerado pelo prompt antigo**: depois de uma mudança grande no prompt, a IA talvez nunca chegasse àquele ponto. Mitigação: a pergunta do caso ("dado este ponto, o próximo passo está certo?") continua válida, e a fumaça cobre o caminho de ponta a ponta.
- **Custo acima do teto com 40 a 60 casos × 3 + fumaça.** Mitigação:
  - a estimativa roda antes e para com a saída 4 (aviso, sem bloquear);
  - a T2 mede o custo real no modo falso com tokens estimados por caso (tamanho do histórico);
  - se passar do teto, a fumaça cai para 1 tentativa antes de se pensar em subir o teto.
- **Ruído do juiz em critério crítico.** Os críticos devem ser, sempre que possível, **checagens de código**. Crítico só com juiz exige 2 de 3 e o controle negativo da rodada. Juiz indisponível não reprova (como hoje).
- **O `app` não pode importar `evals`** (import-linter). O formato do rascunho é duplicado como `TypedDict` no `app`, e o teste de contrato da T9 garante que as duas pontas falam o mesmo JSON.
- **O formato do histórico** é o `serializar_mensagem` de produção (`transcricao.py:107`). O caso gravado do eval e o rascunho de produção têm o mesmo formato, e o executor reusa o `desserializar_mensagem`.
- **Config da loja sem histórico** (só `perfis_atendimento` é versionado). O rascunho usa a config atual e avisa; a equipe confere antes de aprovar o caso.
- **Teste do perfil com mais casos.** Ele roda 1 tentativa por caso (como hoje: repete só o que falhou, e compara com o padrão só se falhar de novo). O teto continua em US$ 0,70 por teste. Se a estimativa passar, o teste roda só os casos com rubrica de voz ou rapport (a T5 mede e registra).
- **`workflow_dispatch` só existe depois que o `eval.yml` chega à `main`.** O PR da própria M46 não passa pelo portão novo: na M46 vale o aviso do CD da M45.
- Decisão: **crítico vs desejável é escolhido pela equipe no caso**, nunca calculado.
- Decisão: **a linha de base mora no repositório**, atualizada pelo PR que passou no eval. Ela entra na `main` junto com a mudança que a gerou.

## Fora do escopo técnico
- Juiz calibrado e a métrica de tom no raio-x.
- Casos gerados a partir das violações do raio-x.
- Montar o caso no painel (critérios e gravidade continuam no arquivo).
- Avaliar as regras por loja com a LLM real.
- Paralelizar as chamadas do eval real (pode vir depois, se o tempo do job incomodar).

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-14 | Rascunho inicial |
| 2026-12-14 | M45 implementada (EQ-217 a EQ-222); M46 planejada |
| 2026-12-14 | A spec 036 (curadoria do eval, EQ-238) entra antes da M46: a migration da M46 vira `0027`, e o portão (EQ-224) passa a bloquear só nos casos `aprovado` com o hash atual no `backend/evals/passo/curadoria.json` e a exigir a concordância com o juiz ≥ 0,90 gravada nele (ajustar T7 na execução) |
