# PRD 027 — Cloudflare: backup no R2, Turnstile no login e proxy na frente da VPS

- **Status:** aprovado em 2026-12-11
- **Tech-spec:** [tech-spec.md](tech-spec.md)
- **Milestone / issue:** M37 — Cloudflare: backup, Turnstile e proxy (#437–#441)

## Pedido original
> por enquanto, vamos criar apenas o armazenamento pelo R2, o Turnstile e o proxy contra ddos, firewall e ip da vps escondido.

(Contexto da conversa: o dono está registrando o domínio na Cloudflare; o sistema roda numa VPS da Hostinger com o Caddy na frente.)

## Problema
- **Não há backup.** O banco (lojas, leads, conversas, fichas, kanban, configurações) e as fotos/áudios das conversas existem só no disco da VPS. Se a VPS morrer, for invadida ou alguém apagar algo por engano, perde-se tudo de todas as lojas. A pendência já está anotada em `docs/deploy-vps.md` §7.
- **O login do painel só tem o limite de tentativas** por e-mail e por IP. Um robô que troca de IP e de e-mail a cada tentativa passa por baixo do limite.
- **A VPS fica exposta direto na internet.** O IP é público; um ataque de negação de serviço (DDoS) derruba o atendimento de todas as lojas, e não há firewall de aplicação na frente.

## Objetivo
Ter uma cópia diária, criptografada e fora da VPS, de tudo que é preciso para reerguer o sistema; barrar robôs no login; e colocar a Cloudflare na frente da VPS, de modo que só ela fale com o servidor, escondendo o IP e filtrando ataques — sem que lojas, clientes no WhatsApp ou o deploy percebam diferença.

## Quem usa
- **Dono da plataforma (admin):** recebe o aviso se o backup falhar e é quem restaura em caso de desastre.
- **Dono da loja e vendedores:** fazem login no painel (passam pelo Turnstile sem perceber, na maioria das vezes).
- **Cliente final no WhatsApp:** não vê nada; as mensagens continuam chegando e saindo como hoje.

## Como deve funcionar
**Backup (R2)**
1. Todo dia de madrugada a VPS faz uma cópia do banco e das fotos/áudios novos, criptografa com uma chave que só o dono tem e manda para um bucket do R2 (Cloudflare).
2. Ficam guardadas: uma cópia por dia dos últimos 7 dias, uma por semana das últimas 4 semanas e uma por mês dos últimos 6 meses. As mais antigas são apagadas sozinhas.
3. Ao terminar, o backup "bate o ponto" num serviço gratuito de monitoramento (Healthchecks.io). Se não bater até o horário combinado — porque falhou, ou porque a VPS está fora —, o dono recebe um e-mail.
4. Há um comando de restauração documentado, que baixa uma cópia escolhida, descriptografa e restaura num banco (por padrão, um banco separado para conferência, nunca por cima do de produção sem confirmação explícita).

**Turnstile (login)**
1. A tela de login roda a verificação anti-robô da Cloudflare em toda tentativa; para uma pessoa, quase sempre passa sem clicar em nada.
2. O servidor confere a verificação antes de olhar a senha. Sem verificação, ou com verificação inválida, o login é recusado com uma mensagem clara ("não foi possível confirmar que você não é um robô; tente de novo").
3. O limite de tentativas de hoje continua valendo, somado ao Turnstile.

**Proxy (Cloudflare na frente da VPS)**
1. O domínio passa a apontar para a Cloudflare (nuvem laranja); o IP da VPS deixa de aparecer no DNS.
2. A VPS só aceita conexões web (80/443) vindas da Cloudflare. O SSH segue como hoje, para o deploy.
3. A conexão Cloudflare → VPS é criptografada e verificada (SSL "Full (strict)").
4. O sistema continua enxergando o IP real de quem acessa (para o limite de tentativas de login e para os registros).
5. O painel em tempo real (SSE), o webhook do WhatsApp (Evolution) e o deploy automático continuam funcionando.
6. Proteções ligadas: as gerais contra DDoS e as regras gerenciadas gratuitas do firewall. **Sem filtro por país.**

## Regras de negócio (com exemplos)
| Situação | Resultado esperado |
|---|---|
| Backup roda às 3h de uma terça | Sobe uma cópia criptografada do banco e as fotos/áudios novos desde a última; bate o ponto no Healthchecks |
| Dia 8 de backups diários | A cópia diária mais antiga (8 dias atrás) é apagada, a não ser que seja também a cópia da semana ou do mês |
| Backup do banco falha (ex.: disco cheio, R2 fora) | Não bate o ponto; o dono recebe e-mail do Healthchecks; o backup anterior continua intacto |
| Alguém com acesso à conta da Cloudflare abre um backup | Vê só arquivos ilegíveis (criptografados) |
| Dono restaura a cópia de ontem | Os dados voltam a um banco de conferência; restaurar por cima da produção exige uma confirmação explícita no comando |
| Pessoa faz login com senha certa | Turnstile passa sem clique; entra normalmente |
| Robô chama a API de login sem a verificação | Recusado antes de conferir a senha; conta como tentativa falha no limite |
| Turnstile (serviço da Cloudflare) fora do ar ao conferir | Login liberado só com o limite de tentativas de hoje; o episódio fica no log |
| Verificação inválida, expirada ou reutilizada | Recusada (isso não é "serviço fora do ar") |
| Acesso direto ao IP da VPS na porta 443 | Não responde (só a Cloudflare entra) |
| Cliente manda mensagem no WhatsApp | Chega ao agente como hoje |
| Login errado 5 vezes do mesmo IP atrás da Cloudflare | O limite vale para o IP real do visitante, não para o IP da Cloudflare |

## Casos de borda
- **Chave de criptografia perdida** → os backups ficam inúteis. Por isso ela é gerada na instalação e o passo a passo manda guardá-la no mesmo cofre das outras chaves do `.env`, **nunca** no R2 nem junto do dump. A `CHAVE_MESTRA_SEGREDOS` também nunca vai no backup.
- **Bucket do R2 cheio (acima dos 10 GB grátis)** → continua funcionando, com custo de ~US$ 0,015/GB/mês; o tamanho de cada backup fica no log.
- **Lista de IPs da Cloudflare muda** → a VPS atualiza a liberação sozinha (periodicamente). Se a lista baixada vier vazia ou quebrada, mantém a anterior (nunca fecha a porta para todo mundo).
- **Ambiente de desenvolvimento e testes** → Turnstile desligado quando não houver chave configurada; testes nunca chamam a Cloudflare.
- **Domínio .com.br no Registro.br** → funciona: basta apontar os servidores de nome (DNS) do domínio para a Cloudflare (zona gratuita).
- **Deploy automático** → o CD acessa a VPS por SSH (não passa pela Cloudflare) e confere o site pelo domínio (passa pela Cloudflare): os dois continuam funcionando.

## Fora do escopo
- Mover as fotos/áudios para morar no R2 (continuam sendo servidos pela VPS; o R2 guarda só a cópia).
- Filtro ou bloqueio por país.
- Cloudflare Access (Zero Trust), Pages, Email Routing, Web Analytics.
- Backup do banco da Evolution (sessões do WhatsApp; em desastre, pareia-se o WhatsApp de novo) e do Redis (dados temporários).
- Turnstile em outras telas além do login.

## Critérios de aceite
- [ ] **Dado** a VPS configurada **quando** o backup diário roda **então** aparecem no R2 o dump do banco e as mídias novas, criptografados, e o Healthchecks recebe o ponto.
- [ ] **Dado** backups de vários dias **quando** a limpeza roda **então** sobram só 7 diários + 4 semanais + 6 mensais.
- [ ] **Dado** uma falha no dump ou no envio **quando** o backup termina **então** o ponto não é batido (sinal de falha) e nenhuma cópia anterior é apagada.
- [ ] **Dado** um backup no R2 **quando** o dono roda o comando de restauração **então** o banco volta num banco de conferência com as mesmas contagens de lojas, leads e mensagens; por cima da produção só com confirmação explícita.
- [ ] **Dado** o login no painel **quando** a pessoa entra com a senha certa **então** passa pelo Turnstile sem clicar e entra.
- [ ] **Dado** uma chamada à API de login sem verificação ou com verificação inválida **quando** chega ao servidor **então** é recusada antes de conferir a senha e conta no limite de tentativas.
- [ ] **Dado** o serviço de verificação da Cloudflare fora do ar **quando** alguém faz login **então** entra só com o limite de tentativas, e fica registrado no log.
- [ ] **Dado** o proxy ligado **quando** alguém acessa o IP da VPS direto nas portas 80/443 **então** não há resposta; pelo domínio funciona.
- [ ] **Dado** o proxy ligado **quando** alguém erra o login várias vezes **então** o limite conta pelo IP real do visitante.
- [ ] **Dado** o proxy ligado **quando** o painel fica aberto **então** o tempo real (SSE) segue funcionando por mais de 100 s sem cair, o WhatsApp recebe e responde, e o deploy automático passa.

## Questões em aberto
- Horário do backup — suposição adotada: 3h (Brasília), fora do horário de atendimento e antes da análise de qualidade das 4h, para não concorrer com ela.
- Fotos/áudios antigos: a cópia é incremental (só o que é novo); arquivos apagados na VPS — suposição adotada: são mantidos no R2 por 6 meses e depois removidos.

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-11 | Rascunho inicial |
| 2026-12-11 | Implementada (M37, #437–#441) |
