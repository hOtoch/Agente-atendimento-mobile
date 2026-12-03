# Tech-spec 004 — Simulador com barra de depuração e fim do chat público

- **Status:** aprovado em 2026-12-02
- **PRD:** [prd.md](prd.md)
- **Formato:** milestone `M17 — Simulador com barra de depuração`
- **Branch:** `milestone/m17-simulador-depuracao`, criada a partir de `milestone/m16-onboarding-guiado` (decisão do usuário). O PR desta milestone entra depois do PR #156; até lá a base dele é a branch do M16.

## Resumo da solução
1. **Chat web só pelo Simulador, com login.** O router `webchat.py` troca o prefixo público `/webchat/{loja_id}` por `/lojas/{loja_id}/simulador` e passa a exigir `loja_autorizada`. Saem as rotas públicas `GET /webchat/{loja_id}` (nome da loja) e `POST /webchat/{loja_id}/sessoes`; a sessão continua nascendo em `POST /lojas/{loja_id}/simulador/sessoes`. Mensagem e stream numa sessão não registrada no Redis → 404. O `SessaoPath`, o `id_externo` e o `remetente=sessao` não mudam: os leads antigos continuam válidos.
2. **Rota de depuração**: `GET /lojas/{loja_id}/simulador/sessoes/{sessao}/depuracao` devolve, numa resposta só, o lead da sessão (detalhe da ficha), o estado bruto (JSON do `EstadoAtendimento`), o rastro dos turnos e um resumo de custo e tokens calculado no backend.
3. **Painel**: o chat do Simulador usa o cliente autenticado (inclusive o SSE, com `withCredentials`). Saem a página `/chat/[loja]`, o `LinkCompartilhavel` e o modo público do `ChatWeb`. A página `/simulador` ganha o layout em duas colunas com a `BarraDepuracao` (resumo + abas Rastro / Ficha / Estado), que no celular abre numa `Sheet`.

## Arquitetura
| Camada | O que entra | Arquivos |
|---|---|---|
| domain | nada novo | — |
| application | `resumir_rastro` (função pura: custo com `Decimal`, tokens, rodadas, `custo_parcial`); porta `LocalizadorLeadSimulador`; caso de uso `ConsultarDepuracao`; fake em memória | `backend/app/application/simulador/{__init__,depuracao}.py` |
| adapters / infra | `LocalizadorLeadSimuladorSql`; rotas do chat sob `/lojas/{id}/simulador` (autenticadas); rota `.../depuracao`; schemas; dependências | `backend/app/adapters/outbound/db/simulador.py`, `backend/app/adapters/inbound/http/{webchat,simulador,schemas_simulador}.py`, `backend/app/infra/dependencias.py` |
| frontend | serviço do chat autenticado; `ChatWeb` só no modo simulador, com `onSessao`/`onResposta`; remoção do chat público; `BarraDepuracao` e `useDepuracao`; `CartaoTurno` exportado do rastro do inbox com opção de recolher; layout da página | `frontend/src/features/simulador/*`, `frontend/src/features/inbox/rastro.tsx`, `frontend/src/app/simulador/page.tsx`, `frontend/src/app/chat/` (removida), `frontend/src/lib/sessao/volta.ts`, `frontend/src/components/layout/app-shell.tsx` |
| agente / prompt | nada | — |

## Contratos

```python
# backend/app/application/simulador/depuracao.py
@dataclass(frozen=True, slots=True)
class ResumoRastro:
    rodadas: int
    custo_usd: Decimal          # soma dos turnos com custo; Decimal("0") sem nenhum
    custo_parcial: bool         # True se alguma chamada ao LLM de algum turno veio com custo_usd nulo
    tokens_entrada: int         # soma de chamadas_llm[].entrada (None conta 0)
    tokens_saida: int

def resumir_rastro(turnos: Sequence[TurnoRastro]) -> ResumoRastro: ...

class LocalizadorLeadSimulador(Protocol):
    async def lead_da_sessao(self, loja_id: UUID, sessao: str) -> UUID | None:
        """Lead do canal webchat cujo contato (`leads.telefone`) é a sessão; None se ainda não existe."""

@dataclass(frozen=True, slots=True)
class Depuracao:
    lead_id: UUID | None
    detalhe: DetalheLead | None          # o mesmo de CasosPainel.detalhe
    estado: dict[str, Any] | None        # EstadoAtendimento.para_dict() do lead
    turnos: list[TurnoRastro]            # mais recente primeiro
    resumo: ResumoRastro

class SessaoSimuladorNaoEncontrada(Exception): ...   # sessão não registrada no Redis → 404

class ConsultarDepuracao:
    def __init__(self, simulador: SessoesSimulador, localizador: LocalizadorLeadSimulador,
                 painel: <porta com detalhe(loja_id, lead_id) e obter_lead(loja_id, lead_id)>,
                 rastro: ConsultarRastro) -> None: ...
    async def consultar(self, loja_id: UUID, sessao: str) -> Depuracao: ...
```
- Lead sem rodada ainda: `turnos=[]`, `resumo` zerado. Sessão registrada sem lead: tudo `None`/vazio (o painel mostra "Aguardando a primeira resposta").
- Lead apagado depois ("Recomeçar do zero"): `lead_da_sessao` devolve `None`, e a resposta é a mesma de "sem lead".
- Valores: `custo_usd` trafega como string (como no rastro), com 6 casas e `ROUND_HALF_UP`.

**Endpoints** (todos com `dependencies=[Depends(loja_autorizada)]`; o teste de varredura de rotas protegidas cobre):
| Antes (público) | Depois (autenticado) | Observação |
|---|---|---|
| `GET /webchat/{loja_id}` | — | removida |
| `POST /webchat/{loja_id}/sessoes` | — | removida (já existe `POST /lojas/{loja_id}/simulador/sessoes`) |
| `POST /webchat/{loja_id}/midias` | `POST /lojas/{loja_id}/simulador/midias` | mesmo corpo e limites |
| `POST /webchat/{loja_id}/sessoes/{sessao}/mensagens` | `POST /lojas/{loja_id}/simulador/sessoes/{sessao}/mensagens` | 404 se a sessão não está registrada |
| `GET /webchat/{loja_id}/sessoes/{sessao}/stream` | `GET /lojas/{loja_id}/simulador/sessoes/{sessao}/stream` | SSE; 404 se a sessão não está registrada |
| — | `GET /lojas/{loja_id}/simulador/sessoes/{sessao}/depuracao` | 200 `DepuracaoSchema`; 404 sessão não registrada |

```text
DepuracaoSchema {
  lead_id: uuid | null
  detalhe: DetalheLeadSchema | null
  estado: object | null
  turnos: TurnoRastroSchema[]          # mais recente primeiro (reusa schemas_rastro)
  resumo: { rodadas: int, custo_usd: str, custo_parcial: bool, tokens_entrada: int, tokens_saida: int }
}
```

**Frontend**:
```ts
// features/simulador/api.ts: um único serviço, autenticado
export type ServicoChat = {
  criarSessao(lojaId: string): Promise<string>
  enviarTexto(...): Promise<void>; enviarMidia(...): Promise<string>
  assinar(lojaId, sessao, onMensagem, opcoes?): () => void   // EventSource com withCredentials
}
export type Depuracao = components["schemas"]["DepuracaoSchema"]
export function obterDepuracao(lojaId: string, sessao: string, cliente?: Cliente): Promise<Depuracao>
// ChatWeb ganha: onSessao?(sessao: string | null) e onResposta?() — chamados ao abrir/trocar sessão e a cada mensagem recebida pelo SSE
```
- A chave do `sessionStorage` do simulador continua `painel:<lojaId>`. A chave pública `<lojaId>` deixa de ser escrita.
- `/chat/...` sai das rotas públicas de `volta.ts` e `app-shell.tsx`. O `SeloEquaitor` fica no design system (vitrine), sem uso em tela.

## Dados e migrations
Nenhuma migration. O rastro e o estado já existem (`rastro_turno`, `fichas.dados`). Leads e mensagens antigos do canal `webchat` ficam no banco e continuam em Kanban e Conversas. As sessões públicas antigas não estão registradas no Redis: nenhuma mensagem nova entra por elas.

## Critério de aceite → teste
| Critério (PRD) | Teste | Tipo |
|---|---|---|
| Layout em duas colunas, sem o link do avaliador | `features/simulador/simulador-pagina.test.tsx::layout_duas_colunas_sem_link` | componente |
| Primeira resposta → Rodada 1, ficha, JSON e custo sem recarregar | `features/simulador/barra-depuracao.test.tsx::atualiza_ao_chegar_resposta`; `tests/integration/test_depuracao_simulador_api.py::test_lead_com_rastro` | componente / integration |
| Mais recente em cima e aberta; resumo soma tudo | `tests/unit/application/test_depuracao.py::test_resumo_soma_turnos`, `::test_turnos_mais_recente_primeiro`; `barra-depuracao.test.tsx::rodada_recente_aberta` | unit / componente |
| Modelo sem preço → "custo parcial" | `test_depuracao.py::test_custo_parcial`; `barra-depuracao.test.tsx::mostra_custo_parcial` | unit / componente |
| Copiar o JSON | `barra-depuracao.test.tsx::copia_estado` | componente |
| Nova conversa limpa chat e barra | `simulador-pagina.test.tsx::nova_conversa_limpa_barra` | componente |
| Falha da rota → "Não foi possível carregar" + Tentar de novo, chat segue | `barra-depuracao.test.tsx::erro_e_tentar_de_novo` | componente |
| Celular: botão Depuração abre gaveta | `simulador-pagina.test.tsx::gaveta_no_celular` | componente |
| `/chat/<loja>` → não encontrado | `app/titulos.test.ts` (rota removida) e `lib/sessao/volta.test.ts` | componente |
| API sem login ou sessão não registrada → recusada, nada na fila | `tests/integration/test_chat_simulador_api.py::test_sem_login_401`, `::test_sessao_nao_registrada_404_sem_enfileirar`, `::test_rotas_publicas_removidas`; `tests/unit/test_rotas_protegidas.py` | integration / unit |
| Sem lead ainda → vazio; lead apagado → vazio | `test_depuracao.py::test_sem_lead`; `test_depuracao_simulador_api.py::test_sessao_sem_lead` | unit / integration |

## Plano de tarefas
| T | Título | Onda | Depende de | Arquivos (posse) | Issue |
|---|---|---|---|---|---|
| T1 | Chat web autenticado sob `/lojas/{id}/simulador`, fim das rotas públicas | 1 | — | `backend/app/adapters/inbound/http/webchat.py`, `backend/app/main.py` (se precisar), testes de integração que usam `/webchat/` (`test_webchat_api.py`→`test_chat_simulador_api.py`, `test_webchat_guarda.py`, `test_webchat_midia_api.py`, `test_comandos_cliente_api.py`, `test_isolamento_lojas.py`, `test_mensagens_picadas_fila.py`, `test_orquestrador_worker.py`, `test_painel_api.py`), `tests/unit/test_rotas_protegidas.py`, `frontend/src/lib/api/{openapi.json,schema.d.ts}` | #159 |
| T2 | Resumo do rastro, porta e caso de uso da depuração + adaptador SQL | 1 | — | `backend/app/application/simulador/{__init__,depuracao}.py`, `backend/app/adapters/outbound/db/simulador.py`, `tests/unit/application/test_depuracao.py`, `tests/integration/test_localizador_lead_simulador.py` | #160 |
| T3 | Rota de depuração e composição | 2 | T1, T2 | `backend/app/adapters/inbound/http/{simulador,schemas_simulador}.py`, `backend/app/adapters/inbound/http/erros.py`, `backend/app/infra/dependencias.py`, `tests/integration/test_depuracao_simulador_api.py`, `frontend/src/lib/api/{openapi.json,schema.d.ts}` | #161 |
| T4 | Painel: chat do Simulador autenticado e remoção do chat público | 2 | T1 | `frontend/src/features/simulador/{api,chat-web,sessao-storage}.ts(x)` + testes, `frontend/src/features/simulador/link-compartilhavel*.tsx` (remover), `frontend/src/app/chat/` (remover), `frontend/src/lib/sessao/volta.ts` + teste, `frontend/src/components/layout/app-shell.tsx` + teste, `frontend/src/app/titulos.test.ts`, `frontend/src/app/simulador/page.tsx` (só tirar o link) | #162 |
| T5 | Barra de depuração e novo layout do Simulador | 3 | T3, T4 | `frontend/src/features/simulador/{barra-depuracao,use-depuracao,resumo-depuracao}.ts(x)` + testes, `frontend/src/features/simulador/api.ts` (só `obterDepuracao`), `frontend/src/features/inbox/rastro.tsx` (exportar `CartaoTurno` com `recolhido`), `frontend/src/app/simulador/page.tsx`, `simulador-pagina.test.tsx` | #163 |

**Arquivos compartilhados e dono por onda:** `pyproject.toml`/`uv.lock`: ninguém · migrations: ninguém · `openapi.json` + cliente TS: T1 (onda 1), T3 (onda 2).

## Riscos e decisões
- **Mover as rotas em vez de criar outras** (o router `webchat.py` muda de prefixo e ganha `loja_autorizada`). Motivo: o SSE, o upload e o `ReceberMensagem` continuam iguais, e não fica rota pública sobrando. Alternativa descartada: manter `/webchat/...` aberto e só checar a sessão no Redis, porque deixaria o upload de mídia aberto a qualquer um.
- **SSE com cookie**: o `EventSource` passa a usar `withCredentials`, como o `/lojas/{id}/eventos` do painel. O CORS já aceita credenciais da origem do painel.
- **Uma rota só para a barra**: evita três chamadas (lead da sessão, detalhe e rastro) a cada resposta. O detalhe e o rastro reaproveitam `CasosPainel.detalhe` e `ConsultarRastro`.
- **O resumo de custo é calculado no backend** (`resumir_rastro`, `Decimal`): dinheiro nunca é somado em `float` no painel.
- **Atualização da barra**: o painel busca de novo a depuração a cada mensagem que chega pelo SSE da sessão, com um atraso curto (~800 ms), e mais uma vez após ~3 s, descartando respostas fora de ordem. O rastro é gravado pelo observador do fim da rodada, que pode terminar depois de a resposta chegar ao chat: a segunda busca cobre esse caso, e o botão Atualizar cobre o resto.
- **Guarda do M16**: a checagem de sessão do simulador na `GuardaLiberacao` continua como está. Ela deixa de ser a única barreira, porque agora nenhuma sessão não registrada consegue mandar mensagem.
- **k6**: o teste de carga usa o webhook da Evolution, não o webchat. Não muda.
- **Docs** citam o chat público (`roteiro-demo.md`, `deploy-vps.md`, `canais.md`, `frontend.md`, `README.md`): o doc-sync atualiza.

## Fora do escopo técnico
- Gravar o prompt completo no rastro.
- Apagar leads e mensagens antigas do canal `webchat`.
- Mudar a barra "Ver rastro" da tela Conversas (só o cartão de turno passa a ser exportado e recolhível).

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-02 | Rascunho inicial |
| 2026-12-02 | Onda 1: #159 também mexeu em `infra/dependencias.py` (o parâmetro `sessao` do cookie em `sessao_atual`/`loja_autorizada` colidia com o `{sessao}` do caminho; virou `token` com `Cookie(alias="sessao")`, sem mudar o contrato) e em `tests/unit/test_openapi.py`; o 404 de sessão não registrada no chat é `HTTPException` em `webchat.py`; não há `backend/openapi.json` (só o do frontend). #160 criou o `Protocol` `PainelDepuracao` (`detalhe` + `obter_lead`): a #161 compõe com um adaptador que delega ao `CasosPainel` e ao repositório do painel. |
| 2026-12-03 | Ondas 2 e 3: #162 também ajustou `lib/sessao/sessao.test.tsx` (`/chat/abc` saiu da lista de rotas públicas); o serviço do chat ficou com um nome só (`criarServicoSimulador`/`servicoSimulador`). #163 também acrescentou os testes de `obterDepuracao` em `features/simulador/api.test.ts`; o `useDepuracao` fica na página (a barra é renderizada na coluna e na gaveta) e a `BarraDepuracao` é só apresentação; 404 da rota de depuração (sessão expirada) mostra o estado de erro com "Tentar de novo", e lead sem detalhe mostra "Ficha indisponível" na aba Ficha. |
