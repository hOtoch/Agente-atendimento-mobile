import { act, renderHook } from "@testing-library/react"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

import { criarCliente } from "@/lib/api"

import { INTERVALO_QR_MS, LIMITE_QR_MS, useConexaoWhatsapp } from "./use-conexao-whatsapp"

const LOJA = "00000000-0000-4000-8000-00000000de30"
const STATUS = `/lojas/${LOJA}/whatsapp/status`
const CONECTAR = `/lojas/${LOJA}/whatsapp/conectar`
const DESVINCULAR = `/lojas/${LOJA}/whatsapp/desvincular`

type EstadoConexao = "conectado" | "conectando" | "desconectado" | "inexistente"
type Resposta = { status?: number; corpo: unknown }
type Rota = Resposta | (() => Resposta)

function json(corpo: unknown, status = 200) {
  return new Response(JSON.stringify(corpo), { status, headers: { "Content-Type": "application/json" } })
}

/** Cliente com fetch falso; rotas "MÉTODO /caminho" (valor fixo ou função chamada a cada request). */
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
  vi.useFakeTimers({ shouldAdvanceTime: false })
})

afterEach(() => {
  vi.useRealTimers()
})

function montar(rotas: Record<string, Rota>, onMudou?: () => void) {
  const api = apiFalsa(rotas)
  const hook = renderHook(() => useConexaoWhatsapp(api.cliente, LOJA, onMudou))
  return { ...api, ...hook }
}

describe("useConexaoWhatsapp", () => {
  it("ao montar consulta o status; desconectado não gera QR sozinho", async () => {
    const { result, quantas } = montar({ [`GET ${STATUS}`]: status("desconectado") })
    expect(result.current.estado).toBeNull()
    await avancar(0)
    expect(result.current.estado).toBe("desconectado")
    expect(result.current.qr).toBeNull()
    expect(quantas(`POST ${CONECTAR}`)).toBe(0)
  })

  it("com o status conectando, chama conectar sozinho e mostra o QR", async () => {
    const { result, quantas } = montar({
      [`GET ${STATUS}`]: status("conectando"),
      [`POST ${CONECTAR}`]: conexao("conectando", "QR1"),
    })
    await avancar(0)
    expect(quantas(`POST ${CONECTAR}`)).toBe(1)
    expect(result.current.qr).toBe("QR1")
  })

  it("conectado: traz o número e não consulta mais", async () => {
    const { result, quantas } = montar({ [`GET ${STATUS}`]: status("conectado", "5511987654321") })
    await avancar(0)
    expect(result.current.estado).toBe("conectado")
    expect(result.current.numero).toBe("5511987654321")
    await avancar(30_000)
    expect(quantas(`GET ${STATUS}`)).toBe(1)
  })

  it("troca o QR a cada 20 s", async () => {
    let n = 0
    const { result, quantas } = montar({
      [`GET ${STATUS}`]: status("conectando"),
      [`POST ${CONECTAR}`]: () => ({ corpo: { status: "conectando", qr_base64: `QR${++n}` } }),
    })
    await avancar(0)
    expect(result.current.qr).toBe("QR1")
    await avancar(INTERVALO_QR_MS - 1000)
    expect(quantas(`POST ${CONECTAR}`)).toBe(1)
    await avancar(1000)
    expect(quantas(`POST ${CONECTAR}`)).toBe(2)
    expect(result.current.qr).toBe("QR2")
    await avancar(INTERVALO_QR_MS)
    expect(result.current.qr).toBe("QR3")
  })

  it("consulta o status a cada 3 s enquanto acompanha e avisa quando conectar", async () => {
    let atual: Rota = status("conectando")
    const onMudou = vi.fn()
    const { result, quantas } = montar(
      {
        [`GET ${STATUS}`]: () => (typeof atual === "function" ? atual() : atual),
        [`POST ${CONECTAR}`]: conexao("conectando", "QR1"),
      },
      onMudou,
    )
    await avancar(0)
    const base = quantas(`GET ${STATUS}`)
    await avancar(3000)
    expect(quantas(`GET ${STATUS}`)).toBe(base + 1)

    atual = status("conectado", "5511987654321")
    await avancar(3000)
    expect(result.current.estado).toBe("conectado")
    expect(result.current.numero).toBe("5511987654321")
    expect(result.current.qr).toBeNull()
    expect(onMudou).toHaveBeenCalledTimes(1)

    const depois = quantas(`GET ${STATUS}`)
    await avancar(60_000)
    expect(quantas(`GET ${STATUS}`)).toBe(depois)
  })

  it("sem QR ainda (instância recém-criada): tenta de novo no próximo ciclo", async () => {
    let n = 0
    const { result } = montar({
      [`GET ${STATUS}`]: status("conectando"),
      [`POST ${CONECTAR}`]: () => ({ corpo: { status: "conectando", qr_base64: ++n === 1 ? null : "QR2" } }),
    })
    await avancar(0)
    expect(result.current.qr).toBeNull()
    await avancar(3000)
    expect(result.current.qr).toBe("QR2")
  })

  it("para em 120 s e volta com Gerar novo QR", async () => {
    let n = 0
    const { result, quantas } = montar({
      [`GET ${STATUS}`]: status("conectando"),
      [`POST ${CONECTAR}`]: () => ({ corpo: { status: "conectando", qr_base64: `QR${++n}` } }),
    })
    await avancar(0)
    await avancar(LIMITE_QR_MS)
    expect(result.current.qrExpirou).toBe(true)
    expect(result.current.qr).toBeNull()

    const gets = quantas(`GET ${STATUS}`)
    const posts = quantas(`POST ${CONECTAR}`)
    await avancar(60_000)
    expect(quantas(`GET ${STATUS}`)).toBe(gets)
    expect(quantas(`POST ${CONECTAR}`)).toBe(posts)

    await act(async () => {
      await result.current.conectar()
    })
    expect(result.current.qrExpirou).toBe(false)
    expect(result.current.qr).toBe(`QR${posts + 1}`)
    await avancar(INTERVALO_QR_MS)
    expect(quantas(`POST ${CONECTAR}`)).toBe(posts + 2)
  })

  it("o relógio dos 120 s zera a cada Gerar novo QR da pessoa, não nas renovações", async () => {
    const { result } = montar({
      [`GET ${STATUS}`]: status("desconectado"),
      [`POST ${CONECTAR}`]: conexao("conectando", "QR"),
    })
    await avancar(0)
    await act(async () => {
      await result.current.conectar()
    })
    await avancar(LIMITE_QR_MS - 5000)
    expect(result.current.qrExpirou).toBe(false)
    await act(async () => {
      await result.current.conectar()
    })
    await avancar(LIMITE_QR_MS - 5000)
    expect(result.current.qrExpirou).toBe(false)
    await avancar(5000)
    expect(result.current.qrExpirou).toBe(true)
  })

  it("Evolution fora ao abrir: indisponível; conectar de novo recupera", async () => {
    let fora = true
    const { result } = montar({
      [`GET ${STATUS}`]: () => (fora ? { status: 502, corpo: { erros: [] } } : status("desconectado")),
      [`POST ${CONECTAR}`]: () => (fora ? { status: 502, corpo: { erros: [] } } : { corpo: { status: "conectando", qr_base64: "QR" } }),
    })
    await avancar(0)
    expect(result.current.indisponivel).toBe(true)
    fora = false
    await act(async () => {
      await result.current.conectar()
    })
    expect(result.current.indisponivel).toBe(false)
    expect(result.current.qr).toBe("QR")
  })

  it("desvincular chama a rota, volta Desconectado e avisa quem usa o hook", async () => {
    const onMudou = vi.fn()
    const { result, quantas } = montar(
      {
        [`GET ${STATUS}`]: status("conectado", "5511987654321"),
        [`POST ${DESVINCULAR}`]: { corpo: { status: "desconectado", numero: null } },
      },
      onMudou,
    )
    await avancar(0)
    let ok = false
    await act(async () => {
      ok = await result.current.desvincular()
    })
    expect(ok).toBe(true)
    expect(quantas(`POST ${DESVINCULAR}`)).toBe(1)
    expect(result.current.estado).toBe("desconectado")
    expect(result.current.numero).toBeNull()
    expect(onMudou).toHaveBeenCalledTimes(1)
  })

  it("falha ao desvincular devolve false e mantém Conectado", async () => {
    const onMudou = vi.fn()
    const { result } = montar(
      {
        [`GET ${STATUS}`]: status("conectado", "5511987654321"),
        [`POST ${DESVINCULAR}`]: { status: 502, corpo: { erros: [{ caminho: "whatsapp", mensagem: "fora" }] } },
      },
      onMudou,
    )
    await avancar(0)
    let ok = true
    await act(async () => {
      ok = await result.current.desvincular()
    })
    expect(ok).toBe(false)
    expect(result.current.estado).toBe("conectado")
    expect(result.current.numero).toBe("5511987654321")
    expect(onMudou).not.toHaveBeenCalled()
  })

  it("para tudo ao desmontar", async () => {
    const { unmount, quantas } = montar({
      [`GET ${STATUS}`]: status("conectando"),
      [`POST ${CONECTAR}`]: conexao("conectando", "QR"),
    })
    await avancar(0)
    unmount()
    const gets = quantas(`GET ${STATUS}`)
    const posts = quantas(`POST ${CONECTAR}`)
    await avancar(200_000)
    expect(quantas(`GET ${STATUS}`)).toBe(gets)
    expect(quantas(`POST ${CONECTAR}`)).toBe(posts)
  })
})
