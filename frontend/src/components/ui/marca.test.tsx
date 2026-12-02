import { render, screen } from "@testing-library/react"
import { describe, expect, it } from "vitest"

import { Logotipo, SeloEquaitor, SimboloEquador } from "./marca"

describe("SimboloEquador", () => {
  it("é decorativo (aria-hidden) quando não tem título", () => {
    const { container } = render(<SimboloEquador />)
    const svg = container.querySelector("svg")
    expect(svg).not.toBeNull()
    expect(svg).toHaveAttribute("aria-hidden", "true")
    expect(svg).not.toHaveAttribute("role")
    expect(screen.queryByRole("img")).toBeNull()
  })

  it("com título vira role=img com esse nome", () => {
    render(<SimboloEquador titulo="Atendimento da IA" />)
    const img = screen.getByRole("img", { name: "Atendimento da IA" })
    expect(img).not.toHaveAttribute("aria-hidden")
    expect(img.querySelector("title")?.textContent).toBe("Atendimento da IA")
  })

  it("desenha o globo e a linha do equador", () => {
    const { container } = render(<SimboloEquador />)
    expect(container.querySelector("circle")).not.toBeNull()
    expect(container.querySelector("line")).not.toBeNull()
  })

  it("usa a classe do tom: marca = text-brand, ia = text-ia", () => {
    const { container, rerender } = render(<SimboloEquador tom="marca" />)
    expect(container.querySelector("svg")).toHaveClass("text-brand")
    rerender(<SimboloEquador tom="ia" />)
    expect(container.querySelector("svg")).toHaveClass("text-ia")
    expect(container.querySelector("svg")).not.toHaveClass("text-brand")
  })

  it("tom atual herda a cor do texto (nem text-brand nem text-ia)", () => {
    const { container } = render(<SimboloEquador tom="atual" />)
    const svg = container.querySelector("svg")
    expect(svg).not.toHaveClass("text-brand")
    expect(svg).not.toHaveClass("text-ia")
  })

  it("o padrão é o tom da marca e aceita className", () => {
    const { container } = render(<SimboloEquador className="ml-2" />)
    const svg = container.querySelector("svg")
    expect(svg).toHaveClass("text-brand")
    expect(svg).toHaveClass("ml-2")
  })

  it("os tamanhos mudam a classe de dimensão", () => {
    const { container, rerender } = render(<SimboloEquador tamanho="xs" />)
    const xs = container.querySelector("svg")?.getAttribute("class")
    rerender(<SimboloEquador tamanho="lg" />)
    const lg = container.querySelector("svg")?.getAttribute("class")
    expect(xs).not.toEqual(lg)
  })

  it("não usa cor fixa: traço em currentColor", () => {
    const { container } = render(<SimboloEquador />)
    const html = container.innerHTML
    expect(html).toContain("currentColor")
    expect(html).not.toMatch(/#[0-9a-fA-F]{3,8}\b|rgb\(|hsl\(/)
  })
})

describe("Logotipo", () => {
  it("tem o nome acessível EquAItor", () => {
    render(<Logotipo />)
    expect(screen.getByRole("img", { name: "EquAItor" })).toBeInTheDocument()
  })

  it("destaca o AI com a cor da IA", () => {
    const { container } = render(<Logotipo />)
    const destaque = container.querySelector('[data-slot="ia"]')
    expect(destaque).not.toBeNull()
    expect(destaque?.textContent).toBe("AI")
    expect(destaque).toHaveClass("text-ia")
    expect(container.textContent).toBe("EquAItor")
  })

  it("usa a fonte de títulos no texto", () => {
    const { container } = render(<Logotipo />)
    expect(container.querySelector(".font-heading")).not.toBeNull()
  })

  it("compacto mostra só o símbolo, mas mantém o nome acessível", () => {
    const { container } = render(<Logotipo compacto />)
    expect(screen.getByRole("img", { name: "EquAItor" })).toBeInTheDocument()
    expect(container.querySelector("svg")).not.toBeNull()
    expect(container.textContent).not.toContain("EquAItor")
    expect(container.querySelector('[data-slot="ia"]')).toBeNull()
  })

  it("só há um elemento com o nome da marca (sem duplicar para leitor de tela)", () => {
    render(<Logotipo />)
    expect(screen.getAllByRole("img")).toHaveLength(1)
  })

  it("aceita tamanho e className", () => {
    const { container } = render(<Logotipo tamanho="lg" className="mt-4" />)
    expect(container.firstElementChild).toHaveClass("mt-4")
  })
})

describe("SeloEquaitor", () => {
  it("mostra 'feito com EquAItor'", () => {
    const { container } = render(<SeloEquaitor />)
    expect(container.textContent).toMatch(/feito com/i)
    expect(screen.getByRole("img", { name: "EquAItor" })).toBeInTheDocument()
  })

  it("aceita className", () => {
    const { container } = render(<SeloEquaitor className="mx-auto" />)
    expect(container.firstElementChild).toHaveClass("mx-auto")
  })
})
