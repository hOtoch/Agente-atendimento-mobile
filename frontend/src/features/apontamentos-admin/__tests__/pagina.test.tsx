import { render, screen } from "@testing-library/react"
import { beforeEach, describe, expect, it, vi } from "vitest"

import { PaginaApontamentos } from "../pagina"

const mocks = vi.hoisted(() => ({ GET: vi.fn(), admin: false }))

vi.mock("@/lib/api", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/lib/api")>()),
  api: { GET: mocks.GET },
}))
vi.mock("@/lib/sessao", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/lib/sessao")>()),
  useSessao: () => ({ admin: mocks.admin }),
}))

beforeEach(() => {
  mocks.GET.mockReset()
  mocks.GET.mockImplementation(async (caminho: string) =>
    caminho === "/admin/lojas" ? { data: [] } : { data: { itens: [], pagina: 1, por_pagina: 20, total: 0 } },
  )
})

describe("PaginaApontamentos", () => {
  it("login de loja não vê a página e a API nem é chamada", () => {
    mocks.admin = false
    render(<PaginaApontamentos />)
    expect(screen.getByText("Acesso só para o admin")).toBeInTheDocument()
    expect(mocks.GET).not.toHaveBeenCalled()
  })

  it("admin vê a fila", async () => {
    mocks.admin = true
    render(<PaginaApontamentos />)
    expect(await screen.findByRole("heading", { name: "Erros apontados" })).toBeInTheDocument()
    expect(mocks.GET).toHaveBeenCalled()
  })
})
