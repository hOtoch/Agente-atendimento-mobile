# PRD 033 — Erros apontados pela loja e regras da equipe

- **Status:** aprovado em 2026-12-12
- **Tech-spec:** [tech-spec.md](tech-spec.md)
- **Jira:** SCRUM-142, épico SCRUM-193 (M43)

## Pedido original
> SCRUM-142 — Auditoria por mensagem: loja aponta erro e correção, equipe decide a regra. Prioridade P1, antes de ligar a IA no cliente. Pedido por Achei, Laviola e grupo. Decisões do dono (2026-12-11): na loja, dono e vendedores marcam qualquer mensagem da IA como erro, em Conversas e no simulador, e escrevem a resposta certa e o porquê. Tudo que a loja marcar vai para o admin geral (equipe EquAItor), que decide o que vira regra para a IA seguir. A IA não aprende sozinha. Sem teste pago por correção.

## Problema
Hoje a loja não tem como dizer "essa resposta da IA está errada, o certo seria isto". A tela "Qualidade da IA" é só do admin e trata das checagens automáticas da madrugada, não de mensagens apontadas por gente. O único jeito de a loja influenciar a IA é o perfil "Como sua IA atende" e o campo de outras informações. Os erros que os lojistas veem se perdem em conversas de WhatsApp com a equipe.

## Objetivo
A loja aponta o erro na própria mensagem, com a resposta certa. A equipe EquAItor recebe tudo numa fila, decide, responde à loja e, quando for o caso, escreve uma regra que a IA daquela loja passa a seguir.

## Quem usa
- Dono e vendedores da loja (qualquer login da loja): apontam erros e acompanham a resposta.
- Equipe EquAItor (admin geral): analisa, decide e escreve as regras.
- A IA: segue as regras da equipe daquela loja.

## Como deve funcionar
1. Em Conversas e no simulador, cada mensagem da IA tem **"Apontar erro"**. O formulário pede a **resposta certa** (obrigatória) e o **motivo** (opcional).
2. O apontamento guarda a loja, a conversa, a mensagem, quem apontou, o texto original da IA, a correção e o motivo. Ele nasce **pendente**.
3. A mensagem passa a mostrar um selo com a situação ("Apontado · em análise", "Virou regra", "Não é erro", "Já resolvido"). A loja tem também a lista **"Erros apontados"**, com filtro por situação.
4. Enquanto está pendente, a loja pode **editar ou retirar** o apontamento. Depois que a equipe decide, ele trava.
5. A equipe vê a **fila** no admin geral, com filtro por loja e por situação, e um **contador de pendentes** no menu.
6. Para cada apontamento, a equipe escolhe **"Vira regra"**, **"Não é erro"** ou **"Já resolvido"**, com uma nota. **A nota aparece para a loja.**
7. **Regras da equipe:** cada loja tem uma lista de regras que só o admin edita, com **até 30 regras de até 300 caracteres**. Ao marcar "Vira regra", a equipe pode já escrever a regra, que entra na lista da loja. Também dá para criar, editar e apagar regras direto.
8. A IA da loja passa a seguir as regras da equipe a partir da **próxima mensagem**, sem teste pago e sem reprocessar nada.
9. A loja vê as regras da equipe em Configurações, **só para leitura**.
10. Uma regra que vale para todas as lojas continua pelo caminho normal (spec, código ou config), fora desta tela.

## Regras de negócio (com exemplos)
| Situação | Resultado esperado |
|---|---|
| Vendedor aponta a mensagem "Temos o iPhone 15 por R$ 5.000" com a correção "Não temos o 15 em estoque, só o 14" | Apontamento pendente com o texto original, a correção e o autor; o selo aparece na mensagem |
| Correção em branco | Não salva; aviso "Escreva a resposta certa" |
| A loja edita o apontamento ainda pendente | A correção nova substitui a antiga |
| A loja tenta editar depois de "Não é erro" | Não deixa; aparece a decisão com a nota da equipe |
| A equipe marca "Vira regra" e escreve "Nunca ofereça modelos sem estoque; ofereça o mais próximo disponível" | Apontamento vira "Virou regra", com nota; a regra entra na lista da loja e vale na próxima mensagem da IA |
| A loja já tem 30 regras | A equipe não consegue criar a 31ª; aviso para consolidar |
| Regra com mais de 300 caracteres | Não salva; aviso do limite |
| A mesma mensagem é apontada duas vezes (por vendedores diferentes) | Ficam dois apontamentos; a equipe decide cada um |
| Mensagem que não é da IA (cliente ou vendedor) | Não tem "Apontar erro" |
| Login de outra loja tenta ver ou apontar | Proibido (regra atual de acesso às lojas) |

## Casos de borda
- A conversa é apagada ou a loja é desativada → o apontamento continua guardado com o texto original copiado.
- O admin apaga uma regra → a IA deixa de seguir na próxima mensagem; o apontamento ligado continua "Virou regra".
- Mensagem da IA no simulador → o apontamento é marcado como "simulador" para a equipe saber a origem.
- O texto original guardado tem dados do cliente (telefone, nome) → a fila da equipe mostra o texto **anonimizado**, como a "Qualidade da IA"; a loja vê o próprio texto como está.

## Fora do escopo
- Aplicar regra automaticamente ou a IA aprender sozinha com as correções.
- Rodar o roteiro pago a cada regra.
- Regras gerais para todas as lojas por esta tela.
- Avisos por e-mail.

## Critérios de aceite
- [ ] **Dado** uma mensagem da IA em Conversas ou no simulador, **quando** a loja aponta erro com a resposta certa, **então** o apontamento é salvo pendente com loja, conversa, mensagem, autor, texto original, correção e motivo, e o selo aparece na mensagem.
- [ ] **Dado** a resposta certa vazia, **então** o apontamento não é salvo.
- [ ] **Dado** um apontamento pendente, **então** a loja pode editá-lo ou retirá-lo; **dado** um decidido, **então** não pode.
- [ ] **Dado** a fila do admin, **então** ela filtra por loja e situação, mostra o texto anonimizado e o menu mostra o contador de pendentes.
- [ ] **Dado** um apontamento, **quando** a equipe decide ("vira regra", "não é erro" ou "já resolvido") com nota, **então** a loja vê a situação e a nota.
- [ ] **Dado** uma regra da equipe criada para a loja, **quando** chega a próxima mensagem do cliente, **então** a regra está no que a IA recebe; nenhuma outra loja a recebe.
- [ ] **Dado** 30 regras ou um texto com mais de 300 caracteres, **então** a regra nova não é salva.
- [ ] A loja vê as regras da equipe em Configurações, sem editar.
- [ ] Rotas de loja com `loja_autorizada`; fila e regras com `admin_autorizada`. Testes de domínio, API e componentes.

## Questões em aberto
- **Onde a regra entra no prompt:** suposição: num bloco próprio "Regras da equipe para esta loja", depois das informações da loja, sem passar pelo teste automático do perfil de atendimento (decisão do dono: sem teste pago por correção).
- **Quem pode apontar no simulador:** decidido na execução: só os logins da loja (o admin geral recebe 403 ao apontar). A equipe não precisa apontar para si mesma: ela cria a regra direto.

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-12 | Rascunho inicial, com as respostas da entrevista (regras da loja editadas só pela equipe e visíveis à loja, nota da equipe visível, selo + lista "Erros apontados", contador no menu do admin, edição só enquanto pendente, até 30 regras de 300 caracteres) |
