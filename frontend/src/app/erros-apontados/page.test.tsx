import { render, screen } from "@testing-library/react"
import { describe, expect, it, vi } from "vitest"

import Page from "./page"

vi.mock("@/lib/sessao", () => ({ useSessao: () => ({ lojaId: "loja-1" }) }))
vi.mock("@/features/apontamentos/erros-apontados", () => ({
  ErrosApontados: ({ lojaId }: { lojaId: string }) => <p>Lista da loja {lojaId}</p>,
}))

describe("/erros-apontados", () => {
  it("mostra a lista da loja da sessão", () => {
    render(<Page />)
    expect(screen.getByText("Lista da loja loja-1")).toBeInTheDocument()
  })

  it("o título da rota é 'Erros apontados'", async () => {
    const { metadata } = await import("./layout")
    expect(metadata.title).toBe("Erros apontados")
  })
})
