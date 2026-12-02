# Tech-spec 001 — Conversa pronta para produção

- **Status:** aprovado em 2026-11-30
- **PRD:** [prd.md](prd.md)
- **Formato:** milestone `M13 — Conversa pronta para produção`
- **Branch:** `milestone/m13-conversa-producao`

## Resumo da solução
O M13 mexe quase todo no mesmo núcleo: `ferramentas.py` (1.600 linhas, as 11 ferramentas), `processar_conversa.py`, `estado.py`, `prompt.py` e `sistema_base.md`. Para paralelizar sem duas issues no mesmo arquivo, a **onda 1 cria os contratos**:
1. `ferramentas.py` vira o pacote `ferramentas/`, com um módulo por grupo de ferramentas e módulos vazios reservados para as ferramentas novas. Só move código, sem mudar comportamento.
2. O ciclo do turno ganha **ganchos** (antes do LLM, depois do texto, fim da rodada) e a entrada ganha ganchos (antes de registrar, depois de registrar). Cada gancho fica num módulo próprio, começa vazio e é preenchido pela issue dona. O `EstadoAtendimento` e a `Ficha` recebem já todos os campos novos do M13.
3. Uma migration única com todo o schema do M13, a config da loja e do follow-up na API, e o OpenAPI e o cliente TS regerados.

As ondas seguintes só preenchem o próprio módulo. O prompt (`sistema_base.md`) tem um dono por onda e é reescrito por inteiro no fim (#110).

## Arquitetura
| Camada | O que entra | Arquivos |
|---|---|---|
| domain | funções puras novas, cada uma num módulo: `pedido_atendente`, `guarda_entrada`, `registro`, `preco_aparelho`, `catalogo`, `intencoes`, `comandos`, `preferencia`, `recomendacao`, `retirada`, `foto`; campos novos na `Ficha`; sequência e recontato no `followup` | `backend/app/domain/*.py` |
| application | pacote `agente/ferramentas/`; pacote `agente/turno/` (ganchos do turno); pacote `entrada/` (ganchos da entrada); casos de uso `vigia`, `comandos_cliente`, `fotos`, leitura do rastro | `backend/app/application/...` |
| adapters / infra | migration 0010, repositórios `rastro` e `fotos`, rotas de rastro e de fotos, fábricas de ganchos em `infra/ganchos/`, jobs do worker | `backend/app/adapters/...`, `backend/app/infra/...`, `backend/migrations/versions/` |
| frontend | campos novos no onboarding, comandos em Configurações, recontato no follow-up, fotos na grade de estoque, ficha nova e "Ver rastro" na inbox, negrito no `MessageBubble` | `frontend/src/features/...`, `frontend/src/components/ui/message-bubble.tsx` |
| agente / prompt | ferramentas novas (`registrar_cliente`, `consultar_preco`, `recomendar_aparelho`, `sugerir_upgrade`, `agendar_retirada`, `enviar_foto`, `registrar_retorno`, `registrar_indicacao`); notas do turno vindas dos ganchos; prompt reescrito com o método de vendas, nas nossas palavras | `backend/app/application/agente/...` |

## Contratos
Criados na onda 1 e consumidos depois. Os nomes abaixo são o contrato; o operário pode ajustar detalhes internos, nunca a assinatura sem avisar o orquestrador.

### Pacote de ferramentas (T1)
```python
# app/application/agente/ferramentas/__init__.py — mesma API pública de hoje
class CatalogoFerramentas: ...          # definicoes(), executar(nome, entrada, ctx) como hoje
# reexporta o que testes e outros módulos importam hoje (ex.: cliente_falou_de_troca, ErroFerramenta)

# cada módulo declara as suas ferramentas; o __init__ junta as listas na ordem fixa abaixo
@dataclass(frozen=True)
class Ferramenta:
    definicao: DefinicaoFerramenta
    handler: _Handler   # assinatura real: (entrada, estado: EstadoAtendimento, ctx) -> _Saida (em _comum.py)
FERRAMENTAS: list[Ferramenta]
```
Ordem das definições (importa para o cache do prefixo): o `__init__` fixa `_ORDEM_ORIGINAL` com as 11 de sempre, na ordem de antes; as ferramentas dos módulos reservados entram depois, na ordem cliente → preco → recomendacao → retirada → foto → recontato. Ferramenta nova = `_DEF_X` + handler + `Ferramenta(...)` em `FERRAMENTAS` do próprio módulo, sem mexer no `__init__`.
| Módulo | Ferramentas | Situação |
|---|---|---|
| `_comum.py` | leitura defensiva, `_situacao`, `_bloqueio`, invalidação de acordo/confirmação | movido |
| `interesse.py` | `registrar_interesse` | movido |
| `estoque.py` | `consultar_estoque`, `confirmar_item` | movido |
| `usado.py` | `registrar_usado`, `registrar_leitura_imagem` | movido |
| `compra.py` | `registrar_compra` | movido |
| `negociacao.py` | `calcular_proposta`, `liberar_desconto` | movido |
| `fechamento.py` | `confirmar_pedido`, `fechar_acordo`, `chamar_vendedor` | movido |
| `cliente.py` · `preco.py` · `recomendacao.py` · `retirada.py` · `foto.py` · `recontato.py` | — | criados vazios (`FERRAMENTAS = []`) |

### Ganchos do turno (T2)
```python
# app/application/agente/turno/__init__.py — tipos e a ordem fixa dos ganchos
@dataclass(frozen=True)
class ContextoTurno:
    loja_id: UUID; lead_id: UUID; conversa_id: UUID
    perfil: PerfilLoja; textos: tuple[str, ...]; hoje: date; agora: datetime

@dataclass(frozen=True)
class ResultadoEntrada:
    estado: EstadoAtendimento
    notas: tuple[str, ...] = ()            # linhas extras na mensagem de estado do turno
    resposta_direta: str | None = None     # o código responde sem chamar o LLM (ex.: cartão)
    forcar_handoff: str | None = None      # motivo; o turno chama o vendedor e avisa
    eventos: tuple[tuple[str, dict[str, Any]], ...] = ()

class ProcessadorEntrada(Protocol):
    async def __call__(self, ctx: ContextoTurno, estado: EstadoAtendimento) -> ResultadoEntrada: ...

@dataclass(frozen=True)
class SaidaProcessada:
    texto: str
    eventos: tuple[tuple[str, dict[str, Any]], ...] = ()

class ProcessadorSaida(Protocol):
    async def __call__(self, ctx: ContextoTurno, estado: EstadoAtendimento, texto: str,
                       resultados: Sequence[dict[str, Any]]) -> SaidaProcessada: ...

@dataclass(frozen=True)
class ResumoRodada:
    entradas: tuple[str, ...]; estado_antes: EstadoAtendimento; estado_depois: EstadoAtendimento
    ferramentas: tuple[dict[str, Any], ...]   # nome, entrada, saída resumida, erro, latência
    chamadas_llm: tuple[dict[str, Any], ...]  # modelo, tokens, cache, latência
    texto_final: str | None; saidas_enviadas: int
    handoff_solicitado: bool; motivo_handoff: str | None
    eventos: tuple[tuple[str, dict[str, Any]], ...]; erro: str | None

class GarantiaSaida(Protocol):      # devolve o texto a enviar quando a rodada não enviou nada
    async def __call__(self, ctx: ContextoTurno, resumo: ResumoRodada) -> str | None: ...

class ObservadorRodada(Protocol):   # registra a rodada (não envia nada)
    async def __call__(self, ctx: ContextoTurno, resumo: ResumoRodada) -> None: ...
```
Ordem fixa (no `turno/__init__.py`, criada pela T2; cada módulo começa como no-op):

| Gancho | Ordem | Módulo (dono) |
|---|---|---|
| antes do LLM | 1 | `turno/guarda.py` (#99) |
| | 2 | `turno/pedido_atendente.py` (#98) |
| | 3 | `turno/registro.py` (#100) |
| | 4 | `turno/pedidos_preco.py` (#105) |
| | 5 | `turno/perguntas.py` → `antes` (#107) |
| depois do texto | 1 | `turno/perguntas.py` → `depois` (FAQ que faltou) (#107) |
| | 2 | `turno/validacao_saida.py` (#102) |
| fim da rodada (garantia) | — | `turno/invariante.py` (#98) |
| fim da rodada (observador) | — | `turno/rastro.py` (#108) |

O `ProcessarConversa` (T2) roda os ganchos, junta as `notas` na mensagem de estado, respeita `resposta_direta` e `forcar_handoff`, embrulha a rodada inteira para sempre montar o `ResumoRodada` (inclusive com `erro`) e envia o texto devolvido pela `GarantiaSaida`.

### Ganchos da entrada (T2)
```python
# app/application/entrada/__init__.py
@dataclass(frozen=True)
class Interceptada:            # comando do cliente: não registra, não agenda o agente
    resposta: str | None
class PreprocessadorEntrada(Protocol):
    async def __call__(self, msg: MensagemEntrada) -> MensagemEntrada | Interceptada: ...
class AposRegistrar(Protocol):
    async def __call__(self, conversa_id: UUID, msg: MensagemEntrada) -> None: ...
```
Ordem no `ReceberMensagem`: `entrada/comandos.py` (#103) → `entrada/mascarar.py` (#99) → registra → `entrada/vigia.py` (#98).

### Composição, worker e contexto (T2)
- `app/infra/ganchos/{vigia,comandos,rastro,fotos}.py`: cada um expõe `criar(factory, settings, ...)` e começa devolvendo no-op; `composicao.py` só chama essas fábricas. Dono de cada arquivo: a issue do gancho.
- Worker: jobs `vigia_job(conversa_id, mensagem_id)` e cron `limpar_rastros_cron`, que delegam para `application/vigia.py` (#98) e para a limpeza do rastro (#108); começam no-op.
- `ContextoFerramentas` ganha `enviar_imagem: Callable[[str], Awaitable[None]] | None` e `fotos: RepositorioFotos | None` (porta em `application/fotos.py`, stub; dono #127).

### Estado e ficha (T2)
Campos novos, com padrão e (des)serialização compatível com estados antigos (sem a chave = padrão):

| Onde | Campo | Tipo | Dono do comportamento |
|---|---|---|---|
| `EstadoAtendimento` | `registro_cliente`, `perfil_cliente` | `str \| None` | #100 |
| | `nome_cliente`, `tratamento` | `str \| None` | #100 |
| | `pedidos_de_preco` | `int` (0) | #105 |
| | `perguntas_abertas` | `tuple[dict, ...]` | #107 |
| | `upgrade_oferecido` | `bool` | #109 |
| | `retirada` | `dict \| None` | #95 |
| | `fotos_enviadas` | `tuple[str, ...]` (SKUs) | #127 |
| | `data_retorno`, `motivo_retorno`, `decisor`, `indicacoes` | `date \| None`, `str \| None`, `str \| None`, `tuple[dict, ...]` | #128 |
| | `ultima_mensagem_ia_em`, `aviso_vendedor_em` | `datetime \| None` | #98 |
| `Ficha` | `orcamento_max` | `Dinheiro \| None` (sem efeito nas pendências) | #109 |
| | `uso` | `str \| None` | #109 |

`sem_preferencia` (cor, capacidade, bateria) mexe nas pendências e fica com a #106, dona da `Ficha` na onda 3.

### Config da loja e API (T3)
- `PerfilLoja`: `garantia: str | None`, `entrega_motoboy: bool = False`, `entrega_observacao: str | None`, `nome_atendente: str | None`, `papel_atendente: str | None`, `comandos_cliente_ativos: bool = True`, `programa_indicacao: str | None`.
- `ConfigFollowup`: `intervalo_horas` padrão 48 para lojas novas, `max_tentativas` padrão 3, `textos_etapas: dict[str, str] | None` (`reabordagem`, `preocupacao`, `encerramento`), `recontato_antecedencia_dias: int = 2`.
- Endpoints existentes, corpo estendido: `GET/PUT /lojas/{id}/config/perfil`, `GET/PUT /lojas/{id}/config/followup` (422 uniforme `{"erros": [...]}` nos campos novos).
- Endpoints novos nas ondas seguintes: `GET /lojas/{id}/leads/{lead_id}/rastro` (#108); `GET/POST /lojas/{id}/estoque/fotos`, `DELETE /lojas/{id}/estoque/fotos/{foto_id}` (#127). Todos com `loja_autorizada`.

### Como os contratos ficaram (onda 1, implementado)
- **Turno** (#130): tipos em `turno/tipos.py` (reexportados pelo `turno/__init__.py`); `GanchosTurno(antes, depois, garantia, observador)` e `ganchos_padrao(observador=...)`; `ProcessarConversa` e `montar_processar_conversa` aceitam `ganchos` e `fotos`. Nos testes, `criar_cenario` (`tests/unit/application/agente/apoio_processar.py`) aceita `ganchos` e `fotos`.
  - `resposta_direta` encerra a cadeia de entrada, não passa pelos processadores de saída e grava usuário + assistente na transcrição.
  - `forcar_handoff` usa o primeiro motivo, marca `handoff_solicitado`, registra o evento `handoff` e deixa o LLM escrever o aviso; o `_passar_ao_vendedor` chama o vendedor.
  - `resultados` dos processadores de saída = `ResumoRodada.ferramentas`: dicts com `nome`, `entrada`, `saida` (completa; o rastro trunca), `erro`, `latencia_ms`.
  - Texto alterado por um processador de saída é o que vai para o canal e para a transcrição.
  - Exceção na rodada: resumo com `erro="Tipo: msg"`, chama a garantia; se ela devolve texto e o envio funciona, a exceção só vai para o log; sem texto, a exceção é relançada. O observador sempre recebe o resumo.
  - Resposta descartada (mensagem nova do cliente): a garantia **não** é chamada; o observador recebe o resumo com `saidas_enviadas=0` e o evento `resposta_descartada`.
- **Entrada** (#130): `ReceberMensagem(preprocessadores, apos_registrar, responder_interceptada)`; `obter_ou_criar` roda antes dos preprocessadores (uma mensagem interceptada ainda cria lead e conversa e volta como `(conversa_id, False)`); a resposta de `Interceptada` sai por `responder_interceptada` (a #103 liga). `composicao.criar_ganchos_entrada(factory, settings)` devolve `(preprocessadores, apos_registrar)`; `infra/dependencias.py` passa os dois ao `ReceberMensagem` do webchat e do WhatsApp.
- **Worker** (#130): job `vigia` (fábrica `infra/ganchos/vigia.criar_job`) e cron `limpar_rastros` às 03:30 (`infra/ganchos/rastro.criar_limpeza`); `ctx` aceita `vigia` e `limpar_rastros` injetáveis. `fotos.criar` devolve `None`; `RepositorioFotos` é um `Protocol` vazio até a #127. `ContextoFerramentas.enviar_imagem` envia `IMAGEM` pelo canal da conversa (a #127 confere se os adaptadores de saída suportam).
- **Config** (#131): `ConfigFollowup` padrão 48 h e 3 tentativas para lojas novas (as existentes mantêm o gravado); limites: `garantia` e `programa_indicacao` 500, `entrega_observacao` 300, `nome_atendente`/`papel_atendente` 60, cada texto de `textos_etapas` 500 (chaves `reabordagem`, `preocupacao`, `encerramento`), `recontato_antecedencia_dias` 0–30; texto em branco vira `None`. Linhas `RastroTurnoRow` e `FotoEstoqueRow` em `adapters/outbound/db/models.py`. OpenAPI em `frontend/src/lib/api/openapi.json`; os formulários atuais só repassam os campos novos no PUT (a #107 e a #128 fazem as telas).

### Onda 2 (implementado) — desvios aceitos
- **#98**: o evento `sem_resposta` (motivos `texto_vazio`, `excecao`, `handoff_sem_texto`, `handoff_sem_aviso`) é gravado pelo `ProcessarConversa`, não pela garantia; texto final vazio deixa de virar `MENSAGEM_LIMITE` e segue para a garantia; `_passar_ao_vendedor` roda também quando a rodada levanta exceção. Motivo novo `pedido_do_cliente` no painel. `VIGIA_SEGUNDOS` (60) nas settings; job id `vigia:<mensagem_id>`; trava ocupada → `arq.Retry(5 s)`.
- **#99**: evento extra `entrada_dado_cartao` (sem conteúdo). Diners de 14 dígitos fica de fora (colide com CNPJ). A transcrição do áudio também passa pela máscara (fix do orquestrador).
- **#100**: estado ganhou `mensagens_cliente`, `trocas_de_perfil` e `cliente_usa_emoji`; ferramenta `registrar_cliente(nome, tratamento, perfil?, confianca?)` em `ferramentas/cliente.py`.
- **#101**: normalização e deduplicação compartilhadas em `application/catalogo_estoque.py`; nome canônico da cor = o do fabricante (comparação por `chave_cor`); `consultar_estoque` com modelo fora do estoque devolve `nao_tem` + `equivalentes` (sem preço) em vez de erro. A descrição da ferramenta ainda diz "apresente todas": a #110 troca junto com o snapshot.
- **#102**: chave Pix só sai se o texto contiver a `mensagem_ao_cliente` do `fechar_acordo` da rodada; escolha sem opções acrescenta até 3 opções com "•". Os 3 textos de ferramenta que repassavam campo vazio foram reescritos pelo orquestrador.
- **#103**: o preprocessador de comandos envia a resposta ele mesmo e devolve `Interceptada(resposta=None)` (o `responder_interceptada` não é usado); `/reset` não é idempotente a webhook duplicado (raro, aceito).
- **#105**: produto definido = item confirmado, ou capacidade e condição determinadas (a cor não conta). A faixa termina com a pergunta do dado que falta, e só o preço exato termina com a pergunta de compromisso.
- **#107**: a linha do FAQ entra antes da pergunta final, para manter uma pergunta por mensagem; `perguntas_abertas` vale por rodada; evento `faq_acrescentada`.
- **#108**: `RASTRO_DIAS` (30) e `RASTRO_SAIDA_KB` (4) nas settings; schemas em `http/schemas_rastro.py`; rota com `?limite=` (1–200, padrão 50); `rodada` sequencial por lead; o rastro aplica a máscara própria e depois a da #99.
- **#128**: o recontato por data prevista é derivado no worker (`agendar_recontato` sobre `ficha.data_prevista_compra`; `data_retorno` explícita vence); com recontato agendado o remarketing espera; texto do LLM com valor é descartado; áudio na reabordagem existe mas fica desligado (falta campo por loja). A #132 mostra a data derivada com `data_do_recontato(fatos, config)`.

### Onda 3 (implementado) — desvios aceitos
- **#106**: `CampoPreferencia` (cor, capacidade, bateria; "armazenamento" é apelido de capacidade); `InteresseInformado.sem_preferencia` (frozenset, lista no JSONB) persiste por modelo; `resolver_sem_preferencia(itens, campos, orcamento_max=None)` já recebe o orçamento da ficha (ponto de extensão da #109 ligado); `consultar_estoque` devolve `instrucao_preferencia` quando resolve um "tanto faz". As definições de `registrar_interesse` e `consultar_estoque` ganharam o campo `sem_preferencia` (snapshot atualizado).
- **#127**: as fotos ficam num cartão "Fotos dos aparelhos" abaixo da grade de estoque (o `DataGrid` não tem ação por linha); o agente envia só a primeira foto escolhida; até 3 por destino, só JPEG/PNG/WebP conferidos pelos bytes; remover apaga só a linha (o arquivo fica em `MIDIA_DIR`: a porta `ArmazenamentoMidia` não tem `apagar` — dívida).
- **#95**: `agendar_retirada` ganhou `periodo` (manha/tarde/noite); estado `retirada` = {`modo`, `a_combinar`, `data`, `hora`, `periodo`, `endereco`, `horario_a_confirmar`}; antecedência mínima de 30 min e limite de 30 dias; `AcordoFechado.retirada` + `descricao_retirada` para o painel (#132); `confirmar_pedido` devolve `opcoes_entrega`; no motoboy a mensagem final não manda o cliente à loja; `Cenario.perfil_loja` no eval; `_sem_confirmacao_velha` zera a retirada quando o pedido muda. "Validade da proposta" não existe no código: o prompt proíbe inventar prazo, escassez ou promoção.

### Onda 4 (implementado) — desvios aceitos
- **#109**: `domain/recomendacao.py` (`parse_orcamento` aceita "até 2.500", "2,5 mil", "3k"; abaixo de R$ 100 é erro; `UPSELL_MAX_PCT` = 25%); `recomendar_aparelho` sem orçamento pergunta em vez de indicar; o orçamento é comparado com o valor à vista no Pix (a conta da #105); `aviso_orcamento` também entra na ficha enviada ao cliente; `ResumoHandoff.perfil_de_compra`. As duas pontas fora da posse foram feitas pelo orquestrador: filtro de orçamento no `consultar_preco` (sem nada no teto → `acima_do_orcamento` e manda `recomendar_aparelho`) e a linha de orçamento e uso no WhatsApp do vendedor. Efeito conhecido: mudar orçamento ou uso depois da ficha derruba a confirmação (`_sem_aceite_velho` compara a ficha inteira).
- **#132**: `DetalheLead` ganhou registro, perfil, nome, tratamento, orçamento, uso, `retirada` (objeto com `descricao`), `data_retorno`, `recontato_em` (derivado com `data_do_recontato` quando falta `data_retorno`), motivo, decisor e indicações; a composição passa `config_followup` ao `CasosPainel`; "Ver rastro" busca os 50 turnos mais recentes a cada abertura (sem SSE: #119). O teste anti-cor-hardcoded reprova "#NNN" em comentário de `.ts`/`.tsx`.

### Ajustes do teste manual (2026-12-01, decididos pelo dono)
- **Recomendação** (`domain/recomendacao.py`): o principal é o aparelho com o maior preço dentro do orçamento (empate: o modelo mais novo, depois o novo); `Recomendacao` troca o `upsell` por `acima` e `abaixo` (`Alternativa`), os vizinhos de preço sem repetir o aparelho (modelo, capacidade e condição; a cor não conta). O `acima` vai até `ACIMA_DO_ORCAMENTO_MAX_PCT` = 15% além do orçamento. "Presente" deixa de filtrar só novos; "fotos" continua preferindo 128GB ou mais. `candidato_de_upgrade` (depois da ficha) não muda.
- **Busca com folga**: `dentro_do_orcamento` (usada por `consultar_estoque` e `consultar_preco`) usa `teto_da_busca` (orçamento + 15%), senão a opção "um pouco acima" sumiria na consulta seguinte.
- **Texto da recomendação**: `texto_pronto` em lista de tópicos ("• aparelho por *R$ x* à vista no Pix. Motivo."), principal, acima e abaixo, com uma pergunta no fim.
- **Formatação**: o prompt pede opções em tópicos ("• ") e proíbe ponto e vírgula; `validar_saida` troca todo ";" por ponto final (correção `sem_ponto_e_virgula`); os textos prontos do código também perderam o ";" (o formato interno de `formatar_horarios` continua com ";", nunca chega ao cliente).
- **Vocativo**: `domain/registro.vocativo` detecta como o cliente chama a IA ("irmão", "mano", "parceiro", "chefe"...) logo após uma saudação ou no fim da frase ("pro meu irmão" não conta); fica em `EstadoAtendimento.vocativo_cliente` e entra na nota do registro (não vale para cliente formal nem quando há tratamento).
- **Frequência do vocativo** (teste manual de 2026-12-02): o código decide, a cada resposta, se vai vocativo e qual. `EstadoAtendimento.respostas_com_vocativo` conta as respostas da IA desde que o vocativo foi detectado (volta a 0 quando o cliente troca de vocativo). `domain/registro.vocativo_da_resposta(vocativo, indice)` devolve a palavra quando `indice % 3 == 0` e `None` nas outras, alternando a família do vocativo do cliente, começando pela palavra que ele usou: irmão/mano/parceiro/parça/brother/bro → irmão, mano, parceiro, brother, cara; irmã/mana/parceira → irmã, mana, parceira; chefe/patrão → chefe, patrão; patroa → patroa, chefe; amigo → amigo, meu amigo; amiga → amiga, minha amiga. A nota do registro diz "nesta resposta, chame-o de '<v>' uma vez" ou, quando não é a vez, "nesta resposta, não chame o cliente de nenhum apelido" (formal e tratamento continuam fora). As linhas de gíria e informal pedem para variar o começo da resposta, sem repetir "Fechou"/"Beleza" em sequência.
- **Roteiro**: a checagem do caso `orcamento` aceita o 1º valor dentro do teto e os demais até 15% acima.
- **Só grava o que o cliente disse** (`domain/evidencia.py`): cada campo novo da ficha precisa de prova, o cliente citou o assunto na mensagem (`fala_cita`) ou a ÚLTIMA resposta da IA perguntou sobre ele (`assuntos_perguntados`, gravado em `EstadoAtendimento.assuntos_perguntados` a cada resposta). `registrar_usado(tem_troca=true)` ganhou a mesma trava do `false` (`afirma_troca`: citou a troca, "tenho um iPhone…", ou a IA perguntou e ele disse sim ou o aparelho; com a troca já na ficha, o checklist segue). `registrar_compra` não grava data, forma, parcelas, bandeira nem entrada sem prova: devolve `nao_registrado` e a `proxima_pergunta`, e grava o resto. Interesse (modelo, capacidade, cor) fica de fora: o estoque confirma o item e o "tanto faz" já tem regra própria.
- **6ª rodada real**: o eval roda num instante fixo (`evals.modelos.AGORA`, 20/11 às 10h de Brasília) e o `ProcessarConversa` passa o relógio de parede injetado às ferramentas (`ctx.agora`); `RecusaDeNegocio` (`ErroFerramenta` com `recusa: true`) marca as travas de propósito (aceite da ficha, horário inválido da retirada, "não presuma") e a checagem `ferramentas_sem_erro` trata a recusa como aviso; gancho de saída `aprovacao` (antes da `apresentacao`): item confirmado no turno sem aprovação no texto ganha o elogio de `domain/elogio.py` (bateria ≥ 90%, ≥ 256GB, novo ou a cor; versão leve para informal/gíria), nunca em mensagem pronta (ficha, fechamento); a linha de registro informal/gíria traz exemplos ("pra", "tá") e o que evitar ("Olá", "disponível").

## Dados e migrations
Migration única `0010_conversa_producao` (T3):
- colunas novas no perfil da loja (lista acima), com padrões; `comandos_cliente_ativos` padrão `true`;
- colunas novas em `config_followup` (`textos_etapas` JSONB nulo, `recontato_antecedencia_dias` padrão 2); lojas existentes mantêm intervalo e tentativas;
- tabela `rastro_turno` (`id`, `loja_id`, `lead_id`, `conversa_id`, `rodada`, `criado_em`, `dados` JSONB), índices `(lead_id, criado_em)` e `(criado_em)` para a limpeza;
- tabela `fotos_estoque` (`id`, `loja_id`, `modelo`, `cor` nulo, `sku` nulo, `midia_url`, `ordem`, `criado_em`), índices `(loja_id, modelo, cor)` e `(loja_id, sku)`.
- `downgrade` remove tudo. O estado do atendimento continua em `fichas.dados` (JSONB): os campos novos não pedem migration.

## Critério de aceite → teste
| Critério (PRD) | Teste | Tipo |
|---|---|---|
| Nada sem resposta; vigia de 60 s | `tests/unit/agente/turno/test_invariante.py`, `tests/unit/application/test_vigia.py`, `tests/integration/test_vigia_arq.py` | unit / integration |
| Gerente falso e cartão | `tests/unit/domain/test_guarda_entrada.py`, `tests/unit/agente/turno/test_guarda.py`, `tests/unit/application/entrada/test_mascarar.py` | unit |
| Tom e tratamento mantidos | `tests/unit/domain/test_registro.py`, `tests/unit/agente/turno/test_registro.py` | unit |
| Preço em até 2 mensagens, com a pergunta da data | `tests/unit/domain/test_preco_aparelho.py`, `tests/unit/agente/ferramentas/test_preco.py`, `evals/roteiro_power/formal.py` | unit / eval fake |
| Catálogo limpo, até 3 opções, equivalente | `tests/unit/domain/test_catalogo.py`, `tests/unit/agente/ferramentas/test_estoque.py`, `tests/integration/test_sincronizacao_normaliza.py` | unit / integration |
| "Tanto faz" | `tests/unit/domain/test_preferencia.py`, `evals/roteiro_power/tanto_faz.py` | unit / eval fake |
| Perguntas paralelas | `tests/unit/domain/test_intencoes.py`, `tests/unit/agente/turno/test_perguntas.py`, `evals/roteiro_power/paralelas.py` | unit / eval fake |
| Orçamento e upgrade | `tests/unit/domain/test_recomendacao.py`, `tests/unit/agente/ferramentas/test_recomendacao.py`, `evals/roteiro_power/orcamento.py` | unit / eval fake |
| Retirada ou entrega agendada | `tests/unit/domain/test_retirada.py`, `tests/unit/agente/ferramentas/test_retirada.py` | unit |
| Recontato e remarketing | `tests/unit/domain/test_followup.py` (sequência e recontato), `tests/unit/application/test_followup.py` | unit |
| `/reset` e `/ia` | `tests/unit/domain/test_comandos.py`, `tests/unit/application/test_comandos_cliente.py`, rotas Evolution/webchat | unit |
| Rastro sem cartão | `tests/unit/agente/turno/test_rastro.py`, `tests/integration/test_rastro_sql.py`, `frontend/src/features/inbox/rastro.test.tsx` | unit / integration / componente |
| Roteiro 14/14 e custo | `evals/roteiro_power/*` (fake no CI, real no deploy), `infra/prod/deploy.ps1` em modo seco | eval |
| Contratos sem mudança de comportamento | bateria inteira verde depois da onda 1 + eval fake igual | todos |

## Plano de tarefas
| T | Título | Onda | Depende de | Arquivos (posse) | Issue |
|---|---|---|---|---|---|
| T1 | Contratos: `ferramentas.py` vira pacote (só move) | 1 | — | `application/agente/ferramentas.py` → `application/agente/ferramentas/*` (todos os módulos, inclusive os vazios); testes que importam helpers privados | #129 |
| T2 | Contratos: ganchos do turno e da entrada, estado e ficha novos | 1 | — | `application/agente/{processar_conversa,estado,prompt,contexto}.py`, `application/agente/turno/*` (stubs), `application/entrada/*` (stubs), `application/canal.py`, `application/{vigia,fotos}.py` (stubs), `domain/ficha.py`, `infra/{worker,composicao}.py`, `infra/ganchos/*` (stubs) | #130 |
| T3 | Contratos: migration 0010, config da loja e do follow-up na API | 1 | — | `migrations/versions/0010_*`, `adapters/outbound/db/{models,config,followup}.py`, `application/config/*`, `domain/followup.py` (só `ConfigFollowup`), `application/followup_memoria.py`, `adapters/inbound/http/{config,schemas_config,followup,schemas_followup}.py`, `openapi.json`, cliente TS | #131 |
| T4 | Roteiro de regressão da Power + IA avaliadora | 1 | — | `backend/evals/*` (casos em `evals/roteiro_power/<caso>.py`, um arquivo por caso), `infra/prod/deploy.ps1` | #104 |
| T5 | Nenhuma mensagem sem resposta e vigia de 60 s | 2 | T2 | `domain/pedido_atendente.py`, `turno/{invariante,pedido_atendente}.py`, `entrada/vigia.py`, `application/vigia.py`, `infra/ganchos/vigia.py`, `domain/metricas.py`, `application/metricas.py` | #98 |
| T6 | Guarda de entrada: manipulação e cartão | 2 | T2 | `domain/guarda_entrada.py`, `turno/guarda.py`, `entrada/mascarar.py` | #99 |
| T7 | Registro e perfil do cliente | 2 | T1, T2 | `domain/registro.py`, `turno/registro.py`, `ferramentas/cliente.py` | #100 |
| T8 | Preço em até 2 mensagens | 2 | T1, T2 | `domain/preco_aparelho.py`, `turno/pedidos_preco.py`, `ferramentas/preco.py`, `templates/sistema_base.md` (dono na onda 2) | #105 |
| T9 | Catálogo limpo, até 3 opções, escassez verdadeira e equivalente | 2 | T1 | `domain/catalogo.py`, `application/estoque_erp.py`, `application/importacao/*`, `ferramentas/estoque.py` | #101 |
| T10 | Checagem da saída | 2 | T2 | `application/agente/texto_resposta.py`, `turno/validacao_saida.py` | #102 |
| T11 | Perguntas paralelas e FAQ da loja | 2 | T2, T3 | `domain/intencoes.py`, `turno/perguntas.py`, `frontend/src/features/onboarding/*` | #107 |
| T12 | `/reset` e `/ia` pelo canal | 2 | T2, T3 | `domain/comandos.py`, `entrada/comandos.py`, `application/comandos_cliente.py`, `infra/ganchos/comandos.py`, `frontend/src/features/configuracoes/configuracoes.tsx` (+ teste) | #103 |
| T13 | Rastro de cada turno (backend) | 2 | T2, T3 | `turno/rastro.py`, `application/painel/rastro.py`, `adapters/outbound/db/rastro.py`, `infra/ganchos/rastro.py`, `adapters/inbound/http/painel.py`, `openapi.json`, cliente TS (dono na onda 2) | #108 |
| T14 | "Tanto faz" | 3 | T9 | `domain/preferencia.py`, `domain/ficha.py`, `ferramentas/interesse.py`, `ferramentas/estoque.py` | #106 |
| T15 | Retirada agendada ou entrega por motoboy | 3 | T1, T2, T3 | `domain/retirada.py`, `ferramentas/{retirada,fechamento}.py`, `application/agente/acordo.py`, `application/{handoff,notificar_vendedor}.py`, `templates/sistema_base.md` (dono na onda 3), `evals/{roteiros.py,cenarios/catalogo.py}` | #95 |
| T16 | Foto do aparelho escolhido | 3 | T2, T3, T9 | `domain/foto.py`, `ferramentas/foto.py`, `application/fotos.py`, `adapters/outbound/db/fotos.py`, `infra/ganchos/fotos.py`, `adapters/inbound/http/fotos.py`, `app/main.py`, `openapi.json`, cliente TS (dono na onda 3), `frontend/src/features/onboarding/*` | #127 |
| T17 | Recontato, remarketing e indicação | 2 | T1, T2, T3 | `domain/followup.py`, `application/followup.py`, `ferramentas/recontato.py`, `frontend/src/features/configuracoes/{followup-config.tsx,followup.ts}` (+ testes) | #128 |
| T18 | Orçamento e recomendação consultiva | 4 | T8, T14 | `domain/recomendacao.py`, `domain/ficha.py`, `ferramentas/{interesse,estoque,negociacao,recomendacao}.py`, `application/handoff.py` | #109 |
| T19 | Painel: ficha nova e "Ver rastro" na inbox | 4 | T13, T15, T17 | `application/painel/casos_de_uso.py`, `adapters/inbound/http/schemas_painel.py`, `openapi.json`, cliente TS (dono na onda 4), `frontend/src/features/inbox/*` | #132 |
| T20 | Prompt reescrito com o método de vendas | 5 | T5–T19 | `templates/sistema_base.md`, `application/agente/{prompt,proposta,acordo}.py`, `ferramentas/preco.py` (texto pronto com garantia), `frontend/src/components/ui/message-bubble.tsx` (+ teste), testes de prompt, `evals/roteiros.py` | #110 |
| T21 | Roteiro 14/14 no modo real e custo medido | 6 | T20 | `infra/prod/deploy.ps1`, `docs/custos.md`, `docs/roteiro-demo.md` e o que o roteiro apontar | #111 |

**Arquivos compartilhados e dono por onda:** `pyproject.toml`/`uv.lock`: nenhuma dependência nova prevista (se uma issue precisar, avisa o orquestrador antes) · migrations: T3 (onda 1), mais nenhuma · `openapi.json` + cliente TS: T3 (onda 1), T13 (onda 2), T16 (onda 3), T19 (onda 4) · `sistema_base.md`: T8 (onda 2), T15 (onda 3), T20 (onda 5) · `domain/ficha.py`: T2 (1), T14 (3), T18 (4) · `application/handoff.py`: T15 (3), T18 (4) · `evals/`: T4 (1), T15 (3), T20 (5).

**O que mudou de dono em relação às issues publicadas antes desta spec** (a issue diz isso no topo):
- Linhas de prompt da #99 (cartão), da #100 (tom da loja como limite) e a persona da #107 no bloco da loja → #110.
- Badge de registro e perfil (#100), "Ver rastro" (#108), retirada no painel (#95) e indicações (#128) → T19.
- Passo 2 do prompt da #101 → instrução no próprio resultado de `consultar_estoque` (e #110).
- A varredura de textos de campo vazio da #102 vira só teste; se achar algo, a correção é um `fix` do orquestrador.
- Tirar o `xfail` de cada caso do roteiro é tarefa do orquestrador ao integrar a onda em que o caso passa a passar.

## Riscos e decisões
- **Ondas 1 grandes (T2, T3)** → são mecânicas e não mudam comportamento; a bateria inteira e o eval fake precisam dar o mesmo resultado de antes. Se passarem de ~400 linhas, o operário avisa e o orquestrador decide se divide.
- **Ferramentas novas somam campos nulos** e podem estourar o limite de uniões do modo estrito da Anthropic (`test_ferramentas_strict_dentro_dos_limites_da_api`) → ferramentas novas não estritas por padrão (validação no handler), como `registrar_interesse`; o teste roda a cada integração.
- **Custo**: prompt reescrito e ferramentas novas aumentam o prefixo → teto de +20% no prefixo estável (#110) e o roteiro real mede o custo (#111).
- **Comportamento entre ondas**: entre a onda 2 e a 5 o prompt ainda é o antigo; as ferramentas novas se guiam pela própria descrição e pelo `proximo_passo` dos resultados. O roteiro real só é exigido na onda 6.
- **Material da Power** fica em `docs/` excluído do git por `.git/info/exclude` → as worktrees não o recebem; a #110 lê o PDF da cópia principal.
- Decisões da conversa: preço do aparelho com produto definido ou 2 pedidos e a pergunta da data na mesma mensagem; roteiro real no deploy com teto de US$ 0,50; emoji espelha o cliente; material da Power orienta o prompt com as nossas palavras (atualizar `CLAUDE.md` §1.6 e §1.7 nos commits da #104 e da #110).

## Fora do escopo técnico
- Dividir `processar_conversa.py` além dos ganchos; mudar o provedor ou o modelo do LLM.
- Armazenamento de mídia em S3/R2 (fotos usam a `ArmazenamentoMidia` atual, em disco).
- Envio automático para indicados.

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-11-30 | Rascunho inicial: onda 1 de contratos (pacote de ferramentas, ganchos, migration única) e posse de arquivos por onda |
| 2026-11-30 | #128 para a onda 2 e #95 sem depender da #107; aprovado pelo usuário |
| 2026-12-01 | Ajustes do teste manual do dono: recomendação com 3 opções perto do orçamento, busca com folga de 15%, opções em tópicos, sem ponto e vírgula e vocativo do cliente |
| 2026-12-01 | Ficha só grava o que o cliente disse: troca "sim" com prova e `registrar_compra` com `nao_registrado` |
| 2026-12-01 | 6ª rodada real: relógio fixo do eval, recusa de negócio como aviso, elogio da escolha pelo código e registro informal com exemplos |
| 2026-12-02 | Teste manual do dono: vocativo em 1 de cada 3 respostas, alternando a família de gírias, e aberturas variadas |
