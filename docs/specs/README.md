# Specs (SDD)

Cada task começa aqui, pela skill `/nova-task`, antes de qualquer código:

- `NNN-slug/prd.md` — o quê e por quê, em linguagem de negócio. **Aprovado pelo usuário.**
- `NNN-slug/tech-spec.md` — como: arquitetura por camada, contratos, mapa critério → teste, tarefas, ondas e arquivos de cada issue.

A spec é a fonte da verdade da task: issues, operários e revisor trabalham a partir dela. Se algo mudar durante a
implementação, a spec é atualizada no mesmo PR. Fluxo completo em `CLAUDE.md` §2; modelos em `.claude/skills/nova-task/templates/`.

Material confidencial (benchmark, formulários e metodologia recebidos) não entra aqui.

| Spec | Título | Formato | Status |
|---|---|---|---|
| [001-conversa-producao](001-conversa-producao/prd.md) | Conversa pronta para produção | milestone M13 | planejada |
| [002-identidade-equaitor](002-identidade-equaitor/prd.md) | Identidade visual EquAItor | milestone M15 | implementada |
| [003-onboarding-guiado](003-onboarding-guiado/prd.md) | Onboarding guiado e liberação do agente | milestone M16 | implementada |
| [004-simulador-depuracao](004-simulador-depuracao/prd.md) | Simulador com barra de depuração e fim do chat público | milestone M17 | implementada |
| [005-perfil-atendimento](005-perfil-atendimento/prd.md) | Perfil de atendimento da loja | milestone M18 | implementada |
| [006-tom-so-no-atendimento](006-tom-so-no-atendimento/prd.md) | Tom da IA perguntado num lugar só | issue #192 | implementada |
| [007-rapport-perfil-formulario](007-rapport-perfil-formulario/prd.md) | Opção de rapport, perfil só por formulário e aprovação automática | milestone M19 | implementada |
| [008-uma-pergunta-preco-elogio](008-uma-pergunta-preco-elogio/prd.md) | Uma pergunta por mensagem, preço na hora e elogio no lugar certo | milestone M20 | implementada |
| [009-nao-perder-lead](009-nao-perder-lead/prd.md) | Não perder lead: plano B no transbordo, menos transbordo e nenhum termo técnico | milestone M21 | implementada |
| [010-preco-sem-trava](010-preco-sem-trava/prd.md) | Preço sem trava e nenhuma pergunta repetida | milestone M22 | implementada |
| [011-catalogo-cadastro](011-catalogo-cadastro/prd.md) | Catálogo limpo e cadastro que responde | milestone M23 | implementada |
| [012-ci-enxuto-cd](012-ci-enxuto-cd/prd.md) | CI enxuto e deploy automático (CD) com roteiro real só quando a conversa muda | milestone M24 | implementada |
| [013-raio-x-producao](013-raio-x-producao/prd.md) | Raio-x da produção: qualidade da IA nas conversas reais, por código, numa tela da equipe | milestone M25 | implementada |
| [014-admin-geral](014-admin-geral/prd.md) | Admin geral da plataforma: login sem loja, acesso às lojas (vê tudo, altera só configuração) e tela de operação | milestone M26 | implementada |
| [015-troca-sem-repeticao](015-troca-sem-repeticao/prd.md) | Troca sem repetição (valor só no fim), mensagens em até 3 partes, foto pedida, parcelas com troca, sem juros até Nx e aviso do desconto | milestone M27 | implementada |
| [016-pergunta-sempre](016-pergunta-sempre/prd.md) | Toda resposta puxa o próximo passo (pergunta garantida pelo código) e a dica da bateria depois da pergunta | milestone M28 | implementada |
| [017-fala-natural](017-fala-natural/prd.md) | Fala natural: menos frase colada pelo código, cores certas (pedidas e recusadas, em português) e lista no lugar | milestone M29 | implementada |
| [018-identidade-equatorial-axis](018-identidade-equatorial-axis/prd.md) | Identidade visual oficial "Equatorial Axis" no painel (paleta, logo, tema escuro padrão, shell e login em Deep Space, IA em gradiente) | milestone M30 | implementada |
| [019-onboarding-capitulos](019-onboarding-capitulos/prd.md) | Onboarding em 3 capítulos e menos texto (ajuda "?", Negócio uma pergunta por vez, exemplo de preço ao vivo calculado pelo backend) | milestone M31 | implementada |
| [020-dia-a-dia-vendedor](020-dia-a-dia-vendedor/prd.md) | Dia a dia do vendedor: tela Hoje, menu de quatro itens, Conversas em Quadro/Lista, cartões do Kanban mais visuais e passe em três linhas | milestone M32 | implementada |
| [021-menos-texto](021-menos-texto/prd.md) | Menos texto: Ajustes (follow-up com interruptor e sequência, ERP com selo), Desempenho com detalhes técnicos fechados, telas do admin e limite de 60 caracteres no painel todo | milestone M33 | implementada |
| [022-mais-conversas-simultaneas](022-mais-conversas-simultaneas/prd.md) | Mais conversas simultâneas: worker com 40 vagas, janela de 6 s, turno sem conexão do banco presa durante a IA e tempo de fila no rastro | issue #382 | implementada |
| [023-preco-cor-condicao](023-preco-cor-condicao/prd.md) | Preço sem enrolação: trava em modelo, capacidade e data; dois preços quando falta a condição; cor só quando muda o valor; lista com todas as cores; cor mais barata na negociação | milestone M34 | implementada |
| [024-negociacao-preco-seguro](024-negociacao-preco-seguro/prd.md) | Negociação e preço seguro: teto de desconto em % do preço, desconto antes da ficha, preço do concorrente, ameaça de ir embora, recomendação na marca pedida, troca limitada ao preço de venda, parcela com troca e "não temos" corrigido | milestone M35 | implementada |
| [025-chave-erp-por-loja](025-chave-erp-por-loja/prd.md) | Chave do Mercado Phone por loja: chave criptografada no banco colada pelo dono em Ajustes, testar com as unidades da chave, cliente por loja em sincronização, conferência, vendedores e handoff, chave fora do `.env` com comando de transição | milestone M36 | implementada |
| [026-preco-pendente-elogio](026-preco-pendente-elogio/prd.md) | Preço pedido não se perde e elogio uma vez só | issue #432 | implementada |
| [027-cloudflare-protecao-backup](027-cloudflare-protecao-backup/prd.md) | Cloudflare: backup diário criptografado no R2 com aviso no Healthchecks, Turnstile no login e proxy na frente da VPS (IP real, Origin CA, firewall só para a Cloudflare) | milestone M37 | implementada |
| [028-negociacao-troca-nome](028-negociacao-troca-nome/prd.md) | Nome do WhatsApp, valor da troca opcional (opção da loja), preço com troca só com a data, desconto pedido pela ferramenta, concorrente sem valor e contraproposta, desconto sem repetir a ficha | milestone M38 | implementada |
| [029-conversa-certa](029-conversa-certa/prd.md) | Conversa certa: cor sempre perguntada, desconto e troca recalculam à vista e parcela, troca até o preço do aparelho, marca da troca × desejada, hora e loja aberta no turno, nova tentativa e vendedor no lugar de "já te confirmo", garantia obrigatória e checada | milestone M39 (SCRUM-149) | implementada |
| [030-landing-login](030-landing-login/prd.md) | Landing page pública no endereço principal (quem já entrou vai direto ao painel) e login em duas colunas (o login voltou à versão de uma coluna em seguida, a pedido do dono, SCRUM-176) | milestone M40 (SCRUM-161) | implementada |
| [031-primeira-mensagem-garantida](031-primeira-mensagem-garantida/prd.md) | Primeira mensagem garantida: conversa única por lead, mídia não suportada ao vendedor, trava que cobre o turno, nova tentativa e depois vendedor após falha ou estouro, varredura de mensagens sem resposta, cenário k6 de primeiras mensagens simultâneas | milestone M41 (SCRUM-167) | implementada |
| [032-retorno-ia-opcoes](032-retorno-ia-opcoes/prd.md) | Retorno da IA com opções da loja: volta mesmo depois de fala do vendedor (A), retoma o cliente calado no horário da loja com aviso e retomada (B, prazo próprio), espera de até 12 h | milestone M42 (SCRUM-185) | implementada |
| [033-erros-apontados](033-erros-apontados/prd.md) | Erros apontados pela loja (correção na mensagem da IA, selo, lista) e fila da equipe com decisão e nota; regras da equipe por loja (até 30 de 300 caracteres) no prompt | milestone M43 (SCRUM-193) | implementada |
| [034-horario-da-ia](034-horario-da-ia/prd.md) | Horário de atendimento da IA: 24h ou por dia da semana; fora dele a IA fica calada e o vendedor é avisado; retomada na abertura com desculpa pela demora (até 72 h) | milestone M44 (SCRUM-201) | implementada |
| [035-eval-proximo-turno](035-eval-proximo-turno/prd.md) | Eval de próximo turno, uma régua só: histórico fixo e só a próxima resposta avaliada, 3 tentativas (crítico 2/3 bloqueia), linha de base da `main`, fumaça; migra o roteiro da Power e o eval geral; eval real antes do merge (US$ 1,00); "Corrigir no agente" e rascunho de caso a partir do apontamento | tarefas EQ-228 (M45) e EQ-229 (M46) | M45 implementada; M46 planejada |
| [036-curadoria-eval](036-curadoria-eval/prd.md) | Curadoria do eval e calibração do juiz: tela "Eval da IA" no admin (rodar no worker, US$ 1,00, 3 por dia), Concordo/Discordo por critério do juiz e checagem, decisão do caso (aprovado/ajustar/arquivar, rubrica editável), golden pronto (aprovados + concordância ≥ 90%), export aplicado ao repositório | tarefa EQ-238 (subtarefas EQ-239 a EQ-244) | implementada |
| [037-conversa-direta](037-conversa-direta/prd.md) | Conversa direta: etapas capacidade → condição → cor → data, uma por mensagem (pular ou "tanto faz" = a mais cara, com aviso; a data trava), preço com a pergunta da troca, bateria só depois da escolha do seminovo, fim do "últimas unidades", cor sempre em português, reescrita com 2 perguntas ou mais; regressão da conversa de 2026-12-14 | tarefa EQ-245 (subtarefas EQ-246 a EQ-251) | implementada |
| [038-taxas-erp](038-taxas-erp/prd.md) | Taxas da maquininha puxadas do ERP (Mercado Phone): `list_payment_methods` junto com o estoque, bandeira pelo nome (genérica vale para todas, duplicadas pela maior), o ERP substitui a tabela, falha mantém a última, ERP vazio volta à planilha, opção em Ajustes ligada por padrão, grade só leitura com o selo "Do ERP" | tarefa EQ-144 (subtarefas EQ-263 a EQ-267) | implementada |
| [039-tela-caso-eval](039-tela-caso-eval/prd.md) | Tela do caso no "Eval da IA" mais simples: conversa congelada como chat (ferramentas em linha curta), resposta avaliada em destaque, uma tentativa por vez (abre na primeira reprovada), veredito do juiz junto da resposta; Concordo/Discordo só nos critérios e na checagem que reprovou; "Detalhes técnicos" fechado | tarefa EQ-273 (subtarefas EQ-274 e EQ-275) | implementada |
| [040-identidade-revisada](040-identidade-revisada/prd.md) | Identidade visual revisada pelo designer: preto #0C0C0C, claro #EBEEF2, ciano #00DAFF, Axiforma em títulos e texto, símbolo redesenhado, ® nos logos grandes, frase "Inteligência de negócio através de IA." | tarefa EQ-276 (subtarefas EQ-277 a EQ-280) | implementada |
| [041-ajustes-visual](041-ajustes-visual/prd.md) | Ajustes mais visual e didático: grade de 9 blocos em 3 grupos (ícone, nome, estado), painel lateral por ajuste (tela cheia no celular), ERP em passo a passo de 4 passos, Testar a IA no topo, `?ajuste=` | tarefa EQ-281 (subtarefas EQ-289 a EQ-292) | implementada |
| [043-onboarding-trilha](043-onboarding-trilha/prd.md) | Onboarding em trilha: as 11 etapas numa trilha vertical em 3 capítulos com o estado em ícone e palavra, "N de 10 prontas", um título por etapa com o "?", Continuar para a próxima que falta e "Etapa N de 11" no celular | tarefa EQ-306 (subtarefas EQ-307 a EQ-309) | implementada |
