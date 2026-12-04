# Tech-spec 006 — Tom da IA perguntado num lugar só

- **Status:** aprovado em 2026-12-03
- **PRD:** [prd.md](prd.md)
- **Formato:** issue única
- **Branch:** `task/006-tom-so-no-atendimento`

## Resumo da solução
- **Painel:** a aba Loja do onboarding (`PassoPerfil`) perde o cartão "Tom de voz" e passa a se chamar "Dados da loja". O campo `tom_de_voz` continua no tipo e no estado do formulário, carregado do `GET` e devolvido igual no `PUT`, para o tom antigo não se perder.
- **Prompt:** `_bloco_loja` deixa de escrever a linha "Tom de voz:" quando o texto está vazio.
- **Backend, API e banco:** não mudam.

## Arquitetura
| Camada | O que entra | Arquivos |
|---|---|---|
| domain | nada | — |
| application | nada | — |
| adapters / infra | nada (schema `PerfilSchema` e coluna `tom_de_voz` ficam como estão) | — |
| frontend | remove o cartão de tom, `TONS_PRONTOS`, `OPCOES_TOM`, `escolherTom`, `opcaoDoTom` e o estado `tomOutro`; mantém `tom_de_voz` no `Perfil` e no corpo do `PUT`; título e descrição da aba Loja | `frontend/src/features/onboarding/passo-perfil.tsx`, `frontend/src/features/onboarding/passos.ts` |
| agente / prompt | linha "Tom de voz:" só com texto não vazio (`perfil.tom_de_voz.strip()`) e sem perfil de atendimento (como hoje) | `backend/app/application/agente/prompt.py` |

## Contratos
Nenhum contrato novo. `PUT /lojas/{loja_id}/config/perfil` continua recebendo `tom_de_voz` (padrão `""`); o painel manda o valor que recebeu no `GET`.

## Dados e migrations
Nenhuma migration. A coluna `perfil_loja.tom_de_voz` fica; lojas novas gravam `""`.

## Critério de aceite → teste
| Critério (PRD) | Teste | Tipo |
|---|---|---|
| Aba Loja sem pergunta de tom, título "Dados da loja" (regressão do caso de 2026-12-03) | `frontend/src/features/onboarding/passo-perfil.test.tsx` (não há grupo "Tom de voz" nem o campo "Descreva o tom de voz"); `onboarding.test.tsx` (heading "Dados da loja") | componente |
| Salvar a aba Loja não muda o tom salvo | `passo-perfil.test.tsx`: perfil carregado com `tom_de_voz: "simpático e direto, sem gírias"`, altera o endereço e salva; o corpo do `PUT` leva o mesmo `tom_de_voz` | componente |
| Sem tom salvo e sem perfil: sem linha de tom | `backend/tests/unit/agente/test_prompt.py::test_sem_tom_salvo_nao_escreve_linha_de_tom` (vazio e só espaços) | unit |
| Tom antigo salvo e sem perfil: continua no prompt | `test_prompt.py::test_snapshot_sistema_loja_demo` intacto (o seed tem tom) + `::test_sem_voz_bloco_da_loja_identico` | unit |

## Plano de tarefas
| T | Título | Onda | Depende de | Arquivos (posse) | Issue |
|---|---|---|---|---|---|
| T1 | Tom da IA só no Atendimento: aba Loja sem a pergunta e prompt sem linha vazia | — | — | `frontend/src/features/onboarding/{passo-perfil.tsx,passo-perfil.test.tsx,passos.ts,onboarding.test.tsx}`, `backend/app/application/agente/prompt.py`, `backend/tests/unit/agente/test_prompt.py` | #192 |

**Arquivos compartilhados e dono por onda:** nenhum (sem dependência nova, migration nem `openapi.json`).

## Riscos e decisões
- **Preservar pelo painel, não pela API.** O `PUT` do perfil grava o objeto inteiro; o painel já monta o corpo a partir do que o `GET` devolveu (`{...perfil}`), então manter `tom_de_voz` no estado basta. Mudar o schema (`tom_de_voz: str | None`, "None = não mexe") pediria regenerar o `openapi.json` e o cliente TS sem ganho para o dono. Risco: outro cliente que mande `tom_de_voz` vazio apaga o tom; hoje só o painel grava o perfil.
- **Configurações** (`configuracoes.tsx`, `followup-config.tsx`) também regravam o perfil a partir do `GET` e não mudam.
- O snapshot `sistema_loja_demo.txt` não muda porque o seed da loja demo tem tom salvo; lojas sem tom deixam de receber a linha "Tom de voz: " vazia.

## Fora do escopo técnico
- Remover a coluna, o campo do schema ou o tom do seed.
- Converter o tom antigo em `TomPartida`.

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-03 | Rascunho inicial |
| 2026-12-03 | Aprovada pelo dono |
| 2026-12-03 | Implementada (#192), sem desvios |
