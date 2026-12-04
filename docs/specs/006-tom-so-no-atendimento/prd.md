# PRD 006 — Tom da IA perguntado num lugar só

- **Status:** aprovado em 2026-12-03
- **Tech-spec:** [tech-spec.md](tech-spec.md)
- **Milestone / issue:** issue única #192

## Pedido original
> A gente ta perguntando o tom da ia tanto na aba de loja quanto na aba de atendimento

Decisão do dono (2026-12-03): o tom fica **só no Atendimento**.

## Problema
Depois do M18 (perfil de atendimento), o dono responde o tom da IA duas vezes no onboarding:
- **aba Loja**, "Tom de voz": Amigável, Profissional, Descontraído ou Outro (texto livre);
- **aba Atendimento**, "Tom de partida": formal, neutro ou descontraído.

As respostas podem se contradizer (por exemplo, "Profissional" numa e "descontraído" na outra). Quando o perfil é aprovado, a da aba Loja deixa de valer sem que o dono saiba. A spec 005 deixou essa remoção fora do escopo; esta spec a faz.

## Objetivo
O dono escolhe o tom da IA num único lugar, a aba Atendimento ("Como sua IA atende"), sem perder o que já escolheu antes.

## Quem usa
Dono da loja, no onboarding (a aba Loja também é onde ele edita os dados da loja depois de liberado).

## Como deve funcionar
1. A aba Loja passa a se chamar "Dados da loja" e não pergunta mais o tom de voz. O resto da aba não muda.
2. O tom é escolhido só na aba Atendimento, que continua opcional.
3. Loja que não preencher o Atendimento atende no tom padrão da Power.
4. Loja que já tinha escolhido um tom na aba Loja continua com ele até ter um perfil de atendimento aprovado. Nada do que já foi salvo se perde quando o dono salva a aba Loja de novo.

## Regras de negócio (com exemplos)
| Situação | Resultado esperado |
|---|---|
| Loja nova abre a aba Loja | Não há pergunta de tom; o título é "Dados da loja" |
| Loja nova, sem perfil de atendimento, conversa no Simulador | A IA usa o tom padrão da Power; o prompt não leva linha "Tom de voz" |
| Loja antiga com "Profissional e objetivo" salvo, sem perfil, edita o endereço e salva a aba Loja | O tom salvo continua "Profissional e objetivo" e continua valendo na conversa |
| A mesma loja aprova um perfil com tom "descontraído" | Vale o perfil (como já é hoje) |
| Loja com perfil aprovado e depois desativado | Volta a valer o tom antigo salvo, se houver; senão, o padrão da Power (como já é hoje) |

## Casos de borda
- Tom antigo salvo como texto livre ("Outro") → continua valendo igual, sem conversão.
- Tom antigo vazio ou só com espaços → tratado como "sem tom": padrão da Power.

## Fora do escopo
- Apagar a coluna `tom_de_voz` do banco ou converter o tom antigo para o perfil de atendimento.
- Mostrar o tom antigo em algum lugar do painel.
- Mudar o questionário do Atendimento.

## Critérios de aceite
- [ ] **Dado** a aba Loja do onboarding **quando** o dono a abre **então** não há pergunta de tom de voz e o título é "Dados da loja".
- [ ] **Dado** uma loja com tom antigo salvo **quando** o dono salva a aba Loja **então** o tom salvo não muda.
- [ ] **Dado** uma loja sem tom salvo e sem perfil **quando** a IA monta a conversa **então** não aparece linha de tom de voz (vale o padrão da Power).
- [ ] **Dado** uma loja com tom antigo salvo e sem perfil **quando** a IA monta a conversa **então** o tom antigo continua no prompt (prompt da loja demo idêntico ao de hoje).
- [ ] **Dado** o caso reportado em 2026-12-03 **quando** os testes rodam **então** há um teste de regressão que falha se a aba Loja voltar a perguntar o tom.

## Questões em aberto
- Nenhuma.

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-03 | Rascunho inicial |
| 2026-12-03 | Aprovado pelo dono |
