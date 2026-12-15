import { existsSync, readFileSync } from "node:fs"
import { join } from "node:path"
import { describe, expect, it, vi } from "vitest"

vi.mock("next/font/google", () => ({
  Geist_Mono: (opts: { variable: string }) => ({
    variable: opts.variable,
    className: "geist-mono",
  }),
}))
vi.mock("next/font/local", () => ({
  default: (opts: { variable: string }) => ({ variable: opts.variable, className: "axiforma" }),
}))
vi.mock("@/components/layout/app-shell", () => ({ AppShell: () => null }))
vi.mock("@/components/ui/toast", () => ({ Toaster: () => null }))
vi.mock("@/lib/sessao", () => ({ SessaoProvider: () => null }))
vi.mock("./globals.css", () => ({}))

describe("layout raiz: metadata", () => {
  it("título padrão EquAItor e modelo '%s · EquAItor'", async () => {
    const { metadata } = await import("./layout")
    expect(metadata.title).toEqual({ template: "%s · EquAItor", default: "EquAItor" })
  })

  it("descreve o produto", async () => {
    const { metadata } = await import("./layout")
    expect(String(metadata.description)).toMatch(/atendimento/i)
  })
})

describe("layout raiz: fontes", () => {
  it("usa Axiforma (local) em títulos e texto e Geist Mono no código, sem Sora e Inter", () => {
    const layout = readFileSync(join(__dirname, "layout.tsx"), "utf8")
    const globals = readFileSync(join(__dirname, "globals.css"), "utf8")
    expect(layout).toMatch(/localFont\(\{/)
    expect(layout).toMatch(/variable: "--font-axiforma"/)
    expect(layout).toMatch(/display: "swap"/)
    for (const peso of ["regular", "medium", "semibold", "bold"]) {
      expect(layout, peso).toContain(`./fonts/axiforma-${peso}.woff2`)
    }
    for (const w of ["400", "500", "600", "700"]) {
      expect(layout, w).toContain(`weight: "${w}"`)
    }
    expect(layout).toMatch(/Geist_Mono\(\{\s*variable: "--font-geist-mono"/)
    expect(layout).not.toMatch(/Sora|Inter\b|--font-sora|--font-inter/)
    expect(globals).toMatch(/--font-sans:\s*var\(--font-axiforma\)/)
    expect(globals).toMatch(/--font-heading:\s*var\(--font-axiforma\)/)
    expect(globals).toMatch(/--font-mono:\s*var\(--font-geist-mono\)/)
    expect(globals).not.toMatch(/--font-(sora|inter)/)
  })

  it("o <html> recebe a variável da Axiforma e a do Geist Mono", async () => {
    const { default: RootLayout } = await import("./layout")
    const arvore = RootLayout({ children: null }) as { props: { className: string } }
    expect(arvore.props.className).toContain("--font-axiforma")
    expect(arvore.props.className).toContain("--font-geist-mono")
    expect(arvore.props.className).not.toMatch(/sora|inter/i)
  })

  it("os quatro arquivos da fonte existem em src/app/fonts", () => {
    for (const peso of ["regular", "medium", "semibold", "bold"]) {
      expect(existsSync(join(__dirname, "fonts", `axiforma-${peso}.woff2`)), peso).toBe(true)
    }
  })

  it("liga as classes de marca no Tailwind", () => {
    const globals = readFileSync(join(__dirname, "globals.css"), "utf8")
    for (const t of [
      "--color-brand:",
      "--color-brand-foreground:",
      "--color-ia:",
      "--color-ia-foreground:",
      "--color-ia-muted:",
      "--width-sidebar-recolhida:",
    ]) {
      expect(globals, t).toContain(t)
    }
  })
})
