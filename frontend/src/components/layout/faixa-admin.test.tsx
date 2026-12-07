import { render, screen } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { beforeEach, describe, expect, it, vi } from "vitest"

import { FaixaAdmin } from "./faixa-admin"

const mocks = vi.hoisted(() => ({
  push: vi.fn(),
  escolher: vi.fn(),
  sessao: { admin: true, lojaId: "loja-a", lojaNome: "Loja A" },
}))

vi.mock("next/navigation", () => ({ useRouter: () => ({ push: mocks.push }) }))
vi.mock("@/lib/sessao", () => ({
  useSessao: () => ({ ...mocks.sessao, escolherLoja: mocks.escolher }),
}))

beforeEach(() => {
  mocks.push.mockReset()
  mocks.escolher.mockReset()
  mocks.sessao = { admin: true, lojaId: "loja-a", lojaNome: "Loja A" }
})

describe("FaixaAdmin", () => {
  it("mostra 'Vendo como admin: Loja A'", () => {
    render(<FaixaAdmin />)
    expect(screen.getByRole("status")).toHaveTextContent("Vendo como admin: Loja A")
  })

  it("'Sair da loja' esquece a escolha e volta para /lojas", async () => {
    render(<FaixaAdmin />)
    await userEvent.click(screen.getByRole("button", { name: "Sair da loja" }))
    expect(mocks.escolher).toHaveBeenCalledWith(null)
    expect(mocks.push).toHaveBeenCalledWith("/lojas")
  })

  it("não aparece para o lojista nem para o admin sem loja", () => {
    mocks.sessao = { admin: false, lojaId: "loja-a", lojaNome: "Loja A" }
    const { container, rerender } = render(<FaixaAdmin />)
    expect(container).toBeEmptyDOMElement()

    mocks.sessao = { admin: true, lojaId: "", lojaNome: "" }
    rerender(<FaixaAdmin />)
    expect(container).toBeEmptyDOMElement()
  })
})
