# Tech-spec 007 — Opção de rapport, perfil só por formulário e aprovação automática

- **Status:** aprovado em 2026-12-04 · implementado em 2026-12-04 (M19)
- **PRD:** [prd.md](prd.md)
- **Formato:** milestone `M19 — Rapport e perfil por formulário`
- **Branch:** `milestone/m19-rapport-perfil-formulario`

## Resumo da solução
1. **Estilo do turno no domínio.** Uma função pura (`domain/estilo.py::estilo_do_turno`) decide, a cada turno, o **tom da resposta**, a **política de emoji** e se o **apelido do cliente** é espelhado, a partir do tom do cliente e do perfil da loja (tom, emoji, rapport). O gancho de entrada `turno/registro.py` troca a `linha_de_registro` pela `linha_de_estilo`, que é a única instrução de tom e emoji do turno. Sem perfil, a linha é **byte a byte** a de hoje. O tom efetivo fica no estado (`tom_resposta`) e o elogio, a apresentação e a frase do preço passam a lê-lo.
2. **Perfil só por formulário.** `RespostasAtendimento` ganha `cumprimentos`, `despedidas`, `frases` e `rapport`. Sai tudo da leitura de conversas: upload multipart, `exportacao_whatsapp`, `ExtratorVozLLM`, `CasosLeituraPerfil`, o job `ler_perfil_atendimento`, as colunas `voz`, `conversas` e `divergencias` e as situações `em_leitura` e `falha_leitura`. Os filtros ganham uma lista fixa de palavrões.
3. **Aprovação automática.** O envio cria a versão `em_teste` e enfileira o job `testar_perfil_atendimento`. O job roda o mesmo `testar_perfil` do `--testar` (LLM real, teto de US$ 0,50) por uma porta `TestadorPerfil`. A decisão (aprovar, recusar com motivo, repetir, mandar para a equipe) é do domínio (`decidir_teste`). Há um limite de 3 testes por loja por dia (Brasília) e uma varredura de testes parados.

## Arquitetura
| Camada | O que entra | Arquivos |
|---|---|---|
| domain | `estilo_do_turno`, `EstiloTurno`, `linha_de_estilo`; no perfil: campos novos, `rapport`, palavrões, situação `em_teste`, `decidir_teste`, limite diário, recusa de aprovado com retorno ao anterior, `MOTIVO_POR_CASO` | `backend/app/domain/estilo.py` (novo), `backend/app/domain/perfil_atendimento.py`, `backend/app/domain/palavroes.py` (novo) |
| application | Portas `TestadorPerfil`, `FilaTestePerfil`, `ErroTeste`; `CasosPerfilDono.enviar_versao` (JSON, limite), `CasosTestePerfil` (job e varredura), `CasosPerfilEquipe` (aprovar/recusar ampliados); gancho de estilo no turno | `backend/app/application/perfil_atendimento/`, `backend/app/application/agente/turno/{registro,aprovacao,apresentacao}.py`, `backend/app/application/agente/ferramentas/preco.py`, `backend/app/application/agente/estado.py`, `backend/app/application/agente/prompt.py` |
| adapters / infra | Repositório SQL, migration 0013, router JSON, `TestadorPerfilRoteiro` (embrulha `evals.roteiro_power.teste_perfil.testar_perfil`), fila arq, job e cron no worker | `backend/app/adapters/outbound/db/{models,perfil_atendimento}.py`, `backend/migrations/versions/0013_perfil_formulario.py`, `backend/app/adapters/inbound/http/{perfil_atendimento,schemas_perfil_atendimento}.py`, `backend/app/infra/{perfil_atendimento,teste_perfil,worker,dependencias,composicao}.py` |
| evals | Perfis do CI com os campos novos e um perfil sem rapport; rubrica e checagens de `formal` e `giria` conforme o rapport; cobertura de `MOTIVO_POR_CASO` | `backend/evals/roteiro_power/{base,perfis,voz,teste_perfil,formal,giria}.py`, `backend/evals/ambiente.py` |
| frontend | Formulário com os campos novos, o rapport e o aviso; sem conversas; página com "testando", "recusado (motivo)", "em análise"; pré-preenchimento | `frontend/src/features/perfil-atendimento/`, `frontend/src/features/onboarding/aba-atendimento.tsx` |
| agente / prompt | `bloco_voz` informa o tom e o emoji da loja, manda seguir a linha de estilo do turno, diz se a loja espelha ou não e cita cumprimentos, despedidas e frases. O prompt base (`sistema_base.md`) **não muda** | `backend/app/application/agente/prompt.py` |

## Contratos

### Domínio do estilo (T2, onda 1)
```python
# backend/app/domain/estilo.py
class FonteEstilo(StrEnum):
    LOJA = "loja"
    CLIENTE = "cliente"

class PoliticaEmoji(StrEnum):
    NUNCA = "nunca"      # "Não use emoji."
    UM = "um"            # no máximo um por mensagem, quando combinar
    LIVRE = "livre"      # à vontade, ligado ao que a frase diz

@dataclass(frozen=True, slots=True)
class EstiloLoja:
    tom: TomPartida
    emoji: UsoEmoji
    rapport: bool

@dataclass(frozen=True, slots=True)
class EstiloTurno:
    tom: Registro                 # tom efetivo desta resposta
    emoji: PoliticaEmoji
    fonte: FonteEstilo
    espelha_vocativo: bool

TOM_DA_LOJA: Final[dict[TomPartida, Registro]]  # formal→FORMAL, neutro→NEUTRO, descontraido→INFORMAL

def estilo_do_turno(
    registro_cliente: Registro | None, cliente_usa_emoji: bool, loja: EstiloLoja | None
) -> EstiloTurno | None: ...

def linha_de_estilo(
    estilo: EstiloTurno, *, loja: EstiloLoja | None, tratamento: str | None,
    vocativo: VocativoDaResposta | None,
) -> str: ...
```
Regras de `estilo_do_turno` (tabela de verdade testada caso a caso):

| `loja` | `rapport` | tom do cliente | tom | emoji | fonte | vocativo |
|---|---|---|---|---|---|---|
| `None` | — | `None` | → `None` (sem nota, como hoje) | | | |
| `None` | — | qualquer | o do cliente | `UM` se o cliente usa emoji e não é formal; senão `NUNCA` | CLIENTE | sim |
| perfil | sim | `None` ou `NEUTRO` | `TOM_DA_LOJA[tom]` | da loja: nenhum→`NUNCA`, poucos→`UM`, bastante→`LIVRE` | LOJA | sim |
| perfil | sim | `FORMAL`, `INFORMAL`, `GIRIA` | o do cliente | como sem perfil, mas loja `nenhum` → `NUNCA` | CLIENTE | sim |
| perfil | não | qualquer | `TOM_DA_LOJA[tom]` | da loja | LOJA | **não** |

`linha_de_estilo`:
- com `fonte = CLIENTE` e `loja is None`, devolve **exatamente** `linha_de_registro(...)` de hoje (garante o prompt idêntico sem perfil);
- com `fonte = CLIENTE` e perfil, devolve o mesmo texto, trocando a frase de emoji quando a loja proíbe;
- com `fonte = LOJA`, devolve "Estilo desta resposta (o da loja): <frase fixa do tom> <frase fixa do emoji>", mais o tratamento pedido, se houver. Nunca cita apelido quando `espelha_vocativo` é falso.

As frases fixas por valor (`_TOM`, `_EMOJI` de `prompt.py`) **mudam para** `domain/estilo.py` (`FRASE_TOM`, `FRASE_EMOJI`) e o `prompt.py` passa a importá-las.

### Domínio do perfil (T1, onda 1, aditivo: nada antigo sai nesta onda)
```python
# backend/app/domain/perfil_atendimento.py
CUMPRIMENTOS_MAX = 3; DESPEDIDAS_MAX = 3; FRASES_MAX = 5   # tamanhos: 80, 80, 140 (os de hoje)
LIMITE_TESTES_DIA = 3
TETO_TESTE_US = Decimal("0.50")
TENTATIVAS_TESTE_MAX = 2      # a 1a e mais uma

class SituacaoPerfil(StrEnum):   # + EM_TESTE (as antigas ficam até a T8)
    EM_TESTE = "em_teste"
    ...

@dataclass(frozen=True, slots=True)
class RespostasAtendimento:      # campos novos com padrão: o que já existe continua compilando
    ...
    cumprimentos: tuple[str, ...] = ()
    despedidas: tuple[str, ...] = ()
    frases: tuple[str, ...] = ()
    rapport: bool = True

@dataclass(frozen=True, slots=True)
class VersaoPerfil:              # campos novos com padrão
    ...
    tentativas_teste: int = 0
    conta_no_limite: bool = True
    aprovado_em: datetime | None = None

@dataclass(frozen=True, slots=True)
class ResultadoTeste:            # o que o TestadorPerfil devolve, já traduzido
    completo: bool
    controle_ok: bool | None
    quebrados: tuple[str, ...]   # ids dos casos quebrados pelo perfil
    custo_usd: Decimal
    detalhes: dict[str, Any]     # `ResultadoTestePerfil.para_dict()`, gravado em `teste`

class DecisaoTeste(StrEnum):
    APROVAR = "aprovar"; RECUSAR = "recusar"; REPETIR = "repetir"; EQUIPE = "equipe"

def decidir_teste(r: ResultadoTeste | None, tentativas_feitas: int) -> DecisaoTeste: ...
#   quebrados não vazio → RECUSAR (mesmo incompleto)
#   completo e controle_ok is not False e sem quebrados → APROVAR
#   resto (r None = ErroTeste, incompleto, controle falho) → REPETIR se tentativas_feitas < 2, senão EQUIPE
def motivo_para_o_dono(quebrados: Sequence[str]) -> str     # usa MOTIVO_POR_CASO; fallback genérico
MOTIVO_POR_CASO: Final[dict[str, str]]                       # um por id de caso do roteiro (14)

def aplicar_decisao(v, decisao, resultado, agora) -> VersaoPerfil   # EM_TESTE → APROVADO / RECUSADO / EM_TESTE(+1) / EM_REVISAO(conta_no_limite=False)
def aprovar(v, agora)            # aceita EM_REVISAO e RECUSADO; carimba aprovado_em
def recusar(v, motivo, agora)    # aceita EM_REVISAO e APROVADO
def anterior_a_restaurar(versoes) -> VersaoPerfil | None   # a SUBSTITUIDO mais recente com aprovado_em
def inicio_do_dia(agora: datetime) -> datetime              # 00:00 de Brasília (UTC-3 fixo, como domain/metricas.py)
def testes_no_dia(versoes, desde: datetime) -> int          # criado_em >= desde e conta_no_limite
def validar_respostas(r) -> list[ErroCampo]                 # + campos novos e palavrões (caminhos: "cumprimentos.0" etc.)
```
`backend/app/domain/palavroes.py`: `tem_palavrao(texto) -> bool`. A lista é fixa, com palavras normalizadas (sem acento, minúsculas) e casadas por palavra inteira, para não recusar "cuscuz" por causa de "cu". A lista é revisada no PR.

### Portas novas (T1, onda 1, aditivo)
```python
# backend/app/application/perfil_atendimento/portas.py
class ErroTeste(Exception): ...          # falha nossa: sem chave, modelo sem preço, erro do LLM

class TestadorPerfil(Protocol):
    async def testar(self, perfil: PerfilAtendimento, teto_us: Decimal) -> ResultadoTeste: ...

class FilaTestePerfil(Protocol):
    async def enfileirar(self, versao_id: UUID, *, atraso_s: int = 0) -> None: ...
```

### API (T4, onda 2)
- `POST /lojas/{loja_id}/perfil-atendimento/versoes`: o corpo passa a ser **JSON** `RespostasAtendimentoSchema` (`tom`, `emoji`, `ritmo`, `diferenciais`, `diferenciais_extras`, `expressoes`, `cumprimentos`, `despedidas`, `frases`, `rapport`), e não mais multipart.
  - 201 → `EstadoPerfilSchema` (a versão nova em `em_andamento`, com situação `em_teste`).
  - 422 `{"erros":[{"caminho","mensagem"}]}`: validação, inclusive palavrão e valor.
  - 429 `{"erros":[{"caminho":"limite","mensagem":"Você já enviou 3 perfis hoje. Pode reenviar amanhã."}]}`.
- `GET .../perfil-atendimento`: mesmo formato. `VersaoPerfilSchema` perde `voz` e ganha os campos novos dentro de `respostas`. `SituacaoPerfil` vira `em_teste | em_revisao | aprovado | recusado | substituido`.
- `ativar` e `desativar`: sem mudança.
- `openapi.json` e `schema.d.ts` regenerados (dono: T4).

### Job e cron (T4, onda 2)
- `testar_perfil_atendimento(versao_id)`: `timeout = 1800 s`, `max_tries = 1`. Um teste por vez por processo (`asyncio.Semaphore(1)` no `ctx`), para não ocupar o worker das conversas. Ordem:
  1. lê a versão; se não está `em_teste`, sai sem gastar;
  2. chama `TestadorPerfil.testar` (fora de transação);
  3. `travar_loja`, relê e só aplica se ainda está `em_teste` (um reenvio no meio descarta o resultado);
  4. aplica `decidir_teste` com `aplicar_decisao`: `APROVAR` também marca o aprovado anterior como `substituido`; `REPETIR` reenfileira com `atraso_s = 300`.
- Cron `varrer_testes_perfil` a cada 10 min: uma versão `em_teste` com `criado_em` (ou a última tentativa) há mais de 40 min conta como falha nossa (`REPETIR` ou `EQUIPE`). Isso cobre o worker que morreu no meio.
- `CasosPerfilEquipe.recusar` sobre uma versão `aprovado` restaura `anterior_a_restaurar` como `aprovado`.

## Dados e migrations
`0013_perfil_formulario` (dono: T4):
- `perfis_atendimento`:
  - adiciona `tentativas_teste int not null default 0`, `conta_no_limite bool not null default true` e `aprovado_em timestamptz null`;
  - preenche `aprovado_em` com `decidido_em` nas linhas `aprovado`.
- Conversão de dados (só há dados de teste e demo; nenhuma loja real):
  - `respostas.cumprimentos = [voz.cumprimento]` (se houver) e `despedidas = [voz.despedida]` (se houver);
  - `frases = voz.frases_exemplo[:5]`;
  - `expressoes` = as de `respostas` mais as de `voz`, sem repetir, até 5;
  - `rapport = true`;
  - linhas `em_leitura` e `falha_leitura` → `substituido`.
- Remove as colunas `voz`, `conversas` e `divergencias`. A check constraint `situacao` passa a aceitar `em_teste, em_revisao, aprovado, recusado, substituido`.
- `downgrade`: recria as três colunas (`voz` e `conversas` nulas, `divergencias` `'[]'`), mapeia `em_teste` → `em_revisao`, restaura a constraint antiga e remove as colunas novas. Os textos novos ficam em `respostas`, inofensivos para o código antigo.
- `EstadoAtendimento.tom_resposta: str | None = None` (JSON do estado da conversa, sem migration; `None` em estados antigos → `registro_cliente`).

## Critério de aceite → teste
| Critério (PRD) | Teste | Tipo |
|---|---|---|
| Sem perfil (ou desativado), o que a IA recebe é idêntico | `tests/unit/domain/test_estilo.py::test_sem_perfil_a_linha_e_a_de_registro` (todas as combinações de `Registro` × emoji × tratamento × vocativo contra `linha_de_registro`); `tests/unit/agente/test_registro_estilo.py::test_sem_perfil_a_nota_e_a_linha_de_registro_de_sempre`; `tests/unit/agente/test_prompt.py::test_sem_voz_bloco_da_loja_identico` e o snapshot sem voz | unit |
| Rapport ligado + cliente neutro → estilo da loja | `test_estilo.py::test_rapport_e_cliente_neutro_vale_a_loja`, `test_rapport_loja_bastante_cliente_neutro_emoji_livre`; `test_registro_estilo.py::test_rapport_ligado_cliente_neutro_vale_a_linha_da_loja` | unit |
| Rapport ligado + cliente não neutro → estilo do cliente | `test_estilo.py::test_rapport_e_cliente_marcado_vale_o_cliente`, `test_rapport_loja_formal_cliente_giria_com_emoji`; `test_registro_estilo.py::test_rapport_ligado_cliente_de_giria_e_espelhado` | unit |
| Rapport desligado → loja e sem apelido | `test_estilo.py::test_sem_rapport_vale_sempre_a_loja_e_sem_vocativo`, `test_sem_rapport_nunca_cita_apelido_sem_tratamento`; `test_registro_estilo.py::test_rapport_desligado_nao_manda_chamar_de_apelido_e_o_contador_nao_anda` | unit |
| Rapport desligado + "me chame de senhor" | `test_estilo.py::test_sem_rapport_cliente_formal_com_tratamento_e_sem_apelido`; `test_registro_estilo.py::test_rapport_desligado_mantem_o_tratamento_pedido` | unit |
| "emoji: nenhum" sempre removido | `tests/unit/agente/test_emoji_todas_as_saidas.py` (parametrizado com `rapport` falso e verdadeiro) | unit |
| Uma única instrução de tom e emoji por turno | `test_registro_estilo.py::test_com_perfil_uma_unica_linha_de_tom_e_emoji_por_turno` (rapport × tom × emoji × jeito do cliente); `test_prompt.py::test_bloco_voz_manda_seguir_a_linha_de_estilo_do_turno` (o bloco não traz mais "acompanhe-o") | unit |
| Elogio, apresentação e preço seguem o tom efetivo | `tests/unit/agente/test_tom_resposta.py` (aprovação, apresentação e `preco._leve` com loja formal sem rapport e cliente em gíria) | unit |
| Formulário com 3/3/5 textos → `em_teste` e texto exato | `tests/unit/application/perfil_atendimento/test_casos_dono.py::test_envio_cria_em_teste_e_enfileira`; `test_casos_dono.py::test_envio_grava_o_texto_repetido_uma_vez_so`; `test_prompt.py::test_bloco_voz_cumprimentos_despedidas_e_frases_do_formulario`; `tests/integration/test_perfil_atendimento_api.py::test_envio_json` | unit / integration |
| Valor, dígito, promoção ou palavrão → 422 no campo certo | `tests/unit/domain/test_perfil_atendimento.py::test_campos_novos_recusam_valor_promocao_e_palavrao`, `test_campos_novos_quantidade_e_tamanho`, `test_sem_repetidos_tira_o_repetido_do_campo_e_entre_campos`; `tests/unit/domain/test_palavroes.py`; `test_perfil_atendimento_api.py::test_422_com_caminho` | unit / integration |
| Refazer abre preenchido | `frontend/src/features/perfil-atendimento/formulario-perfil.test.tsx` ("vem preenchido com as respostas anteriores ao refazer") | componente |
| Sem envio de conversas na página e na aba | `perfil-atendimento.test.tsx`; `frontend/src/features/onboarding/onboarding.test.tsx` | componente |
| Teste passa → aprovado sem comando | `tests/unit/application/perfil_atendimento/test_casos_teste.py::test_aprovado_substitui_o_anterior`; `tests/unit/domain/test_perfil_atendimento.py::test_decidir_completo_sem_quebrados_aprova` | unit |
| Caso quebrado → recusado com motivo simples | `test_casos_teste.py::test_quebrado_recusa_com_motivo`; `test_perfil_atendimento.py::test_decidir_quebrado_recusa_mesmo_incompleto`, `test_motivo_para_o_dono_usa_o_texto_do_caso` | unit |
| Falha nossa duas vezes → em análise, fora do limite, no `--listar` | `test_casos_teste.py::test_erro_repete_uma_vez_e_vai_para_equipe`; `test_casos_teste.py::test_varredura_de_teste_parado`; `tests/unit/evals/test_teste_perfil.py::test_caso_em_que_a_llm_cai_nas_tres_rodadas_nao_e_avaliado`; `tests/unit/infra/test_teste_perfil.py::test_llm_do_agente_fora_do_ar_nao_aprova`; `tests/unit/scripts/test_perfil_atendimento_cli.py::test_listar_em_analise` | unit |
| Quarto envio do dia → 429 sem teste | `test_casos_dono.py::test_limite_diario`; `test_perfil_atendimento.py::test_testes_no_dia_fuso_brasilia`; `test_perfil_atendimento_api.py::test_429` | unit / integration |
| Teste nunca passa de US$ 0,50 e grava o custo | `tests/unit/infra/test_teste_perfil.py::test_teto_e_custo_gravados` (LLM falsa); `test_casos_teste.py::test_grava_detalhes_do_teste` | unit |
| Rapport desligado: `formal` e `giria` conferem o tom da loja | `tests/unit/evals/test_roteiro_perfis.py::test_casos_formal_e_giria_passam_no_fake_com_o_perfil_sem_rapport`, `test_controle_negativo_giria_sem_rapport_reprova_quem_espelha_o_cliente`, `test_formal_sem_rapport_reprova_rigidez_que_nao_e_da_loja`, `test_juiz_recebe_a_variante_sem_rapport_so_com_o_perfil_sem_rapport` | eval fake |
| CI roda o perfil sem rapport; testes do teste automático só com LLM falsa | `tests/unit/evals/test_roteiro_perfis.py::test_fake_roda_o_padrao_e_os_4_perfis_e_agrupa_o_relatorio`; `python -m evals.roteiro --modo fake` no CI | eval fake |
| Reenvio durante o teste descarta o resultado | `test_casos_teste.py::test_reenvio_no_meio_descarta` | unit |
| Equipe recusa aprovado → volta o anterior | `test_perfil_atendimento.py::test_anterior_a_restaurar_e_a_substituida_mais_recente_com_aprovado_em`; `test_perfil_atendimento_cli.py::test_recusar_perfil_aprovado_restaura_a_anterior`; `tests/unit/application/perfil_atendimento/test_casos_equipe.py::test_recusar_aprovado_restaura_anterior` | unit |
| Migration converte e reverte | `tests/integration/test_banco.py::test_0013_converte_voz_e_reverte` | integration |

## Plano de tarefas
| T | Título | Onda | Depende de | Arquivos (posse) | Issue |
|---|---|---|---|---|---|
| T1 | Domínio do perfil: campos novos, rapport, palavrões, `em_teste`, decisão do teste, limite diário, portas novas (aditivo) | 1 | — | `backend/app/domain/perfil_atendimento.py`, `backend/app/domain/palavroes.py`, `backend/app/application/perfil_atendimento/portas.py`, `backend/tests/unit/domain/{test_perfil_atendimento,test_palavroes}.py` | #194 |
| T2 | Domínio do estilo do turno (`estilo_do_turno`, `linha_de_estilo`, frases fixas) | 1 | — | `backend/app/domain/estilo.py`, `backend/tests/unit/domain/test_estilo.py` | #195 |
| T3 | Agente: linha de estilo no turno, `tom_resposta` e o `bloco_voz` novo | 2 | T1, T2 | `backend/app/application/agente/turno/{registro,aprovacao,apresentacao}.py`, `backend/app/application/agente/ferramentas/preco.py`, `backend/app/application/agente/estado.py`, `backend/app/application/agente/prompt.py`, `backend/tests/unit/agente/{test_prompt,test_registro_estilo,test_tom_resposta,test_emoji_todas_as_saidas,test_processar_conversa_voz}.py` e snapshots do prompt | #196 |
| T4 | Backend do perfil: envio JSON, limite, job de teste automático, varredura, migration 0013, API e remoção da leitura de conversas | 2 | T1 | `backend/app/application/perfil_atendimento/{casos_de_uso,portas,memoria,__init__}.py` (na onda 2: tira as portas da leitura e acrescenta os métodos novos do repositório), `backend/app/adapters/outbound/db/{models,perfil_atendimento}.py`, `backend/migrations/versions/0013_perfil_formulario.py`, `backend/app/adapters/inbound/http/{perfil_atendimento,schemas_perfil_atendimento}.py`, `backend/app/infra/{perfil_atendimento,teste_perfil,worker,dependencias,composicao}.py`, remove `backend/app/domain/exportacao_whatsapp.py` e `backend/app/adapters/outbound/llm/extrator_voz.py` (com os testes deles), `backend/tests/unit/application/perfil_atendimento/`, `backend/tests/unit/infra/test_teste_perfil.py`, `backend/tests/contract/*perfis*`, `backend/tests/integration/{test_repositorio_perfis_sql,test_perfil_atendimento_api,test_banco}.py`, `frontend/src/lib/api/{openapi.json,schema.d.ts}` | #197 |
| T5 | Evals: perfis do CI com os campos novos e sem rapport, rubrica e checagens de `formal`/`giria` conforme o rapport, cobertura de `MOTIVO_POR_CASO` | 2 | T1 | `backend/evals/roteiro_power/{base,perfis,voz,teste_perfil,formal,giria}.py`, `backend/evals/ambiente.py`, `backend/tests/unit/evals/{test_roteiro_perfis,test_teste_perfil,_perfil_falsos}.py` | #198 |
| T6 | Painel: formulário novo (campos, rapport, aviso), sem conversas, estados do teste e pré-preenchimento | 3 | T4 | `frontend/src/features/perfil-atendimento/` (remove `envio-conversas.tsx`, `participantes.ts` e o teste), `frontend/src/features/onboarding/aba-atendimento.tsx`, `frontend/src/features/onboarding/onboarding.test.tsx` | #199 |
| T7 | Comando da equipe e limpeza do domínio (sai `VozExtraida`, `combinar`, `divergencias`, `em_leitura`, `falha_leitura`) | 3 | T3, T4, T5 | `backend/scripts/perfil_atendimento.py`, `backend/tests/unit/scripts/test_perfil_atendimento_cli.py`, `backend/app/domain/perfil_atendimento.py`, `backend/tests/unit/domain/test_perfil_atendimento.py`, `backend/app/adapters/outbound/db/perfil_atendimento.py` (só o que sobrar de `voz`) | #200 |

**Arquivos compartilhados e dono por onda:** `pyproject.toml`/`uv.lock`: ninguém (sem dependência nova) · migrations: T4 · `openapi.json` + cliente TS: T4.

Notas da quebra:
- **Onda 1 é aditiva.** Os campos novos têm padrão, `EM_TESTE` entra ao lado das situações antigas e as portas novas não substituem as antigas. A bateria continua verde sem os consumidores.
- **Na onda 2, T3 e T4 não se tocam.** O T3 não lê `voz`, e o T4 deixa `PerfilAtendimento.voz` e `VozExtraida` no domínio (o adaptador SQL preenche `VozExtraida()` vazio) até a limpeza da T7.
- **O T4 é a maior tarefa** (~450 linhas de produção). Ela fica inteira porque a API, a migration e o job dependem do mesmo caso de uso e precisam fechar juntas para o `openapi.json` sair na onda 2. Do diff, um terço é remoção (export, extrator, leitura).

## Decisões tomadas na implementação

### Revisão 1 do PR (2026-12-04)
- **Texto repetido:** `sem_repetidos` tira o repetido antes de gravar (ver a regra do formulário acima).
- **Teste com outro rodando** volta para a fila em vez de esperar numa vaga do arq (ver os riscos).
- **Queda parcial da LLM:** o caso em que a LLM falhou na repetição ou no padrão sai `nao_avaliado`, e o teste fica incompleto (falha nossa).
- **Mensagens de erro:** seguem o padrão que já valia para expressões e diferenciais: "Não use números, valores nem palavras de promoção" e "Não use palavrão nem ofensa". O PRD (tabela "Formulário e aprovação") cita "Sem valores, números ou promoções nas frases" e "Sem palavrões ou termos ofensivos" como exemplo; o sentido é o mesmo e a tela fica com uma mensagem só por tipo de erro.
- A tabela "Critério de aceite → teste" aponta para os nomes reais dos testes.

### Onda 1 (#194, #195)
- `decidir_teste(r, tentativas_feitas)`: quem chama passa `v.tentativas_teste + 1` (a tentativa que acabou de rodar). A 1ª falha nossa dá `REPETIR` e a 2ª dá `EQUIPE`. `aplicar_decisao` só soma `tentativas_teste` em `REPETIR`. `EQUIPE` vai para `EM_REVISAO` com `conta_no_limite = False`. `RECUSAR` sem resultado levanta `ValueError`. Com resultado `None`, `teste` mantém o que havia.
- Caminhos dos erros: nos campos novos, o erro de item vai em `campo.i` (`frases.2`) e o de quantidade em `campo`. Em `expressoes` e `diferenciais_extras`, o palavrão fica sem índice, como os erros que já existiam.
- Dígito: recusado nos campos novos; `diferenciais_extras` continua aceitando, como antes.
- Texto repetido não é erro: a quantidade máxima conta os itens distintos (normalizados), e `sem_repetidos` (domínio) tira o repetido antes de gravar, dentro do campo e entre campos (fica a primeira ocorrência, na ordem do formulário). Corrigido na revisão 1: antes a versão guardava todos os itens.
- `aprovar` de uma `RECUSADO` limpa `motivo_recusa`; `recusar` de uma `APROVADO` mantém `aprovado_em`. `anterior_a_restaurar` escolhe a `SUBSTITUIDO` com maior `(aprovado_em, numero)`.
- `motivo_para_o_dono` junta as frases dos casos quebrados sem repetir, e o id nunca aparece no texto. A lista de palavrões (~80 termos, por palavra inteira) deixa "rola" e "pau" de fora de propósito.
- `linha_de_estilo` com fonte `LOJA`: "Estilo desta resposta (o da loja): <FRASE_TOM>. <frase da PoliticaEmoji>", mais o tratamento ou o vocativo. Com fonte `LOJA` exige `loja` (senão `ValueError`). Com fonte `CLIENTE`, delega para `linha_de_registro` com `usa_emoji = (emoji is UM)`.
- A #194 acrescentou `em_teste` ao `openapi.json`, ao `schema.d.ts` e o selo "Em teste" em `versao-do-perfil.tsx`, o mínimo para o `test_openapi.py` e o `typecheck`. A T4 regenera e a T6 refaz a tela.
- Nomes que o pytest coleta: importar `TestadorPerfil` e `testes_no_dia` com alias nos arquivos de teste.

### Onda 2 (#196, #197, #198)
- **Posse ampliada pelo orquestrador.** A #197 fez ajustes mínimos no frontend e no comando da equipe para o CI ficar verde até a onda 3:
  - envio em JSON, tipos sem `voz` nem `aviso`;
  - sem `envio-conversas.tsx`, `participantes.ts` e o teste dele, que a #199 não precisa mais remover;
  - `test_perfil_atendimento_cli.py` adaptado.
  A #198 tocou `evals/roteiro_power/executor.py`, que nenhuma outra issue da onda usava.
- **API:** `SituacaoPerfil` é um enum próprio do schema, com só as 5 situações novas, para o `openapi.json` não mudar na onda 3. O 429 sai como `JSONResponse` da própria rota. `CasosPerfilDono.enviar_versao` devolve `VersaoPerfil`, e `ResultadoEnvio`/`aviso` saíram.
- **Fila:** `FilaTestePerfil.enfileirar(versao_id, *, atraso_s=0, tentativa=0)`; job id `perfil-teste:<versao>:<tentativa>`.
- **Varredura:** `decidido_em` marca a última tentativa de uma versão `em_teste` que repetiu. `em_teste_desde(antes)` usa `coalesce(decidido_em, criado_em) < antes`, sem coluna nova.
- **Trava de segurança no `TestadorPerfilRoteiro`:** se nenhum caso passou, o resultado é `completo = False` (falha nossa). O roteiro engole o `ErroLLM` do agente dentro do caso, e sem a trava um agente fora do ar viraria "já falhava no padrão" em todos os casos, aprovando o perfil sozinho. Na revisão 1 entrou também a queda parcial: o caso em que a LLM falhou na repetição com o perfil ou no padrão (erro da conversa ou evento `erro_llm` do agente) sai `nao_avaliado` e o resultado `completo = False`, em vez de virar "já falhava no padrão".
- **Envio:** `travar_loja` vem antes da contagem do limite, seguro contra dois envios simultâneos.
- **Equipe:** `recusar` pega a mais recente entre `em_revisao` e `aprovado` (se aprovada, restaura a anterior). `aprovar` pega a mais recente `em_revisao` ou `recusado` mais nova que a aprovada em uso. As travas do teste e o `--forcar` seguem como antes.
- **O worker importa `evals` de forma tardia,** dentro do `TestadorPerfilRoteiro`; a API não carrega `evals`.
- **Linha de estilo:** sem perfil e sem tom detectado, continua sem nota nenhuma. O contador de vocativo só anda quando `estilo is None or estilo.espelha_vocativo`. `tom_resposta` é gravado sempre que há estilo. `tom_da_resposta` está em `estado.py`.
- **Roteiro:**
  - `Caso.para_perfil(perfil)` troca a rubrica e as checagens para a variante sem rapport (`RUBRICA_COMUM_SEM_RAPPORT`, `Caso.rubrica_sem_rapport`, `Caso.sem_rapport`);
  - o `giria` sem rapport usa `tom_da_loja_sem_espelhar_giria`; o `formal` sem rapport (loja não formal) usa `tom_da_loja_sem_espelhar_formalidade`;
  - o `JuizFalso` reprova qualquer pedido com "mano", então as rubricas sem rapport evitam o termo.
- **Correção da integração:** o comentário "#199" em `formulario.ts` foi lido como cor hexadecimal pelo teste do design system e virou "issue 199".

## Riscos e decisões
- **O worker passa a importar `evals`** (`app/infra/teste_perfil.py` → `evals.roteiro_power.teste_perfil`). O import-linter não proíbe (`evals` fica fora de `app`), e o release da VPS já leva `backend/evals/` (o comando da equipe usa). Decisão: aceitar e registrar em `docs/apps/nucleo-backend.md`. Mover o roteiro para dentro de `app` seria uma refatoração grande sem ganho agora.
- **Custo real em produção sem humano no meio.** Decisão do dono (§1.6 do `CLAUDE.md` ganha a exceção na publicação): até US$ 0,50 por teste (`TETO_TESTE_US`, conferido antes pela estimativa e durante pelo gasto medido), 3 testes por loja por dia, e falha nossa não conta. Pior caso por loja: 3 envios + 3 repetições = US$ 3,00/dia. Os testes usam LLM falsa (`FakeLLM`, testador falso); o teste real só roda em produção.
- **Teste longo no worker das conversas.** Mitigação: um teste por vez por processo (semáforo) e `timeout` de 30 min. O teste ocupa no máximo uma vaga ativa do arq: o que chega com outro rodando volta para a fila (60 s) e termina na hora, em vez de esperar no semáforo numa vaga (corrigido na revisão 1; a espera também gastava o `timeout`). Risco que fica: com muitos testes na fila, o que esperar mais de 40 min é tratado pela varredura como parado (repete e depois vai para a equipe). Se o volume crescer, uma fila separada é o próximo passo (fora do escopo).
- **Modelos do teste.** Os do `--testar` (`resolver_modelos`: `LLM_MODEL`, `ROTEIRO_MODELO_CLIENTE`, `ROTEIRO_MODELO_JUIZ`). Se a estimativa passar do teto, nada roda e conta como falha nossa. Ponto de atenção já registrado no M18: com Sonnet como modelo da IA a estimativa passa do teto, e com o modelo atual de produção cabe.
- **Prompt base intacto.** Decisão: não mexer em `sistema_base.md` (prefixo cacheado e comportamento das lojas sem perfil). Quem resolve o conflito é a linha de estilo do turno, mais o `bloco_voz` dizendo que essa linha manda e, sem rapport, que a loja não espelha nem usa apelido.
- **`MOTIVO_POR_CASO` no domínio** é texto de produto ligado aos ids dos casos do roteiro. Um teste do T5 quebra se um caso do roteiro ficar sem motivo.
- **O roteiro real do `deploy.ps1`** roda sem perfil e não muda. O comportamento das lojas sem perfil é garantido pela igualdade da linha de estilo.
- **Corrida no aprovar automático:** o job aplica o resultado com `travar_loja` e `salvar_se_situacao(EM_TESTE)`, o mesmo padrão do #181.

## Fora do escopo técnico
- Fila arq separada para os testes de perfil.
- Notificação ativa (equipe ou dono).
- Mostrar `tom_resposta` na barra de depuração do Simulador.
- Mudar a heurística de `detectar_registro`.

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-04 | Rascunho inicial |
| 2026-12-04 | Aprovado pelo dono |
| 2026-12-04 | Implementado no M19 (#194–#200) |
