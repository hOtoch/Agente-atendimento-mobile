import { render, screen } from "@testing-library/react"
import { describe, expect, it } from "vitest"

import Home, { metadata } from "./page"

describe("raiz pública", () => {
  it("renderiza a landing: h1 dentro de um main escuro", () => {
    const { container } = render(<Home />)
    expect(screen.getByRole("heading", { level: 1, name: "A IA atende. Seu vendedor fecha." })).toBeInTheDocument()
    expect(container.querySelector("main.dark")).not.toBeNull()
  })

  it("tem link para entrar no painel", () => {
    render(<Home />)
    for (const link of screen.getAllByRole("link", { name: "Entrar no painel" })) {
      expect(link).toHaveAttribute("href", "/login")
    }
  })

  it("tem descrição para buscadores", () => {
    expect(typeof metadata.description).toBe("string")
  })
})
