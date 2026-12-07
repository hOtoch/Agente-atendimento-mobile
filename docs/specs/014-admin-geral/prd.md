# PRD 014 — Admin geral da plataforma

- **Status:** aprovado em 2026-12-07
- **Tech-spec:** [tech-spec.md](tech-spec.md)
- **Milestone / issue:** M26 — Admin geral da plataforma (#285–#289)

## Pedido original
> eu quero que tenha um login de admin geral da plataforma, onde iremos ter essa tela de qualidade de IA e ter esse acesso
> aos dados das lojas. Ele nao precisa estar ligado a nenhuma loja.

## Problema
- A tela **Qualidade da IA** (M25) só abre para um login **de loja** marcado como equipe. Todo login hoje pertence a uma
  loja, e criar um login exige criar uma loja junto: um "admin" seria um lojista com poder extra, e uma loja vazia
  apareceria nos filtros.
- Para ver o que acontece numa loja (conversas, kanban, configuração) a equipe precisa pedir a senha do lojista ou olhar o banco.
- A operação do dia a dia (liberar ou suspender a IA, criar loja, redefinir senha, aprovar perfil de atendimento) só existe
  em comandos na VPS.

## Objetivo
Um login de **admin geral**, sem loja, que entra no painel, vê a Qualidade da IA, abre qualquer loja (vendo tudo e
alterando só a configuração) e faz a operação das lojas por uma tela, sem precisar da VPS.

## Quem usa
A equipe da plataforma (o dono do produto). O lojista não percebe nada, exceto que a configuração dele pode ter sido
ajustada pelo suporte.

## Como deve funcionar
1. A equipe cria o login de admin por um comando na VPS, com o e-mail do admin; o comando mostra a senha provisória uma
   vez. Pode haver mais de um admin. O mesmo comando lista e desativa admins.
2. O admin entra pelo mesmo `/login` do painel e troca a senha provisória no primeiro acesso, como qualquer login.
3. Ao entrar, cai na tela **Lojas**. O menu do admin tem **Lojas** e **Qualidade da IA**, e um **seletor de loja** no topo.
4. **Tela Lojas** (só admin): lista todas as lojas com nome, e-mail do dono, situação da IA, data do envio do onboarding e
   perfil de atendimento em análise. Ações:
   - **liberar a IA** (com as mesmas regras do comando: loja sem onboarding enviado só com confirmação extra "liberar mesmo assim");
   - **suspender a IA** (com confirmação);
   - **criar loja + login do dono** (nome e e-mail; mostra a senha provisória uma única vez);
   - **redefinir a senha do dono** (com confirmação; mostra a nova senha provisória uma vez e desconecta os aparelhos dele);
   - **perfil em análise**: ver as tentativas e a falha do teste automático, **aprovar** (só versão testada, com confirmação
     extra para "aprovar mesmo assim") ou **recusar** com motivo.
5. **Abrir uma loja**: o admin escolhe a loja no seletor (ou clica nela na tela Lojas). O menu normal aparece (conversas,
   kanban, desempenho, configurações, simulador...) mostrando os dados daquela loja, com uma faixa fixa
   **"Vendo como admin: Loja X"** e o botão para sair da loja.
6. Dentro da loja, o admin:
   - **pode alterar**: configurações da loja (preço, pagamento, taxas, troca, estoque, vendedores, follow-up, conexão do
     ERP), perfil de atendimento e onboarding, estoque (planilha e fotos) e usar o **simulador**;
   - **só vê**: conversas, kanban, desempenho e o status do WhatsApp. Não responde cliente, não assume conversa, não move
     card, não gera QR nem desconecta o WhatsApp. Esses botões não aparecem para ele, e o servidor recusa se forem chamados.
7. A escolha da loja é lembrada no navegador até o admin trocar ou sair da loja.

## Regras de negócio (com exemplos)
| Situação | Resultado esperado |
|---|---|
| Admin abre a Loja A e vê as conversas | Vê a lista e o histórico; não aparece campo de resposta nem botão "assumir" |
| Admin (de algum jeito) envia uma resposta para um cliente da Loja A | Recusado (acesso negado); nada é enviado |
| Admin muda a taxa do cartão da Loja A | Salva; vale na próxima mensagem do cliente, como se o lojista tivesse mudado |
| Admin envia o perfil de atendimento da Loja A | Igual ao lojista: dispara o teste automático e conta no limite de 3 testes por dia da loja |
| Admin usa o simulador da Loja A | Funciona como para o lojista (LLM real, com custo) |
| Admin tenta gerar o QR do WhatsApp da Loja A | Recusado; vê só se está conectado |
| Admin libera a IA de uma loja que enviou o onboarding | Situação vira "liberada"; o lojista vê o aviso sumir na próxima vez que o painel carregar |
| Admin libera a IA de uma loja sem onboarding enviado | Pede confirmação extra; confirmando, libera |
| Admin suspende uma loja liberada | Pede confirmação; a IA para de responder naquela loja |
| Admin cria a "Loja X" com o e-mail dono@x.com | Loja criada com a IA desligada até liberar; a senha provisória aparece uma vez |
| Admin cria loja com e-mail que já existe | Recusado: "e-mail já cadastrado"; nada é criado |
| Admin redefine a senha do dono da Loja A | Nova senha provisória aparece uma vez; o dono é desconectado de todos os aparelhos |
| Admin aprova um perfil que o teste não aprovou | Pede confirmação extra; aprova |
| Admin recusa um perfil com o motivo "tom agressivo" | O lojista vê a recusa com o motivo, como hoje pelo comando |
| Lojista da Loja A tenta abrir a tela Lojas, a Qualidade da IA ou os dados da Loja B | Acesso negado (como hoje) |
| Login de loja que a M25 marcou como equipe | Perde o acesso à Qualidade da IA: a marca deixa de existir; só o admin geral vê |
| Admin desativado pelo comando | Perde o acesso na próxima requisição |

## Casos de borda
- Admin sem loja escolhida tenta abrir uma tela de loja (ex.: `/conversas`) → volta para a tela Lojas com o aviso "escolha uma loja".
- Loja escolhida e lembrada no navegador deixa de existir → a escolha é apagada e o admin volta para a tela Lojas.
- Loja que ainda não terminou o onboarding → o admin vê o painel da loja normalmente (o lojista é que é levado ao onboarding).
- Dois admins mudam a mesma configuração ao mesmo tempo → vale a última gravação (como entre dois aparelhos do lojista hoje).
- O admin abre a loja numa aba e o lojista muda algo noutra → o admin vê ao recarregar, como hoje.
- Ação de operação que falha (ex.: liberar uma loja já liberada) → mensagem clara na tela, nada muda.

## Fora do escopo
- Registro (auditoria) de quem abriu os dados de qual loja. Decidido: não registrar agora.
- Testar perfil com LLM real pela tela (`perfil_atendimento.py --testar` continua só por comando, pago).
- Criar admin pela tela; papéis dentro da loja (admin/vendedor da loja, #115).
- Apagar loja, editar nome da loja, trocar e-mail do dono.
- Admin responder cliente, assumir conversa, mover card, mexer na conexão do WhatsApp.

## Critérios de aceite
- [ ] **Dado** o comando de criar admin com um e-mail **quando** roda **então** cria um login sem loja e mostra a senha provisória uma vez; listar e desativar funcionam.
- [ ] **Dado** o login de admin **quando** entra **então** troca a senha provisória e cai na tela Lojas, com Lojas e Qualidade da IA no menu.
- [ ] **Dado** o admin **quando** escolhe a Loja A no seletor **então** vê conversas, kanban, desempenho e configurações da Loja A, com a faixa "Vendo como admin: Loja A".
- [ ] **Dado** o admin na Loja A **quando** abre uma conversa **então** não há campo de resposta, "assumir", mover card nem ação no WhatsApp; e o servidor recusa essas ações para o admin.
- [ ] **Dado** o admin na Loja A **quando** altera configuração, perfil de atendimento, onboarding, estoque ou usa o simulador **então** funciona como para o lojista.
- [ ] **Dado** a tela Lojas **quando** o admin libera, suspende, cria loja ou redefine senha **então** a ação acontece com as mesmas regras dos comandos de hoje e as senhas aparecem uma vez só.
- [ ] **Dado** um perfil em análise **quando** o admin aprova ou recusa com motivo **então** o resultado é o mesmo do comando de hoje.
- [ ] **Dado** um login de loja (com ou sem a antiga marca de equipe) **quando** tenta a tela Lojas, a Qualidade da IA ou outra loja **então** recebe acesso negado e não vê os itens no menu.
- [ ] **Dado** o admin desativado **quando** faz a próxima requisição **então** recebe acesso negado.
- [ ] **Dado** o admin sem loja escolhida **quando** abre uma tela de loja **então** volta para a tela Lojas.
- [ ] Nenhum teste chama LLM ou API paga.

## Questões em aberto
- Nome do comando — suposição: `scripts/admin.py --criar/--listar/--desativar --email x` (substitui o `scripts/equipe.py`).
- A tela Lojas mostra contagem de conversas do dia? — suposição: não nesta entrega (só os dados da operação).

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-07 | Rascunho inicial (entrevista: admin sem loja; vê tudo e altera só configuração, perfil/onboarding, estoque e simulador; WhatsApp só status; seletor de loja no topo; substitui a marca "equipe"; sem auditoria; tela Lojas com liberar/suspender, criar loja, redefinir senha e aprovar/recusar perfil; admin criado por comando na VPS) |
| 2026-12-07 | Implementada na M26 (#285–#289) |
