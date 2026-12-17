import { act, render, screen, waitFor } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { afterEach, beforeEach, describe, expect, it, vi, type Mock } from "vitest"

import type { EventoPainel } from "@/lib/api"
import { avisarVistoGravado, CHAVE_AVISOS_SILENCIADOS } from "@/lib/avisos"

import { PendenciasProvider, usePendencias } from "./pendencias-provider"

const sessao = vi.hoisted(() => ({ lojaId: "loja-1", admin: false }))
vi.mock("@/lib/sessao", () => ({ useSessao: () => sessao }))

const api = vi.hoisted(() => ({ GET: vi.fn() }))
vi.mock("@/lib/api", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/lib/api")>()),
  api: { GET: api.GET },
}))

const rota = vi.hoisted(() => ({ atual: "/hoje" }))
vi.mock("next/navigation", () => ({ usePathname: () => rota.atual }))

const A = "11111111-1111-1111-1111-111111111111"
const B = "22222222-2222-2222-2222-222222222222"

function resposta(...leads: string[]) {
  return { data: { total: leads.length, leads } }
}

const em = "2026-12-16T10:00:00Z"
const mensagemDoCliente = (lead: string): EventoPainel => ({
  evento: "MensagemNova",
  lead_id: lead,
  conversa_id: "c",
  autor: "cliente",
  direcao: "entrada",
  tipo: "texto",
  texto: "oi",
  midia_url: null,
  em,
})
const mensagemDaIa = (lead: string): EventoPainel => ({ ...mensagemDoCliente(lead), autor: "ia", direcao: "saida" }) as EventoPainel
const donoMudou = (lead: string): EventoPainel => ({
  evento: "DonoMudou",
  lead_id: lead,
  dono: "vendedor",
  vendedor_id: "v1",
  em,
})

let emitir: (e: EventoPainel) => void
let falhar: () => void
let fechou: Mock<() => void>
const assinar = vi.fn((_loja: string, aoEvento: (e: EventoPainel) => void, opcoes?: { onErro?: (e: Event) => void }) => {
  emitir = aoEvento
  falhar = () => opcoes?.onErro?.(new Event("error"))
  return fechou
})

let bipes: number
let notificacoes: string[]

function Consumidor() {
  const p = usePendencias()
  return (
    <div>
      <span data-testid="total">{p.total}</span>
      <span data-testid="silenciado">{String(p.silenciado)}</span>
      <button onClick={p.alternarSilencio}>silenciar</button>
    </div>
  )
}

function montar() {
  return render(
    <PendenciasProvider assinar={assinar}>
      <Consumidor />
    </PendenciasProvider>,
  )
}

const total = () => screen.getByTestId("total").textContent
const esperar = (ms: number) => new Promise((r) => setTimeout(r, ms))
const interagir = () => window.dispatchEvent(new Event("pointerdown"))

beforeEach(() => {
  sessao.lojaId = "loja-1"
  sessao.admin = false
  rota.atual = "/hoje"
  window.history.replaceState(null, "", "/")
  api.GET.mockReset()
  api.GET.mockResolvedValue(resposta())
  assinar.mockClear()
  fechou = vi.fn()
  localStorage.clear()
  document.title = "Hoje · EquAItor"

  bipes = 0
  notificacoes = []
  class Contexto {
    currentTime = 0
    state = "running"
    destination = {}
    resume = vi.fn().mockResolvedValue(undefined)
    createOscillator() {
      bipes++
      return { frequency: { value: 0 }, type: "sine", connect: vi.fn(), start: vi.fn(), stop: vi.fn() }
    }
    createGain() {
      return {
        gain: { setValueAtTime: vi.fn(), exponentialRampToValueAtTime: vi.fn(), linearRampToValueAtTime: vi.fn() },
        connect: vi.fn(),
      }
    }
  }
  vi.stubGlobal("AudioContext", Contexto)
  class Notificacao {
    static permission: NotificationPermission = "granted"
    static requestPermission = vi.fn()
    onclick = null
    constructor(titulo: string, opcoes?: NotificationOptions) {
      notificacoes.push(`${titulo}|${opcoes?.body}`)
    }
    close() {}
  }
  vi.stubGlobal("Notification", Notificacao)
})

afterEach(() => {
  vi.unstubAllGlobals()
})

describe("PendenciasProvider", () => {
  it("lê as pendências da loja e mostra o total", async () => {
    api.GET.mockResolvedValue(resposta(A, B))
    montar()
    await waitFor(() => expect(total()).toBe("2"))
    expect(api.GET).toHaveBeenCalledWith("/lojas/{loja_id}/leads/pendencias", { params: { path: { loja_id: "loja-1" } } })
  })

  it("a aba mostra '(N) título' e volta ao título puro quando zera ou desmonta", async () => {
    api.GET.mockResolvedValue(resposta(A, B))
    const { unmount } = montar()
    await waitFor(() => expect(document.title).toBe("(2) Hoje · EquAItor"))
    unmount()
    expect(document.title).toBe("Hoje · EquAItor")
  })

  it("quando o Next troca o título da página, o número continua na frente", async () => {
    api.GET.mockResolvedValue(resposta(A))
    montar()
    await waitFor(() => expect(document.title).toBe("(1) Hoje · EquAItor"))
    await act(async () => {
      document.title = "Conversas · EquAItor"
      await esperar(10)
    })
    expect(document.title).toBe("(1) Conversas · EquAItor")
  })

  it("admin geral: não consulta nem assina o SSE", async () => {
    sessao.admin = true
    montar()
    await esperar(20)
    expect(api.GET).not.toHaveBeenCalled()
    expect(assinar).not.toHaveBeenCalled()
    expect(total()).toBe("0")
  })

  it("sem loja na sessão: não consulta", async () => {
    sessao.lojaId = ""
    montar()
    await esperar(20)
    expect(api.GET).not.toHaveBeenCalled()
  })

  it("falha na consulta: fica sem número, sem erro na tela", async () => {
    api.GET.mockRejectedValue(new Error("rede"))
    montar()
    await esperar(20)
    expect(total()).toBe("0")
  })

  it("mensagem do cliente: recarrega depois de 300 ms, juntando a rajada numa consulta só", async () => {
    montar()
    await waitFor(() => expect(api.GET).toHaveBeenCalledTimes(1))
    api.GET.mockResolvedValue(resposta(A))
    act(() => {
      emitir(mensagemDoCliente(A))
      emitir(mensagemDoCliente(A))
      emitir(mensagemDoCliente(B))
    })
    await esperar(100)
    expect(api.GET).toHaveBeenCalledTimes(1)
    await waitFor(() => expect(api.GET).toHaveBeenCalledTimes(2), { timeout: 1500 })
    await waitFor(() => expect(total()).toBe("1"))
  })

  it("DonoMudou recarrega; mensagem da IA ou do vendedor não", async () => {
    montar()
    await waitFor(() => expect(api.GET).toHaveBeenCalledTimes(1))
    act(() => emitir(mensagemDaIa(A)))
    await esperar(450)
    expect(api.GET).toHaveBeenCalledTimes(1)
    act(() => emitir(donoMudou(A)))
    await waitFor(() => expect(api.GET).toHaveBeenCalledTimes(2), { timeout: 1500 })
  })

  it("visto gravado pela Lista: recarrega na hora e o número cai sem esperar evento do SSE", async () => {
    // Revisão do PR #489 (2026-12-16): abrir a conversa Nova apagava o selo, mas o menu e a aba ficavam em (1).
    api.GET.mockResolvedValue(resposta(A))
    montar()
    await waitFor(() => expect(total()).toBe("1"))
    api.GET.mockResolvedValue(resposta())
    act(() => avisarVistoGravado())
    await waitFor(() => expect(total()).toBe("0"))
    expect(api.GET).toHaveBeenCalledTimes(2)
  })

  it("visto gravado depois da recarga da mensagem: o número final não conta a conversa aberta", async () => {
    rota.atual = "/conversas"
    window.history.replaceState(null, "", `/conversas?lead=${A}`)
    montar()
    await waitFor(() => expect(api.GET).toHaveBeenCalledTimes(1))
    api.GET.mockResolvedValue(resposta(A))
    act(() => emitir(mensagemDoCliente(A)))
    await waitFor(() => expect(total()).toBe("1"), { timeout: 1500 })
    api.GET.mockResolvedValue(resposta())
    act(() => avisarVistoGravado())
    await waitFor(() => expect(total()).toBe("0"))
    expect(bipes).toBe(0)
  })

  it("fecha o SSE ao desmontar", async () => {
    const { unmount } = montar()
    await waitFor(() => expect(assinar).toHaveBeenCalledWith("loja-1", expect.any(Function), expect.any(Object)))
    unmount()
    expect(fechou).toHaveBeenCalled()
  })
})

describe("PendenciasProvider: som e notificação", () => {
  async function comUmaPendente() {
    api.GET.mockResolvedValue(resposta(A))
    const view = montar()
    await waitFor(() => expect(total()).toBe("1"))
    interagir()
    return view
  }

  async function chegou(evento: EventoPainel, depois: ReturnType<typeof resposta>) {
    api.GET.mockResolvedValue(depois)
    const antes = api.GET.mock.calls.length
    act(() => emitir(evento))
    await waitFor(() => expect(api.GET.mock.calls.length).toBe(antes + 1), { timeout: 1500 })
    await waitFor(() => expect(total()).toBe(String(depois.data.total)))
  }

  it("a carga inicial é em silêncio", async () => {
    api.GET.mockResolvedValue(resposta(A, B))
    montar()
    interagir()
    await waitFor(() => expect(total()).toBe("2"))
    expect(bipes).toBe(0)
    expect(notificacoes).toEqual([])
  })

  it("toca e notifica só no aumento do total", async () => {
    await comUmaPendente()
    await chegou(donoMudou(B), resposta(B, A))
    expect(bipes).toBe(1)
    expect(notificacoes).toHaveLength(1)

    await chegou(donoMudou(B), resposta(A)) // diminuiu: em silêncio
    expect(bipes).toBe(1)
    expect(notificacoes).toHaveLength(1)
  })

  it("mensagem do cliente numa conversa minha que não está aberta: avisa mesmo com o total igual", async () => {
    await comUmaPendente()
    await chegou(mensagemDoCliente(A), resposta(A))
    expect(bipes).toBe(1)
    expect(notificacoes).toHaveLength(1)
  })

  it("mensagem do cliente na conversa que está aberta: não avisa", async () => {
    rota.atual = "/conversas"
    window.history.replaceState(null, "", `/conversas?lead=${A}`)
    await comUmaPendente()
    await chegou(mensagemDoCliente(A), resposta(A))
    expect(bipes).toBe(0)
    expect(notificacoes).toEqual([])
  })

  it("com outra conversa aberta, a mensagem da conversa pendente avisa", async () => {
    rota.atual = "/conversas"
    window.history.replaceState(null, "", `/conversas?lead=${B}`)
    await comUmaPendente()
    await chegou(mensagemDoCliente(A), resposta(A))
    expect(bipes).toBe(1)
  })

  it("o ?lead= de outra tela não conta como conversa aberta", async () => {
    rota.atual = "/kanban"
    window.history.replaceState(null, "", `/kanban?lead=${A}`)
    await comUmaPendente()
    await chegou(mensagemDoCliente(A), resposta(A))
    expect(bipes).toBe(1)
  })

  it("silenciado não toca nem notifica, mas o número continua", async () => {
    localStorage.setItem(CHAVE_AVISOS_SILENCIADOS, "1")
    await comUmaPendente()
    expect(screen.getByTestId("silenciado")).toHaveTextContent("true")
    await chegou(donoMudou(B), resposta(B, A))
    expect(bipes).toBe(0)
    expect(notificacoes).toEqual([])
    expect(document.title).toBe("(2) Hoje · EquAItor")
  })

  it("silenciar fica lembrado no navegador e volta ao desfazer", async () => {
    await comUmaPendente()
    await userEvent.click(screen.getByRole("button", { name: "silenciar" }))
    expect(localStorage.getItem(CHAVE_AVISOS_SILENCIADOS)).toBe("1")
    await userEvent.click(screen.getByRole("button", { name: "silenciar" }))
    expect(localStorage.getItem(CHAVE_AVISOS_SILENCIADOS)).toBeNull()
  })

  it("sem interação ainda: o som não toca e não dá erro (a notificação sai)", async () => {
    api.GET.mockResolvedValue(resposta(A))
    montar()
    await waitFor(() => expect(total()).toBe("1"))
    await chegou(donoMudou(B), resposta(B, A))
    expect(bipes).toBe(0)
    expect(notificacoes).toHaveLength(1)
  })

  it("permissão não dada: toca mas não notifica", async () => {
    ;(globalThis.Notification as unknown as { permission: string }).permission = "default"
    await comUmaPendente()
    await chegou(donoMudou(B), resposta(B, A))
    expect(bipes).toBe(1)
    expect(notificacoes).toEqual([])
  })

  it("ao reconectar o SSE, recarrega em silêncio mesmo com o total maior", async () => {
    await comUmaPendente()
    act(() => falhar())
    await chegou(donoMudou(B), resposta(B, A))
    expect(bipes).toBe(0)
    expect(notificacoes).toEqual([])
    // e volta a avisar nos eventos seguintes
    await chegou(donoMudou("33333333-3333-3333-3333-333333333333"), resposta("33333333-3333-3333-3333-333333333333", B, A))
    expect(bipes).toBe(1)
  })
})
