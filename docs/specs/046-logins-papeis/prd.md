# PRD 046 — Logins da equipe da loja: gerente e vendedor

- **Status:** aprovado em 2026-12-15
- **Tech-spec:** [tech-spec.md](tech-spec.md)
- **Jira:** [EQ-331](https://otochpower.atlassian.net/browse/EQ-331)
- **Próxima:** [047 — Conversas do jeito do atendente](../047-conversas-atendente/prd.md), que começa depois do merge desta.

## Pedido original
> Eu iria deixar isso para depois, mas creio que sera melhor resolvermos isso junto com essa task: Vamos precisar criar logins diferentes para uma mesma conta com um sistema de roles. Temos a role admin que é o administrador geral do sistema, com acesso a todas as lojas, que ja existe hoje, e a ideia é termos uma role de gerente e uma role de vendedor. O gerente tem permissao para visualizar todas as conversas, mexer nos ajustes e ter acesso as estatisticas dos atendimentos. O vendedor deve focar nas conversas que estao com a IA, assumindo a conversa quando necessario e as conversas que foram repassadas a ele.

## Problema
- Hoje cada loja tem **um login só**, o do dono. Todo vendedor usa esse login, vê tudo e pode mexer em tudo, inclusive nos ajustes e no preço.
- Quem está atendendo é escolhido à mão em "Atendendo como", sem senha. Qualquer um pode se passar por outro vendedor.
- Não há como o vendedor ver só o que é dele.

## Objetivo
Cada pessoa da loja tem o próprio login, com um papel:
- o **gerente** vê e ajusta tudo da loja;
- o **vendedor** vê só o que precisa para atender.

O sistema passa a saber quem é quem, sem escolha manual.

## Quem usa
- O **gerente**: o dono da loja ou quem ele indicar.
- O **vendedor**.
- O **admin geral** da EquAItor, que não muda.

## Papéis
| Papel | O que faz |
|---|---|
| Admin geral (já existe) | Opera a plataforma, abre qualquer loja para olhar e mexe só no que já pode hoje. Não muda nesta spec. |
| Gerente | Tudo o que o login da loja faz hoje: Hoje, todas as Conversas, Desempenho, Ajustes, Minha loja, Simulador e Erros apontados. **Também gerencia os acessos da equipe.** Pode assumir e responder qualquer conversa, mesmo sem estar na lista de vendedores. |
| Vendedor | Vê **Conversas** e **Hoje**, só com o que é dele: as conversas atribuídas a ele, as que estão com a IA sem vendedor e as que aguardam vendedor sem ninguém definido. Assume, responde, devolve para a IA e aponta erro da IA. Não vê Desempenho, Ajustes, Minha loja nem o Simulador, e não apaga conversa. |

## Como deve funcionar
1. O login que a loja já tem vira **gerente**, sem nenhuma ação de ninguém.
2. Em **Ajustes > Vendedores**, cada vendedor cadastrado ganha o botão **Dar acesso**:
   - o gerente digita o e-mail do vendedor;
   - o painel mostra uma **senha provisória uma única vez**, para o gerente repassar;
   - no primeiro acesso o vendedor troca a senha, como já acontece hoje.
3. No mesmo lugar, o gerente pode **Redefinir senha**, que gera uma nova senha provisória e derruba as sessões abertas, e **Tirar acesso**, que bloqueia o login na hora.
4. Ainda em Ajustes, um bloco **Gerentes** lista os logins de gerente. O gerente pode criar outro gerente pelo e-mail, também com senha provisória, e pode tirar o acesso de outro gerente.
5. Ao entrar, o painel mostra o menu do papel. O vendedor cai em **Conversas**. O nome de quem está logado aparece no menu.
6. Nas Conversas, o vendedor **não escolhe mais "Atendendo como"**: assumir e responder ficam no nome dele.
7. O gerente que assume uma conversa aparece nela com o próprio nome. Ele não entra no rodízio de novos clientes.
8. A tela **Hoje** do vendedor mostra só os números e a fila dele.
9. O servidor confere o papel em toda chamada. Se o vendedor chamar a API de Ajustes, o servidor recusa. Se pedir uma conversa de outro vendedor, também recusa.

## Regras de negócio (com exemplos)
| Situação | Resultado esperado |
|---|---|
| Loja com o login do dono, antes desta mudança | Depois do deploy, o dono entra como gerente e vê tudo como antes |
| Gerente dá acesso à Ana com ana@loja.com | O painel mostra a senha provisória uma vez; a Ana entra e precisa trocar a senha |
| E-mail já usado por outro login (de qualquer loja) | Recusa: "Este e-mail já tem acesso" |
| Ana (vendedora) entra | O menu tem só Hoje e Conversas, e ela cai em Conversas |
| Ana abre a conversa atribuída ao Bruno pelo endereço | "Conversa não encontrada"; o servidor responde 404, sem revelar que a conversa existe |
| Ana assume uma conversa da IA | A conversa fica com a Ana, sem escolher nome |
| Gerente Carlos, que não está na lista de vendedores, assume uma conversa | A conversa fica "com Carlos (gerente)", e o Carlos não recebe clientes do rodízio |
| Gerente tira o acesso da Ana | Na próxima ação, a Ana volta para o login; as conversas atribuídas a ela continuam com ela |
| A vendedora Ana é removida da lista de vendedores | O acesso dela também é tirado |
| Gerente tenta tirar o próprio acesso, ou o do último gerente | Recusa: a loja precisa ter pelo menos um gerente ativo |
| Admin geral abre a loja | Igual a hoje: vê como a loja, só leitura nas conversas |

## Casos de borda
- Um vendedor sem acesso continua recebendo clientes e o aviso no WhatsApp, como hoje. O login é opcional.
- O mesmo e-mail não pode ser de duas lojas: cada login pertence a uma loja só.
- O vendedor esqueceu a senha: o gerente redefine em Ajustes. A equipe EquAItor continua podendo redefinir pelo comando de hoje.
- O gerente perdeu a senha e não há outro gerente: a equipe EquAItor redefine pelo comando de hoje.
- O vendedor está com o painel aberto quando o acesso é tirado: a próxima chamada leva ao login.

## Fora do escopo
- O que muda na **experiência** da Lista de Conversas: ordem pela última mensagem, selo Nova, contador, bloco "Precisa de você", avisos e celular. Isso é a spec 047.
- Papéis com permissões configuráveis, ou outros papéis além de gerente e vendedor.
- Recuperar a senha por e-mail.
- Registro do que cada pessoa fez (auditoria).

## Critérios de aceite
- [ ] **Dado** uma loja que já existia **quando** o dono entra depois do deploy **então** ele é gerente e vê o mesmo menu de antes, mais a gestão de acessos em Ajustes.
- [ ] **Dado** o gerente em Ajustes > Vendedores **quando** dá acesso à Ana com um e-mail novo **então** aparece a senha provisória uma vez, e a Ana entra com ela e precisa trocar a senha.
- [ ] **Dado** um e-mail já usado **quando** o gerente tenta dar acesso com ele **então** aparece "Este e-mail já tem acesso" e nada é criado.
- [ ] **Dado** a Ana logada **quando** o painel abre **então** o menu tem só Hoje e Conversas, e ela não consegue abrir Ajustes, Desempenho, Minha loja nem o Simulador, nem pelo endereço nem pela API.
- [ ] **Dado** a Ana logada **quando** a Lista de Conversas carrega **então** aparecem só as conversas dela, as da IA sem vendedor e as aguardando sem vendedor.
- [ ] **Dado** a Ana logada **quando** ela pede pela API a conversa de outro vendedor **então** o servidor responde 404.
- [ ] **Dado** a Ana logada **quando** ela assume uma conversa **então** a conversa fica com a Ana, sem o campo "Atendendo como".
- [ ] **Dado** o gerente Carlos, fora da lista de vendedores, **quando** ele assume uma conversa e responde **então** a conversa mostra "Carlos (gerente)" e ele não entra no rodízio.
- [ ] **Dado** o gerente **quando** ele tira o acesso da Ana **então** a próxima chamada da Ana leva ao login.
- [ ] **Dado** um único gerente ativo **quando** ele tenta tirar o próprio acesso **então** a ação é recusada.
- [ ] **Dado** a Ana logada **quando** ela abre Hoje **então** os números e a fila são só os dela.

## Questões em aberto
- Um gerente que também vende pode ser ligado a um vendedor cadastrado, para entrar no rodízio? Suposição: **sim**. Ao criar o acesso de um vendedor, o gerente escolhe o papel "Gerente" ou "Vendedor". Um gerente ligado a um vendedor recebe clientes normalmente.
- O vendedor vê o Quadro (funil)? Suposição: **sim**, com o mesmo recorte da Lista.

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-15 | Rascunho inicial. O pedido dos papéis veio no meio da entrevista da 047. Decisões: o gerente cria os acessos em Ajustes; o vendedor vê Conversas e Hoje; o gerente sempre pode assumir e responder; duas specs em sequência (046 papéis, 047 Conversas). |
