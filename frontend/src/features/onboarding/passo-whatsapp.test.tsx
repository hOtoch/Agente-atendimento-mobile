import { act, render, screen } from "@testing-library/react"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

import { criarCliente } from "@/lib/api"

import { PassoWhatsapp } from "./passo-whatsapp"

// Os casos da conexão (QR, renovação, número, desvincular) estão em features/whatsapp/conexao-whatsapp.test.tsx.

const LOJA = "00000000-0000-4000-8000-00000000de30"

function json(corpo: unknown, status = 200) {
  return new Response(JSON.stringify(corpo), { status, headers: { "Content-Type": "application/json" } })
}

beforeEach(() => {
  vi.useFakeTimers({ shouldAdvanceTime: false })
})

afterEach(() => {
  vi.useRealTimers()
})

describe("PassoWhatsapp", () => {
  it("é só o texto de introdução e a conexão do WhatsApp", async () => {
    const fetchFalso = vi.fn(async (req: Request) =>
      new URL(req.url).pathname === `/lojas/${LOJA}/whatsapp/status`
        ? json({ status: "conectado", numero: "5511987654321" })
        : json({ erros: [] }, 404),
    )
    render(<PassoWhatsapp cliente={criarCliente("http://api.local", fetchFalso)} lojaId={LOJA} />)
    await act(async () => {
      await vi.advanceTimersByTimeAsync(0)
    })
    expect(screen.getByText("Leia o QR Code com o celular da loja.")).toBeInTheDocument()
    expect(screen.getByRole("group", { name: "Situação da conexão" })).toBeInTheDocument()
    expect(screen.getByText("Conectado: (11) 98765-4321")).toBeInTheDocument()
  })

  it("o gerente e o admin geral veem o mesmo botão Conectar (sem modo só leitura)", async () => {
    const fetchFalso = vi.fn(async () => json({ status: "desconectado", numero: null }))
    render(<PassoWhatsapp cliente={criarCliente("http://api.local", fetchFalso)} lojaId={LOJA} />)
    await act(async () => {
      await vi.advanceTimersByTimeAsync(0)
    })
    expect(screen.getByRole("button", { name: "Conectar" })).toBeEnabled()
    expect(screen.queryByText(/só leitura/i)).not.toBeInTheDocument()
  })
})
