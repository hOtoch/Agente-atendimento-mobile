import { render, screen } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { describe, expect, it, vi } from "vitest"

import { Expansivel } from "./expansivel"

describe("Expansivel", () => {
  it("fechado esconde o conteúdo e abre quando aberto vira true", () => {
    const { rerender } = render(<Expansivel titulo="Ver detalhes">Conteúdo interno</Expansivel>)
    const detalhes = screen.getByText("Ver detalhes").closest("details")!
    expect(detalhes.open).toBe(false)
    rerender(
      <Expansivel titulo="Ver detalhes" aberto>
        Conteúdo interno
      </Expansivel>,
    )
    expect(detalhes.open).toBe(true)
    expect(screen.getByText("Conteúdo interno")).toBeVisible()
  })

  it("clicar no título avisa aoMudar", async () => {
    const user = userEvent.setup()
    const aoMudar = vi.fn()
    render(
      <Expansivel titulo="Ver detalhes" aberto={false} aoMudar={aoMudar}>
        Conteúdo
      </Expansivel>,
    )
    await user.click(screen.getByText("Ver detalhes"))
    expect(aoMudar).toHaveBeenCalledWith(true)
  })

  it("sem aberto controlado, abre e fecha sozinho", async () => {
    const user = userEvent.setup()
    render(<Expansivel titulo="Mais">Dentro</Expansivel>)
    const detalhes = screen.getByText("Mais").closest("details")!
    await user.click(screen.getByText("Mais"))
    expect(detalhes.open).toBe(true)
    await user.click(screen.getByText("Mais"))
    expect(detalhes.open).toBe(false)
  })
})
