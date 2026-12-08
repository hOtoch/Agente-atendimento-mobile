import { render, screen } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { describe, expect, it } from "vitest"

import { AjudaCampo } from "./ajuda-campo"

describe("AjudaCampo", () => {
  it("começa fechada e abre e fecha pelo botão ?", async () => {
    const user = userEvent.setup()
    render(<AjudaCampo rotulo="Parcelas sem juros">Texto da ajuda. Com mais de uma frase.</AjudaCampo>)
    const botao = screen.getByRole("button", { name: "Ajuda: Parcelas sem juros" })
    expect(botao).toHaveAttribute("aria-expanded", "false")
    expect(screen.queryByText(/Texto da ajuda/)).not.toBeInTheDocument()

    await user.click(botao)
    expect(botao).toHaveAttribute("aria-expanded", "true")
    expect(screen.getByText(/Texto da ajuda/)).toBeVisible()

    await user.click(botao)
    expect(botao).toHaveAttribute("aria-expanded", "false")
    expect(screen.queryByText(/Texto da ajuda/)).not.toBeInTheDocument()
  })

  it("aria-controls aponta para o texto aberto", async () => {
    const user = userEvent.setup()
    render(<AjudaCampo rotulo="Prazo">Explicação.</AjudaCampo>)
    const botao = screen.getByRole("button", { name: "Ajuda: Prazo" })
    await user.click(botao)
    const texto = screen.getByText("Explicação.")
    expect(botao.getAttribute("aria-controls")).toBe(texto.id)
    expect(texto.id).not.toBe("")
  })

  it("é um botão de tipo button (não envia formulário)", () => {
    render(<AjudaCampo rotulo="X">y</AjudaCampo>)
    expect(screen.getByRole("button", { name: "Ajuda: X" })).toHaveAttribute("type", "button")
  })
})
