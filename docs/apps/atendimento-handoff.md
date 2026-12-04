# Atendimento: handoff, distribuição, follow-up e agendamento

> Código: `backend/app/application/{handoff,distribuir_lead,distribuicao_memoria,notificar_vendedor,followup,followup_memoria,agendamento,relogio}.py`, `backend/app/adapters/inbound/http/{followup,schemas_followup}.py`

## Visão geral (para quem não é técnico)

Este módulo cuida do "vai e vem" entre a IA e as pessoas da loja, e do ritmo das conversas:

1. **Handoff (passagem de bastão).** A IA conduz o cliente até um ponto em que precisa de um humano (cliente fechou o pedido, pediu mais desconto do que a IA pode dar, ou a IA teve uma falha técnica). Ela então "chama o vendedor": a conversa passa a ficar com a pessoa, a IA fica em silêncio, e o vendedor recebe um **resumo pronto** (o que o cliente quer, troca, proposta, o que falta, últimas falas). Quando o vendedor terminar, ele pode **devolver** a conversa à IA, que continua de onde parou sem repetir perguntas.
2. **Distribuição de leads.** Quando há vários vendedores, cada novo lead vai para um deles respeitando a **porcentagem** que o dono da loja definiu (por exemplo 60% / 40%). Quem decide é o código, com uma fórmula justa e determinística.
3. **Aviso ao vendedor no WhatsApp.** Assim que o lead é atribuído, o vendedor recebe uma mensagem no WhatsApp pessoal com o resumo e um link que abre a conversa no painel.
4. **Follow-up automático.** Se o cliente some no meio da conversa, a IA manda **uma** mensagem curta para retomar (poucas vezes, só em horário comercial, só enquanto o lead é da IA). Quem decide *quem* e *quando* é o código; o LLM só redige o texto.
5. **Espera entre mensagens (debounce).** Cliente costuma mandar várias mensagens seguidas ("oi", "queria um iphone", "o 15"). O sistema espera alguns segundos de silêncio e só então responde, uma vez, a tudo.
6. **Relógio injetado.** O tempo nunca é lido direto da máquina nas regras de negócio: passa-se um relógio que, nos testes, é falso e avança sozinho. Assim, testar "o cliente sumiu por 26 horas" leva milissegundos.

Analogia: a IA é a recepcionista; o handoff é ela chamando um consultor e entregando uma ficha resumida; a distribuição é o sorteio justo de qual consultor atende; o follow-up é o lembrete gentil "ainda está por aí?"; o debounce é esperar o cliente terminar de falar antes de responder.

## Responsabilidades

| Responsabilidade | Onde |
|---|---|
| Quem é o dono da conversa (`ia` ou `vendedor`): assumir, devolver, chamar o vendedor | `application/handoff.py` (`CasosHandoff`) |
| Montar o resumo do handoff (parte estruturada determinística + observações opcionais do LLM) | `application/handoff.py` (`montar_resumo_estruturado`, `ResumoHandoff`) |
| Encadear ações depois do handoff (avisar o vendedor, depois exportar ao ERP) sem que uma falha derrube as outras | `application/handoff.py` (`GanchosHandoff`) |
| Escolher o vendedor por porcentagem (cálculo no domínio; orquestração aqui) | `application/distribuir_lead.py`; regra em `backend/app/domain/distribuicao.py` |
| Atribuir o dono, avisar o vendedor no WhatsApp com o resumo | `application/notificar_vendedor.py` |
| Follow-up: achar leads parados, decidir (domínio), redigir (LLM), enviar, registrar | `application/followup.py`; regra em `backend/app/domain/followup.py` |
| Configuração do follow-up (rotas REST) | `adapters/inbound/http/{followup,schemas_followup}.py` |
| Debounce por conversa e trava de processamento | `application/agendamento.py` |
| Portas de relógio e relógios falsos de teste | `application/relogio.py` |

## Arquivos (arquivo → papel)

| Arquivo | Papel |
|---|---|
| `backend/app/application/handoff.py` | `CasosHandoff` (`assumir`, `devolver`, `chamar_vendedor`, `resumo_do_lead`), `ResumoHandoff`, `AcordoFechado`, `GanchosHandoff`, porta `AoSolicitarHandoff`, exceções `LeadNaoEncontrado`/`VendedorNaoEncontrado`/`ConflitoDono` |
| `backend/app/application/distribuir_lead.py` | `DistribuirLead.executar`; portas `ListaVendedores` e `AtribuicoesLead` (`travar_loja`, `vendedor_atribuido`, `contar_por_vendedor`, `atribuir`) |
| `backend/app/application/distribuicao_memoria.py` | `MemoriaAtribuicoes`: implementação em memória (testes) |
| `backend/app/application/notificar_vendedor.py` | `NotificarVendedorNoHandoff` (gancho real), `montar_mensagem_vendedor`, `formatar_brl`, `numero_whatsapp` |
| `backend/app/application/followup.py` | `EnviarFollowups`, `ConfigurarFollowup`, `RedatorFollowupLLM`, `CandidatoFollowup`, portas `RepositorioConfigFollowup`/`RepositorioFollowup`/`RegistroTentativas`/`RegistroSaida`/`RedatorFollowup` |
| `backend/app/application/followup_memoria.py` | `ConfigFollowupEmMemoria`, `FollowupEmMemoria` (testes) |
| `backend/app/application/agendamento.py` | Portas `AgendadorConversas`/`TravaConversa`; `ProcessarQuandoQuieto`; `AgendadorEmMemoria`, `TravaEmMemoria` |
| `backend/app/application/relogio.py` | Portas `RelogioPort` (monotônico) e `RelogioParedePort` (UTC); `RelogioFalso`, `RelogioParedeFalso` |
| `backend/app/adapters/inbound/http/followup.py` | `GET`/`PUT /lojas/{loja_id}/config/followup` |
| `backend/app/adapters/inbound/http/schemas_followup.py` | `FollowupSchema` (entrada e saída) |

Arquivos de apoio fora do escopo, mas essenciais para entender: `backend/app/domain/distribuicao.py` (algoritmo de déficit), `backend/app/domain/followup.py` (`decidir_followup`), `backend/app/adapters/outbound/db/{distribuicao,followup}.py` (SQL), `backend/app/infra/fila.py` (`AgendadorArq`, `TravaRedis`), `backend/app/infra/worker.py` (cron), `backend/app/infra/relogio.py` (relógios reais). Ver [dominio.md](dominio.md) e [nucleo-backend.md](nucleo-backend.md).

## Entidades e dados

| Dado | Onde | Observação |
|---|---|---|
| `leads.dono` | `leads` | `ia` ou `vendedor`. "Aguardando vendedor" = `dono=vendedor` **sem** `vendedor_id` |
| `leads.vendedor_id` | `leads` | Vendedor atribuído; é o que a distribuição conta |
| `vendedores` | tabela | `peso_percentual` (0 a 100), `ativo`, `telefone` (para o aviso). Pesos não precisam somar 100 |
| `eventos` tipo `dono_mudou` | `eventos` | Auditoria de cada troca de dono (`origem`: `distribuicao`, `celular_da_loja`; ou vazio quando vem do painel) |
| `eventos` tipo `handoff_resumo` | `eventos` | Payload = `ResumoHandoff.para_dict()`; o último é lido por `resumo_do_lead` |
| `eventos` tipo `followup` | `eventos` | Uma linha por tentativa (`tentativa`, `etapa`), com `criado_em` explícito; é o histórico de tentativas |
| `config_followup` | tabela (`ConfigFollowupRow`) | Uma linha por loja (`ligado`, `horas_por_etapa` JSON, `max_tentativas`, `intervalo_horas`, `hora_inicio`, `hora_fim`, `max_dias_parado`) |
| `estado.handoff_solicitado`, `estado.motivo_handoff` | estado do atendimento (JSON versionado) | Marcados pela ferramenta `chamar_vendedor` ou pela falha do LLM; lidos por `ProcessarConversa._passar_ao_vendedor` |
| `estado.devolvida_a_ia` | estado do atendimento (JSON versionado) | `CasosHandoff.devolver` grava `True` (sempre, mesmo sem handoff pendente); `chamar_vendedor` que transfere de verdade grava `False`. Impede a IA de transferir de novo sem novo pedido do cliente |
| Chaves Redis `ultima_mensagem:{id}`, `trava:{id}` | Redis | Debounce e trava (ver Fluxos) |

Esquema completo em [../database.md](../database.md).

## Interfaces

### Rotas HTTP do escopo

| Método e rota | Handler | O que faz |
|---|---|---|
| `GET /lojas/{loja_id}/config/followup` | `obter_followup` | Lê a configuração; sem gravação anterior devolve o padrão (desligado; qualificado 2 h, interesse identificado 24 h) |
| `PUT /lojas/{loja_id}/config/followup` | `atualizar_followup` | Valida (`ConfigurarFollowup.atualizar`) e grava; erros de validação voltam por campo (`ErrosDeValidacao`) |

O router declara `dependencies=[Depends(loja_autorizada)]` (regra do `CLAUDE.md` §6). Campos de `FollowupSchema`: `ligado`, `horas_por_etapa` (etapa do kanban -> horas), `max_tentativas` (1 a 5), `intervalo_horas`, `hora_inicio`/`hora_fim` (`HH:MM`, fuso de Brasília), `max_dias_parado`.

As rotas que **disparam** o handoff manual ficam no painel ([painel-api.md](painel-api.md)): `POST /lojas/{loja_id}/leads/{lead_id}/assumir` (corpo `vendedor_id`) e `POST .../leads/{lead_id}/devolver`, que chamam `CasosHandoff.assumir`/`devolver` via `CasosPainel`. A distribuição de porcentagens é configurada em `GET/PUT /lojas/{loja_id}/config/vendedores` ([config-loja.md](config-loja.md)).

### Ferramenta do agente

| Ferramenta | Definida em | Efeito |
|---|---|---|
| `chamar_vendedor(motivo)` | `application/agente/ferramentas.py:1186` | Marca `handoff_solicitado=True` e `motivo_handoff` no estado. Idempotente. O motivo `acordo_fechado` só é aceito depois de `fechar_acordo` (senão `ErroFerramenta`). Com `acordo` gravado o motivo é sempre `acordo_fechado`. Se a conversa foi **devolvida à IA** (`estado.devolvida_a_ia`) e o cliente não pediu uma pessoa de novo (`pede_atendente`), não transfere: devolve `status: nao_transferido` e a IA segue a venda (o acordo fechado é a exceção). Não passa a conversa ao vendedor na hora: isso acontece **depois** da resposta ao cliente (ver fluxo) |

### Portas (Protocol) e implementações

| Porta | Definida em | Implementações |
|---|---|---|
| `AoSolicitarHandoff.handoff_solicitado(loja_id, lead_id, resumo)` | `handoff.py` | `NotificarVendedorNoHandoff`, `ExportarHandoffParaErp` ([estoque-erp.md](estoque-erp.md)), `GanchosHandoff` (composição), `AoSolicitarHandoffNulo` |
| `AtribuicoesLead`, `ListaVendedores` | `distribuir_lead.py` | `AtribuicoesLeadSql`, `RepositorioVendedoresSql`; `MemoriaAtribuicoes` (testes) |
| `RepositorioConfigFollowup`, `RepositorioFollowup`, `RegistroTentativas`, `RegistroSaida` | `followup.py` | `RepositorioConfigFollowupSql`, `RepositorioFollowupSql`, `RegistroTentativasSql`, `RepositorioProcessamentoSql`; `ConfigFollowupEmMemoria`/`FollowupEmMemoria` |
| `RedatorFollowup` | `followup.py` | `RedatorFollowupLLM` |
| `AgendadorConversas`, `TravaConversa` | `agendamento.py` | `AgendadorArq`, `TravaRedis` (`infra/fila.py`); `AgendadorEmMemoria`, `TravaEmMemoria` |
| `RelogioPort`, `RelogioParedePort` | `relogio.py` | `RelogioSistema`, `RelogioParedeSistema` (`infra/relogio.py`), `RelogioParede` (epoch, `infra/fila.py`); `RelogioFalso`, `RelogioParedeFalso` |

## Fluxos principais

### Handoff: quem assume e quem devolve

```mermaid
stateDiagram-v2
  [*] --> IA: lead novo (dono ia)
  IA --> AguardandoVendedor: chamar_vendedor (IA) ou falha do LLM
  IA --> Vendedor_pausa: vendedor responde pelo celular da loja (fromMe)
  AguardandoVendedor --> VendedorAtribuido: distribuicao por porcentagem (gancho)
  AguardandoVendedor --> VendedorAtribuido: assumir (vendedor no painel)
  VendedorAtribuido --> IA: devolver (painel)
  AguardandoVendedor --> IA: devolver (painel)
  Vendedor_pausa --> IA: devolver (painel)
  Vendedor_pausa --> VendedorAtribuido: assumir (painel)
```

Legenda do estado no banco: `IA` = `dono=ia`; `AguardandoVendedor` = `dono=vendedor`, `vendedor_id` vazio; `VendedorAtribuido` = `dono=vendedor`, `vendedor_id` preenchido; `Vendedor_pausa` = pausa provisória do celular (`dono=vendedor`, `vendedor_id` preservado se já houvesse; veja [canais.md](canais.md)). Enquanto `dono=vendedor`, o worker consome as mensagens do cliente e **não responde** (`ProcessarConversa.__call__`, `application/agente/processar_conversa.py:173`).

Regras de `assumir` (`CasosHandoff.assumir`): exige vendedor existente na loja; se já é do mesmo vendedor, devolve sem publicar de novo; se é de **outro** vendedor, `ConflitoDono("A conversa ja esta com outro vendedor.")`. Aceita também a conversa "aguardando vendedor" e a pausa do celular. `devolver` só vale se `dono=vendedor` (senão `ConflitoDono("A conversa ja esta com a IA.")`).

### Handoff pedido pela IA (do clique ao WhatsApp do vendedor)

```mermaid
sequenceDiagram
  participant Cli as Cliente
  participant IA as ProcessarConversa (worker)
  participant H as CasosHandoff.chamar_vendedor
  participant LLM as LLM (so observacoes)
  participant G as GanchosHandoff
  participant N as NotificarVendedorNoHandoff
  participant D as DistribuirLead
  participant WA as Evolution (WhatsApp do vendedor)
  Cli->>IA: mensagem que fecha o pedido ou pede mais desconto
  IA->>IA: ferramenta chamar_vendedor(motivo) marca handoff_solicitado
  IA->>Cli: responde (aviso de que o vendedor vai continuar)
  IA->>H: _passar_ao_vendedor(motivo)
  H->>H: dono = vendedor sem vendedor_id (limpa vendedor antigo), publica DonoMudou
  H->>H: monta resumo estruturado (so le estado e mensagens)
  H->>LLM: 2 a 3 frases de observacoes (falha ou vazio = None)
  H->>H: grava evento handoff_resumo
  H->>G: handoff_solicitado(loja, lead, resumo)
  G->>N: gancho 1 (avisar o vendedor)
  N->>D: transacao propria: travar_loja, ja atribuido? senao escolher_vendedor
  D-->>N: vendedor_id ou SemVendedorDisponivel
  N->>N: definir_dono(vendedor:id, origem distribuicao), commit solta a trava
  N->>N: publica DonoMudou (card mostra quem atende)
  N->>WA: enviar_texto(resumo + link do painel); registra id (RegistroEnviadas)
  G->>G: gancho 2 (exportar ao ERP, depois da atribuicao)
```

Detalhes que importam:

- **A IA responde primeiro, o handoff vem depois** (`ProcessarConversa.rodar`: `_conversar` e então `_passar_ao_vendedor`). Falha no handoff é logada e engolida: a conversa já respondeu ao cliente.
- **Motivos** (`motivo`), traduzidos por `_motivo_legivel` para texto que o vendedor entende:

| Motivo | Quem gera | Texto no resumo |
|---|---|---|
| `acordo_fechado` | IA, após `fechar_acordo` | "Acordo fechado pela IA: cliente vai à loja em <data> para concluir; confira os detalhes abaixo." (precisa do bloco `acordo` no estado; senão o motivo passa direto) |
| `negociacao` | Ferramenta de desconto quando o cliente pede mais do que o teto/brinde (`ferramentas.py:1045`) | "Negociação: o cliente pediu mais desconto/brinde ... Desconto já liberado pela IA: ... (teto da IA: ...). Proposta atual: ... A IA parou aqui: siga com o cliente." |
| `falha_llm` | `ProcessarConversa._falha_llm` quando o LLM está indisponível | "A IA teve uma falha técnica e passou o atendimento para você. O cliente estava em <etapa>; falta: ..." (até 3 pendências + "e mais N") |
| qualquer outro texto | IA (texto livre) | Passa direto |

- **Resumo (`ResumoHandoff`) é determinístico**: `montar_resumo_estruturado` só lê o estado (ficha, `ultima_proposta`, `acordo`) e as mensagens; **nenhum valor é calculado aqui** (vêm do domínio via `ultima_proposta`) e nada monetário é decidido pelo LLM. O único trecho de LLM é `observacoes` (até 600 caracteres, `max_tokens=300`, sem ferramentas; se o LLM falha, devolve vazio ou pede ferramenta, vira `None`). Conteúdo: motivo, aparelho desejado (com aviso "bateria não cadastrada" em seminovo sem dado), cor, SKU, troca e condição do usado, `troca_status` (`avaliada`/`avaliacao_na_loja`/`sem_troca`), valores (aparelho, troca, desconto, proposta, parcelas), forma de pagamento, data prevista, pendências da ficha, últimas 3 falas do cliente (140 caracteres cada) e o `AcordoFechado` (forma, total, data, endereço, horários, chave Pix). Serialização com `para_dict`/`de_dict`, tolerante a resumos antigos sem os campos novos.
- **Chamada repetida**: se `lead.dono` já é `vendedor`, `chamar_vendedor` não troca o dono nem republica `DonoMudou`, mas ainda grava novo resumo e roda os ganchos; o gancho de aviso retorna cedo se já há vendedor atribuído.
- **Falha de gancho nunca desfaz o handoff**: `GanchosHandoff` captura exceção de cada gancho, loga e segue para o próximo. A ordem importa: o ERP vê a atribuição feita pelo aviso.

### Devolver à IA

```mermaid
sequenceDiagram
  participant V as Vendedor (painel)
  participant H as CasosHandoff.devolver
  participant T as Transcricao da IA
  participant E as Estado do atendimento
  V->>H: POST .../devolver
  H->>H: dono == vendedor? senao ConflitoDono
  H->>T: acrescenta (por acrescimo) mensagem system: instrucao de continuar sem repetir perguntas + o que foi dito com o vendedor
  H->>E: limpa handoff_solicitado e motivo_handoff; marca devolvida_a_ia=true
  H->>H: definir_dono(ia); publica DonoMudou
```

A mensagem de contexto inclui as falas do **vendedor** e as do cliente já consumidas desde a última fala da IA; entradas do cliente ainda não consumidas ficam de fora (viram a mensagem `user` do próximo turno, sem duplicar). A instrução manda registrar com a ferramenta certa qualquer dado novo passado ao vendedor antes de perguntar de novo. Se o vendedor não trocou mensagens, o texto diz isso.

### Distribuição de leads por porcentagem

O algoritmo é o do domínio (`escolher_vendedor`, `backend/app/domain/distribuicao.py`), puro e determinístico:

- **Elegível** = `ativo` e `disponivel` e `peso > 0`. Quem não é elegível não recebe e **não entra** no total da proporção.
- Para cada elegível: `peso_alvo = peso / soma_pesos_elegiveis` e `participacao = leads_atribuidos / total_atribuido_aos_elegiveis`. Recebe o maior **déficit** (`peso_alvo - participacao`). A comparação é feita escalando por `soma * total` em `Decimal` (sem divisão, sem erro de arredondamento).
- Empate: maior peso; depois, menor id (`UUID.int`). A ordem dos candidatos não influencia.
- Sem candidatos, nenhum ativo/disponível ou pesos zerados: devolve `SemVendedorDisponivel(motivo)` (`sem_candidatos`, `nenhum_ativo_disponivel`, `pesos_zerados`) e o lead segue "aguardando vendedor".

`DistribuirLead.executar` (a orquestração):

1. `travar_loja`: `pg_advisory_xact_lock(hashtextextended('distribuicao-leads:<loja>', 0))`, dura até o commit/rollback do chamador (serializa distribuições concorrentes da mesma loja; lojas não se bloqueiam).
2. Se o lead já tem vendedor, devolve esse (idempotente).
3. Lê pesos **a cada chamada** (mudança no painel vale para o próximo lead), conta `leads` por `vendedor_id` na loja (todo o histórico) e escolhe.
4. `atribuir` grava só `leads.vendedor_id`; quem muda o `dono` é o gancho.

`NotificarVendedorNoHandoff` abre uma **sessão própria e curta** (`abrir`: commit ao sair) para distribuir e definir o dono, e só **depois de fechada** envia o WhatsApp: nenhuma chamada HTTP segura a trava da loja.

### Aviso ao vendedor no WhatsApp

Mensagem montada por `montar_mensagem_vendedor` (só formata o que o resumo trouxe): "Novo cliente esperando atendimento", cliente (nome ou "sem nome"), contato (`+<dígitos>`, só se o canal é WhatsApp), motivo, aparelho/cor/SKU, troca (com condição e valor, ou "avaliação na loja"), proposta e valores, pagamento, data prevista, bloco "Acordo fechado" (forma, total, data, endereço, horário, chave Pix), pendências, últimas mensagens do cliente, observações e `Abrir no painel: <PAINEL_URL>/conversas?lead=<id>`. Valores com `formatar_brl` (`ROUND_HALF_UP`, `R$ 1.234,56`).

O número do vendedor passa por `numero_whatsapp`: só dígitos; 10 ou 11 dígitos recebem o DDI `55`; 12 ou mais seguem como estão; menos que 10 vira `None`. O envio usa a **instância WhatsApp da própria loja** (`WhatsAppGateway.enviar_texto`) e registra o id em `RegistroEnviadas` para o eco `fromMe` não virar "vendedor pelo celular".

Tolerâncias (todas não fatais, apenas log): lead não encontrado; sem vendedor disponível (fica aguardando); vendedor sem telefone válido (atribuído, mas não avisado); falha no envio (atribuído, não avisado).

### Follow-up automático

```mermaid
sequenceDiagram
  participant C as Cron arq (a cada 5 min, unique)
  participant E as EnviarFollowups
  participant Cfg as RepositorioConfigFollowup
  participant R as RepositorioFollowup
  participant D as decidir_followup (dominio)
  participant Tr as TravaRedis
  participant Re as RedatorFollowupLLM
  participant Ca as CanalPort
  C->>E: followup_cron -> followups()
  E->>Cfg: lojas_com_followup_ligado
  loop cada loja
    E->>R: listar_candidatos(etapas, parado_antes_de = agora - menor horas configurada)
    loop cada candidato
      E->>D: decidir(config, fatos, agora)
      alt nao enviar
        D-->>E: motivo de espera
      else enviar (tentativa n)
        E->>Tr: adquirir(conversa) (ocupada = tenta na proxima rodada)
        E->>Re: redigir (None = nao envia)
        E->>E: registra evento followup ANTES do envio
        E->>Ca: enviar texto
        E->>E: registrar_saida, acrescenta na transcricao, publica EventoMensagemNova
        E->>Tr: liberar
      end
    end
  end
```

Decisão (`decidir_followup`, `backend/app/domain/followup.py`), na ordem; o primeiro "espera" vence:

| # | Condição | `MotivoEspera` |
|---|---|---|
| 1 | Follow-up desligado na loja | `desligado` |
| 2 | Dono não é a IA | `dono_vendedor` |
| 3 | Etapa sem horas configuradas (só valem `novo_contato`, `interesse_identificado`, `interesse_qualificado`) | `etapa_nao_configurada` |
| 4 | Última mensagem é do cliente (a IA ainda vai responder) | `aguardando_ia` |
| 5 | `tentativas >= max_tentativas` (tentativas = follow-ups **depois** da última fala do cliente; se ele responde, o ciclo recomeça) | `maximo_de_tentativas` |
| 6 | Parado há mais de `max_dias_parado` dias | `abandonado` |
| 7 | Parado há menos que as horas da etapa | `ainda_nao_parado` |
| 8 | Último follow-up há menos que `intervalo_horas` | `intervalo` |
| 9 | Fora do horário comercial (`hora_inicio` inclusivo, `hora_fim` exclusivo, fuso fixo UTC-3) | `fora_do_horario` |

Caso contrário: `enviar=True` com `tentativa = tentativas + 1`.

Observações de execução:

- **Loja não liberada = nenhum follow-up.** `EnviarFollowups` consulta `GuardaLiberacao.loja_liberada(loja)` em cada loja com follow-up ligado e devolve 0 se a situação não for `liberado` (aqui o simulador **não** vale: lead de teste não recebe follow-up). Ver [onboarding.md](onboarding.md).
- **Texto** redigido por `RedatorFollowupLLM` com o prompt do sistema da loja (`montar_sistema`), um resumo "o que já sabemos" da ficha e as últimas 6 mensagens; a instrução pede até 2 frases, sem preços, descontos, prazos ou disponibilidade, tom da loja e, na última tentativa, "deixe a porta aberta". Sem ferramentas (`max_tokens=300`). `ErroLLM` vira "não envia agora".
- **Voz da loja e emoji (M18).** `EnviarFollowups`, `RedatorFollowupLLM` e o `Vigia` recebem `perfis: LeitorPerfilAtivo | None` (ligado a `LeitorPerfilAtivoPorFabrica` em `criar_followups` e `ganchos/vigia.criar_job`). O redator passa a voz ao `montar_sistema`; com o perfil "emojis: nenhum", a instrução da reabordagem deixa de sugerir "UM emoji" e diz "não use emoji" (o recontato também), e **todo** texto enviado sai sem emoji: o da LLM e o modelo fixo `textos_etapas` da loja (`_sem_emoji_do_perfil`). O vigia aplica o mesmo filtro em "Recebi sua mensagem, já te respondo" e no aviso do vendedor. Sem perfil (o padrão) nada muda; falha ao ler o perfil vale o padrão. Ver [perfil-atendimento.md](perfil-atendimento.md).
- **Texto**, no canal do lead; a reabordagem (etapa 1) vira nota de voz só para loja com voz ligada (`audio` + `loja_com_voz`). Canal sem adaptador no mapa é pulado em silêncio.
- **Trava por conversa**: usa a mesma `TravaRedis` do processamento (`_TRAVA_TTL_S = 120`), então nunca colide com o agente respondendo.
- **Registro antes do envio**: o evento `followup` é gravado antes de `canal.enviar`. Na dúvida, prefere **não repetir** a mensagem ao cliente (ao custo de gastar uma tentativa se o envio falhar).
- Uma exceção em um lead ou loja é logada e não impede os demais. A rodada devolve quantos follow-ups enviou (`followup_cron` loga).
- `listar_candidatos` (SQL) pega a conversa mais recente de cada lead, a última mensagem, as tentativas e o último follow-up, e faz `commit` ao final (encerra a transação de leitura).

### Agendamento e espera entre mensagens (debounce)

```mermaid
sequenceDiagram
  participant Ent as Entrada (canal)
  participant Ag as AgendadorArq (Redis + arq)
  participant J as Job processar_conversa
  participant PQ as ProcessarQuandoQuieto
  participant Tr as TravaRedis
  participant P as ProcessarConversa
  Ent->>Ag: agendar(conversa) grava ultima_mensagem e enfileira job (defer = FILA_JANELA_S)
  Note over Ag: cada mensagem nova = novo job (id conversa:id:ts_ms)
  J->>PQ: executar(conversa)
  PQ->>Ag: pendente? None = nada novo, sai
  alt passou menos que a janela desde a ultima mensagem
    PQ->>Ag: reagendar(janela - decorrido)
  else quieto
    PQ->>Tr: adquirir(conversa, ttl)
    alt trava ocupada
      PQ->>Ag: reagendar(1 s, nova_tentativa=True)
    else
      PQ->>P: processar(conversa)
      PQ->>Tr: liberar
      PQ->>Ag: concluir(ate) (so se nao chegou mensagem mais nova)
    end
  end
```

Por que assim (`backend/app/infra/fila.py`, docstring): o arq ignora job duplicado com o mesmo `_job_id` e só apaga a chave ao terminar; um id fixo por conversa perderia a mensagem que chega durante o processamento. Por isso o id é `conversa:{id}:{ts_ms}` (por última mensagem): reenfileirar a mesma mensagem é ignorado, e quando um job antigo dispara e vê mensagem mais nova, `reagendar` cai no id do job mais novo (já existente). Só o job da última mensagem processa. O estado "última mensagem não processada" fica em Redis (`ultima_mensagem:{id}`, expira em 24 h) porque API e worker são processos diferentes. A trava é `SET NX PX` com token por posse e liberação por compare-and-delete em Lua.

Também ligado a essa espera: se o cliente escrever **durante** a geração da resposta, o agente pode descartar a resposta e reprocessar; o limite (`FILA_MAX_DESCARTES`, `DescartesRedis`) é do módulo do agente ([agente.md](agente.md)).

### Relógio injetado

Três "relógios" diferentes convivem, cada um para um fim:

| Relógio | Tipo | Para quê | Real | Falso (testes) |
|---|---|---|---|---|
| `RelogioPort` | `agora() -> float` (monotônico) + `dormir(s)` | Medir intervalos (latência do LLM, duração da rodada) | `RelogioSistema` (`time.monotonic`) | `RelogioFalso` (`dormir` avança sem esperar e registra) |
| `RelogioParedePort` | `agora() -> datetime` UTC | Comparar com horários gravados (telemetria do agente) | `RelogioParedeSistema` | `RelogioParedeFalso` (`avancar`, `definir`) |
| `RelogioParede` (`infra/fila.py`) | epoch `float` (`time.time()`) | Debounce: comparável entre API e worker, ao contrário do monotônico | `RelogioParede` | `RelogioFalso` serve (mesma interface) |

Handoff e follow-up usam um `agora: Callable[[], datetime]` injetado (padrão `datetime.now(UTC)` / `agora_utc` em `composicao.py:468`), o que permite testar "parado há 26 h" sem esperar. `decidir_followup` exige `agora` com fuso (`ValueError` caso contrário).

## Integração com outros módulos

```mermaid
graph TD
  AG["agente: ferramenta chamar_vendedor, _passar_ao_vendedor, _falha_llm"] --> HO["CasosHandoff"]
  PA["painel-api: assumir, devolver"] --> HO
  CAN["canais: fromMe -> PausarIAProvisorio"] -.-> HO
  HO --> RES["ResumoHandoff (evento handoff_resumo)"]
  HO --> GA["GanchosHandoff"]
  GA --> NV["NotificarVendedorNoHandoff"]
  GA --> ERP["ExportarHandoffParaErp (estoque-erp)"]
  NV --> DI["DistribuirLead"]
  DI --> DOM["domain/distribuicao.escolher_vendedor"]
  NV --> WA["WhatsAppGateway (canais)"]
  NV --> PUB["PublicadorPainel (DonoMudou)"]
  CRON["worker: followup_cron"] --> EF["EnviarFollowups"]
  EF --> DF["domain/followup.decidir_followup"]
  EF --> LLM["LLMPort (so redige)"]
  EF -->|"sem emoji se o perfil proibe"| PERF["perfil-atendimento: LeitorPerfilAtivo"]
  EF --> CP["CanalPort (canais)"]
  CFG["config-loja: vendedores e pesos"] --> DI
  FILA["canais -> AgendadorArq"] --> PQ["ProcessarQuandoQuieto"] --> AG
```

- O agente usa `CasosHandoff` através da porta que o `ProcessarConversa` recebe (`c._handoff`); a composição está em `infra/composicao.py` (`montar_casos_handoff`, `montar_aviso_handoff`, `montar_gancho_handoff`, `criar_gancho_handoff`) e o worker injeta `criar_gancho_handoff` em `criar_processador`.
- Em produção, `get_casos_painel` usa `montar_casos_painel`, que cria `CasosHandoff` **sem** gancho de aviso (`aviso=None` -> `AoSolicitarHandoffNulo`): assumir/devolver pelo painel não avisam ninguém, o que é esperado, pois o aviso só vale no `chamar_vendedor`.
- O resumo gravado também alimenta a tela do lead no painel ([painel-api.md](painel-api.md)) e a exportação ao ERP ([estoque-erp.md](estoque-erp.md)).

## Configuração

| Item | Onde | Efeito |
|---|---|---|
| `PAINEL_URL` (`Settings.painel_url`) | `.env` | Base do link `/conversas?lead=<id>` do aviso ao vendedor (padrão `http://localhost:3000`) |
| `FILA_JANELA_S` | `.env` | Debounce, padrão 10 s |
| `FILA_TRAVA_TTL_S` | `.env` | TTL da trava de conversa, padrão 120 s |
| `FILA_MAX_DESCARTES` | `.env` | Respostas descartadas por mensagem nova durante a geração (módulo do agente) |
| Cron `followup_automatico` | `infra/worker.py` | Minutos múltiplos de 5, `unique=True`, `timeout=300`, sem `run_at_startup` |
| Pesos dos vendedores | painel -> `config/vendedores` | `peso_percentual`, `ativo`, `telefone`; lidos a cada lead |
| Config do follow-up | painel -> `config/followup` | `ligado` (padrão **desligado**), `horas_por_etapa`, `max_tentativas` (padrão 2, máx. 5), `intervalo_horas` (padrão 24), `hora_inicio`/`hora_fim` (09:00 a 18:00), `max_dias_parado` (padrão 7) |
| `EVOLUTION_*`, `API_PUBLICA_URL` | `.env` | Necessárias para o aviso ao vendedor (instância WhatsApp da loja conectada); ver [canais.md](canais.md) |
| `LLM_*`, `ANTHROPIC_API_KEY` | `.env` | Redação do follow-up e das observações do resumo |

## Testes

| Arquivo | Cobre |
|---|---|
| `backend/tests/unit/application/test_handoff.py` | Assumir/devolver (dono, conflitos, evento `DonoMudou`), contexto da devolução sem duplicar, `chamar_vendedor`, resumo estruturado completo/sem LLM, motivos legíveis, acordo, seminovo sem bateria, serialização ida e volta e compatibilidade com resumos antigos |
| `backend/tests/unit/application/test_ganchos_handoff.py` | Ordem dos ganchos e isolamento de falhas |
| `backend/tests/unit/application/test_notificar_vendedor.py` | Texto do aviso, normalização do telefone, falhas não fatais |
| `backend/tests/unit/application/test_distribuir_lead.py`, `backend/tests/unit/domain/test_distribuicao.py` | Orquestração com `MemoriaAtribuicoes`; algoritmo de déficit, empates, inelegíveis |
| `backend/tests/unit/application/test_followup.py`, `backend/tests/unit/domain/test_followup.py` | Rodada completa com relógio falso, redator, trava; regras de decisão e horário comercial |
| `backend/tests/unit/agente/test_emoji_todas_as_saidas.py` | Regressão #180: follow-up (LLM e modelo fixo) e vigia sem emoji com o perfil "emojis: nenhum" |
| `backend/tests/unit/application/test_agendamento.py` | Debounce, reagendamento, trava ocupada, `AgendadorEmMemoria` |
| `backend/tests/unit/infra/test_worker_followup.py` | Cron a cada 5 minutos, hook do `ctx` |
| `backend/tests/integration/test_distribuicao_sql.py` | Contagem, atribuição e trava por loja no Postgres |
| `backend/tests/integration/test_notificar_vendedor_sql.py` | Gancho real com SQL e gateway falso |
| `backend/tests/integration/test_followup_sql.py`, `test_followup_api.py` | Candidatos/tentativas no Postgres e rotas de configuração |
| `backend/tests/integration/test_fila_redis.py` | `AgendadorArq`/`TravaRedis` reais (Redis) |

## Pegadinhas e dívidas técnicas

- **"Disponível" é sempre verdadeiro.** `DistribuirLead.executar` monta `Candidato(..., disponivel=True)` com o comentário "Divida: o schema nao tem horario por vendedor" (`distribuir_lead.py:62`). Distribuição não considera escala, folga ou horário.
- **A contagem da distribuição é de todo o histórico** (`contar_por_vendedor` não tem janela). Um vendedor novo (0 atribuídos) recebe a fila toda até alcançar a proporção; reativar ou mudar pesos não "zera" o placar. Leads reatribuídos contam só para o vendedor atual.
- **Resumo de handoff por reenvio pode regravar.** `chamar_vendedor` grava um novo evento `handoff_resumo` a cada chamada, mesmo se o lead já é do vendedor; `resumo_do_lead` lê o mais recente.
- **Pausa pelo celular não é handoff.** O `fromMe` usa `PausarIAProvisorio` (muda o dono sem resumo, aviso nem distribuição); a docstring de `get_pausar_ia` (`infra/dependencias.py`) diz que "sera religada ao handoff (#32)". Ver [canais.md](canais.md).
- **Assumir/devolver pelo painel sem aviso nem ERP**: `montar_casos_painel` não injeta o gancho. Só o handoff pedido pela IA distribui, avisa e exporta.
- **Aviso depende do WhatsApp da loja conectado**: o texto ao vendedor sai pela instância da própria loja; se a Evolution está fora ou desconectada o aviso é perdido (apenas log) e não há nova tentativa. O vendedor ainda vê o lead no painel (dono atribuído).
- **Follow-up gasta a tentativa mesmo se o envio falhar** (o evento é gravado antes). Decisão consciente (evitar duplicar mensagem ao cliente), mas pode deixar um lead sem o follow-up que "deveria" ter.
- **Follow-up só em WhatsApp e webchat.** `_criar_canais` não tem Instagram; lead de canal sem adaptador é pulado sem log. Também **só texto**, mesmo se o cliente falava por áudio.
- **Fuso fixo UTC-3** (`FUSO_LOJA`): sem horário de verão desde 2019, mas lojas fora do horário de Brasília (ex.: Acre, Fernando de Noronha) têm o horário comercial deslocado. Não há fuso por loja.
- **Horas do 1º follow-up são por etapa, mas o corte do SQL usa a menor delas** (`min(horas_por_etapa)`): lead em etapa de horas maiores aparece como candidato cedo e é filtrado pelo domínio (`ainda_nao_parado`); correto, porém consulta mais leads do que o necessário.
- **Três relógios** (monotônico, parede `datetime`, parede epoch) e `agora: Callable` soltos em composição: ao testar algo de tempo, confira qual deles o código usa. `RelogioParede` de `infra/fila.py` não é o `RelogioParedeSistema` de `infra/relogio.py`.
- **`chamar_vendedor` marca o estado, não muda o dono na hora**: entre a ferramenta e `_passar_ao_vendedor` a IA ainda responde ao cliente; se o processo cair nesse intervalo, o estado diz `handoff_solicitado=True` mas o `dono` continua `ia` (a conversa só passa ao vendedor na próxima rodada que chamar `_passar_ao_vendedor`, que depende de novas mensagens do cliente).
- **`devolvida_a_ia` só volta a `false` numa transferência real**: depois de `devolver`, a IA recusa `chamar_vendedor` (`nao_transferido`) até o cliente pedir uma pessoa (`pede_atendente`, heurística por regras) ou o acordo fechar. Se o cliente pedir de forma que a heurística não reconhece, a IA não passa ao vendedor. Sem a fala do turno (`ctx.fala_do_cliente is None`, caso de testes antigos) o pedido conta como feito.
- **`MemoriaAtribuicoes`/`FollowupEmMemoria` vivem em `application/`**, apesar de serem fakes de teste (conveniência de arquitetura: o `import-linter` permite, pois não importam adapters). Não os use em produção.

## Specs relacionadas

- [003-onboarding-guiado](../specs/003-onboarding-guiado/prd.md): follow-up e vigia do silêncio respeitam a liberação do agente (`followup.py`, `vigia.py`, #147) ([tech-spec](../specs/003-onboarding-guiado/tech-spec.md)).
- [005-perfil-atendimento](../specs/005-perfil-atendimento/prd.md): o "nunca emoji" do perfil vale também no follow-up e no vigia (`perfis`, #180) ([tech-spec](../specs/005-perfil-atendimento/tech-spec.md)).
