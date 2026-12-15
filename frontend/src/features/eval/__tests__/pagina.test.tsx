import { render, screen } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { beforeEach, describe, expect, it, vi } from "vitest"

import { detalheItem, detalheRodada, listaRodadas, RODADA_1 } from "../fixtures"
import { PaginaEval } from "../pagina"

const mocks = vi.hoisted(() => ({ GET: vi.fn(), admin: false }))

vi.mock("@/lib/api", async (importOriginal) => {
  const real = await importOriginal<typeof import("@/lib/api")>()
  return { ...real, api: { GET: mocks.GET, PUT: vi.fn(), POST: vi.fn() } }
})

vi.mock("@/lib/sessao", () => ({ useSessao: () => ({ admin: mocks.admin }) }))

beforeEach(() => {
  mocks.GET.mockReset()
  mocks.GET.mockImplementation(async (caminho: string) => {
    if (caminho === "/admin/eval/rodadas") return { data: listaRodadas() }
    if (caminho === "/admin/eval/rodadas/{rodada_id}") return { data: detalheRodada() }
    if (caminho === "/admin/eval/rodadas/{rodada_id}/itens/{item_id}") return { data: detalheItem() }
    return { data: undefined, error: {} }
  })
})

describe("PaginaEval", () => {
  it("login de loja vê 'acesso só para o admin' e a API nem é chamada", () => {
    mocks.admin = false
    render(<PaginaEval />)
    expect(screen.getByText("Acesso só para o admin")).toBeInTheDocument()
    expect(mocks.GET).not.toHaveBeenCalled()
  })

  it("admin navega da lista para a rodada, para o caso e volta", async () => {
    mocks.admin = true
    render(<PaginaEval />)
    expect(screen.getByRole("heading", { level: 1, name: "Eval da IA" })).toBeInTheDocument()
    await userEvent.click(await screen.findByRole("button", { name: /Abrir a rodada de 14\/12\/2026/ }))
    expect(mocks.GET).toHaveBeenCalledWith("/admin/eval/rodadas/{rodada_id}", { params: { path: { rodada_id: RODADA_1 } } })
    await userEvent.click(await screen.findByRole("button", { name: "Abrir o caso Desconto acima do limite" }))
    expect(await screen.findByRole("button", { name: "Voltar à rodada" })).toBeInTheDocument()
    await userEvent.click(screen.getByRole("button", { name: "Voltar à rodada" }))
    await userEvent.click(await screen.findByRole("button", { name: "Voltar às rodadas" }))
    expect(await screen.findByRole("button", { name: "Rodar eval" })).toBeInTheDocument()
  })
})
