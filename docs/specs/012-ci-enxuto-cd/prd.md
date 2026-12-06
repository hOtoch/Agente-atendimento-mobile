# PRD 012 — CI enxuto + CD

- **Status:** aprovado em 2026-12-06
- **Tech-spec:** [tech-spec.md](tech-spec.md)
- **Milestone / issue:** M24 — CI enxuto e deploy automático (#261–#265)

## Pedido original
> precisamos criar um CD, fazer esse deploy na mão está bem ruim

> rodar o roteiro com LLM real apenas quando a branch mergeada alterou algo na conversação da IA

(e o CI está estourando a franquia de minutos do GitHub Actions do repositório privado)

## Problema
- **Deploy na mão**: hoje o deploy é o `infra/prod/deploy.ps1`, rodado pelo dono no PowerShell do Windows, a partir de um
  clone separado em `D:\`. Depende do PC do dono ligado, de lembrar de rodar e de manter dois ambientes (WSL e Windows).
- **Roteiro real a cada deploy**: o roteiro da Power com LLM real (~US$ 0,56 por rodada) roda em todo deploy, mesmo quando
  a mudança não tem nada a ver com a conversa da IA (ex.: uma tela do painel).
- **CI caro**: as 100 execuções de 03 a 05/12 somaram ~823 minutos faturáveis (~8,3 min por push). A franquia do plano
  gratuito é de 2.000 min/mês. Três desperdícios: cada push numa branch com PR aberto roda o CI duas vezes; os 4 jobs
  rodam sempre, até em commit só de documentação; e não há filtro por pasta.

## Objetivo
Merge na `main` com o CI verde publica sozinho na VPS, com o mesmo release seguro de hoje (rollback automático), e o roteiro
real só roda quando a conversa da IA mudou. O CI passa a gastar só o que a mudança pede.

## Quem usa
O dono (e a equipe de desenvolvimento, incluindo os agentes do fluxo `/executar` e `/revisar`).

## Como deve funcionar
**CI**
1. Cada push numa branch roda o CI uma vez só (não duas, mesmo com PR aberto).
2. O CI olha quais pastas mudaram e roda só os jobs delas: backend, painel, ERP simulado, infra.
3. Commit só de documentação não roda job pesado. Mudança no próprio arquivo do CI roda tudo.
4. Job que não precisou rodar aparece como "pulado" e não bloqueia o PR nem o merge.

**CD**
1. O PR é aprovado e entra na `main` (como hoje, pela `/executar`).
2. O CI roda na `main`. Verde → o deploy começa sozinho. Vermelho → nada é publicado.
3. O deploy compara o commit novo com o que está publicado na VPS:
   - só documentação mudou → não publica e registra o motivo no resumo;
   - a conversa da IA mudou → roda o roteiro real antes (teto US$ 0,70); se reprovar, **só avisa** com destaque e segue;
   - o resto → publica sem rodar o roteiro.
4. Publica do mesmo jeito que o `deploy.ps1` faz hoje: monta o painel, envia para a VPS, troca o release, confere a saúde e
   volta sozinho para o release anterior se algo falhar.
5. No fim, o resumo da execução no GitHub mostra: commit publicado, se o roteiro rodou ou pulou (e por quê), resultado e custo.
6. **Botão manual** no GitHub ("Run workflow"): escolhe o commit (padrão: `main`) e o roteiro (automático, forçar ou pular).
   Serve para refazer um deploy ou voltar para um commit anterior.
7. O `deploy.ps1` é aposentado e o clone de deploy em `D:\` deixa de ser necessário. Emergência = botão manual.

## Regras de negócio (com exemplos)
| Situação | Resultado esperado |
|---|---|
| Push numa branch que só mexeu em `frontend/` | Roda só o job do painel; backend, ERP simulado e infra aparecem como pulados |
| Push que só mexeu em arquivos `.md` de `docs/` | Nenhum job pesado roda |
| Push que mexeu no arquivo do CI | Roda todos os jobs |
| Branch com PR aberto recebe um push | O CI roda uma vez (não duas) |
| Merge na `main` de uma mudança só no painel, CI verde | Deploy roda sem o roteiro real; resumo diz "roteiro pulado: conversa não mudou" |
| Merge na `main` que mexeu no prompt/ferramentas do agente ou no domínio | Roteiro real roda (teto US$ 0,70) e depois o deploy |
| Roteiro reprova | Deploy segue; aviso destacado no resumo da execução |
| Estimativa do roteiro acima de US$ 0,70 | Roteiro não gasta; aviso no resumo; deploy segue |
| Merge na `main` só de documentação | Não publica; resumo diz "nada implantável mudou" |
| CI vermelho na `main` | Nada é publicado |
| Dois merges seguidos | Os deploys entram em fila, um depois do outro (o segundo não cancela o primeiro) |
| Botão manual com commit antigo e roteiro "pular" | Publica aquele commit sem roteiro (volta de versão) |
| Botão manual com roteiro "forçar" | Roda o roteiro mesmo sem mudança na conversa |
| A comparação entre commits é feita contra **o que está publicado na VPS**, não contra o commit anterior da `main` | Se dois merges entrarem e só o segundo for publicado, o roteiro considera as mudanças dos dois |

**O que é "a conversa da IA"** (lista versionada no repositório, pastas inteiras): o agente e suas ferramentas, o domínio,
o perfil de atendimento, a porta e os adaptadores da LLM, os evals/roteiro e as dependências do backend. Painel, infra,
documentação, importação, métricas e login ficam fora.

## Casos de borda
- Não dá para ler o commit publicado na VPS (primeiro deploy pelo CD, release antigo com nome fora do padrão) → trata como
  "tudo mudou": roda o roteiro e publica.
- Chave da LLM ausente ou provedor fora → roteiro não roda, aviso no resumo, deploy segue.
- VPS fora do ar / SSH falha → o deploy falha antes de trocar o release; o GitHub avisa por e-mail; nada muda na VPS.
- Release novo não sobe → rollback automático para o anterior (como hoje); a execução fica vermelha.
- Migration: o rollback não desfaz migration; continua valendo a regra de migrations só aditivas.

## Fora do escopo
- Imagens Docker/registro de imagens, Coolify/Kamal, ambiente de homologação (staging).
- Rollback de migration.
- Notificação fora do GitHub (o GitHub já manda e-mail quando a execução falha).
- Rodada semanal do roteiro (só roda quando a conversa muda ou pelo botão "forçar").

## Critérios de aceite
- [ ] **Dado** um push numa branch com PR aberto **quando** o CI dispara **então** há uma execução só.
- [ ] **Dado** um push que só altera `frontend/` **quando** o CI roda **então** só o job do painel executa e os outros aparecem pulados.
- [ ] **Dado** um push que só altera `.md` de `docs/` **quando** o CI roda **então** nenhum job pesado executa.
- [ ] **Dado** um push que altera `.github/workflows/ci.yml` **quando** o CI roda **então** todos os jobs executam.
- [ ] **Dado** um PR com jobs pulados **quando** a `/executar` e a `/revisar` conferem o CI **então** tratam pulado como sucesso.
- [ ] **Dado** uma lista de arquivos alterados **quando** algum está numa pasta da conversa da IA **então** o decisor diz "roda o roteiro" (e "não roda" quando nenhum está). Testado com exemplos reais.
- [ ] **Dado** só arquivos de documentação alterados **quando** o CD decide **então** não publica.
- [ ] **Dado** o commit publicado ilegível **quando** o CD decide **então** roda o roteiro e publica.
- [ ] **Dado** o CI verde na `main` **quando** termina **então** o CD publica sozinho na VPS e `https://<domínio>/api/health` e `/login` respondem.
- [ ] **Dado** o roteiro reprovado **quando** o CD roda **então** o deploy segue e o resumo mostra o aviso.
- [ ] **Dado** o botão manual com um commit anterior e roteiro "pular" **quando** roda **então** a VPS volta para aquele commit.
- [ ] **Dado** a chave SSH do CD **quando** usada fora do fluxo de deploy **então** não dá shell livre na VPS (só o receptor de deploy).
- [ ] **Dado** o fim da milestone **então** o `deploy.ps1` e seus testes foram removidos e `docs/deploy-vps.md` e o `CLAUDE.md` descrevem o CD.

## Questões em aberto
- Plano do GitHub do dono (Free 2.000 min ou Pro 3.000) — suposição: Free; a meta é ficar bem abaixo disso.
- Chave da LLM do CD — suposição: uma chave separada, com limite de gasto configurado no provedor pelo dono.
- Passo único na VPS (cadastrar a chave SSH do CD com comando forçado) — feito pelo dono, seguindo `docs/deploy-vps.md`.

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-06 | Rascunho inicial (a partir da entrevista registrada no handoff) |
| 2026-12-06 | Implementada na M24 (#261–#265) |
