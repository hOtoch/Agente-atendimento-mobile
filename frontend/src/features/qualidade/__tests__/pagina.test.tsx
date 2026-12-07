import { render, screen } from "@testing-library/react"
import { beforeEach, describe, expect, it, vi } from "vitest"

import { PaginaQualidade } from "../pagina"

const mocks = vi.hoisted(() => ({ GET: vi.fn(), equipe: false }))

vi.mock("@/lib/api", async (importOriginal) => {
  const real = await importOriginal<typeof import("@/lib/api")>()
  return { ...real, api: { GET: mocks.GET, PUT: vi.fn(), DELETE: vi.fn() } }
})

vi.mock("@/lib/sessao", () => ({ useSessao: () => ({ equipe: mocks.equipe }) }))

beforeEach(() => {
  mocks.GET.mockReset()
  mocks.GET.mockImplementation(() => new Promise(() => undefined))
})

describe("PaginaQualidade", () => {
  it("login comum vê 'acesso só para a equipe' e a API da equipe nem é chamada", () => {
    mocks.equipe = false
    render(<PaginaQualidade />)
    expect(screen.getByText("Acesso só para a equipe")).toBeInTheDocument()
    expect(mocks.GET).not.toHaveBeenCalled()
  })

  it("login da equipe vê a tela Qualidade da IA", () => {
    mocks.equipe = true
    render(<PaginaQualidade />)
    expect(screen.getByRole("heading", { level: 1, name: "Qualidade da IA" })).toBeInTheDocument()
    expect(screen.queryByText("Acesso só para a equipe")).toBeNull()
  })
})
