"use client"

import { usePathname } from "next/navigation"
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  useSyncExternalStore,
  type ReactNode,
} from "react"

import { api, assinarEventosLoja, type EventoPainel } from "@/lib/api"
import {
  criarBipe,
  decidirAviso,
  EVENTO_VISTO_GRAVADO,
  gravarSilenciado,
  lerSilenciado,
  notificar,
  pedirPermissao,
  permissaoDeNotificacao,
  semContadorNoTitulo,
  tituloComPendencias,
  type PermissaoDeNotificacao,
} from "@/lib/avisos"
import { useSessao } from "@/lib/sessao"

/** Espera para juntar uma rajada de eventos numa consulta só (spec 047). */
const ESPERA_MS = 300

const EVENTO_AVISOS = "equaitor:avisos-mudaram"

export type Pendencias = {
  /** Há provedor ativo (login de loja com loja escolhida); o admin geral nunca tem. */
  disponivel: boolean
  /** Conversas que precisam do login (mesmo número do bloco "Precisa de você"). */
  total: number
  leads: readonly string[]
  silenciado: boolean
  alternarSilencio: () => void
  permissao: PermissaoDeNotificacao
  /** Pede a permissão de notificação ao navegador (chamar a partir de um clique). */
  ativarAvisos: () => Promise<void>
}

const SEM_PROVEDOR: Pendencias = {
  disponivel: false,
  total: 0,
  leads: [],
  silenciado: false,
  alternarSilencio: () => {},
  permissao: "indisponivel",
  ativarAvisos: async () => {},
}

const Contexto = createContext<Pendencias>(SEM_PROVEDOR)

export function usePendencias(): Pendencias {
  return useContext(Contexto)
}

function assinarAvisos(aviso: () => void): () => void {
  window.addEventListener(EVENTO_AVISOS, aviso)
  window.addEventListener("storage", aviso)
  return () => {
    window.removeEventListener(EVENTO_AVISOS, aviso)
    window.removeEventListener("storage", aviso)
  }
}

type Assinar = typeof assinarEventosLoja

/**
 * Mantém, para qualquer tela, o número de conversas que precisam do login: lê `GET .../leads/pendencias`, recarrega
 * no SSE (`DonoMudou` e mensagem do cliente, com 300 ms de espera), põe o "(N)" no título da aba e dá o som e a
 * notificação. Não roda para o admin geral. `assinar` só existe para os testes.
 */
export function PendenciasProvider({
  children,
  assinar = assinarEventosLoja,
}: {
  children: ReactNode
  assinar?: Assinar
}) {
  const { lojaId, admin } = useSessao()
  const pathname = usePathname()
  const ativo = !admin && lojaId !== ""

  const [estado, setEstado] = useState<{ total: number; leads: readonly string[] }>({ total: 0, leads: [] })
  const silenciado = useSyncExternalStore(assinarAvisos, lerSilenciado, () => false)
  const permissao = useSyncExternalStore(assinarAvisos, permissaoDeNotificacao, () => "indisponivel" as const)

  const silenciadoRef = useRef(silenciado)
  const pathnameRef = useRef(pathname)
  useEffect(() => {
    silenciadoRef.current = silenciado
    pathnameRef.current = pathname
  })

  // Consulta, SSE e avisos.
  useEffect(() => {
    if (!ativo) return
    const bipe = criarBipe()
    const pararDeObservar = bipe.observar()
    let anteriores: readonly string[] | null = null
    let sequencia = 0
    let temporizador: ReturnType<typeof setTimeout> | null = null
    let offline = false
    let voltou = false
    let mensagensDeClientes = new Set<string>()

    function leadAberto(): string | null {
      if (!pathnameRef.current.startsWith("/conversas")) return null
      return new URLSearchParams(window.location.search).get("lead")
    }

    async function recarregar() {
      const minha = ++sequencia
      try {
        const { data } = await api.GET("/lojas/{loja_id}/leads/pendencias", { params: { path: { loja_id: lojaId } } })
        if (!data || minha !== sequencia) return
        const atuais = data.leads ?? []
        const mensagens = mensagensDeClientes
        mensagensDeClientes = new Set()
        const silencioso = anteriores === null || voltou
        voltou = false
        const { avisar, novas } = decidirAviso({
          anteriores: anteriores ?? [],
          atuais,
          mensagensDeClientes: mensagens,
          leadAberto: leadAberto(),
        })
        anteriores = atuais
        setEstado({ total: data.total ?? atuais.length, leads: atuais })
        if (silencioso || !avisar || silenciadoRef.current) return
        bipe.tocar()
        notificar(
          "EquAItor",
          novas === 0 ? "Seu cliente respondeu." : novas === 1 ? "Você tem uma conversa nova." : `Você tem ${novas} conversas novas.`,
        )
      } catch {
        // sem número até a próxima tentativa; nenhum erro na tela
      }
    }

    function agendar() {
      if (temporizador) clearTimeout(temporizador)
      temporizador = setTimeout(() => {
        temporizador = null
        void recarregar()
      }, ESPERA_MS)
    }

    function aoEvento(evento: EventoPainel) {
      if (offline) {
        offline = false
        voltou = true
        agendar()
      }
      if (evento.evento === "DonoMudou") {
        agendar()
      } else if (evento.evento === "MensagemNova" && evento.autor === "cliente") {
        mensagensDeClientes.add(evento.lead_id)
        agendar()
      }
    }

    // O visto da Lista não passa pelo SSE: recontar na hora, sem esperar a rajada.
    function aoVisto() {
      if (temporizador) {
        clearTimeout(temporizador)
        temporizador = null
      }
      void recarregar()
    }

    void recarregar()
    window.addEventListener(EVENTO_VISTO_GRAVADO, aoVisto)
    const fechar = assinar(lojaId, aoEvento, {
      onErro: () => {
        offline = true
      },
    })

    return () => {
      sequencia++
      if (temporizador) clearTimeout(temporizador)
      window.removeEventListener(EVENTO_VISTO_GRAVADO, aoVisto)
      pararDeObservar()
      fechar()
    }
  }, [ativo, lojaId, assinar])

  const total = ativo ? estado.total : 0

  // Título da aba: o Next troca o título a cada rota, então o número é reaplicado quando ele muda.
  useEffect(() => {
    if (!ativo) return
    const aplicar = () => {
      const novo = tituloComPendencias(document.title, total)
      if (document.title !== novo) document.title = novo
    }
    aplicar()
    const observador = new MutationObserver(aplicar)
    observador.observe(document.head, { childList: true, subtree: true, characterData: true })
    return () => {
      observador.disconnect()
      document.title = semContadorNoTitulo(document.title)
    }
  }, [ativo, total])

  const alternarSilencio = useCallback(() => {
    gravarSilenciado(!lerSilenciado())
    window.dispatchEvent(new Event(EVENTO_AVISOS))
  }, [])

  const ativarAvisos = useCallback(async () => {
    await pedirPermissao()
    window.dispatchEvent(new Event(EVENTO_AVISOS))
  }, [])

  const valor = useMemo<Pendencias>(
    () => ({
      disponivel: ativo,
      total,
      leads: ativo ? estado.leads : [],
      silenciado,
      alternarSilencio,
      permissao,
      ativarAvisos,
    }),
    [ativo, total, estado.leads, silenciado, alternarSilencio, permissao, ativarAvisos],
  )

  return <Contexto.Provider value={valor}>{children}</Contexto.Provider>
}
