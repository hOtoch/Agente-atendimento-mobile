import { render, screen } from "@testing-library/react"
import { describe, expect, it } from "vitest"

import { Progresso } from "./progresso"

describe("Progresso", () => {
  it("3 de 10 expõe os valores e o texto", () => {
    render(<Progresso atual={3} total={10} rotulo="Andamento do cadastro" />)
    const barra = screen.getByRole("progressbar", { name: "Andamento do cadastro" })
    expect(barra).toHaveAttribute("aria-valuenow", "3")
    expect(barra).toHaveAttribute("aria-valuemin", "0")
    expect(barra).toHaveAttribute("aria-valuemax", "10")
    expect(barra).toHaveAttribute("aria-valuetext", "3 de 10")
    expect(screen.getByText("3 de 10")).toBeInTheDocument()
  })

  it("limita o valor ao intervalo 0..total", () => {
    render(<Progresso atual={15} total={10} />)
    expect(screen.getByRole("progressbar")).toHaveAttribute("aria-valuenow", "10")
  })
})
