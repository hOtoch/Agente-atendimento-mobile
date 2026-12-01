import { readFileSync } from "node:fs"
import { join } from "node:path"
import { describe, expect, it, vi } from "vitest"

vi.mock("next/font/google", () => {
  const fonte = (nome: string) => (opts: { variable: string }) => ({
    variable: opts.variable,
    className: nome,
  })
  return { Sora: fonte("sora"), Inter: fonte("inter"), Geist_Mono: fonte("geist-mono") }
})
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
  it("usa Inter no corpo, Sora nos títulos e Geist Mono no código", async () => {
    const layout = readFileSync(join(__dirname, "layout.tsx"), "utf8")
    const globals = readFileSync(join(__dirname, "globals.css"), "utf8")
    expect(layout).toMatch(/Sora\(\{\s*variable: "--font-sora"/)
    expect(layout).toMatch(/Inter\(\{\s*variable: "--font-inter"/)
    expect(layout).toMatch(/Geist_Mono\(\{\s*variable: "--font-geist-mono"/)
    expect(globals).toMatch(/--font-sans:\s*var\(--font-inter\)/)
    expect(globals).toMatch(/--font-heading:\s*var\(--font-sora\)/)
    expect(globals).toMatch(/--font-mono:\s*var\(--font-geist-mono\)/)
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
