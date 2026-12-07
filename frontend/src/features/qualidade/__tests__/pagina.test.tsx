import { render, screen } from "@testing-library/react"
import { beforeEach, describe, expect, it, vi } from "vitest"

import { PaginaQualidade } from "../pagina"

const mocks = vi.hoisted(() => ({ GET: vi.fn(), admin: false }))

vi.mock("@/lib/api", async (importOriginal) => {
  const real = await importOriginal<typeof import("@/lib/api")>()
  return { ...real, api: { GET: mocks.GET, PUT: vi.fn(), DELETE: vi.fn() } }
})

vi.mock("@/lib/sessao", () => ({ useSessao: () => ({ admin: mocks.admin }) }))

beforeEach(() => {
  mocks.GET.mockReset()
  mocks.GET.mockImplementation(() => new Promise(() => undefined))
})

describe("PaginaQualidade", () => {
  it("login de loja vê 'acesso só para o admin' e a API do admin nem é chamada", () => {
    mocks.admin = false
    render(<PaginaQualidade />)
    expect(screen.getByText("Acesso só para o admin")).toBeInTheDocument()
    expect(mocks.GET).not.toHaveBeenCalled()
  })

  it("login de admin vê a tela Qualidade da IA", () => {
    mocks.admin = true
    render(<PaginaQualidade />)
    expect(screen.getByRole("heading", { level: 1, name: "Qualidade da IA" })).toBeInTheDocument()
    expect(screen.queryByText("Acesso só para o admin")).toBeNull()
  })
})
