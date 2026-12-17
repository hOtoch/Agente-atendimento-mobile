# Tech-spec 051 — QR do WhatsApp que aparece, se renova e desvincula

- **Status:** aprovado em 2026-12-16
- **PRD:** [prd.md](prd.md)
- **Formato:** tarefa com subtarefas (EQ-377)
- **Branch:** `task/051-qr-whatsapp`

## Resumo da solução
O backend ganha duas capacidades na porta `WhatsAppGateway`: `desconectar` (logout da instância na Evolution, idempotente) e `numero_conectado` (o `ownerJid` da instância). Três mudanças no router do WhatsApp da loja: a autorização vira `loja_autorizada_admin_altera`, para o admin geral também conectar e desvincular (correção do caso relatado); o `GET .../whatsapp/status` passa a devolver o `numero` quando está conectado; e entra o `POST .../whatsapp/desvincular`.
No painel, a tela do passo WhatsApp vira um componente da feature `whatsapp`, com o estado num hook. Ele mostra o QR sozinho quando a conexão está em "Conectando", renova o QR a cada 20 s até 2 min e depois pausa com "Gerar novo QR", mostra o número conectado e tem o Desvincular com confirmação. O mesmo componente é usado no onboarding e num bloco novo, "WhatsApp", em Ajustes.

## Arquitetura
| Camada | O que entra | Arquivos |
|---|---|---|
| domain | — (nenhuma regra de negócio nova; o número formatado é apresentação) | — |
| application | Porta `WhatsAppGateway` + `desconectar` e `numero_conectado`; `SituacaoWhatsApp` (status e número só quando conectado); `DesvincularWhatsApp` | `backend/app/application/whatsapp.py` |
| adapters / infra | `EvolutionGateway.desconectar` (`DELETE /instance/logout/<nome>`, aceita 400 e 404) e `numero_conectado` (`GET /instance/fetchInstances?instanceName=<nome>`, `ownerJid` → dígitos); router da loja com `loja_autorizada_admin_altera`, `numero` no status e a rota `desvincular` | `backend/app/adapters/outbound/canal/evolution_api.py`, `backend/app/adapters/inbound/http/whatsapp.py` |
| frontend | `features/whatsapp/`: hook `useConexaoWhatsapp` (polling, QR, pausa, desvincular) e componente `ConexaoWhatsapp`; `PassoWhatsapp` vira um invólucro dele; bloco e painel `whatsapp` em Ajustes | `frontend/src/features/whatsapp/*`, `frontend/src/features/onboarding/passo-whatsapp.tsx`, `frontend/src/features/configuracoes/configuracoes.tsx` |
| agente / prompt | — | — |

## Contratos
```python
# backend/app/application/whatsapp.py
class WhatsAppGateway(Protocol):
    ...
    async def desconectar(self, loja_id: UUID) -> None:
        """Idempotente: tira o numero da instancia (logout). Instancia ja desconectada ou
        inexistente nao e erro. Evolution fora: ErroGateway."""
    async def numero_conectado(self, loja_id: UUID) -> str | None:
        """Digitos do numero dono da instancia (DDI+DDD+numero), ou None se a Evolution nao
        informar. A Evolution guarda o ultimo numero mesmo desconectada: quem chama so usa
        este valor com o status CONECTADO."""

@dataclass(frozen=True, slots=True)
class SituacaoConexao:
    status: EstadoConexao
    numero: str | None  # so preenchido quando status is CONECTADO

class SituacaoWhatsApp:      # __call__(loja_id) -> SituacaoConexao
class DesvincularWhatsApp:   # __call__(loja_id) -> SituacaoConexao(DESCONECTADO, None)
```
- `GET /lojas/{loja_id}/whatsapp/status` → `{"status": EstadoConexao, "numero": str | null}` (campo novo `numero`, só com `conectado`; continua 404 sem loja e 502 com a Evolution fora).
- `POST /lojas/{loja_id}/whatsapp/conectar` → sem mudança no contrato.
- `POST /lojas/{loja_id}/whatsapp/desvincular` → 200 `{"status": "desconectado", "numero": null}` (mesmo schema do status); 404 sem loja; 502 com a Evolution fora. Idempotente.
- Autorização das três rotas: `loja_autorizada_admin_altera` (gerente da loja e admin geral; vendedor 403). O teste de varredura `tests/unit/test_rotas_protegidas.py` tira `POST .../whatsapp/conectar` de `ESCRITAS_SO_DA_LOJA` e põe `conectar` e `desvincular` na lista das escritas que o admin altera.
- `openapi.json` e o cliente TS (`frontend/src/lib/api/schema.d.ts`) regerados na onda 1.

Frontend (onda 2):
```ts
// frontend/src/features/whatsapp/use-conexao-whatsapp.ts
export const INTERVALO_STATUS_MS = 3000
export const INTERVALO_QR_MS = 20000
export const LIMITE_QR_MS = 120000
type Conexao = {
  estado: EstadoConexao | null      // null = carregando
  numero: string | null
  qr: string | null
  qrExpirou: boolean                // passou LIMITE_QR_MS sem leitura: pausa e mostra "Gerar novo QR"
  indisponivel: boolean
  ocupado: boolean                  // conectando ou desvinculando
  conectar(): Promise<void>         // também serve para "Gerar novo QR" e "Tentar de novo"
  desvincular(): Promise<boolean>   // true = desvinculou
}
// frontend/src/features/whatsapp/conexao-whatsapp.tsx
export function ConexaoWhatsapp(props: { cliente: Cliente; lojaId: string; onMudou?: () => void })
// frontend/src/features/whatsapp/numero.ts
export function formatarNumeroWhatsapp(digitos: string): string // "5511987654321" -> "(11) 98765-4321"
```

## Comportamento da tela (onda 2)
- Ao montar: `GET status`. Se vier `conectando`, chama `conectar()` sozinha (mostra o QR sem clique) e começa a acompanhar.
- Acompanhando: status a cada 3 s; QR novo a cada 20 s (ou já no ciclo seguinte enquanto não há QR); ao passar 120 s desde o último `conectar()` disparado pela pessoa, para o polling, limpa o QR e mostra "O QR Code expirou." e o botão **Gerar novo QR** (que chama `conectar()` e zera o relógio).
- Ajuda do cartão com QR: "O QR Code se renova sozinho a cada 20 segundos." e a instrução "No celular, abra Aparelhos conectados no WhatsApp."
- QR maior que hoje (classe de tamanho do Tailwind sem valor arbitrário, ex.: `size-64`), fundo `bg-background` com borda, centralizado.
- `conectado`: selo Conectado; texto "Conectado: (11) 98765-4321" (só "WhatsApp conectado" se `numero` vier null); botão **Desvincular** (`variant="outline"`). Clique abre `DialogoConfirmacao` (de `features/lojas/dialogo-confirmacao`, `destrutivo`), título "Desvincular o WhatsApp?", descrição com o número e "A loja para de receber as conversas do WhatsApp até conectar de novo. As conversas já recebidas ficam no painel.", botão "Desvincular". Confirmou: `POST desvincular`; sucesso fecha o diálogo e a tela fica em Desconectado com o botão Conectar; falha mostra o erro no diálogo e não muda a tela.
- Evolution fora (status 502/rede): aviso "Evolution indisponível…" com **Tentar de novo** (como hoje).
- O componente **não** usa mais `usePodeAgir`: o admin geral também age. O vendedor não chega à tela (rotas de gerente, Ajustes de gerente).
- `onMudou` é chamado depois de conectar (status virou `conectado`) e de desvincular, para Ajustes recarregar o resumo do bloco.
- Ajustes: bloco **WhatsApp** (ícone `MessageCircle` do lucide) no grupo "Loja e sistema", `IdPainel` `whatsapp` (abre por `?ajuste=whatsapp`); resumo pelo `GET status`: `conectado` → "Conectado" (tom ok), `conectando` → "Conectando" (atenção), `desconectado`/`inexistente` → "Desconectado" (atenção), falha → "Não carregou". O painel mostra `ConexaoWhatsapp`.

## Dados e migrations
Nenhuma. A instância continua `loja-<uuid>` na Evolution; nada é gravado no nosso banco.

## Critério de aceite → teste
| Critério (PRD) | Teste | Tipo |
|---|---|---|
| Admin geral conecta e vê o QR (regressão de 2026-12-16) | `tests/unit/test_rotas_protegidas.py` (conectar/desvincular na lista do admin altera) e `tests/unit/adapters/test_whatsapp_loja_api.py::test_admin_geral_conecta_e_recebe_o_qr` (`autenticacao_real`); `conexao-whatsapp.test.tsx` "admin geral vê o botão Conectar e o QR" | unit / componente |
| QR aparece sozinho com "Conectando" | `conexao-whatsapp.test.tsx` "com a conexão em conectando, mostra o QR sem clicar" | componente |
| QR renova a cada 20 s | `use-conexao-whatsapp.test.tsx` (timers falsos) "troca o QR a cada 20 s" | componente |
| Pausa em 2 min e Gerar novo QR | `use-conexao-whatsapp.test.tsx` "para em 120 s e volta com Gerar novo QR" | componente |
| Conectado mostra o número | `test_whatsapp_conexao.py::test_situacao_traz_o_numero_so_quando_conectado`; `test_evolution_gateway.py::test_numero_conectado_le_o_owner_jid`; `numero.test.ts`; `conexao-whatsapp.test.tsx` "mostra Conectado: (11) 98765-4321" | unit / componente |
| Desvincular com confirmação; cancelar não muda | `test_whatsapp_conexao.py::test_desvincular_chama_o_gateway`; `test_evolution_gateway.py::test_desconectar_faz_logout`; `test_whatsapp_loja_api.py::test_desvincular_devolve_desconectado`; `conexao-whatsapp.test.tsx` "desvincula ao confirmar" e "cancelar não desvincula" | unit / componente |
| Já desconectado ou sem instância: sem erro | `test_evolution_gateway.py::test_desconectar_aceita_400_e_404` | unit |
| Evolution fora: aviso, sem mudar | `test_evolution_gateway.py::test_desconectar_evolution_fora_e_erro_gateway`; `test_whatsapp_loja_api.py::test_desvincular_com_evolution_fora_e_502`; `conexao-whatsapp.test.tsx` "falha ao desvincular mostra o erro no diálogo" | unit / componente |
| Bloco WhatsApp em Ajustes | `configuracoes.test.tsx` "bloco WhatsApp mostra Conectado e abre a tela de conexão" | componente |
| Vendedor recebe 403 | `tests/unit/test_rotas_protegidas.py` (varredura: rota fora de `ROTAS_DE_EQUIPE` é recusada ao vendedor) | unit |

## Plano de tarefas
| T | Título | Onda | Depende de | Arquivos (posse) | Jira |
|---|---|---|---|---|---|
| T1 | Backend: desvincular, número conectado e o admin geral conecta | 1 | — | `backend/app/application/whatsapp.py`, `backend/app/adapters/outbound/canal/evolution_api.py`, `backend/app/adapters/inbound/http/whatsapp.py`, `backend/tests/unit/application/test_whatsapp_conexao.py` (novo), `backend/tests/unit/adapters/test_evolution_gateway.py`, `backend/tests/unit/adapters/test_whatsapp_loja_api.py` (novo), `backend/tests/unit/test_rotas_protegidas.py`, fakes do `WhatsAppGateway` nos testes que implementam a porta (ex.: `backend/tests/integration/test_evolution_webhook_api.py`), `frontend/src/lib/api/openapi.json`, `frontend/src/lib/api/schema.d.ts` | EQ-378 |
| T2 | Painel: QR que aparece e se renova, número, Desvincular e bloco em Ajustes | 2 | T1 | `frontend/src/features/whatsapp/*` (novo), `frontend/src/features/onboarding/passo-whatsapp.tsx`, `frontend/src/features/onboarding/passo-whatsapp.test.tsx`, `frontend/src/features/onboarding/textos.test.tsx` e `onboarding.test.tsx` (só se quebrarem), `frontend/src/features/configuracoes/configuracoes.tsx`, `frontend/src/features/configuracoes/configuracoes.test.tsx` | EQ-379 |

**Arquivos compartilhados e dono por onda:** `pyproject.toml`/`uv.lock`: ninguém · migrations: ninguém · `openapi.json` + cliente TS: T1.

## Riscos e decisões
- **Admin geral passa a alterar o WhatsApp da loja** — decisão do dono (2026-12-16): ele conecta na reunião de onboarding. Muda a regra registrada na spec 046 e no `docs/apps/onboarding.md` ("a conexão do WhatsApp é só leitura para ele"); o doc-sync atualiza.
- **`ownerJid` velho**: a Evolution mantém o último número mesmo com a instância em `close` (visto no local em 2026-12-16). Por isso `SituacaoWhatsApp` só consulta e devolve o número com `CONECTADO`; com outro status nem chama `numero_conectado` (uma chamada a menos por polling).
- **Logout x apagar**: logout mantém a instância e o webhook; o próximo Conectar gera QR na hora (decisão do dono). `DELETE /instance/logout` responde 400 quando já desconectada e 404 sem instância (conferido na Evolution v2.3.7 local): os dois viram sucesso.
- **Polling com `numero`**: o status a cada 3 s faz uma segunda chamada à Evolution só quando está conectado, e aí o polling já parou (só a abertura da tela e o resumo de Ajustes consultam). Custo desprezível.
- **Pausa de 2 min**: evita a aba esquecida gerando QR e a Evolution desistir da instância (limite de QR dela). O relógio conta a partir do último Conectar/Gerar novo QR da pessoa, não das renovações automáticas.
- **Conflito com a spec 049** (telas do cadastro do ERP) em `configuracoes.tsx`: a mudança aqui é pequena (um bloco, um painel, um id); quem entrar depois resolve no rebase.
- **Produção**: a causa relatada é a permissão. Se a Evolution de produção também não gerar QR (ex.: versão do WhatsApp Web), é outra tarefa (questão em aberto do PRD).

## Fora do escopo técnico
- Webhook `CONNECTION_UPDATE` (a tela segue por polling).
- Apagar a instância (`DELETE /instance/delete`), código de pareamento, auditoria de quem conectou.
- Mudar `formatarTelefone` do inbox.

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-16 | Rascunho inicial |
| 2026-12-16 | Implementada (EQ-378 e EQ-379); PR em revisão |
