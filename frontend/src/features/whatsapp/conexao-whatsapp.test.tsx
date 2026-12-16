import { act, fireEvent, render, screen, within } from "@testing-library/react"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

import { criarCliente } from "@/lib/api"

import { ConexaoWhatsapp } from "./conexao-whatsapp"

// O componente não depende da sessão: o admin geral também conecta e desvincula (caso de 2026-12-16).
const sessao = vi.hoisted(() => ({ admin: false }))
vi.mock("@/lib/sessao", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/lib/sessao")>()),
  usePodeAgir: () => !sessao.admin,
}))

const LOJA = "00000000-0000-4000-8000-00000000de30"
const STATUS = `/lojas/${LOJA}/whatsapp/status`
const CONECTAR = `/lojas/${LOJA}/whatsapp/conectar`
const DESVINCULAR = `/lojas/${LOJA}/whatsapp/desvincular`
const PNG = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg=="

type EstadoConexao = "conectado" | "conectando" | "desconectado" | "inexistente"
type Resposta = { status?: number; corpo: unknown }
type Rota = Resposta | (() => Resposta)

function json(corpo: unknown, status = 200) {
  return new Response(JSON.stringify(corpo), { status, headers: { "Content-Type": "application/json" } })
}

function apiFalsa(rotas: Record<string, Rota>) {
  const chamadas: string[] = []
  const fetchFalso = vi.fn(async (req: Request) => {
    const chave = `${req.method} ${new URL(req.url).pathname}`
    chamadas.push(chave)
    const rota = rotas[chave]
    if (!rota) return json({ erros: [{ caminho: "rota", mensagem: `sem rota ${chave}` }] }, 404)
    const r = typeof rota === "function" ? rota() : rota
    return json(r.corpo, r.status ?? 200)
  })
  const quantas = (chave: string) => chamadas.filter((c) => c === chave).length
  return { cliente: criarCliente("http://api.local", fetchFalso), quantas }
}

const status = (s: EstadoConexao, numero: string | null = null): Resposta => ({ corpo: { status: s, numero } })
const conexao = (s: EstadoConexao, qr: string | null): Resposta => ({ corpo: { status: s, qr_base64: qr } })

async function avancar(ms: number) {
  await act(async () => {
    await vi.advanceTimersByTimeAsync(ms)
  })
}

beforeEach(() => {
  sessao.admin = false
  vi.useFakeTimers({ shouldAdvanceTime: false })
})

afterEach(() => {
  vi.useRealTimers()
})

function preparar(rotas: Record<string, Rota>, onMudou?: () => void) {
  const api = apiFalsa(rotas)
  // fireEvent: o `asyncWrapper` do user-event/RTL trava com os timers falsos do vitest
  const user = { click: async (el: HTMLElement) => void fireEvent.click(el) }
  const tela = render(<ConexaoWhatsapp cliente={api.cliente} lojaId={LOJA} onMudou={onMudou} />)
  return { ...api, user, ...tela }
}

describe("ConexaoWhatsapp: sessão", () => {
  it("admin geral vê o botão Conectar e o QR (caso de 2026-12-16: o Conectar sumia para ele)", async () => {
    sessao.admin = true
    const { user, quantas } = preparar({
      [`GET ${STATUS}`]: status("desconectado"),
      [`POST ${CONECTAR}`]: conexao("conectando", PNG),
    })
    await avancar(0)
    await user.click(screen.getByRole("button", { name: "Conectar" }))
    await avancar(0)
    expect(screen.getByRole("img", { name: /qr code/i })).toBeInTheDocument()
    expect(quantas(`POST ${CONECTAR}`)).toBe(1)
    expect(screen.queryByText(/só leitura/i)).not.toBeInTheDocument()
  })
})

describe("ConexaoWhatsapp", () => {
  it("a situação e a conexão ficam em cartões", async () => {
    preparar({ [`GET ${STATUS}`]: status("desconectado") })
    await avancar(0)
    expect(screen.getByRole("group", { name: "Situação da conexão" })).toBeInTheDocument()
    expect(screen.getByRole("group", { name: "Conectar o WhatsApp da loja" })).toBeInTheDocument()
  })

  it("desconectado: mostra o estado e oferece Conectar", async () => {
    preparar({ [`GET ${STATUS}`]: status("desconectado") })
    await avancar(0)
    expect(screen.getByText("Desconectado")).toBeInTheDocument()
    expect(screen.getByRole("button", { name: "Conectar" })).toBeEnabled()
    expect(screen.queryByRole("img")).not.toBeInTheDocument()
  })

  it("com a conexão em conectando, mostra o QR sem clicar", async () => {
    const { quantas, user } = preparar({
      [`GET ${STATUS}`]: status("conectando"),
      [`POST ${CONECTAR}`]: conexao("conectando", `data:image/png;base64,${PNG}`),
    })
    await avancar(0)
    expect(quantas(`POST ${CONECTAR}`)).toBe(1)
    expect(screen.getByRole("img", { name: /qr code/i })).toHaveAttribute("src", `data:image/png;base64,${PNG}`)
    expect(screen.getByText("Conectando")).toBeInTheDocument()
    await user.click(screen.getByRole("button", { name: "Ajuda: Conectar o WhatsApp da loja" }))
    expect(screen.getByText("O QR Code se renova sozinho a cada 20 segundos.")).toBeInTheDocument()
    expect(screen.getByText(/aparelhos conectados/i)).toBeInTheDocument()
    expect(screen.queryByRole("button", { name: "Conectar" })).not.toBeInTheDocument()
  })

  it("acrescenta o prefixo data: quando o base64 vem cru", async () => {
    preparar({ [`GET ${STATUS}`]: status("conectando"), [`POST ${CONECTAR}`]: conexao("conectando", PNG) })
    await avancar(0)
    expect(screen.getByRole("img", { name: /qr code/i })).toHaveAttribute("src", `data:image/png;base64,${PNG}`)
  })

  it("o QR é grande (size-64)", async () => {
    preparar({ [`GET ${STATUS}`]: status("conectando"), [`POST ${CONECTAR}`]: conexao("conectando", PNG) })
    await avancar(0)
    expect(screen.getByRole("img", { name: /qr code/i })).toHaveClass("size-64")
  })

  it("sem QR ainda: avisa que está gerando e mostra quando chega", async () => {
    let n = 0
    preparar({
      [`GET ${STATUS}`]: status("conectando"),
      [`POST ${CONECTAR}`]: () => ({ corpo: { status: "conectando", qr_base64: ++n === 1 ? null : PNG } }),
    })
    await avancar(0)
    expect(screen.queryByRole("img")).not.toBeInTheDocument()
    expect(screen.getByText(/gerando o qr code/i)).toBeInTheDocument()
    await avancar(3000)
    expect(screen.getByRole("img", { name: /qr code/i })).toBeInTheDocument()
  })

  it("renova o QR e mostra o novo depois de 20 s", async () => {
    let n = 0
    preparar({
      [`GET ${STATUS}`]: status("conectando"),
      [`POST ${CONECTAR}`]: () => ({ corpo: { status: "conectando", qr_base64: n++ === 0 ? "AAAA" : "BBBB" } }),
    })
    await avancar(0)
    expect(screen.getByRole("img", { name: /qr code/i })).toHaveAttribute("src", "data:image/png;base64,AAAA")
    await avancar(20_000)
    expect(screen.getByRole("img", { name: /qr code/i })).toHaveAttribute("src", "data:image/png;base64,BBBB")
  })

  it("passados 120 s: mostra 'O QR Code expirou.' e Gerar novo QR; clicar volta ao QR", async () => {
    const { user } = preparar({
      [`GET ${STATUS}`]: status("conectando"),
      [`POST ${CONECTAR}`]: conexao("conectando", PNG),
    })
    await avancar(0)
    await avancar(120_000)
    expect(screen.queryByRole("img")).not.toBeInTheDocument()
    expect(screen.getByText("O QR Code expirou.")).toBeInTheDocument()

    await user.click(screen.getByRole("button", { name: "Gerar novo QR" }))
    await avancar(0)
    expect(screen.getByRole("img", { name: /qr code/i })).toBeInTheDocument()
    expect(screen.queryByText("O QR Code expirou.")).not.toBeInTheDocument()
  })

  it("quando o status vira conectado, mostra o número formatado e avisa onMudou", async () => {
    let atual: Rota = status("conectando")
    const onMudou = vi.fn()
    preparar(
      {
        [`GET ${STATUS}`]: () => (typeof atual === "function" ? atual() : atual),
        [`POST ${CONECTAR}`]: conexao("conectando", PNG),
      },
      onMudou,
    )
    await avancar(0)
    atual = status("conectado", "5511987654321")
    await avancar(3000)
    expect(screen.getByText("Conectado: (11) 98765-4321")).toBeInTheDocument()
    expect(screen.queryByRole("img")).not.toBeInTheDocument()
    expect(onMudou).toHaveBeenCalledTimes(1)
  })

  it("conectado: mostra Conectado: (11) 98765-4321 e o botão Desvincular", async () => {
    preparar({ [`GET ${STATUS}`]: status("conectado", "5511987654321") })
    await avancar(0)
    expect(screen.getByText("Conectado")).toBeInTheDocument()
    expect(screen.getByText("Conectado: (11) 98765-4321")).toBeInTheDocument()
    expect(screen.getByRole("button", { name: "Desvincular" })).toBeInTheDocument()
    expect(screen.queryByRole("button", { name: "Conectar" })).not.toBeInTheDocument()
  })

  it("conectado sem número: só 'WhatsApp conectado'", async () => {
    preparar({ [`GET ${STATUS}`]: status("conectado") })
    await avancar(0)
    expect(screen.getByText(/whatsapp conectado/i)).toBeInTheDocument()
    expect(screen.getByRole("button", { name: "Desvincular" })).toBeInTheDocument()
  })

  it("desvincula ao confirmar: chama a rota, volta Desconectado com o botão Conectar", async () => {
    const onMudou = vi.fn()
    const { user, quantas } = preparar(
      {
        [`GET ${STATUS}`]: status("conectado", "5511987654321"),
        [`POST ${DESVINCULAR}`]: { corpo: { status: "desconectado", numero: null } },
      },
      onMudou,
    )
    await avancar(0)
    await user.click(screen.getByRole("button", { name: "Desvincular" }))
    const dialogo = screen.getByRole("dialog", { name: "Desvincular o WhatsApp?" })
    expect(dialogo).toHaveTextContent("(11) 98765-4321")
    expect(dialogo).toHaveTextContent("A loja para de receber as conversas do WhatsApp até conectar de novo.")
    expect(quantas(`POST ${DESVINCULAR}`)).toBe(0)

    await user.click(within(dialogo).getByRole("button", { name: "Desvincular" }))
    await avancar(0)
    expect(quantas(`POST ${DESVINCULAR}`)).toBe(1)
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument()
    expect(screen.getByText("Desconectado")).toBeInTheDocument()
    expect(screen.getByRole("button", { name: "Conectar" })).toBeInTheDocument()
    expect(onMudou).toHaveBeenCalledTimes(1)
  })

  it("cancelar não desvincula", async () => {
    const { user, quantas } = preparar({
      [`GET ${STATUS}`]: status("conectado", "5511987654321"),
      [`POST ${DESVINCULAR}`]: { corpo: { status: "desconectado", numero: null } },
    })
    await avancar(0)
    await user.click(screen.getByRole("button", { name: "Desvincular" }))
    await user.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Cancelar" }))
    await avancar(0)
    expect(quantas(`POST ${DESVINCULAR}`)).toBe(0)
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument()
    expect(screen.getByText("Conectado: (11) 98765-4321")).toBeInTheDocument()
  })

  it("falha ao desvincular mostra o erro no diálogo e a tela continua Conectado", async () => {
    const { user } = preparar({
      [`GET ${STATUS}`]: status("conectado", "5511987654321"),
      [`POST ${DESVINCULAR}`]: { status: 502, corpo: { erros: [{ caminho: "whatsapp", mensagem: "Evolution fora." }] } },
    })
    await avancar(0)
    await user.click(screen.getByRole("button", { name: "Desvincular" }))
    const dialogo = screen.getByRole("dialog")
    await user.click(within(dialogo).getByRole("button", { name: "Desvincular" }))
    await avancar(0)
    expect(within(screen.getByRole("dialog")).getByRole("alert")).toBeInTheDocument()
    expect(screen.getByText("Conectado: (11) 98765-4321")).toBeInTheDocument()
    expect(screen.queryByText("Desconectado")).not.toBeInTheDocument()
  })

  it("Evolution fora (502): mostra o aviso e permite tentar de novo", async () => {
    let falhar = true
    const { user } = preparar({
      [`GET ${STATUS}`]: status("desconectado"),
      [`POST ${CONECTAR}`]: () =>
        falhar
          ? { status: 502, corpo: { erros: [{ caminho: "whatsapp", mensagem: "Evolution fora." }] } }
          : { corpo: { status: "conectando", qr_base64: PNG } },
    })
    await avancar(0)
    await user.click(screen.getByRole("button", { name: "Conectar" }))
    await avancar(0)
    expect(screen.getByRole("alert")).toHaveTextContent(/evolution indisponível/i)

    falhar = false
    await user.click(screen.getByRole("button", { name: /tentar de novo/i }))
    await avancar(0)
    expect(screen.queryByRole("alert")).not.toBeInTheDocument()
    expect(screen.getByRole("img", { name: /qr code/i })).toBeInTheDocument()
  })

  it("rede caída ao abrir também vira Evolution indisponível", async () => {
    const fetchQuebrado = vi.fn(async () => {
      throw new TypeError("fetch failed")
    })
    render(<ConexaoWhatsapp cliente={criarCliente("http://api.local", fetchQuebrado)} lojaId={LOJA} />)
    await avancar(0)
    expect(screen.getByRole("alert")).toHaveTextContent(/evolution indisponível/i)
  })
})
