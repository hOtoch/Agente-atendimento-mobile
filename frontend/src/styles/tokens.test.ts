import { readFileSync } from "node:fs"
import { join } from "node:path"
import { describe, expect, it } from "vitest"

const css = readFileSync(join(__dirname, "tokens.css"), "utf8")

function block(selector: string): string {
  const start = css.indexOf(`${selector} {`)
  if (start < 0) return ""
  const end = css.indexOf("\n}", start)
  return css.slice(start, end)
}

function vars(body: string): Record<string, string> {
  const out: Record<string, string> = {}
  for (const m of body.matchAll(/(--[\w-]+):\s*([^;]+);/g)) out[m[1]] = m[2].trim()
  return out
}

const root = vars(block(":root"))
const dark = vars(block(".dark"))

const SEMANTIC = [
  "--background",
  "--foreground",
  "--primary",
  "--primary-foreground",
  "--muted",
  "--muted-foreground",
  "--border",
  "--success",
  "--warning",
  "--danger",
  "--stage-novo-contato",
  "--stage-interesse-identificado",
  "--stage-interesse-qualificado",
  "--stage-com-vendedor",
  "--stage-venda-fechada",
  "--radius",
  "--space-unit",
  "--font-size-base",
]

describe("tokens de design", () => {
  it.each(SEMANTIC)("define %s no tema claro", (name) => {
    expect(root[name], name).toBeTruthy()
  })

  it("tema escuro (classe .dark) troca as variáveis de cor", () => {
    for (const name of [
      "--background",
      "--foreground",
      "--muted",
      "--border",
      "--success",
      "--warning",
      "--danger",
    ]) {
      expect(dark[name], name).toBeTruthy()
      expect(dark[name], `${name} igual nos dois temas`).not.toBe(root[name])
    }
  })

  it("aplica a classe dark ao documento sem quebrar a lista de classes", () => {
    document.documentElement.classList.add("dark")
    expect(document.documentElement.matches(".dark")).toBe(true)
    document.documentElement.classList.remove("dark")
    expect(document.documentElement.matches(".dark")).toBe(false)
  })

  it("a ação principal segue a marca nos dois temas", () => {
    expect(root["--primary"]).toBe("var(--brand)")
    expect(dark["--primary"]).toBe("var(--brand)")
    expect(root["--primary-foreground"]).toBe("var(--brand-foreground)")
    expect(dark["--primary-foreground"]).toBe("var(--brand-foreground)")
    expect(root["--sidebar-primary"]).toBe("var(--primary)")
  })
})

const MARCA = ["--brand", "--brand-foreground", "--ia", "--ia-foreground", "--ia-muted"]

describe("tokens da marca EquAItor", () => {
  it.each(MARCA)("define %s nos dois temas", (name) => {
    expect(root[name], `${name} claro`).toBeTruthy()
    expect(dark[name], `${name} escuro`).toBeTruthy()
  })

  it.each(["--brand", "--brand-foreground", "--ia", "--ia-foreground", "--ia-muted"])(
    "%s tem valor diferente em cada tema",
    (name) => {
      expect(dark[name], name).not.toBe(root[name])
    },
  )

  it("a largura da barra recolhida é 3.5rem", () => {
    expect(root["--sidebar-width-recolhida"]).toBe("3.5rem")
  })

  it("o foco (ring) segue o matiz da marca, não o azul antigo", () => {
    expect(root["--ring"]).not.toContain("255")
    expect(dark["--ring"]).not.toContain("255")
  })
})
