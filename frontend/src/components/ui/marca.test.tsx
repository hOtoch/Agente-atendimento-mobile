import { readFileSync } from "node:fs"
import { join } from "node:path"

import { render, screen } from "@testing-library/react"
import { describe, expect, it } from "vitest"

import { Horizonte, LinhaEixo, Logotipo, SeloEquaitor, SimboloEquador } from "./marca"

function idDoGradiente(svg: Element): string {
  const gradiente = svg.querySelector("linearGradient")
  expect(gradiente).not.toBeNull()
  return gradiente!.getAttribute("id")!
}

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

  it("desenha o anel cortado pela lente: um caminho com os três contornos", () => {
    const { container } = render(<SimboloEquador />)
    const caminhos = container.querySelectorAll("svg > path")
    expect(caminhos).toHaveLength(1)
    const d = caminhos[0].getAttribute("d")!
    // arco de cima do anel, arco de baixo do anel e a lente (curvas quadráticas)
    expect(d.match(/A32 32/g)).toHaveLength(2)
    expect(d.match(/A24 24/g)).toHaveLength(2)
    expect(d).toContain("Q57 39 114 50 Q57 61 0 50")
    expect(container.querySelector("circle")).toBeNull()
  })

  it("no tom marca (padrão) preenche com o gradiente do eixo, sem hex", () => {
    const { container } = render(<SimboloEquador />)
    const svg = container.querySelector("svg")!
    const id = idDoGradiente(svg)
    expect(svg.querySelector("path")).toHaveAttribute("fill", `url(#${id})`)
    const paradas = svg.querySelectorAll("stop")
    expect(paradas).toHaveLength(2)
    expect(paradas[0].getAttribute("style")).toContain("var(--eixo-de)")
    expect(paradas[1].getAttribute("style")).toContain("var(--eixo-ate)")
    expect(container.innerHTML).not.toMatch(/#[0-9a-fA-F]{3,8}\b|rgb\(|hsl\(/)
  })

  it("dois símbolos na mesma tela têm gradientes com ids diferentes, cada um com o seu", () => {
    const { container } = render(
      <>
        <SimboloEquador />
        <SimboloEquador />
      </>,
    )
    const [a, b] = Array.from(container.querySelectorAll("svg"))
    const idA = idDoGradiente(a)
    const idB = idDoGradiente(b)
    expect(idA).not.toEqual(idB)
    expect(a.querySelector("path")).toHaveAttribute("fill", `url(#${idA})`)
    expect(b.querySelector("path")).toHaveAttribute("fill", `url(#${idB})`)
  })

  it("tom atual não tem gradiente e usa currentColor", () => {
    const { container } = render(<SimboloEquador tom="atual" />)
    expect(container.querySelector("linearGradient")).toBeNull()
    expect(container.querySelector("path")).toHaveAttribute("fill", "currentColor")
    expect(container.innerHTML).not.toContain("url(#")
  })

  it("tom ia segue aceito e desenha igual ao tom marca (sinônimo até a T5)", () => {
    const { container } = render(<SimboloEquador tom="ia" />)
    expect(container.querySelector("linearGradient")).not.toBeNull()
    expect(container.querySelector("path")?.getAttribute("fill")).toMatch(/^url\(#/)
  })

  it("aceita className", () => {
    const { container } = render(<SimboloEquador className="ml-2" />)
    expect(container.querySelector("svg")).toHaveClass("ml-2")
  })

  it("os tamanhos mudam a classe de dimensão", () => {
    const { container, rerender } = render(<SimboloEquador tamanho="xs" />)
    const xs = container.querySelector("svg")?.getAttribute("class")
    rerender(<SimboloEquador tamanho="lg" />)
    const lg = container.querySelector("svg")?.getAttribute("class")
    expect(xs).not.toEqual(lg)
  })

  it("no menor tamanho engrossa o contorno para a lente não sumir", () => {
    const { container, rerender } = render(<SimboloEquador tamanho="xs" />)
    expect(container.querySelector("path")?.getAttribute("stroke-width")).not.toBeNull()
    rerender(<SimboloEquador tamanho="md" />)
    expect(container.querySelector("path")).not.toHaveAttribute("stroke-width")
  })
})

describe("Logotipo", () => {
  it("tem um único role=img com o nome EquAItor", () => {
    render(<Logotipo />)
    expect(screen.getAllByRole("img")).toHaveLength(1)
    expect(screen.getByRole("img", { name: "EquAItor" })).toBeInTheDocument()
  })

  it("o AI usa o gradiente e o resto das letras herda a cor do texto", () => {
    const { container } = render(<Logotipo />)
    const letrasIA = container.querySelectorAll('[data-slot="ia"]')
    expect(letrasIA).toHaveLength(2)
    const svg = letrasIA[0].closest("svg")!
    const id = idDoGradiente(svg)
    letrasIA.forEach((p) => expect(p).toHaveAttribute("fill", `url(#${id})`))
    const outras = Array.from(svg.querySelectorAll("path")).filter((p) => !Array.from(letrasIA).includes(p))
    expect(outras).toHaveLength(6)
    outras.forEach((p) => expect(p).toHaveAttribute("fill", "currentColor"))
  })

  it("preserva o transform de cada letra e o logotipo herda text-foreground", () => {
    const { container } = render(<Logotipo />)
    const letras = container.querySelectorAll('[data-slot="letras"] path')
    expect(letras).toHaveLength(8)
    letras.forEach((p) => expect(p.getAttribute("transform")).toMatch(/scale\(0\.0\d+ -0\.0\d+\)/))
    expect(container.firstElementChild).toHaveClass("text-foreground")
  })

  it("o símbolo do logotipo tem gradiente próprio, diferente do das letras", () => {
    const { container } = render(<Logotipo />)
    const simbolo = container.querySelector('[data-slot="simbolo-equador"]')!
    const letras = container.querySelector('[data-slot="letras"]')!.closest("svg")!
    expect(idDoGradiente(simbolo)).not.toEqual(idDoGradiente(letras))
  })

  it("não usa cor fixa (hex, rgb)", () => {
    const { container } = render(<Logotipo descritor="Atendimento" />)
    expect(container.innerHTML).not.toMatch(/#[0-9a-fA-F]{3,8}\b|rgb\(|hsl\(/)
  })

  it("o descritor aparece sob o nome e fica fora do nome acessível", () => {
    render(<Logotipo descritor="Atendimento" />)
    expect(screen.getByText("Atendimento")).toBeInTheDocument()
    expect(screen.getByText("Atendimento")).toHaveClass("uppercase")
    expect(screen.getByRole("img", { name: "EquAItor" })).toBeInTheDocument()
  })

  it("sem descritor não há texto", () => {
    const { container } = render(<Logotipo />)
    expect(container.textContent).toBe("")
  })

  it("compacto some com as letras e o descritor, sobra o símbolo e o nome acessível", () => {
    const { container } = render(<Logotipo compacto descritor="Atendimento" />)
    expect(screen.getByRole("img", { name: "EquAItor" })).toBeInTheDocument()
    expect(container.querySelectorAll("svg")).toHaveLength(1)
    expect(container.querySelector('[data-slot="simbolo-equador"]')).not.toBeNull()
    expect(container.querySelector('[data-slot="ia"]')).toBeNull()
    expect(container.textContent).not.toContain("Atendimento")
  })

  it("os tamanhos mudam a altura e o className vai para o elemento externo", () => {
    const { container, rerender } = render(<Logotipo tamanho="sm" className="mt-4" />)
    const sm = container.querySelector('[data-slot="letras"]')!.closest("svg")!.getAttribute("class")
    expect(container.firstElementChild).toHaveClass("mt-4")
    rerender(<Logotipo tamanho="lg" className="mt-4" />)
    const lg = container.querySelector('[data-slot="letras"]')!.closest("svg")!.getAttribute("class")
    expect(sm).not.toEqual(lg)
  })
})

describe("LinhaEixo e Horizonte", () => {
  it("LinhaEixo é decorativa, em gradiente, e aceita className", () => {
    const { container } = render(<LinhaEixo className="my-2" />)
    const svg = container.querySelector("svg")!
    expect(svg).toHaveAttribute("aria-hidden", "true")
    expect(svg).toHaveClass("my-2")
    expect(svg.querySelector("rect")).toHaveAttribute("fill", `url(#${idDoGradiente(svg)})`)
    expect(screen.queryByRole("img")).toBeNull()
  })

  it("Horizonte é decorativo, um arco em gradiente, e aceita className", () => {
    const { container } = render(<Horizonte className="mt-8" />)
    const svg = container.querySelector("svg")!
    expect(svg).toHaveAttribute("aria-hidden", "true")
    expect(svg).toHaveClass("mt-8")
    const arco = svg.querySelector("path")!
    expect(arco.getAttribute("d")).toContain("Q400 -180")
    expect(arco).toHaveAttribute("stroke", `url(#${idDoGradiente(svg)})`)
    expect(arco).toHaveAttribute("fill", "none")
  })

  it("cada instância tem o seu id de gradiente e nenhum hex", () => {
    const { container } = render(
      <>
        <LinhaEixo />
        <LinhaEixo />
        <Horizonte />
      </>,
    )
    const ids = Array.from(container.querySelectorAll("svg")).map(idDoGradiente)
    expect(new Set(ids).size).toBe(3)
    expect(container.innerHTML).not.toMatch(/#[0-9a-fA-F]{3,8}\b|rgb\(|hsl\(/)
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

describe("app/icon.svg (favicon)", () => {
  const icone = readFileSync(join(__dirname, "../../app/icon.svg"), "utf8")

  it("tem o fundo Deep Space arredondado", () => {
    expect(icone).toMatch(/<rect[^>]*rx="26"[^>]*fill="#080D17"/)
  })

  it("tem o caminho do símbolo em gradiente roxo para ciano", () => {
    expect(icone).toContain("M25 44 A32 32 0 0 1 89 44")
    expect(icone).toContain("Q57 39 114 50 Q57 61 0 50")
    expect(icone).toContain("#7C3AED")
    expect(icone).toContain("#00D4FF")
  })

  it("não depende do tema do navegador nem usa o âmbar antigo", () => {
    expect(icone).not.toContain("prefers-color-scheme")
    expect(icone).not.toContain("oklch")
  })
})
