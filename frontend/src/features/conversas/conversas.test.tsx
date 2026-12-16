import { render, screen } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { beforeEach, describe, expect, it, vi } from "vitest"

import { Conversas } from "./conversas"

const mocks = vi.hoisted(() => ({
  replace: vi.fn(),
  params: new URLSearchParams(),
  vendedor: false,
}))

vi.mock("@/lib/sessao", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/lib/sessao")>()),
  useEhVendedor: () => mocks.vendedor,
}))

vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace: mocks.replace }),
  usePathname: () => "/conversas",
  useSearchParams: () => mocks.params,
}))

vi.mock("@/features/kanban/kanban-board", () => ({
  KanbanBoard: () => <div data-testid="quadro" />,
}))
vi.mock("@/features/inbox/inbox-da-pagina", () => ({
  InboxDaPagina: () => <div data-testid="lista" />,
}))

beforeEach(() => {
  mocks.replace.mockReset()
  mocks.params = new URLSearchParams()
  mocks.vendedor = false
})

describe("Conversas", () => {
  it("sem parâmetro mostra o Quadro, com o botão Quadro pressionado", () => {
    render(<Conversas lojaId="loja-1" />)
    expect(screen.getByTestId("quadro")).toBeInTheDocument()
    expect(screen.queryByTestId("lista")).not.toBeInTheDocument()
    expect(screen.getByRole("button", { name: "Quadro" })).toHaveAttribute("aria-pressed", "true")
    expect(screen.getByRole("button", { name: "Lista" })).toHaveAttribute("aria-pressed", "false")
  })

  it("clicar em Lista põe ?visao=lista no endereço", async () => {
    render(<Conversas lojaId="loja-1" />)
    await userEvent.click(screen.getByRole("button", { name: "Lista" }))
    expect(mocks.replace).toHaveBeenCalledWith("/conversas?visao=lista", { scroll: false })
  })

  it("?visao=lista mostra a caixa de entrada", () => {
    mocks.params = new URLSearchParams("visao=lista")
    render(<Conversas lojaId="loja-1" />)
    expect(screen.getByTestId("lista")).toBeInTheDocument()
    expect(screen.queryByTestId("quadro")).not.toBeInTheDocument()
    expect(screen.getByRole("button", { name: "Lista" })).toHaveAttribute("aria-pressed", "true")
  })

  it("?lead=X abre a Lista, mesmo sem ?visao", () => {
    mocks.params = new URLSearchParams("lead=X")
    render(<Conversas lojaId="loja-1" />)
    expect(screen.getByTestId("lista")).toBeInTheDocument()
    expect(screen.getByRole("button", { name: "Lista" })).toHaveAttribute("aria-pressed", "true")
  })

  it("?lead=X abre a Lista mesmo com ?visao=quadro", () => {
    mocks.params = new URLSearchParams("visao=quadro&lead=X")
    render(<Conversas lojaId="loja-1" />)
    expect(screen.getByTestId("lista")).toBeInTheDocument()
  })

  it("voltar ao Quadro a partir de uma conversa troca o endereço para ?visao=quadro", async () => {
    mocks.params = new URLSearchParams("lead=X")
    render(<Conversas lojaId="loja-1" />)
    await userEvent.click(screen.getByRole("button", { name: "Quadro" }))
    expect(mocks.replace).toHaveBeenCalledWith("/conversas?visao=quadro", { scroll: false })
  })

  it("valor desconhecido de ?visao cai no Quadro", () => {
    mocks.params = new URLSearchParams("visao=xyz")
    render(<Conversas lojaId="loja-1" />)
    expect(screen.getByTestId("quadro")).toBeInTheDocument()
  })

  it("o topo tem o botão Testar a IA apontando para o simulador", () => {
    render(<Conversas lojaId="loja-1" />)
    expect(screen.getByRole("link", { name: "Testar a IA" })).toHaveAttribute("href", "/simulador")
  })

  it("o vendedor não vê o botão Testar a IA (o simulador é do gerente)", () => {
    mocks.vendedor = true
    render(<Conversas lojaId="loja-1" />)
    expect(screen.queryByRole("link", { name: "Testar a IA" })).not.toBeInTheDocument()
    expect(screen.getByRole("button", { name: "Quadro" })).toBeInTheDocument()
  })
})
