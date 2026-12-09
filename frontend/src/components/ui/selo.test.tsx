import { render, screen } from "@testing-library/react"
import { describe, expect, it } from "vitest"

import { Selo } from "./selo"

describe("Selo", () => {
  it("mostra o texto e o tom (nunca só a cor)", () => {
    render(<Selo tom="perigo">Falhou</Selo>)
    const selo = screen.getByText("Falhou").closest("[data-slot='selo']")
    expect(selo).not.toBeNull()
    expect(selo).toHaveAttribute("data-tom", "perigo")
  })

  it.each(["sucesso", "aviso", "perigo", "neutro"] as const)("aceita o tom %s", (tom) => {
    render(<Selo tom={tom}>Texto</Selo>)
    expect(screen.getByText("Texto").closest("[data-slot='selo']")).toHaveAttribute("data-tom", tom)
  })
})
