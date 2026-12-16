import { render, screen, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { beforeEach, describe, expect, it, vi } from "vitest"

import { ID_A, lojasFicticias } from "../fixtures"
import { PaginaLojas } from "../pagina"

const mocks = vi.hoisted(() => ({
  GET: vi.fn(),
  POST: vi.fn(),
  push: vi.fn(),
  escolherLoja: vi.fn(),
  recarregarLojas: vi.fn(),
  aviso: null as string | null,
  admin: true,
  lojas: [] as unknown[],
}))

vi.mock("@/lib/api", async (importOriginal) => {
  const real = await importOriginal<typeof import("@/lib/api")>()
  return { ...real, api: { GET: mocks.GET, POST: mocks.POST } }
})

vi.mock("@/lib/sessao", () => ({
  useSessao: () => ({
    admin: mocks.admin,
    lojasDoAdmin: mocks.lojas,
    escolherLoja: mocks.escolherLoja,
    recarregarLojas: mocks.recarregarLojas,
  }),
}))

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: mocks.push }),
  useSearchParams: () => ({ get: (k: string) => (k === "aviso" ? mocks.aviso : null) }),
}))

beforeEach(() => {
  for (const m of [mocks.GET, mocks.POST, mocks.push, mocks.escolherLoja, mocks.recarregarLojas]) m.mockReset()
  mocks.recarregarLojas.mockResolvedValue(undefined)
  mocks.aviso = null
  mocks.admin = true
  mocks.lojas = lojasFicticias()
})

function linha(nome: string) {
  return within(screen.getByRole("listitem", { name: nome }))
}

describe("PaginaLojas: lista", () => {
  it("mostra todas as lojas com nome, e-mail do dono, situação da IA, envio do onboarding e perfil em uso", () => {
    render(<PaginaLojas />)

    expect(screen.getByRole("heading", { level: 1, name: "Lojas" })).toBeInTheDocument()
    expect(screen.getAllByRole("listitem")).toHaveLength(3)

    const alfa = linha("Loja Alfa")
    expect(alfa.getByText("alfa@exemplo.com")).toBeInTheDocument()
    expect(alfa.getByText("Aguardando liberação")).toBeInTheDocument()
    expect(alfa.getByText("Onboarding enviado em 05/12/2026")).toBeInTheDocument()
    expect(alfa.getByText("Perfil em uso (v3)")).toBeInTheDocument()

    const beta = linha("Loja Beta")
    expect(beta.getByText("IA liberada")).toBeInTheDocument()
    expect(beta.queryByText(/Perfil em uso/)).toBeNull()

    const gama = linha("Loja Gama")
    expect(gama.getByText("Aguardando onboarding")).toBeInTheDocument()
    expect(gama.getByText("Onboarding não enviado")).toBeInTheDocument()
    expect(gama.getByText("Sem login de dono")).toBeInTheDocument()
  })

  it("mostra 'IA suspensa' para a loja suspensa", () => {
    mocks.lojas = [{ ...lojasFicticias()[1], situacao: "suspenso" }]
    render(<PaginaLojas />)
    expect(screen.getByText("IA suspensa")).toBeInTheDocument()
  })

  it("loja liberada com a IA desligada pela loja mostra o selo; as demais não", () => {
    mocks.lojas = lojasFicticias().map((l) => (l.situacao === "liberado" ? { ...l, ia_pausada: true } : l))
    render(<PaginaLojas />)
    expect(linha("Loja Beta").getByText("IA desligada pela loja")).toBeInTheDocument()
    expect(linha("Loja Alfa").queryByText("IA desligada pela loja")).toBeNull()
    expect(linha("Loja Gama").queryByText("IA desligada pela loja")).toBeNull()
  })

  it("loja liberada com a IA ligada não mostra o selo", () => {
    render(<PaginaLojas />)
    expect(screen.queryByText("IA desligada pela loja")).toBeNull()
  })

  it("loja suspensa com pausa gravada não mostra o selo (só 'IA suspensa')", () => {
    mocks.lojas = [{ ...lojasFicticias()[1], situacao: "suspenso", ia_pausada: true }]
    render(<PaginaLojas />)
    expect(screen.queryByText("IA desligada pela loja")).toBeNull()
  })

  it("loja com o ERP pedindo atenção mostra o selo; as demais não", () => {
    mocks.lojas = lojasFicticias().map((l) => (l.situacao === "liberado" ? { ...l, erp_atencao: true } : l))
    render(<PaginaLojas />)
    expect(linha("Loja Beta").getByText("ERP pede atenção")).toBeInTheDocument()
    expect(linha("Loja Alfa").queryByText("ERP pede atenção")).toBeNull()
    expect(linha("Loja Gama").queryByText("ERP pede atenção")).toBeNull()
  })

  it("sem loja com o ERP pedindo atenção, nenhum selo", () => {
    render(<PaginaLojas />)
    expect(screen.queryByText("ERP pede atenção")).toBeNull()
  })

  it("sem lojas mostra o estado vazio e ainda oferece 'Nova loja'", () => {
    mocks.lojas = []
    render(<PaginaLojas />)
    expect(screen.getByText("Nenhuma loja cadastrada")).toBeInTheDocument()
    expect(screen.getByRole("button", { name: "Nova loja" })).toBeInTheDocument()
  })

  it("'Abrir' escolhe a loja e vai para o Hoje", async () => {
    render(<PaginaLojas />)

    await userEvent.click(linha("Loja Alfa").getByRole("button", { name: "Abrir" }))

    expect(mocks.escolherLoja).toHaveBeenCalledWith(ID_A)
    expect(mocks.push).toHaveBeenCalledWith("/hoje")
  })

  it("liberar só aparece para quem não está liberada e suspender só para a liberada", () => {
    render(<PaginaLojas />)
    expect(linha("Loja Alfa").getByRole("button", { name: "Liberar IA" })).toBeInTheDocument()
    expect(linha("Loja Alfa").queryByRole("button", { name: "Suspender IA" })).toBeNull()
    expect(linha("Loja Beta").getByRole("button", { name: "Suspender IA" })).toBeInTheDocument()
    expect(linha("Loja Beta").queryByRole("button", { name: "Liberar IA" })).toBeNull()
  })

  it("'Derrubar perfil' só aparece quando há perfil em uso; 'Redefinir senha' só com dono", () => {
    render(<PaginaLojas />)
    expect(linha("Loja Alfa").getByRole("button", { name: "Derrubar perfil" })).toBeInTheDocument()
    expect(linha("Loja Beta").queryByRole("button", { name: "Derrubar perfil" })).toBeNull()
    expect(linha("Loja Alfa").getByRole("button", { name: "Redefinir senha" })).toBeInTheDocument()
    expect(linha("Loja Gama").queryByRole("button", { name: "Redefinir senha" })).toBeNull()
  })

  it("com ?aviso=escolha-loja mostra 'Escolha uma loja'; sem o aviso não mostra", () => {
    mocks.aviso = "escolha-loja"
    const { unmount } = render(<PaginaLojas />)
    expect(screen.getByRole("status")).toHaveTextContent("Escolha uma loja")
    unmount()

    mocks.aviso = null
    render(<PaginaLojas />)
    expect(screen.queryByText("Escolha uma loja")).toBeNull()
  })

  it("login de loja vê 'Acesso só para o admin' e a lista não aparece", () => {
    mocks.admin = false
    render(<PaginaLojas />)
    expect(screen.getByText("Acesso só para o admin")).toBeInTheDocument()
    expect(screen.queryByRole("list")).toBeNull()
  })
})
