import { render, screen } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { beforeEach, describe, expect, it, vi } from "vitest"

import { SeletorLoja } from "./seletor-loja"

const LOJAS = [
  { id: "loja-a", nome: "Loja A", email_dono: "a@a.com", situacao: "liberado", enviado_em: null, perfil_em_analise: false },
  { id: "loja-b", nome: "Loja B", email_dono: "b@b.com", situacao: "suspenso", enviado_em: null, perfil_em_analise: false },
]

const mocks = vi.hoisted(() => ({
  escolher: vi.fn(),
  sessao: { admin: true, lojaId: "", lojasDoAdmin: [] as unknown[] },
}))

vi.mock("@/lib/sessao", () => ({
  useSessao: () => ({ ...mocks.sessao, escolherLoja: mocks.escolher }),
}))

beforeEach(() => {
  mocks.escolher.mockReset()
  mocks.sessao = { admin: true, lojaId: "", lojasDoAdmin: LOJAS }
})

describe("SeletorLoja", () => {
  it("lista as lojas do admin e escolhe uma", async () => {
    render(<SeletorLoja />)
    await userEvent.click(screen.getByRole("combobox", { name: "Loja" }))
    // o popover do Select abre de forma assíncrona: espera as opções (no CI o getByRole falhava às vezes)
    expect(await screen.findByRole("option", { name: "Loja A" })).toBeInTheDocument()
    await userEvent.click(await screen.findByRole("option", { name: "Loja B" }))
    expect(mocks.escolher).toHaveBeenCalledWith("loja-b")
  })

  it("mostra a loja escolhida", () => {
    mocks.sessao = { admin: true, lojaId: "loja-a", lojasDoAdmin: LOJAS }
    render(<SeletorLoja />)
    expect(screen.getByRole("combobox", { name: "Loja" })).toHaveTextContent("Loja A")
  })

  it("sem loja escolhida mostra o convite", () => {
    render(<SeletorLoja />)
    expect(screen.getByRole("combobox", { name: "Loja" })).toHaveTextContent("Escolher loja")
  })

  it("não aparece para o lojista", () => {
    mocks.sessao = { admin: false, lojaId: "loja-a", lojasDoAdmin: [] }
    const { container } = render(<SeletorLoja />)
    expect(container).toBeEmptyDOMElement()
  })
})
