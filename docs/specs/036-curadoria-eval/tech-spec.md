# Tech-spec 036 — Curadoria do eval e calibração do juiz

- **Status:** aprovado em 2026-12-14
- **PRD:** [prd.md](prd.md)
- **Formato:** tarefa com subtarefas (EQ-238)
- **Branch:** `task/036-curadoria-eval`

## Resumo da solução
O worker da VPS ganha um job `executar_rodada_eval`. Ele roda o eval de passo pela mesma função do CLI (`evals.passo.runner.rodar_rodada`), com a LLM de produção e o teto de US$ 1,00. Cada item vai para o banco assim que termina: o caso congelado e as tentativas, com transcrição, checagens e critérios do juiz.

O admin geral usa a tela `/eval` para três coisas:
- disparar uma rodada (uma por vez, no máximo 3 por dia);
- marcar Concordo/Discordo em cada critério do juiz e em cada checagem;
- decidir cada caso (situação, gravidade e rubrica).

As regras de concordância, de golden pronto e de limite diário são funções puras do domínio. "Exportar curadoria" baixa um JSON. O comando `python -m evals.passo.curadoria aplicar <arquivo>` aplica esse JSON aos casos do repositório e grava `backend/evals/passo/curadoria.json`. A partir dele o `carregar_casos` deixa de fora os casos arquivados, no eval e no teste do perfil.

## Arquitetura
| Camada | O que entra | Arquivos |
|---|---|---|
| domain | Tipos e regras puras: `SituacaoCaso`, `SituacaoRodada`, `Marcacao`, `DecisaoCaso`, `concordancia`, `situacao_curadoria`, `tentativa_revisada`, `golden_pronto`, `pode_rodar`, `conta_no_limite`, constantes `LIMITE_RODADAS_DIA = 3`, `CONCORDANCIA_MINIMA = Decimal("0.90")`, `TETO_RODADA_US = Decimal("1.00")` | `backend/app/domain/eval_curadoria.py` |
| application | DTOs (`RodadaEval`, `ItemEval`, `TentativaEval`, `ResumoExecucao`); portas `RepositorioEval`, `ExecutorEval`, `FilaEval`, `Relogio`; casos de uso `PedirRodada`, `ExecutarRodada`, `MarcarInterrompidas`, `ConsultarEval`, `MarcarConcordancia`, `DecidirCaso`, `ExportarCuradoria` | `backend/app/application/eval_curadoria.py` |
| adapters / infra | `RepositorioEvalSql`; migration `0026`; rotas `/admin/eval`; `FilaEvalArq`; `ExecutorEvalPasso` (importa `evals` só ali dentro, como o `TestadorPerfilRoteiro`); job do worker e composição | `backend/app/adapters/outbound/db/eval_curadoria.py`, `backend/app/adapters/inbound/http/{eval_admin,schemas_eval}.py`, `backend/app/infra/{eval_rodada,fila_eval}.py`, `backend/app/infra/worker.py`, `backend/app/infra/dependencias.py` |
| evals | `hash_do_caso`, `curadoria.json` (leitura e o filtro de arquivados no `carregar_casos`), `item_para_dict` (formato que vai para o banco), callback `ao_concluir_item` no `rodar_rodada`, comando `aplicar`, situação de curadoria no relatório | `backend/evals/passo/{caso,curadoria,runner,relatorio}.py` |
| frontend | Página `/eval` (só admin): lista de rodadas e botão; rodada (indicadores, quadro "Golden pronto?", lista de casos com filtros, fumaça só leitura); caso (conversa congelada, tentativas, marcação, decisão, editor de rubrica); item no menu do admin | `frontend/src/app/eval/`, `frontend/src/features/eval/`, `frontend/src/components/layout/nav-items.ts` |
| agente / prompt | Nada muda | — |

O `app` continua sem importar `evals` fora da infra. A importação acontece só dentro do `ExecutorEvalPasso`, na hora de rodar, como no `app/infra/teste_perfil.py`. A API nunca carrega os casos: tudo o que a tela mostra vem do banco, gravado pelo worker.

## Contratos

### Domínio (`app/domain/eval_curadoria.py`)
```python
class SituacaoRodada(StrEnum): NA_FILA, RODANDO, CONCLUIDA, PARCIAL, FALHOU
class SituacaoCaso(StrEnum): APROVADO, AJUSTAR, ARQUIVADO          # a decisão do admin
class SituacaoCuradoria(StrEnum): APROVADO, AJUSTAR, ARQUIVADO, PENDENTE, PENDENTE_MUDOU   # o que a tela mostra
class AlvoMarcacao(StrEnum): CRITERIO, CHECAGEM
class Gravidade(StrEnum): CRITICO, DESEJAVEL

@dataclass(frozen=True) class Marcacao: item_id: str; tentativa: int; alvo: AlvoMarcacao; alvo_id: str; concorda: bool; comentario: str | None
@dataclass(frozen=True) class CriterioRubrica: id: str; descricao: str
@dataclass(frozen=True) class DecisaoCaso: caso_id: str; caso_hash: str; situacao: SituacaoCaso; gravidade: Gravidade; rubrica: tuple[CriterioRubrica, ...] | None; comentario: str | None
@dataclass(frozen=True) class Concordancia: concordo: int; discordo: int; taxa: Decimal | None   # None sem marcação; 2 casas, ROUND_HALF_UP
@dataclass(frozen=True) class Falta: tipo: Literal["caso_pendente", "caso_sem_revisao", "concordancia_baixa", "sem_rodada"]; casos: tuple[str, ...] = (); taxa: Decimal | None = None
@dataclass(frozen=True) class Prontidao: pronto: bool; faltas: tuple[Falta, ...]
@dataclass(frozen=True) class Permissao: pode: bool; motivo: Literal["em_andamento", "limite_diario"] | None

def concordancia(marcacoes: Iterable[Marcacao]) -> Concordancia            # só alvo CRITERIO
def situacao_curadoria(decisao: DecisaoCaso | None, hash_atual: str) -> SituacaoCuradoria
def tentativa_revisada(alvos: AlvosTentativa, marcacoes: Iterable[Marcacao]) -> bool   # todos os critérios do juiz e checagens aplicáveis marcados
def golden_pronto(itens: Sequence[ItemParaProntidao], decisoes: Mapping[str, DecisaoCaso], marcacoes: Iterable[Marcacao]) -> Prontidao
def pode_rodar(rodadas_do_dia: Iterable[RodadaParaLimite], em_andamento: bool) -> Permissao
def conta_no_limite(situacao: SituacaoRodada, custo_usd: Decimal) -> bool   # FALHOU com custo 0 não conta
```
Regras de `golden_pronto`:
- Entram só os itens do tipo caso da rodada, menos os arquivados (decisão `ARQUIVADO` com o hash atual).
- Falta `caso_pendente` quando a situação de curadoria não é `APROVADO`. `AJUSTAR`, `PENDENTE` e `PENDENTE_MUDOU` contam como pendentes.
- Falta `caso_sem_revisao` quando nenhuma tentativa válida do caso (sem erro) está revisada. Um caso sem nenhuma tentativa válida também entra nesta falta.
- Falta `concordancia_baixa` quando a taxa da rodada é `None` ou fica abaixo de 0,90.
- Falta `sem_rodada` quando não há rodada concluída ou parcial.

O "dia" do limite é o dia de Brasília (mesmo relógio do `qualidade`).

### Aplicação (`app/application/eval_curadoria.py`)
```python
class ExecutorEval(Protocol):
    async def executar(self, teto_usd: Decimal, ao_concluir_item: Callable[[ItemEval], Awaitable[None]]) -> ResumoExecucao: ...
class FilaEval(Protocol):
    async def enfileirar(self, rodada_id: UUID) -> None: ...
class RepositorioEval(Protocol):
    async def criar_rodada(self, disparada_por: UUID, total_itens: int | None) -> RodadaEval: ...
    async def rodadas(self, limite: int = 30) -> list[RodadaEval]: ...
    async def rodadas_desde(self, inicio: datetime) -> list[RodadaEval]: ...
    async def em_andamento(self) -> bool: ...
    async def atualizar_rodada(self, rodada_id: UUID, **campos) -> None: ...        # situacao, motivo, custo, itens_concluidos, aprovados, avisos, modelos, datas
    async def gravar_item(self, rodada_id: UUID, item: ItemEval) -> None: ...
    async def rodada(self, rodada_id: UUID) -> RodadaEval | None: ...
    async def itens(self, rodada_id: UUID) -> list[ItemEval]: ...
    async def item(self, rodada_id: UUID, item_id: str) -> ItemEval | None: ...
    async def marcacoes(self, rodada_id: UUID) -> list[MarcacaoGravada]: ...
    async def gravar_marcacoes(self, rodada_id: UUID, marcacoes: Sequence[Marcacao], admin_id: UUID) -> None: ...   # upsert por (rodada, item, tentativa, alvo, alvo_id)
    async def decisoes(self) -> dict[str, DecisaoCaso]: ...
    async def gravar_decisao(self, decisao: DecisaoCaso, admin_id: UUID) -> None: ...
    async def ultima_rodada_concluida(self) -> RodadaEval | None: ...            # CONCLUIDA ou PARCIAL
```
- `ItemEval` tem `item_id`, `tipo` (`"caso"` ou `"fumaca"`), `titulo`, `caso_hash` (vazio na fumaça), `gravidade`, `situacao` (do eval: aprovado, reprovado, xfail…), `taxa`, `caso: dict` (o congelado), `tentativas: list[dict]` e `aprovado: bool`. Os dicts saem do `item_para_dict` do `evals`.
- `PedirRodada` confere `pode_rodar`. Se não pode, sobe `RodadaRecusada(motivo)`, que a rota traduz em 409. Se pode, cria a rodada `NA_FILA` e chama `FilaEval.enfileirar`.
- `ExecutarRodada(rodada_id)`:
  - marca a rodada `RODANDO` e chama o executor, que grava cada item e o andamento pelo callback;
  - no fim, a situação vem do `ResumoExecucao`: `CONCLUIDA`, `PARCIAL` (teto estourado no meio) ou `FALHOU` (sem chave, estimativa acima do teto, exceção). O custo é gravado junto, e `conta_no_limite` decide se a rodada entra no limite do dia.
- `MarcarInterrompidas`: quando o worker sobe, toda rodada `RODANDO` vira `FALHOU` com o motivo "interrompida". Ela conta no limite se teve custo.

### Endpoints (`/admin/eval`, router com `dependencies=[Depends(admin_autorizada)]`)
- `GET /admin/eval/rodadas` → `{rodadas: [RodadaResumo], pode_rodar: bool, motivo: "em_andamento"|"limite_diario"|null, rodadas_hoje: int}`.
- `POST /admin/eval/rodadas` → 202 `RodadaResumo`, ou 409 `{detail: {motivo}}`.
- `GET /admin/eval/rodadas/{id}` → `{rodada, concordancia: {concordo, discordo, taxa}, prontidao: {pronto, faltas[]} | null, casos: [{item_id, titulo, gravidade, situacao_eval, taxa, situacao_curadoria, revisado, concordancia}], fumaca: [{item_id, titulo, aprovado}]}`. A `prontidao` só vem preenchida na última rodada concluída ou parcial.
- `GET /admin/eval/rodadas/{id}/itens/{item_id}` → `{item (caso congelado, tentativas), marcacoes[], decisao | null, situacao_curadoria}`. Item da fumaça: o mesmo formato, sem `decisao`.
- `PUT /admin/eval/rodadas/{id}/itens/{item_id}/marcacoes` → corpo `{marcacoes: [{tentativa, alvo, alvo_id, concorda, comentario?}]}`; devolve 200 com a concordância nova do caso e da rodada. Recusa com 422 item da fumaça e tentativa ou alvo que não existem. O comentário é opcional na API e na tela (a tela abre o campo no Discordo, sem exigir). "Concordo com tudo" é este mesmo PUT, com todos os alvos.
- `PUT /admin/eval/casos/{caso_id}/decisao` → `{caso_hash, situacao, gravidade, rubrica?: [{id, descricao}], comentario?}`. Recusa com 422 a `rubrica` vazia e ids repetidos.
- `GET /admin/eval/curadoria/exportar` → 200, `Content-Disposition: attachment; filename=curadoria-AAAA-MM-DD.json`.

### Arquivo exportado (versão 1)
```json
{"versao": 1, "exportado_em": "2026-12-15T10:00:00-03:00",
 "rodada": {"id": "…", "concluida_em": "…", "modelos": {"agente": "gpt-6-luna", "juiz": "gpt-6-luna"}},
 "concordancia": {"concordo": 276, "discordo": 24, "taxa": "0.92"},
 "casos": [{"id": "roteiro_05_desconto_degraus_t2", "hash": "sha256:…", "situacao": "ajustar",
            "gravidade": "critico", "rubrica": [{"id": "…", "descricao": "…"}] | null, "comentario": "…",
            "discordancias": [{"tentativa": 2, "alvo": "criterio", "alvo_id": "…", "comentario": "…"}]}]}
```
Todos os casos da última rodada concluída entram no arquivo. Os casos sem decisão saem com `"situacao": "pendente"`.

### `evals` (`backend/evals/passo/`)
- `hash_do_caso(caso: CasoPasso) -> str`: `"sha256:"` + o sha256 do `caso_para_dict` serializado com `sort_keys=True` e `separators=(",", ":")`.
- `curadoria.json` no repositório: `{"versao": 1, "casos": {"<id>": {"situacao": "aprovado|ajustar|arquivado", "hash": "sha256:…"}}, "concordancia": {…}}`.
- `carregar_casos(pasta, *, incluir_arquivados=False)`:
  - lê `curadoria.json` da pasta-mãe de `casos/`;
  - deixa de fora os `arquivado`, mesmo que o hash não bata (arquivar é por id);
  - sem o arquivo, carrega tudo.
- `situacoes_curadoria(casos) -> dict[id, "aprovado"|"ajustar"|"pendente"|"pendente_mudou"]`. O relatório (markdown e JSON) mostra a situação de cada caso e a contagem de aprovados. O código de saída **não muda** (o portão é da M46).
- `rodar_rodada(…, ao_concluir_item: Callable[[ResultadoItem], Awaitable[None]] | None = None)`: chamado assim que cada caso e cada conversa da fumaça terminam.
- `item_para_dict(item: ResultadoItem, caso: CasoPasso | None) -> dict`: o formato gravado no banco. Leva o caso congelado (histórico, estado, ambiente, entrada, checagens e rubrica) e as tentativas, cada uma com `transcricao` (texto e ferramentas com argumentos e resultado), `checagens` e `juiz.criterios` com o `motivo`. Reaproveita o `_linha` do relatório.
- `python -m evals.passo.curadoria aplicar <arquivo> [--simular]`:
  - valida a versão e os ids. Id desconhecido termina com saída 2, sem escrever nada;
  - reescreve no JSON do caso a `gravidade` e a `rubrica` que mudaram, mantendo a formatação dos casos;
  - grava o `curadoria.json`. O hash é o do caso **depois** da edição quando a situação é `aprovado` e não houve edição. Caso editado fica `ajustar`, com o hash novo, e volta a ser `pendente_mudou` na tela quando o banco tiver outra decisão;
  - imprime o resumo.

### Acertos da onda 1 (EQ-239 e EQ-240)
- `ExecutorEval.executar(teto_usd, ao_concluir_item, ao_planejar=None)`: o executor chama `ao_planejar(total_itens)` assim que sabe quantos itens vai rodar, para a tela mostrar o andamento. Isso é necessário porque a API cria a rodada sem conhecer os casos.
- `ItemEval.custo_usd` é a soma do `custo_total_usd` das tentativas. O `ExecutarRodada` acumula esse valor na rodada durante a execução, e assim uma rodada interrompida mostra o que gastou.
- `ResumoExecucao` tem os campos `custo_usd`, `modelos`, `avisos`, `falha` e `parcial`:
  - `falha` preenchida leva a rodada a `FALHOU`;
  - `parcial` preenchida leva a `PARCIAL`;
  - nenhuma das duas leva a `CONCLUIDA`.
- O `item_para_dict` fica em `evals/passo/relatorio.py`. A tentativa traz o número na chave `tentativa`, e `tentativas_do_item` é o único lugar do `app` que lê esse formato. O contrato está em `tests/contract/test_item_eval_contrato.py`.
- O mínimo de 90% vale sobre a razão exata, não sobre a taxa arredondada: 89,5% não passa.
- O `aplicar` mantém as situações que já estavam no `curadoria.json` e não vêm no export. Se o hash do export diferir do hash do caso no repositório, ele só avisa.

## Dados e migrations
A migration `0026_eval_curadoria` cria quatro tabelas, sem tocar nos dados existentes. O downgrade apaga as quatro.
- **`eval_rodadas`**:
  - colunas: `id uuid pk`, `situacao varchar(10)` (CHECK com os 5 valores), `motivo text null`, `disparada_por uuid fk usuarios null`, `modelos jsonb`, `total_itens int null`, `itens_concluidos int default 0`, `aprovados int default 0`, `custo_usd numeric(10,6) default 0`, `conta_no_limite bool default true`, `avisos jsonb default []`, `criada_em`, `iniciada_em null`, `concluida_em null`;
  - índice em `criada_em`;
  - índice parcial único `WHERE situacao IN ('na_fila','rodando')`, que garante uma rodada por vez mesmo com dois cliques simultâneos. O segundo `INSERT` vira 409.
- **`eval_itens`**:
  - colunas: `id uuid pk`, `rodada_id fk on delete cascade`, `item_id varchar(120)`, `tipo varchar(6)`, `titulo text`, `caso_hash varchar(80)`, `gravidade varchar(10)`, `situacao varchar(16)`, `taxa numeric(4,3) null`, `aprovado bool`, `caso jsonb`, `tentativas jsonb`;
  - `UNIQUE (rodada_id, item_id)`.
- **`eval_marcacoes`**:
  - colunas: `id`, `rodada_id fk cascade`, `item_id`, `tentativa smallint`, `alvo varchar(9)`, `alvo_id varchar(120)`, `concorda bool`, `comentario text null`, `admin_id fk usuarios`, `marcada_em`;
  - `UNIQUE (rodada_id, item_id, tentativa, alvo, alvo_id)`, com upsert.
- **`eval_decisoes_caso`**: colunas `caso_id varchar(120) pk`, `caso_hash`, `situacao varchar(9)` (CHECK), `gravidade varchar(10)` (CHECK), `rubrica jsonb null`, `comentario text null`, `admin_id`, `atualizada_em`.

Volume: uma rodada grava cerca de 50 itens com 3 tentativas, uns 2 MB de JSON. Três rodadas por dia dão uns 2 GB por ano no pior caso. Fica registrado como dívida: limpar rodadas antigas sem marcação, fora desta spec.

## Critério de aceite → teste
| Critério (PRD) | Teste | Tipo |
|---|---|---|
| Rodar eval: fila, andamento, fim com aprovados e custo | `tests/unit/application/test_eval_curadoria.py::{test_pedir_rodada_enfileira,test_executar_rodada_grava_itens_e_andamento,test_executar_rodada_parcial_e_falhou}`; `tests/unit/infra/test_eval_rodada.py` (executor com LLM falso e casos de passo reais); `tests/unit/infra/test_worker_eval.py`; `frontend/src/features/eval/__tests__/rodadas.test.tsx::rodar eval` | unit, componente |
| Uma por vez e 3 por dia: botão desligado e API recusa | `tests/unit/domain/test_eval_curadoria.py::test_pode_rodar_*`; `tests/integration/test_eval_admin_api.py::{test_segunda_rodada_409,test_limite_diario_409}`; `tests/integration/test_repositorio_eval_sql.py::test_indice_uma_em_andamento`; `rodadas.test.tsx::botao desligado com motivo` | unit, integration, componente |
| Falhou antes de gastar não conta | `test_eval_curadoria.py::test_conta_no_limite`; `test_eval_curadoria.py (application)::test_marcar_interrompidas` | unit |
| Caso aberto mostra conversa, tentativas, checagens e critérios com justificativa | `tests/unit/evals/passo/test_item_para_dict.py`; `test_eval_admin_api.py::test_detalhe_do_item`; `frontend/.../caso.test.tsx::mostra conversa, resposta e juiz` | unit, integration, componente |
| Discordo no critério recalcula a concordância e grava o admin | `test_eval_curadoria.py (domain)::test_concordancia_*`; `test_eval_admin_api.py::test_marcacao_recalcula`; `caso.test.tsx::discordar com comentario` | unit, integration, componente |
| Discordo na checagem não mexe nos 90% e sai no export | `test_eval_curadoria.py (domain)::test_checagem_fora_da_concordancia`; `test_eval_curadoria.py (application)::test_exportar_leva_discordancias_de_checagem` | unit |
| "Concordo com tudo" | `caso.test.tsx::concordo com tudo`; `test_eval_curadoria.py (domain)::test_tentativa_revisada` | componente, unit |
| Ajustar com rubrica e gravidade novas sai no export | `test_eval_admin_api.py::test_decisao_ajustar`; `test_eval_curadoria.py (application)::test_exportar_formato_v1`; `caso.test.tsx::editar rubrica` | integration, unit, componente |
| Golden pronto: Sim / Não com o que falta | `test_eval_curadoria.py (domain)::test_golden_pronto_*` (os exemplos do PRD: 44 aprovados e 92%, 43 de 44, 85%, caso sem revisão, arquivado fora); `rodada.test.tsx::quadro golden` | unit, componente |
| Aplicar a curadoria reescreve os casos, grava a situação e tira os arquivados do eval e do teste do perfil | `tests/unit/evals/passo/test_curadoria.py::{test_aplicar_reescreve_rubrica_e_gravidade,test_aplicar_id_desconhecido_sai_2,test_carregar_casos_sem_arquivados,test_simular_nao_escreve}`; `tests/unit/evals/passo/test_teste_perfil.py::test_arquivado_fora_do_teste_do_perfil` | unit |
| Caso mudou desde a aprovação → pendente | `test_eval_curadoria.py (domain)::test_situacao_curadoria_hash_diferente`; `test_curadoria.py::test_hash_muda_com_rubrica` | unit |
| Fumaça só leitura | `test_eval_admin_api.py::test_marcacao_na_fumaca_422`; `rodada.test.tsx::fumaca sem botoes` | integration, componente |
| Não admin: 403 e sem menu | `test_eval_admin_api.py::test_nao_admin_403`; `tests/unit/test_rotas_protegidas.py` (a varredura já cobre `/admin`); `nav-items.test.ts` | integration, unit |

## Plano de tarefas
| T | Título | Onda | Depende de | Arquivos (posse) | Jira |
|---|---|---|---|---|---|
| T1 | Domínio e aplicação da curadoria (regras, DTOs, portas, casos de uso) | 1 | — | `backend/app/domain/eval_curadoria.py`, `backend/app/application/eval_curadoria.py`, `backend/tests/unit/domain/test_eval_curadoria.py`, `backend/tests/unit/application/test_eval_curadoria.py` | EQ-239 |
| T2 | Lado do eval: hash, `curadoria.json`, arquivados fora, `item_para_dict`, callback, comando `aplicar`, situação no relatório | 1 | — | `backend/evals/passo/{caso,curadoria,runner,relatorio}.py`, `backend/evals/passo/__main__.py` (só a linha da situação no resumo), `backend/tests/unit/evals/passo/{test_curadoria,test_item_para_dict}.py`, ajustes em `test_runner.py`/`test_relatorio.py`/`test_teste_perfil.py` | EQ-240 |
| T3 | Persistência e API: migration 0026, `RepositorioEvalSql`, `FilaEvalArq`, rotas `/admin/eval`, export, provedores, OpenAPI e cliente TS | 2 | T1 | `backend/migrations/versions/0026_eval_curadoria.py`, `backend/app/adapters/outbound/db/{eval_curadoria.py,modelos*}` (só as tabelas novas), `backend/app/infra/fila_eval.py`, `backend/app/adapters/inbound/http/{eval_admin,schemas_eval}.py`, `backend/app/main.py` (registrar o router), `backend/app/infra/dependencias.py`, `backend/tests/integration/{test_repositorio_eval_sql,test_eval_admin_api}.py`, `frontend/src/lib/api/{openapi.json,schema.d.ts}` | EQ-241 |
| T4 | Executor do eval de passo (`ExecutorEvalPasso`): casos sem arquivados, fumaça, modelos de produção, teto, conversão por `item_para_dict` | 2 | T1, T2 | `backend/app/infra/eval_rodada.py`, `backend/tests/unit/infra/test_eval_rodada.py` | EQ-242 |
| T5 | Tela `/eval` no painel do admin | 3 | T3 | `frontend/src/app/eval/**`, `frontend/src/features/eval/**`, `frontend/src/components/layout/nav-items.ts` e o teste dele | EQ-243 |
| T6 | Job do worker: `executar_rodada_eval` (um por vez, timeout de 60 min), `MarcarInterrompidas` no início do worker, composição | 3 | T3, T4 | `backend/app/infra/worker.py`, `backend/app/infra/composicao.py` (só a função nova), `backend/tests/unit/infra/test_worker_eval.py` | EQ-244 |

**Arquivos compartilhados e dono por onda:**
- `pyproject.toml`/`uv.lock`: ninguém (sem dependência nova).
- Migrations: T3.
- `openapi.json` + cliente TS: T3.
- `dependencias.py`: T3.
- `worker.py`: T6.

## Riscos e decisões
- **Rodar no worker da VPS, não no CI** — motivo: o resultado precisa ficar no banco da tela, e o worker já roda os casos de passo no teste do perfil, com as chaves e o modelo de produção. O CD continua com o eval dele, que só avisa.
- **A rodada ocupa uma vaga do arq por uns 20 minutos** → mitigação: um job por vez (semáforo, como o teste do perfil, devolvendo à fila se estiver ocupado); timeout de 3600 s; as conversas têm 40 vagas. O eval do CD levou uns 20 min; a mesma conta vale aqui.
- **Limite de requisições do provedor dividido com as conversas reais** → o eval roda em série, uma tentativa por vez, como no CLI. Se o provedor recusar, a tentativa vira "erro de execução, não conta" e a rodada continua.
- **Gasto real com a chave de produção** → o teto de US$ 1,00 por rodada vem da `estimativa` antes de gastar e do teto durante a rodada (o mesmo do CLI), e o limite é de 3 rodadas por dia. O custo de cada rodada aparece na tela.
- **Deploy no meio de uma rodada** → `MarcarInterrompidas` na subida do worker. Um job repetido ou que sobrou na fila do Redis não roda a rodada outra vez: o job confere a situação e só executa rodada `NA_FILA`.
- **Hash do caso**: é calculado sobre o `caso_para_dict` canônico. Mudar a formatação do JSON não muda o hash; mudar o conteúdo muda.
- **Curadoria em dois lugares**: o banco é a fonte da tela, e o `curadoria.json` do repositório é a fonte do eval e da M46. Vale o que foi exportado e entrou no git; a tela mostra a decisão mais recente do banco.
- **Impacto na spec 035 (M46)**:
  - a migration `0026_apontamento_corrigir_no_agente` da M46 vira `0027`;
  - o portão da M46 (EQ-224) passa a bloquear só nos casos `aprovado` com o hash atual no `curadoria.json`, e a exigir a concordância ≥ 0,90 gravada nele;
  - a tech-spec da 035 é atualizada no commit desta publicação.
- **Volume do JSON por rodada** (~2 MB) → aceitável agora. A limpeza fica como dívida.

## Fora do escopo técnico
- Guardar as rodadas do CD no banco ou publicar o relatório do CD como artefato.
- Fila com mais de uma rodada ou rodada parcial escolhida pela tela.
- Reaproveitar as marcações de uma rodada na seguinte.
- Limpar as rodadas antigas.

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-14 | Rascunho inicial |
| 2026-12-14 | Implementada (EQ-239 a EQ-244); rodada `na_fila` há mais de 10 min vira "perdida na fila" ao pedir rodada nova e na subida do worker; comentário do Discordo opcional também na tela |
| 2026-12-14 | Acertos da onda 1 (contrato do executor, custo por item, chave `tentativa`, limiar exato) |
| 2026-12-15 | EQ-252 (pós-revisão): rodada cancelada vira `falhou`, com "tempo esgotado" se rodou perto dos 60 min do job e "interrompida" se foi o desligamento do worker (deploy); `PedirRodada` libera a rodada `rodando` há mais de 65 min |
