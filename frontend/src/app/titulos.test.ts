import { describe, expect, it, vi } from "vitest"

vi.mock("@/features/simulador/chat-web", () => ({ ChatWeb: () => null }))

const ROTAS: [string, string, () => Promise<{ metadata: { title?: unknown } }>][] = [
  ["kanban", "Kanban", () => import("./kanban/layout")],
  ["conversas", "Conversas", () => import("./conversas/layout")],
  ["onboarding", "Onboarding", () => import("./onboarding/layout")],
  ["simulador", "Simulador", () => import("./simulador/layout")],
  ["desempenho", "Desempenho", () => import("./desempenho/layout")],
  ["configuracoes", "Configurações", () => import("./configuracoes/layout")],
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

  it("o chat público usa 'Chat com a loja'", async () => {
    const { metadata } = await import("./chat/[loja]/page")
    expect(metadata.title).toBe("Chat com a loja")
  })
})
