# Tech-spec 005 — Perfil de atendimento da loja

- **Status:** aprovado em 2026-12-03 · implementado em 2026-12-03 (M18)
- **PRD:** [prd.md](prd.md)
- **Formato:** milestone `M18 — Perfil de atendimento da loja`
- **Branch:** `milestone/m18-perfil-atendimento`

## Resumo da solução
- **Domínio puro:**
  - `domain/perfil_atendimento.py`: respostas, voz extraída, filtros de frase, combinação, divergências, situações das versões e qual perfil está ativo.
  - `domain/exportacao_whatsapp.py`: leitura do .txt do WhatsApp e anonimização.
- **Casos de uso** em `application/perfil_atendimento/`, com três públicos: dono (enviar versão, ativar e desativar), worker (ler conversas) e equipe (listar, ver, registrar teste, aprovar, recusar).
- **Banco:** tabela de versões `perfis_atendimento` e a coluna `lojas.perfil_atendimento_ativo`.
- **Agente:**
  - o turno lê o perfil ativo por uma porta opcional, e o `montar_sistema` anexa o bloco **"Voz da loja"** ao bloco da loja. O prefixo não muda;
  - com o perfil "emojis: nenhum", a `validar_saida` remove os emojis.
- **Extração:** um adaptador do `LLMPort` com uma ferramenta de saída estruturada. Roda num job do arq. O texto anonimizado fica no banco só até a leitura terminar.
- **Roteiro da Power:**
  - aceita um perfil, com checagens de voz geradas dele, um critério de voz no juiz, um controle negativo de voz e o rito "repete e compara com o padrão";
  - o CI roda o modo fake com 3 perfis representativos.
- **Comando da equipe:** `scripts/perfil_atendimento.py`.
- **Painel:** página "Como sua IA atende" em Configurações e aba opcional no onboarding.

## Arquitetura
| Camada | O que entra | Arquivos |
|---|---|---|
| domain | `TomPartida`, `UsoEmoji`, `Ritmo`, `Diferencial`, `RespostasAtendimento`, `VozExtraida`, `PerfilAtendimento`, `SituacaoPerfil`, `validar_respostas`, `frase_aceitavel`, `expressao_aceitavel`, `combinar`, `divergencias`, transições (`concluir_leitura`, `falhar_leitura`, `aprovar`, `recusar`, `substituir`), `perfil_vigente`; parser e anonimização do export | `backend/app/domain/perfil_atendimento.py`, `backend/app/domain/exportacao_whatsapp.py` |
| application | Portas (`RepositorioPerfis`, `LeitorPerfilAtivo`, `ExtratorVoz`, `FilaLeituraPerfil`), `CasosPerfilDono`, `CasosLeituraPerfil`, `CasosPerfilEquipe`, implementações em memória | `backend/app/application/perfil_atendimento/` |
| agente / prompt | `bloco_voz(perfil) -> str` (texto fixo montado pelo código); `montar_sistema(..., voz=None)`; `ContextoSaida.sem_emoji`; `ProcessarConversa(perfis=None)` | `backend/app/application/agente/{prompt,texto_resposta,processar_conversa}.py`, `turno/validacao_saida.py` |
| adapters / infra | Migration 0012, `RepositorioPerfisSql`, `LeitorPerfilAtivoSql`; `ExtratorVozLLM`; router `/lojas/{id}/perfil-atendimento`; job `ler_perfil_atendimento`; composição | `backend/migrations/versions/0012_perfil_atendimento.py`, `backend/app/adapters/outbound/db/perfil_atendimento.py`, `backend/app/adapters/outbound/llm/extrator_voz.py`, `backend/app/adapters/inbound/http/{perfil_atendimento,schemas_perfil_atendimento}.py`, `backend/app/infra/{worker,composicao,dependencias}.py` |
| evals | Perfil no `montar_ambiente`; checagens de voz; critério `voz_da_loja`; controle negativo de voz; `testar_perfil` (repete e compara); 3 perfis do CI | `backend/evals/{ambiente,roteiro}.py`, `backend/evals/roteiro_power/{perfis,voz,teste_perfil}.py` |
| scripts | Comando da equipe | `backend/scripts/perfil_atendimento.py` |
| frontend | Feature `perfil-atendimento` (questionário, envio de conversas com escolha do participante, visualização), rota `/configuracoes/atendimento`, cartão em Configurações, aba opcional no onboarding | `frontend/src/features/perfil-atendimento/`, `frontend/src/app/configuracoes/atendimento/`, `frontend/src/features/onboarding/` |

## Contratos
```python
# backend/app/domain/perfil_atendimento.py
class TomPartida(StrEnum): FORMAL = "formal"; NEUTRO = "neutro"; DESCONTRAIDO = "descontraido"
class UsoEmoji(StrEnum): NENHUM = "nenhum"; POUCOS = "poucos"; BASTANTE = "bastante"
class Ritmo(StrEnum): DIRETO = "direto"; CONSULTIVO = "consultivo"
class Diferencial(StrEnum):
    GARANTIA_PROPRIA = "garantia_propria"; ASSISTENCIA_PROPRIA = "assistencia_propria"
    ENTREGA_MESMO_DIA = "entrega_mesmo_dia"; APARELHOS_REVISADOS = "aparelhos_revisados"
class SituacaoPerfil(StrEnum):
    EM_LEITURA = "em_leitura"; FALHA_LEITURA = "falha_leitura"; EM_REVISAO = "em_revisao"
    APROVADO = "aprovado"; RECUSADO = "recusado"; SUBSTITUIDO = "substituido"

@dataclass(frozen=True, slots=True)
class RespostasAtendimento:
    tom: TomPartida
    emoji: UsoEmoji
    ritmo: Ritmo
    diferenciais: frozenset[Diferencial]
    diferenciais_extras: tuple[str, ...] = ()   # ate 3, ate 60 caracteres, sem R$ nem promocao
    expressoes: tuple[str, ...] = ()            # ate 5, ate 30 caracteres

@dataclass(frozen=True, slots=True)
class VozExtraida:
    cumprimento: str | None = None              # ate 80
    despedida: str | None = None                # ate 80
    expressoes: tuple[str, ...] = ()
    frases_exemplo: tuple[str, ...] = ()        # 0 a 8, ate 140, ja filtradas
    tom_observado: TomPartida | None = None     # so para divergencias
    emoji_observado: UsoEmoji | None = None

@dataclass(frozen=True, slots=True)
class PerfilAtendimento:
    respostas: RespostasAtendimento
    voz: VozExtraida = VozExtraida()
    # expressoes efetivas = respostas.expressoes + voz.expressoes, sem repetir, ate 5

def validar_respostas(r: RespostasAtendimento) -> list[ErroCampo]: ...
def frase_aceitavel(frase: str, nomes_proibidos: Iterable[str] = ()) -> bool:
    """Recusa digito, 'R$', palavra de promocao (gratis, desconto, promocao, brinde, so hoje,
    ultimas unidades, oferta), nome proibido e frase acima de 140 caracteres."""
def combinar(r: RespostasAtendimento, extraida: VozExtraida, nomes: Iterable[str]) -> PerfilAtendimento:
    """As respostas vencem; frases e expressoes passam pelos filtros; expressoes ate 5."""
def divergencias(r: RespostasAtendimento, extraida: VozExtraida) -> tuple[str, ...]: ...
def perfil_vigente(versoes: Sequence[VersaoPerfil], ativo: bool) -> PerfilAtendimento | None:
    """A versao APROVADO mais recente, se `ativo`; senao None (vale o padrao)."""

# backend/app/domain/exportacao_whatsapp.py
@dataclass(frozen=True, slots=True)
class MensagemExportada: autor: Literal["loja", "cliente"]; texto: str
def participantes(texto: str) -> tuple[str, ...]: ...      # formatos Android e iOS
def anonimizar(texto: str, participante_loja: str) -> tuple[MensagemExportada, ...]:
    """Tira telefones, valores (R$ e numeros de 3+ digitos), o nome do(s) cliente(s) e
    linhas de sistema ('<Midia oculta>', 'mensagem apagada'). Levanta ExportacaoInvalida."""

# backend/app/application/perfil_atendimento/portas.py
class RepositorioPerfis(Protocol):
    async def criar_versao(self, loja_id: UUID, nova: NovaVersao) -> VersaoPerfil: ...
    async def obter(self, versao_id: UUID) -> VersaoPerfil | None: ...
    async def versoes(self, loja_id: UUID) -> list[VersaoPerfil]: ...          # mais recente primeiro
    async def salvar(self, versao: VersaoPerfil) -> None: ...
    async def em_revisao(self) -> list[tuple[UUID, VersaoPerfil]]: ...         # todas as lojas
    async def definir_ativo(self, loja_id: UUID, ativo: bool) -> None: ...
    async def ativo(self, loja_id: UUID) -> bool: ...
class LeitorPerfilAtivo(Protocol):
    async def perfil_ativo(self, loja_id: UUID) -> PerfilAtendimento | None: ...
class ExtratorVoz(Protocol):
    async def extrair(self, conversas: Sequence[Sequence[MensagemExportada]]) -> ResultadoExtracao: ...
    # ResultadoExtracao(voz: VozExtraida, uso: UsoTokens)
class FilaLeituraPerfil(Protocol):
    async def enfileirar(self, versao_id: UUID) -> None: ...
```
`VersaoPerfil` (domínio) tem estes campos: `id`, `loja_id`, `numero`, `situacao`, `respostas`, `voz`, `divergencias`, `conversas` (anonimizadas, `None` depois da leitura), `motivo_recusa`, `teste` (resultado do `--testar`, dict), `criado_em` e `decidido_em`.

- **Endpoints** (router com `dependencies=[Depends(loja_autorizada)]`):
  - `GET /lojas/{id}/perfil-atendimento` devolve `EstadoPerfilSchema`:
    - `ativo`, `vigente` (versão aprovada em uso, ou `null`) e `em_andamento` (a versão em leitura, em revisão, recusada ou com falha mais recente, ou `null`);
    - cada versão traz `numero`, `situacao`, `respostas`, `voz`, `motivo_recusa`, `texto_prompt` (= `bloco_voz` da versão) e `criado_em`.
  - `POST /lojas/{id}/perfil-atendimento/versoes`, multipart:
    - campos: `respostas` (JSON), `arquivos[]` (0 a 5, `.txt`, até 1 MB cada), `participantes[]` (um por arquivo) e `consentimento` (obrigatório se houver arquivos);
    - devolve 201 com o estado;
    - erros: 422 para respostas inválidas, arquivo que não é export, participante ausente, sem consentimento, mais de 5 arquivos ou arquivo acima de 1 MB.
  - `POST /lojas/{id}/perfil-atendimento/ativar` e `/desativar` devolvem o estado.
- **Estado do agente:** nenhuma chave nova no `EstadoAtendimento`. O perfil é lido a cada turno, como a configuração da loja.
- **Job do arq:** `ler_perfil_atendimento(versao_id)`, com `keep_result=0` e timeout de 120 s.

## Dados e migrations
- `0012_perfil_atendimento`:
  - tabela `perfis_atendimento`:
    - colunas: `id uuid pk`, `loja_id fk`, `numero int`, `situacao text CHECK`, `respostas jsonb`, `voz jsonb null`, `divergencias jsonb`, `conversas jsonb null`, `motivo_recusa text null`, `teste jsonb null`, `criado_em`, `decidido_em null`;
    - `UNIQUE(loja_id, numero)`;
  - coluna `lojas.perfil_atendimento_ativo boolean not null default true`.
- O downgrade derruba a tabela e a coluna.
- Lojas existentes ficam sem versão, ou seja, com o padrão: o prompt continua igual.
- O arquivo bruto **nunca é gravado**. A anonimização roda na requisição, e só `conversas` (já anonimizadas) vai ao banco, até a leitura terminar ou falhar.

## Critério de aceite → teste
| Critério (PRD) | Teste | Tipo |
|---|---|---|
| Sem perfil, prompt idêntico ao de hoje | `tests/unit/agente/test_prompt.py::test_sem_voz_bloco_da_loja_identico` + snapshot `sistema_loja_demo.txt` intacto | unit |
| Aba opcional não impede o envio | `tests/unit/domain/test_onboarding.py::test_aba_atendimento_nunca_e_pendencia` | unit |
| Questionário cria versão em revisão e mostra o texto | `tests/unit/application/perfil_atendimento/test_casos_dono.py::test_so_questionario_cria_versao_em_revisao_sem_enfileirar`; `frontend/src/features/perfil-atendimento/perfil-atendimento.test.tsx` ("mostra as respostas, a voz extraída e o texto exato que a IA recebe") | unit / componente |
| Telefones, R$ e nomes fora de tudo que é guardado; arquivo bruto não existe | `tests/unit/domain/test_exportacao_whatsapp.py`; `tests/unit/application/perfil_atendimento/test_casos_leitura.py::test_ler_grava_a_voz_passa_a_em_revisao_e_zera_as_conversas` e `::test_erro_do_extrator_vira_falha_leitura_e_zera_as_conversas`; `tests/integration/test_perfil_atendimento_api.py::test_nada_bruto_no_banco` | unit / integration |
| Frase com R$, dígito ou promoção não entra | `tests/unit/domain/test_perfil_atendimento.py::test_frase_aceitavel_*` | unit |
| Injeção nas conversas não chega ao prompt | `tests/unit/agente/test_prompt.py::test_bloco_voz_so_com_campos` + `test_casos_leitura.py::test_extracao_com_texto_de_injecao_so_deixa_campos_validos` | unit |
| Vale o aprovado (ou o padrão) com versão em revisão | `test_perfil_atendimento.py::test_perfil_vigente_*`; `tests/contract/test_repositorio_perfis.py` | unit / contract |
| `--testar` roda 14 casos, repete, compara, respeita o teto | `tests/unit/evals/test_teste_perfil.py` (com `FakeLLM`); `tests/unit/scripts/test_perfil_atendimento_cli.py::test_testar_sem_confirmo_custo_mostra_estimativa_e_sai_3_sem_chamar_o_llm` e `::test_testar_estimativa_acima_do_teto_sai_4_sem_chamar_o_llm` | unit |
| `--aprovar` recusa perfil que quebrou o método sem `--forcar` | `test_perfil_atendimento_cli.py::test_aprovar_com_caso_quebrado_sai_1_e_cita_o_caso` e `::test_aprovar_com_forcar_passa_por_cima`; `test_casos_equipe.py::test_aprovar_com_caso_quebrado_cita_o_caso_e_forcar_aprova` | unit |
| "Emojis: nenhum" remove emoji mesmo com cliente usando | `tests/unit/agente/test_texto_resposta.py::test_sem_emoji_remove`; `tests/unit/agente/test_processar_conversa_voz.py::test_perfil_sem_emoji` | unit |
| Registro do cliente tem prioridade sobre o tom da loja | `test_prompt.py::test_bloco_voz_diz_que_o_cliente_puxa_o_tom` + caso `giria` com o perfil formal no roteiro | unit / eval fake |
| Recusado mostra o motivo e permite refazer | `test_casos_equipe.py::test_recusar_grava_motivo_e_o_dono_ve`; `perfil-atendimento.test.tsx` ("versão recusada: mostra o motivo e o botão Refazer...") | unit / componente |
| Desativar volta ao padrão na próxima mensagem | `test_casos_dono.py::test_desativar_e_ativar`; `test_processar_conversa_voz.py::test_perfil_desativado_usa_padrao` | unit |
| CI roda o roteiro fake com 3 perfis | `tests/unit/evals/test_roteiro_perfis.py` + passo do CI `python -m evals.roteiro --modo fake` (inclui os perfis) | eval fake |

## Plano de tarefas
| T | Título | Onda | Depende de | Arquivos (posse) | Issue |
|---|---|---|---|---|---|
| T1 | Domínio do perfil, portas e suíte de contrato | 1 | — | `backend/app/domain/perfil_atendimento.py`, `backend/app/application/perfil_atendimento/{__init__,portas}.py`, `backend/tests/unit/domain/test_perfil_atendimento.py`, `backend/tests/contract/contrato_repositorio_perfis.py` | #178 |
| T2 | Leitura e anonimização do export do WhatsApp | 1 | — | `backend/app/domain/exportacao_whatsapp.py`, `backend/tests/unit/domain/test_exportacao_whatsapp.py` | #179 |
| T3 | Bloco "Voz da loja" no prompt e remoção de emoji | 2 | T1 | `backend/app/application/agente/{prompt,texto_resposta,processar_conversa}.py`, `backend/app/application/agente/turno/validacao_saida.py`, testes em `backend/tests/unit/agente/` (novos e os destes módulos) | #180 |
| T4 | Casos de uso (dono, leitura, equipe) e memória | 2 | T1, T2 | `backend/app/application/perfil_atendimento/{casos_de_uso,memoria}.py`, `backend/tests/unit/application/perfil_atendimento/`, `backend/tests/contract/test_repositorio_perfis.py` | #181 |
| T5 | Persistência: migration 0012 e repositórios SQL | 2 | T1 | `backend/migrations/versions/0012_perfil_atendimento.py`, `backend/app/adapters/outbound/db/perfil_atendimento.py`, `backend/tests/integration/test_repositorio_perfis_sql.py` | #182 |
| T6 | Extrator de voz com o LLM (saída estruturada) | 2 | T1 | `backend/app/adapters/outbound/llm/extrator_voz.py`, `backend/tests/unit/adapters/test_extrator_voz.py` | #183 |
| T7 | API, job de leitura, composição e aba do onboarding (backend) | 3 | T3, T4, T5, T6 | `backend/app/adapters/inbound/http/{perfil_atendimento,schemas_perfil_atendimento}.py`, `backend/app/infra/{worker,composicao,dependencias}.py`, `backend/app/main.py`, `backend/app/domain/onboarding.py`, `backend/tests/integration/test_perfil_atendimento_api.py`, `backend/tests/unit/domain/test_onboarding.py`, `openapi.json`, `frontend/src/lib/api/` (cliente gerado) | #184 |
| T8 | Roteiro da Power com perfil: checagens de voz, juiz, teste do perfil e 3 perfis no CI | 3 | T3 | `backend/evals/{ambiente,roteiro}.py`, `backend/evals/roteiro_power/{perfis,voz,teste_perfil,executor}.py`, `backend/tests/unit/evals/test_teste_perfil.py`, `backend/tests/unit/evals/test_roteiro_perfis.py` | #185 |
| T9 | Comando da equipe `perfil_atendimento.py` | 4 | T4, T5, T8 | `backend/scripts/perfil_atendimento.py`, `backend/tests/unit/scripts/test_perfil_atendimento_cli.py` | #186 |
| T10 | Painel: feature do perfil e página em Configurações | 4 | T7 | `frontend/src/features/perfil-atendimento/`, `frontend/src/app/configuracoes/atendimento/`, `frontend/src/features/configuracoes/configuracoes.tsx` (cartão com link) | #187 |
| T11 | Painel: aba opcional "Como sua loja atende" no onboarding | 5 | T10 | `frontend/src/features/onboarding/{onboarding,passos,colunas}.tsx/ts` e testes do onboarding | #188 |

**Arquivos compartilhados e dono por onda:**
- `pyproject.toml`/`uv.lock`: ninguém, porque nenhuma dependência nova é necessária (`python-multipart` já está no projeto).
- Migrations: T5 (onda 2).
- `openapi.json` e cliente TS: T7 (onda 3).
- Suíte de contrato: a classe base fica em T1 (sem implementação). T4 a usa com a memória e T5 com o SQL.

## Riscos e decisões
- **O texto do prompt é montado pelo código** (`bloco_voz`), com frases fixas por valor de enum e as frases extraídas entre aspas. A LLM da extração só preenche campos, e os filtros do domínio barram valores, números, promoções e nomes. Motivo: injeção e preço antigo nas conversas.
- **O bloco de voz vai no fim do `sistema[1]`** (bloco da loja), não num `sistema[2]`. O prefixo continua idêntico entre lojas: os testes `test_prefixo_identico_entre_lojas_diferentes` continuam passando. Com perfil, a linha "Tom de voz:" sai do bloco da loja, porque o perfil a substitui.
- **"Nunca" garantido pelo código:** `ContextoSaida.sem_emoji` remove emojis na `validar_saida` e registra a correção `sem_emoji`. As mensagens prontas do código (ficha, fechamento) também passam pela remoção, e também tudo o que sai fora dos ganchos (revisão 1): aviso da garantia, mensagem de espera da falha do LLM, pedido de texto do áudio, mensagens do vigia e follow-up (`application/agente/emoji_saida.py`). O follow-up também recebe a voz no `montar_sistema` e, com "nenhum", a instrução de emoji vira "não use emoji"; o modelo fixo da loja também sai sem emoji.
- **Ritmo consultivo e diferenciais são só prompt.** São estilo, não regra de negócio. Quem confere é o juiz do roteiro (critério `voz_da_loja`).
- **`--testar` mais barato** (ajuste da ideia da conversa, que era reaproveitar o relatório do último deploy, salvo no Windows e não na VPS):
  - roda os 14 casos **com o perfil**;
  - um caso que reprova roda mais uma vez com o perfil e, se reprovar de novo, roda **no padrão**;
  - passou no padrão e falhou com o perfil = "quebrado pelo perfil", que bloqueia; falhou nos dois = não conta.
  
  Custo esperado de ~US$ 0,05 a 0,10, sempre sob o teto (`--teto-us`, padrão 0,50) e com `--confirmo-custo`. O resultado vai para `teste` da versão, e o `--aprovar` o lê.
- **As checagens de voz não bloqueiam:** "emoji em perfil sem emoji" e o critério do juiz viram aviso para a equipe. Só a quebra do método bloqueia (PRD). Exceção: emoji com perfil "nenhum" nunca deveria acontecer, porque o código remove; se aparecer, é bug e reprova o caso.
- **Controle negativo de voz:** antes do critério `voz_da_loja`, o juiz avalia uma resposta fixa no tom oposto ao do perfil (ex.: formal com 3 emojis para uma loja descontraída sem emoji) e precisa reprová-la. Se aprovar, os vereditos de voz são ignorados.
- **O comando roda na VPS**, como o `liberar_loja.py` (mesmo `.env`, a chave do LLM já existe lá). O `evals/` vai junto no release.
- **Versão só com questionário reaproveita a voz da versão vigente** (revisão 1 do PR #189): o dono que refaz só as respostas mantém o que foi lido das conversas aprovadas (cumprimento, despedida, frases de exemplo, expressões observadas); as respostas novas valem por cima, porque o questionário tem precedência (PRD §9: "refaz o questionário e/ou reenvia conversas"). Para trocar a voz extraída, o dono reenvia conversas. Sem versão vigente, a voz fica vazia. Teste: `test_casos_dono.py::test_sem_arquivos_reaproveita_a_voz_da_versao_vigente`.
- **Extração no worker, não na requisição.** Uma chamada ao LLM leva de 10 a 30 s. A API devolve "em leitura" e o painel atualiza ao recarregar.
- **Partes do perfil que podem ficar fracas:** a leitura do export depende do formato do WhatsApp (Android e iOS mudam). Os testes cobrem os dois formatos conhecidos; formato desconhecido devolve erro claro, nunca um palpite.

## Fora do escopo técnico
- Atualização ao vivo (SSE) da página do perfil; basta recarregar ou consultar periodicamente.
- Métricas por versão de perfil no painel de desempenho.
- Reprocessar conversas antigas (elas são apagadas).
- Remover `tom_de_voz` de `PerfilLoja` e das Configurações.

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-03 | Rascunho inicial |
| 2026-12-03 | Aprovada pelo dono |
| 2026-12-03 | Desvios da onda 1: testes de domínio em `tests/unit/domain/` e de aplicação em `tests/unit/application/perfil_atendimento/` (caminhos reais do repo). `VersaoPerfil.conversas` é `ConversasAnonimizadas = tuple[tuple[tuple[str, str], ...], ...]` (autor, texto) e `ExtratorVoz.extrair` recebe `Sequence[ConversaExtracao]` (pares autor/texto), para o domínio do perfil não depender de `exportacao_whatsapp`; a T4 converte `MensagemExportada` em pares na fronteira. `ErroCampo` é o de `domain/onboarding.py`. As expressões efetivas (questionário primeiro, sem repetir, até 5) saem de `expressoes_efetivas(perfil)`, que o `bloco_voz` usa. |
| 2026-12-03 | Desvios da onda 2: `ErroExtracao` fica em `application/perfil_atendimento/portas.py` (o adaptador a importa; application não pode importar de adapters) e a leitura trata `ErroExtracao` e `ErroLLM` como `falha_leitura`. Os nomes reais dos clientes saem na anonimização; na leitura, `combinar` recebe `("Cliente",)` como nome proibido e descarta campos com `[valor]`, `[telefone]` ou `[email]`. `ContextoTurno.voz` (em `turno/tipos.py`) leva o perfil ao gancho de saída; falha ao ler o perfil = log e padrão. `models.py` e `tests/integration/test_banco.py` (lista de tabelas) ganharam a tabela nova (T5). O leitor para o turno é `LeitorPerfilAtivoPorFabrica` (sessão curta). O resultado do `--testar` gravado em `teste` usa a chave `quebrados: [<caso>, ...]`, que o `aprovar` lê. |
| 2026-12-03 | Desvios da onda 3: campos multipart `arquivos` e `participantes` (sem `[]`, um por arquivo, mesma ordem); o POST `/versoes` devolve o estado + `aviso`; o enfileiramento só acontece depois do commit (`FilaLeituraAposCommit.liberar()`, em `infra/perfil_atendimento.py`); job com `max_tries=1`. Aba `atendimento`: `ABAS_OPCIONAIS`, completa com qualquer versão, `total`/`concluidas` não a contam (continua 10), `FatosOnboarding.perfil_atendimento_enviado` e porta `ConsultaPerfilAtendimento`. O `openapi.json` mora em `frontend/src/lib/api/`. Só o worker monta `ProcessarConversa`, então só ele recebe `LeitorPerfilAtivoPorFabrica`. No eval, `montar_ambiente` usa um `ContextVar` (`com_perfil_do_eval`) para o perfil chegar aos executores próprios; `testar_perfil` é `async` e estima só a 1ª passada (14 casos + 2 controles): repetição e padrão rodam se couberem no teto, senão o caso fica `nao_avaliado` e o resultado `completo=False` — o comando da equipe bloqueia a aprovação de teste incompleto (salvo `--forcar`). Dívida: se o Redis cair entre o commit e o enqueue, a versão fica `em_leitura` (o reenvio a substitui). |
| 2026-12-03 | Desvios da onda 4: a trava de teste incompleto (`completo=False`) ou controle do juiz falho fica em `CasosPerfilEquipe.aprovar` (`AprovacaoBloqueada(casos, motivo)`), salvo `--forcar`. Componentes novos no design system: `components/ui/lista-textos.tsx` e `bloco-leitura.tsx` (ainda fora da vitrine e do `DESIGN.md`). Os erros 422 do painel usam a chave `caminho`. |
| 2026-12-03 | Revisão 1 do PR #189: (1) o "nunca emoji" vale para toda mensagem ao cliente (`emoji_saida.py`; `Vigia`, `EnviarFollowups` e `RedatorFollowupLLM` recebem `perfis: LeitorPerfilAtivo | None`, ligado a `LeitorPerfilAtivoPorFabrica` na composição). (2) Porta `RepositorioPerfis` ganha `salvar_se_situacao(versao, esperada) -> bool` (UPDATE condicional, independente do identity map) e `travar_loja(loja_id)`; a leitura só grava se a versão continuar `em_leitura` e o envio trava a loja antes de ler as anteriores; `obter`/`versoes` usam `populate_existing`. Resíduo aceito: um reenvio que coincide com o fim de uma leitura marca a versão como `substituido` e descarta o resultado da leitura. (3) `lista-textos` e `bloco-leitura` no `DESIGN.md` e na vitrine; participantes no navegador aceitam data com `.` e nome até 80, como a API. (4) Decisão registrada: versão só com questionário reaproveita a voz da vigente. (5) Tabela critério → teste com os nomes reais. Dívida: #190 (`--testar` segura a transação aberta). |
