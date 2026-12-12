# Tech-spec 029 — Conversa certa antes de ligar a IA no cliente

- **Status:** aprovado em 2026-12-11
- **PRD:** [prd.md](prd.md)
- **Formato:** milestone `M39 — Conversa certa` (épico [SCRUM-149](https://otochpower.atlassian.net/browse/SCRUM-149))
- **Branch:** `milestone/m39-conversa-certa`

## Resumo da solução
Cinco frentes, todas com a decisão no código e a LLM só conversando:

| Frente | O que muda |
|---|---|
| Preço e cor | `decidir_preco` diz quando a cor ainda precisa ser perguntada; `consultar_preco` troca a pergunta final pela da cor. |
| Desconto e troca | Uma conta de domínio só, "valor com desconto e troca" (à vista e parcela), usada no degrau sem ficha, no concorrente e no novo `consultar_preco`. A troca ganha um 2º teto: o preço do aparelho desejado. |
| Troca × desejado | `marca_desejada` devolve a marca pedida, "ambígua" ou nada, e não mais a primeira da lista. `registrar_interesse` recusa o modelo que o cliente disse ter. |
| Data e hora | Um módulo de domínio decide se a loja está aberta agora e qual a saudação; a mensagem de estado leva hora, situação da loja e saudação. |
| Promessas e garantia | Nova tentativa automática da ferramenta e transferência com motivo `consulta_falhou`; frases do sistema sem "já te confirmo"; validação de saída barra promessa e garantia diferente da cadastrada; garantia obrigatória no onboarding, com aviso para a loja já liberada. |

## Arquitetura
| Camada | O que entra | Arquivos |
|---|---|---|
| domain | **Cor pendente na decisão de preço.** `PrecoExato.perguntar_cor` | `domain/preco_aparelho.py` |
| domain | **Teto duplo da troca e conta com desconto e troca.** `limitar_troca(..., preco_desejado)` e `valor_negociado(...)` | `domain/troca.py`, `domain/pagamento.py` |
| domain | **Marca desejada com ambiguidade.** `marca_desejada` devolve `str \| MarcaAmbigua \| None` | `domain/recomendacao.py` |
| domain | **Relógio do turno.** `situacao_loja(horarios, agora)` e `saudacao(agora)`, reusando `HorarioFuncionamento` | `domain/relogio_turno.py` (novo) |
| domain | **Garantia.** `garantia_divergente(texto, cadastro)` e garantia como pendência do onboarding | `domain/garantia.py` (novo), `domain/onboarding.py` |
| domain | **Motivo novo de transferência.** `MotivoTransferencia.CONSULTA_FALHOU` | `domain/transferencia.py` |
| application / agente | **Preço e cor**: pergunta da cor | `ferramentas/preco.py` |
| application / agente | **Desconto e troca**: uso de `valor_negociado` e do teto duplo | `ferramentas/{negociacao,concorrente,preco,proposta,usado}.py`, `troca_limite.py` |
| application / agente | **Troca × desejado** | `ferramentas/{recomendacao,interesse}.py` |
| application / agente | **Data e hora**: estado com hora, situação da loja e saudação | `prompt.py` (`mensagem_estado`), `processar_conversa.py` |
| application / agente | **Promessas e garantia** | `ferramentas/__init__.py` (nova tentativa e sinal de transferência), `texto_resposta.py` (frases e promessa), `turno/validacao_saida.py` (garantia), `turno/falha_consulta.py` (novo, transfere) |
| application / onboarding | Fatos com a garantia | `application/onboarding/casos_de_uso.py` |
| frontend | Aviso "cadastre a garantia" para a loja liberada | `components/layout/aviso-situacao.tsx` |

## Contratos
```python
# domain/preco_aparelho.py
@dataclass(frozen=True, slots=True)
class PrecoExato:
    item: ItemEstoque
    cor_assumida: bool
    perguntar_cor: tuple[str, ...] = ()
    """Cores (rótulos prontos) a perguntar nesta mensagem: preço igual entre as cores e nenhuma
    escolhida nem "tanto faz". Vazio = não pergunta (cor escolhida, assumida ou cor única)."""

# domain/troca.py
def limitar_troca(valor: Dinheiro, menor_preco_do_usado: Dinheiro | None,
                  preco_desejado: Dinheiro | None) -> Dinheiro:
    """O menor entre o valor da tabela, o menor preço de venda do modelo do usado e o preço
    do aparelho desejado (None = sem aquele teto)."""

# domain/pagamento.py
@dataclass(frozen=True, slots=True)
class ValorNegociado:
    a_vista: Dinheiro
    parcelas: int
    valor_parcela: Dinheiro
    troca_cobre: bool

def valor_negociado(preco: Dinheiro, desconto: Dinheiro, troca: Dinheiro, regras, taxas,
                    parcelas_max: int) -> ValorNegociado:
    """À vista e parcelamento máximo com desconto e troca (a mesma conta de calcular_pagamento)."""

# domain/recomendacao.py
@dataclass(frozen=True, slots=True)
class MarcaAmbigua:
    marcas: tuple[str, ...]

def marca_desejada(texto: str) -> str | MarcaAmbigua | None: ...

# domain/relogio_turno.py
@dataclass(frozen=True, slots=True)
class LojaAberta:
    fecha_as: time

@dataclass(frozen=True, slots=True)
class LojaFechada:
    abre_em: datetime | None  # None = sem próximo horário cadastrado

SituacaoLoja = LojaAberta | LojaFechada | None  # None = loja sem horário cadastrado

def situacao_loja(horarios: HorarioFuncionamento, agora: datetime) -> SituacaoLoja: ...
def saudacao(agora: datetime) -> str:  # "bom dia" (5h–11h59), "boa tarde" (12h–17h59), "boa noite"

# domain/garantia.py
@dataclass(frozen=True, slots=True)
class CadastroGarantia:
    geral: str | None
    novo: str | None
    seminovo: str | None

def garantia_cadastrada(c: CadastroGarantia) -> bool: ...
def garantia_divergente(frase: str, c: CadastroGarantia) -> bool:
    """A frase cita um prazo de garantia (dias, meses, anos) que não está em nenhum campo do cadastro."""

# domain/transferencia.py
class MotivoTransferencia(StrEnum):
    ...
    CONSULTA_FALHOU = "consulta_falhou"
```
- **Estado e eventos**:
  - Sem chave nova no estado do atendimento. O desconto já dado está em `estado.desconto.liberado`.
  - O resultado de ferramenta ganha `transferir: "consulta_falhou"` quando a nova tentativa também falha. O gancho `turno/falha_consulta.py` transfere pelo `CasosHandoff`, com o motivo novo.
- **Mensagem de estado** (`mensagem_estado`): novos argumentos `agora: datetime`, `situacao: SituacaoLoja` e `saudacao: str | None`. A saudação só vai na 1ª resposta da conversa ou depois de mais de 6 h sem mensagem.
  - Linha nova "Agora são HH:MM (dia). Loja aberta até 18:00" ou "Loja fechada, abre amanhã às 09:00".
  - A hora vai na mensagem de estado, nunca no system (o cache do prefixo não muda).
- **Onboarding**: o checklist `perfil` só fica completo com a garantia (`garantia`, ou `garantia_novo` e `garantia_seminovo`). A pendência tem o texto "Garantia".

## Dados e migrations
Nenhuma migration. As colunas de garantia já existem em `perfil_loja`.

## Critério de aceite → teste
| Critério (PRD) | Teste | Tipo |
|---|---|---|
| Mesmo preço entre cores → valor e pergunta da cor | `tests/unit/domain/test_preco_aparelho.py::test_perguntar_cor_com_preco_igual`, `tests/unit/agente/ferramentas/test_consultar_preco_trava.py::test_pergunta_final_e_a_cor` | unit |
| Preço diferente por cor → pede antes; 3ª vez o mais caro | `test_preco_aparelho.py` (casos já existentes mantidos) | unit |
| Cor já dita não é perguntada | `test_preco_aparelho.py::test_cor_dita_nao_pergunta`, `test_consultar_preco_trava.py::test_cor_dita_sem_pergunta` | unit |
| Desconto antes da ficha com troca → à vista e parcela | `tests/unit/domain/test_pagamento.py::test_valor_negociado_*`, `tests/unit/agente/ferramentas/test_negociacao_sem_ficha.py::test_degrau_com_troca_e_parcela` | unit |
| Novo pedido de preço mantém o desconto | `tests/unit/agente/ferramentas/test_consultar_preco.py::test_preco_com_desconto_liberado` | unit |
| Concorrente com troca e parcela | `tests/unit/agente/ferramentas/test_concorrente.py::test_cobre_com_troca_e_parcela` | unit |
| Troca ≤ preço do desejado | `tests/unit/domain/test_troca.py::test_teto_do_preco_desejado`, `tests/unit/agente/ferramentas/test_troca_limitada.py::test_teto_do_desejado_em_preco_proposta_usado` | unit |
| Troca × desejado (frases do PRD) | `tests/unit/domain/test_recomendacao.py::test_marca_desejada_casos_reais` (parametrizado) | unit |
| Ambígua → pergunta | `test_recomendacao.py::test_marca_ambigua`, `tests/unit/agente/ferramentas/test_recomendacao.py::test_ambigua_pede_escolha` | unit |
| Desejado = aparelho do cliente → recusa | `tests/unit/agente/ferramentas/test_interesse.py::test_recusa_modelo_do_usado` | unit |
| Hora, loja fechada e saudação no estado | `tests/unit/domain/test_relogio_turno.py`, `tests/unit/application/agente/test_prompt.py::test_estado_com_hora_e_loja` | unit |
| Nova tentativa responde | `tests/unit/agente/ferramentas/test_executor.py::test_nova_tentativa_ok` | unit |
| Duas falhas → vendedor, sem "já te confirmo" | `test_executor.py::test_duas_falhas_transferem`, `tests/unit/application/agente/turno/test_falha_consulta.py` | unit |
| Promessa da LLM barrada | `tests/unit/application/agente/test_validar_saida.py::test_promessa_*` | unit |
| Garantia divergente barrada | `tests/unit/domain/test_garantia.py`, `tests/unit/application/agente/turno/test_validacao_garantia.py` | unit |
| Onboarding sem garantia não envia; aviso para liberada | `tests/unit/domain/test_onboarding.py::test_perfil_sem_garantia_pendente`, `frontend/src/components/layout/aviso-situacao.test.tsx` | unit / componente |
| Roteiro fake verde | `evals.roteiro --modo fake` | eval fake |

## Plano de tarefas
| T | Título | Onda | Depende de | Arquivos (posse) | Jira |
|---|---|---|---|---|---|
| T1 | Preço e cor: cor sempre perguntada | 1 | — | `domain/preco_aparelho.py`, `agente/ferramentas/preco.py` e testes | [SCRUM-135](https://otochpower.atlassian.net/browse/SCRUM-135) |
| T2 | Teto duplo da troca e conta com desconto e troca (domínio) | 1 | — | `domain/troca.py`, `domain/pagamento.py` e testes | [SCRUM-150](https://otochpower.atlassian.net/browse/SCRUM-150) |
| T3 | Troca × desejado | 1 | — | `domain/recomendacao.py`, `agente/ferramentas/recomendacao.py`, `agente/ferramentas/interesse.py` e testes | [SCRUM-139](https://otochpower.atlassian.net/browse/SCRUM-139) |
| T4 | Data e hora no turno | 1 | — | `domain/relogio_turno.py` (novo), `agente/prompt.py`, `agente/processar_conversa.py` e testes | [SCRUM-140](https://otochpower.atlassian.net/browse/SCRUM-140) |
| T5 | Garantia obrigatória e checada | 1 | — | `domain/garantia.py` (novo), `domain/onboarding.py`, `application/onboarding/casos_de_uso.py`, `agente/turno/validacao_saida.py`, `frontend/src/components/layout/aviso-situacao.tsx` e testes | [SCRUM-151](https://otochpower.atlassian.net/browse/SCRUM-151) |
| T6 | Desconto e troca nas ferramentas | 2 | T1, T2 | `agente/ferramentas/{negociacao,concorrente,preco,proposta,usado}.py`, `agente/troca_limite.py` e testes | [SCRUM-136](https://otochpower.atlassian.net/browse/SCRUM-136) |
| T7 | Sem promessa: nova tentativa e transferência | 2 | T4 | `agente/ferramentas/__init__.py`, `agente/texto_resposta.py`, `domain/transferencia.py`, `agente/turno/falha_consulta.py` (novo), registro do gancho em `agente/processar_conversa.py` e testes | [SCRUM-141](https://otochpower.atlassian.net/browse/SCRUM-141) |

T7 depende de T4 só por posse de arquivo: as duas mexem em `processar_conversa.py`.

**Arquivos compartilhados e dono por onda:**
- `pyproject.toml`/`uv.lock`: ninguém.
- Migrations: ninguém.
- `openapi.json` + cliente TS: T5 na onda 1, se o contrato do onboarding mudar.

## Riscos e decisões
- **Trocar a pergunta final pela da cor muda o roteiro da Power** (casos de preço). Mitigação: T1 atualiza o roteiro fake junto. O CD roda o roteiro real no deploy, como sempre.
- **Barrar a garantia divergente por regex pode dar falso positivo**, por exemplo "a bateria dura 1 dia". Mitigação: só conta prazo próximo da palavra "garantia" (até 6 palavras). Testes com frases reais.
- **A nova tentativa dobra a espera numa falha.** Decisão do dono: 1 nova tentativa só.
- **`marca_desejada` passa a poder devolver `MarcaAmbigua`.** Mitigação: T3 é dona do único chamador (`ferramentas/recomendacao.py`).
- **Decisão**: a saudação é escolhida pelo código (período do dia); a LLM só usa a palavra pronta. Motivo: regra 1 do CLAUDE.md, a LLM não calcula horário.

## Fora do escopo técnico
- Feriados.
- Janela de atendimento da IA (SCRUM-143).
- Mudanças no vigia: "Recebi sua mensagem, já te respondo" é cumprido pela própria rodada em andamento.

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-11 | Rascunho inicial |
| 2026-12-12 | Implementada. Desvios: `proposta.py` fica em `agente/` (não em `ferramentas/`); o gancho `falha_consulta` é registrado em `turno/__init__.py` (`ganchos_padrao`), não em `processar_conversa.py`; a nova tentativa vale só para `CONSULTAS_SEM_EFEITO` e `EstoqueIndisponivel` (ferramenta com efeito transfere na 1ª falha inesperada); o motivo `consulta_falhou` fica fora de `MOTIVOS_DA_IA` (a IA não o vê); o concorrente sem troca avaliada mantém o texto só com o à vista (specs 024 e 028 intactas) |
| 2026-12-12 | Caminhos reais dos testes: `tests/unit/agente/turno/test_falha_consulta.py`, `tests/unit/agente/turno/test_validacao_garantia.py` e `tests/unit/agente/test_prompt.py`. A garantia entra como pendência "Garantia" da aba `loja` do onboarding (`FatosOnboarding.garantia_cadastrada`), não como item separado do checklist. O roteiro fake não precisou mudar (22/22 com a pergunta da cor) |
