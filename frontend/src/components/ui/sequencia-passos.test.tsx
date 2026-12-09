import { render, screen, within } from "@testing-library/react"
import { describe, expect, it } from "vitest"

import { SequenciaPassos } from "./sequencia-passos"

describe("SequenciaPassos", () => {
  it("é uma lista ordenada com os passos numerados", () => {
    render(<SequenciaPassos rotulo="Etapas do follow-up" passos={["1 dia", "3 dias", "7 dias"]} />)
    const lista = screen.getByRole("list", { name: "Etapas do follow-up" })
    expect(lista.tagName).toBe("OL")
    const itens = within(lista).getAllByRole("listitem")
    expect(itens).toHaveLength(3)
    expect(itens[0]).toHaveTextContent("1")
    expect(itens[0]).toHaveTextContent("1 dia")
    expect(itens[2]).toHaveTextContent("3")
    expect(itens[2]).toHaveTextContent("7 dias")
  })

  it("apagada marca o estado", () => {
    const { rerender } = render(<SequenciaPassos rotulo="Etapas" passos={["A"]} />)
    expect(screen.getByRole("list")).toHaveAttribute("data-apagada", "false")
    rerender(<SequenciaPassos rotulo="Etapas" passos={["A"]} apagada />)
    expect(screen.getByRole("list")).toHaveAttribute("data-apagada", "true")
  })
})
