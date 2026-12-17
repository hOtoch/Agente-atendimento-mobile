import type { CardLead, ColunaKanban, EventoDonoMudou, EventoMensagemNova, MensagemLead } from "@/lib/api"

export type VendedorResumo = { id: string; nome: string; ativo: boolean }

/** `vendedorId` null = aguardando vendedor (a IA chamou um e ninguém assumiu ainda). */
export type DonoLead = { tipo: "ia" } | { tipo: "vendedor"; vendedorId: string | null }

/** `CardLead.dono` é `ia`, `vendedor:<uuid>` ou `vendedor` (aguardando vendedor). */
export function interpretarDono(dono: string): DonoLead {
  if (dono.startsWith("vendedor:")) return { tipo: "vendedor", vendedorId: dono.slice("vendedor:".length) }
  if (dono === "vendedor") return { tipo: "vendedor", vendedorId: null }
  return { tipo: "ia" }
}

/** Conversa que o vendedor ainda pode pegar: com a IA ou aguardando vendedor. */
export function podeAssumir(dono: string): boolean {
  const d = interpretarDono(dono)
  return d.tipo === "ia" || d.vendedorId === null
}

/** O campo de resposta só vale quando o dono é exatamente o vendedor que está atendendo. */
export function podeResponder(dono: string, vendedorAtualId: string | null): boolean {
  const d = interpretarDono(dono)
  return d.tipo === "vendedor" && vendedorAtualId !== null && d.vendedorId === vendedorAtualId
}

/** Lista única de conversas, da última mensagem para a mais antiga (`ultima_mensagem_em ?? criado_em`). */
export function achatarConversas(colunas: Pick<ColunaKanban, "leads">[], atividade: Record<string, string>): CardLead[] {
  const instante = (c: CardLead) =>
    Math.max(Date.parse(atividade[c.id] ?? "") || 0, Date.parse(c.ultima_mensagem_em ?? c.criado_em) || 0)
  return colunas.flatMap((c) => c.leads).sort((a, b) => instante(b) - instante(a))
}

export type PendenciaCard = CardLead["pendencia"]

/** Espelha `precisa_de_voce` do domínio: a "Nova do vendedor" (visão do gerente) não entra. */
export function precisaDeVoce(p: PendenciaCard): boolean {
  return p.nova || p.nao_vistas > 0 || p.aguardando_sem_vendedor
}

/** Separa o bloco "Precisa de você" do resto, mantendo a ordem de entrada. */
export function separarPorPendencia(conversas: CardLead[]): { precisam: CardLead[]; demais: CardLead[] } {
  const precisam: CardLead[] = []
  const demais: CardLead[] = []
  for (const c of conversas) (precisaDeVoce(c.pendencia) ? precisam : demais).push(c)
  return { precisam, demais }
}

/** `todas`, `minhas` ou o id de um vendedor. */
export type FiltroConversas = string
export type OpcaoFiltro = { valor: FiltroConversas; rotulo: string }

export const FILTRO_TODAS = "todas"
export const FILTRO_MINHAS = "minhas"

/**
 * Opções do filtro do gerente: Todas, Minhas (só com vendedor ligado ao login) e os outros vendedores.
 * Vendedor inativo só aparece se ainda tem conversa; quem só aparece nos cards entra pelo nome do card.
 */
export function opcoesDoFiltro(args: {
  vendedores: VendedorResumo[]
  conversas: CardLead[]
  vendedorDoLogin: string | null
}): OpcaoFiltro[] {
  const { vendedores, conversas, vendedorDoLogin } = args
  const comConversa = new Map<string, string>()
  for (const c of conversas) {
    if (c.vendedor_id && !comConversa.has(c.vendedor_id)) comConversa.set(c.vendedor_id, c.vendedor_nome ?? "Vendedor")
  }
  const outros = new Map<string, string>()
  for (const v of vendedores) if (v.ativo || comConversa.has(v.id)) outros.set(v.id, v.nome)
  for (const [id, nome] of comConversa) if (!outros.has(id)) outros.set(id, nome)
  if (vendedorDoLogin) outros.delete(vendedorDoLogin)
  return [
    { valor: FILTRO_TODAS, rotulo: "Todas" },
    ...(vendedorDoLogin ? [{ valor: FILTRO_MINHAS, rotulo: "Minhas" }] : []),
    ...[...outros].map(([valor, rotulo]) => ({ valor, rotulo })),
  ]
}

export function filtrarConversas(conversas: CardLead[], filtro: FiltroConversas, vendedorDoLogin: string | null): CardLead[] {
  if (filtro === FILTRO_TODAS) return conversas
  const alvo = filtro === FILTRO_MINHAS ? vendedorDoLogin : filtro
  return conversas.filter((c) => alvo !== null && c.vendedor_id === alvo)
}

/** Abrir a conversa: some a Nova e o contador do login (a Nova do vendedor e o "sem vendedor" seguem). */
export function marcarComoVista(card: CardLead): CardLead {
  return { ...card, pendencia: { ...card.pendencia, nova: false, nao_vistas: 0 } }
}

const aguardandoSemVendedor = (dono: string, vendedorId: string | null) =>
  interpretarDono(dono).tipo === "vendedor" && vendedorId === null

/**
 * Troca o card da lista pelo devolvido por assumir/devolver. Esses cards trazem a pendência vazia (só o
 * `GET /leads` a calcula), então a pendência e a última mensagem da lista ficam; só o "aguardando sem
 * vendedor" é refeito pelo dono novo.
 */
export function mesclarCard(atual: CardLead, novo: CardLead): CardLead {
  return {
    ...novo,
    ultima_mensagem_em: atual.ultima_mensagem_em ?? novo.ultima_mensagem_em,
    pendencia: { ...atual.pendencia, aguardando_sem_vendedor: aguardandoSemVendedor(novo.dono, novo.vendedor_id) },
  }
}

/** Dono novo pelo SSE: refaz a parte da pendência que dá para saber sem o servidor. */
export function aplicarDono(
  cardAtual: CardLead,
  evento: EventoDonoMudou,
  vendedores: VendedorResumo[],
  meuVendedorId: string | null = null,
): CardLead {
  const vendedorId = evento.vendedor_id ?? null
  const paraMim = vendedorId !== null && vendedorId === meuVendedorId
  const jaEraMinha = cardAtual.vendedor_id === vendedorId
  return {
    ...cardAtual,
    dono: evento.dono,
    vendedor_id: vendedorId,
    vendedor_nome: vendedorId ? (vendedores.find((v) => v.id === vendedorId)?.nome ?? null) : null,
    pendencia: {
      nova: paraMim ? (jaEraMinha ? cardAtual.pendencia.nova : true) : false,
      nao_vistas: paraMim ? cardAtual.pendencia.nao_vistas : 0,
      aguardando_sem_vendedor: aguardandoSemVendedor(evento.dono, vendedorId),
      nova_do_vendedor: false,
    },
  }
}

/** O evento SSE não traz o id da mensagem: usa um id local `sse-<n>` até o próximo recarregamento. */
export function mensagemDeEvento(evento: EventoMensagemNova, sequencia: number): MensagemLead {
  return {
    id: `sse-${sequencia}`,
    conversa_id: evento.conversa_id,
    direcao: evento.direcao,
    autor: evento.autor,
    tipo: evento.tipo,
    texto: evento.texto,
    midia_url: evento.midia_url,
    transcricao: null,
    criada_em: evento.em,
  }
}

const JANELA_ECO_MS = 15_000

const ehLocal = (m: MensagemLead) => m.id.startsWith("sse-")

function ehEco(a: MensagemLead, b: MensagemLead): boolean {
  return (
    a.autor === "vendedor" &&
    b.autor === "vendedor" &&
    a.tipo === b.tipo &&
    a.texto === b.texto &&
    a.midia_url === b.midia_url &&
    ehLocal(a) !== ehLocal(b) &&
    Math.abs(Date.parse(a.criada_em) - Date.parse(b.criada_em)) <= JANELA_ECO_MS
  )
}

/**
 * Acrescenta uma mensagem sem duplicar a que o próprio vendedor enviou: a resposta do POST (id
 * real) e o evento SSE (id `sse-`) descrevem a mesma mensagem, em qualquer ordem de chegada.
 * Só vale para mensagens do vendedor: nunca se descarta mensagem do cliente ou da IA (dois "Oi"
 * seguidos do cliente continuam separados).
 */
export function incorporarMensagem(mensagens: MensagemLead[], nova: MensagemLead): MensagemLead[] {
  if (mensagens.some((m) => m.id === nova.id)) return mensagens
  const i = mensagens.findIndex((m) => ehEco(m, nova))
  if (i < 0) return [...mensagens, nova]
  if (ehLocal(mensagens[i]) && !ehLocal(nova)) return mensagens.map((m, j) => (j === i ? nova : m))
  return mensagens
}
