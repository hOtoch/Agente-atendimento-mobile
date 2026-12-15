import { describe, expect, it, vi } from "vitest"

vi.mock("@/features/simulador/chat-web", () => ({ ChatWeb: () => null }))
vi.mock("./design/vitrine", () => ({ Vitrine: () => null }))

const ROTAS: [string, string, () => Promise<{ metadata: { title?: unknown } }>][] = [
  ["hoje", "Hoje", () => import("./hoje/layout")],
  ["kanban", "Kanban", () => import("./kanban/layout")],
  ["conversas", "Conversas", () => import("./conversas/layout")],
  ["onboarding", "Onboarding", () => import("./onboarding/layout")],
  ["simulador", "Simulador", () => import("./simulador/layout")],
  ["desempenho", "Desempenho", () => import("./desempenho/layout")],
  ["lojas", "Lojas", () => import("./lojas/layout")],
  ["qualidade", "Qualidade da IA", () => import("./qualidade/layout")],
  ["eval", "Eval da IA", () => import("./eval/layout")],
  ["erros-apontados", "Erros apontados", () => import("./erros-apontados/layout")],
  ["apontamentos", "Erros apontados", () => import("./apontamentos/layout")],
  ["configuracoes", "Ajustes", () => import("./configuracoes/layout")],
  ["conta", "Trocar senha", () => import("./conta/layout")],
  ["login", "Entrar", () => import("./login/layout")],
]

describe("títulos por rota (o template '%s · EquAItor' vem do layout raiz)", () => {
  it.each(ROTAS)("/%s tem metadata.title '%s'", async (_rota, titulo, carregar) => {
    const { metadata } = await carregar()
    expect(metadata.title).toBe(titulo)
  })

  it("o layout de cada rota só repassa os filhos", async () => {
    const { default: Layout } = await import("./kanban/layout")
    expect(Layout({ children: "x" })).toBe("x")
  })

  it("a página pública /chat/[loja] não existe mais", async () => {
    const { existsSync } = await import("node:fs")
    const { join } = await import("node:path")
    expect(existsSync(join(__dirname, "chat"))).toBe(false)
  })

  it("a vitrine usa 'Design system' (sem o nome antigo do produto)", async () => {
    const { metadata } = await import("./design/page")
    expect(metadata.title).toBe("Design system")
  })
})

describe("favicon EquAItor (convenção src/app/icon.svg)", () => {
  it("icon.svg existe e desenha o símbolo (anel e lente); não sobra arquivo padrão do Next", async () => {
    const { existsSync, readFileSync } = await import("node:fs")
    const { join } = await import("node:path")
    const icone = join(__dirname, "icon.svg")
    expect(existsSync(icone)).toBe(true)
    const svg = readFileSync(icone, "utf8")
    expect(svg).toContain("M25 44 A32 32 0 0 1 89 44")
    expect(svg).toContain("Q57 39 114 50 Q57 61 0 50")
    expect(existsSync(join(__dirname, "favicon.ico"))).toBe(false)
    for (const padrao of ["next.svg", "vercel.svg", "globe.svg", "file.svg", "window.svg"]) {
      expect(existsSync(join(__dirname, "..", "..", "public", padrao)), padrao).toBe(false)
    }
  })
})
