/**
 * Avisos do painel (spec 047, T3): título da aba com o número, bipe por Web Audio, notificação do navegador
 * e a preferência "silenciar" (lembrada no navegador). Nada aqui chama a API nem o React: o `PendenciasProvider`
 * junta as peças.
 */

/** `localStorage`: "1" = avisos silenciados (sem som e sem notificação; o número continua aparecendo). */
export const CHAVE_AVISOS_SILENCIADOS = "equaitor:avisos-silenciados"

// Só vale quando o storage está bloqueado: aí o silêncio dura até recarregar.
let silencioEmMemoria = false

export function lerSilenciado(): boolean {
  try {
    return localStorage.getItem(CHAVE_AVISOS_SILENCIADOS) === "1"
  } catch {
    return silencioEmMemoria
  }
}

export function gravarSilenciado(silenciado: boolean): void {
  silencioEmMemoria = silenciado
  try {
    if (silenciado) localStorage.setItem(CHAVE_AVISOS_SILENCIADOS, "1")
    else localStorage.removeItem(CHAVE_AVISOS_SILENCIADOS)
  } catch {
    // storage bloqueado: vale só até recarregar.
  }
}

const CONTADOR_NO_TITULO = /^\(\d+\) /

/** O título sem o "(N) " que este módulo põe na frente. */
export function semContadorNoTitulo(titulo: string): string {
  return titulo.replace(CONTADOR_NO_TITULO, "")
}

/** "(N) título" com pendências; sem, o título puro. Troca o número que já estava, não empilha. */
export function tituloComPendencias(titulo: string, total: number): string {
  const limpo = semContadorNoTitulo(titulo)
  return total > 0 ? `(${total}) ${limpo}` : limpo
}

/**
 * Decide se a mudança da lista de pendências merece som e notificação. Avisa quando:
 * - entrou uma conversa que não estava na lista (o total aumentou), ou
 * - chegou mensagem do cliente numa conversa que continua na lista.
 * Em ambos os casos a conversa aberta na tela não conta (quem está nela já está vendo).
 */
export function decidirAviso({
  anteriores,
  atuais,
  mensagensDeClientes,
  leadAberto,
}: {
  anteriores: readonly string[]
  atuais: readonly string[]
  mensagensDeClientes: ReadonlySet<string>
  leadAberto: string | null
}): { avisar: boolean; novas: number } {
  const antes = new Set(anteriores)
  const novas = atuais.filter((id) => !antes.has(id) && id !== leadAberto).length
  const comMensagem = atuais.some((id) => mensagensDeClientes.has(id) && id !== leadAberto)
  return { avisar: novas > 0 || comMensagem, novas }
}

export type Bipe = {
  /** Escuta a primeira interação do usuário (o navegador bloqueia o som antes dela). Devolve quem para de escutar. */
  observar: () => () => void
  /** Toca o bipe. `false` quando ainda não houve interação, não há Web Audio ou o navegador recusou; nunca lança. */
  tocar: () => boolean
}

const EVENTOS_DE_INTERACAO = ["pointerdown", "keydown"] as const

type ContextoDeAudio = typeof AudioContext

/** Um bipe curto gerado no navegador (sem arquivo de áudio). */
export function criarBipe(): Bipe {
  let interagiu = false
  let contexto: AudioContext | null = null

  function marcar() {
    interagiu = true
  }

  function obterContexto(): AudioContext | null {
    if (contexto) return contexto
    const Construtor = (globalThis as { AudioContext?: ContextoDeAudio }).AudioContext
    if (!Construtor) return null
    contexto = new Construtor()
    return contexto
  }

  return {
    observar() {
      for (const evento of EVENTOS_DE_INTERACAO) window.addEventListener(evento, marcar, { once: true, passive: true })
      return () => {
        for (const evento of EVENTOS_DE_INTERACAO) window.removeEventListener(evento, marcar)
      }
    },
    tocar() {
      if (!interagiu) return false
      try {
        const ctx = obterContexto()
        if (!ctx) return false
        if (ctx.state === "suspended") void ctx.resume().catch(() => {})
        const agora = ctx.currentTime
        const oscilador = ctx.createOscillator()
        const volume = ctx.createGain()
        oscilador.type = "sine"
        oscilador.frequency.value = 880
        volume.gain.setValueAtTime(0.0001, agora)
        volume.gain.linearRampToValueAtTime(0.2, agora + 0.02)
        volume.gain.exponentialRampToValueAtTime(0.0001, agora + 0.3)
        oscilador.connect(volume)
        volume.connect(ctx.destination)
        oscilador.start(agora)
        oscilador.stop(agora + 0.3)
        return true
      } catch {
        return false
      }
    },
  }
}

export type PermissaoDeNotificacao = NotificationPermission | "indisponivel"

function construtorDeNotificacao(): typeof Notification | null {
  const Construtor = (globalThis as { Notification?: typeof Notification }).Notification
  return Construtor ?? null
}

export function permissaoDeNotificacao(): PermissaoDeNotificacao {
  const Construtor = construtorDeNotificacao()
  return Construtor ? Construtor.permission : "indisponivel"
}

/** Pede a permissão (só chamar a partir de um clique). Sem suporte ou com erro, não lança. */
export async function pedirPermissao(): Promise<PermissaoDeNotificacao> {
  const Construtor = construtorDeNotificacao()
  if (!Construtor) return "indisponivel"
  try {
    return await Construtor.requestPermission()
  } catch {
    return permissaoDeNotificacao()
  }
}

/** Mostra a notificação se a permissão estiver dada. Devolve se mostrou. */
export function notificar(titulo: string, corpo: string): boolean {
  const Construtor = construtorDeNotificacao()
  if (!Construtor || Construtor.permission !== "granted") return false
  try {
    const n = new Construtor(titulo, { body: corpo, tag: "pendencias" })
    n.onclick = () => {
      window.focus()
      n.close()
    }
    return true
  } catch {
    return false
  }
}

/** Evento do navegador: a Lista gravou um visto e o número do menu e da aba precisa ser recontado (spec 047). */
export const EVENTO_VISTO_GRAVADO = "equaitor:visto-gravado"

/** Avisa o `PendenciasProvider` de que um visto foi gravado no servidor (o visto não passa pelo SSE). */
export function avisarVistoGravado(): void {
  if (typeof window === "undefined") return
  window.dispatchEvent(new Event(EVENTO_VISTO_GRAVADO))
}
