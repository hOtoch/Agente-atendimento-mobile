import { render, screen, waitFor, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { beforeEach, describe, expect, it, vi } from "vitest"

import { ID_A, ID_B, lojasFicticias } from "../fixtures"
import { PaginaLojas } from "../pagina"

const mocks = vi.hoisted(() => ({
  GET: vi.fn(),
  POST: vi.fn(),
  push: vi.fn(),
  escolherLoja: vi.fn(),
  recarregarLojas: vi.fn(),
  lojas: [] as unknown[],
}))

vi.mock("@/lib/api", async (importOriginal) => {
  const real = await importOriginal<typeof import("@/lib/api")>()
  return { ...real, api: { GET: mocks.GET, POST: mocks.POST } }
})

vi.mock("@/lib/sessao", () => ({
  useSessao: () => ({
    admin: true,
    lojasDoAdmin: mocks.lojas,
    escolherLoja: mocks.escolherLoja,
    recarregarLojas: mocks.recarregarLojas,
  }),
}))

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: mocks.push }),
  useSearchParams: () => ({ get: () => null }),
}))

function ok(data: unknown) {
  return { data, response: new Response(null, { status: 200 }) }
}

function falha(status: number, corpo: Record<string, unknown>) {
  return { error: corpo, response: new Response(null, { status }) }
}

beforeEach(() => {
  for (const m of [mocks.GET, mocks.POST, mocks.push, mocks.escolherLoja, mocks.recarregarLojas]) m.mockReset()
  mocks.recarregarLojas.mockResolvedValue(undefined)
  mocks.lojas = lojasFicticias()
})

function linha(nome: string) {
  return within(screen.getByRole("listitem", { name: nome }))
}

describe("PaginaLojas: liberar IA", () => {
  it("pede confirmação, libera e recarrega a lista", async () => {
    mocks.POST.mockResolvedValue(ok({ situacao: "liberado" }))
    render(<PaginaLojas />)

    await userEvent.click(linha("Loja Alfa").getByRole("button", { name: "Liberar IA" }))
    const dialogo = await screen.findByRole("dialog", { name: "Liberar a IA da Loja Alfa?" })
    expect(mocks.POST).not.toHaveBeenCalled()
    await userEvent.click(within(dialogo).getByRole("button", { name: "Liberar" }))

    await waitFor(() => expect(mocks.recarregarLojas).toHaveBeenCalledTimes(1))
    expect(mocks.POST).toHaveBeenCalledWith("/admin/lojas/{id}/liberar", {
      params: { path: { id: ID_A } },
      body: { forcar: false },
    })
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull())
  })

  it("loja sem onboarding (409 sem_envio) pede a confirmação extra e, confirmando, libera com forcar", async () => {
    mocks.POST.mockResolvedValueOnce(
      falha(409, { erros: [{ caminho: "onboarding", mensagem: "x" }], codigo: "sem_envio" }),
    ).mockResolvedValueOnce(ok({ situacao: "liberado" }))
    render(<PaginaLojas />)

    await userEvent.click(linha("Loja Gama").getByRole("button", { name: "Liberar IA" }))
    await userEvent.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Liberar" }))

    const extra = await screen.findByRole("dialog", { name: "Liberar mesmo assim?" })
    expect(extra).toHaveTextContent("ainda não enviou o onboarding")
    expect(mocks.recarregarLojas).not.toHaveBeenCalled()

    await userEvent.click(within(extra).getByRole("button", { name: "Liberar mesmo assim" }))

    await waitFor(() => expect(mocks.recarregarLojas).toHaveBeenCalledTimes(1))
    expect(mocks.POST).toHaveBeenLastCalledWith("/admin/lojas/{id}/liberar", {
      params: { path: { id: expect.any(String) } },
      body: { forcar: true },
    })
  })

  it("cancelar não chama a API", async () => {
    render(<PaginaLojas />)
    await userEvent.click(linha("Loja Alfa").getByRole("button", { name: "Liberar IA" }))
    await userEvent.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Cancelar" }))

    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull())
    expect(mocks.POST).not.toHaveBeenCalled()
  })

  it("erro da API aparece no diálogo, nada muda e a lista não recarrega", async () => {
    mocks.POST.mockResolvedValue(
      falha(409, { erros: [{ caminho: "onboarding", mensagem: "A situação da loja não permite liberar." }], codigo: "transicao_invalida" }),
    )
    render(<PaginaLojas />)

    await userEvent.click(linha("Loja Alfa").getByRole("button", { name: "Liberar IA" }))
    await userEvent.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Liberar" }))

    expect(await screen.findByRole("alert")).toHaveTextContent("A situação da loja não permite liberar.")
    expect(mocks.recarregarLojas).not.toHaveBeenCalled()
    expect(screen.getByRole("dialog")).toBeInTheDocument()
  })

  it("falha de rede mostra mensagem clara", async () => {
    mocks.POST.mockRejectedValue(new TypeError("fetch failed"))
    render(<PaginaLojas />)

    await userEvent.click(linha("Loja Alfa").getByRole("button", { name: "Liberar IA" }))
    await userEvent.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Liberar" }))

    expect(await screen.findByRole("alert")).toHaveTextContent("Não foi possível falar com o servidor")
  })
})

describe("PaginaLojas: suspender IA", () => {
  it("pede confirmação, suspende e recarrega a lista", async () => {
    mocks.POST.mockResolvedValue(ok({ situacao: "suspenso" }))
    render(<PaginaLojas />)

    await userEvent.click(linha("Loja Beta").getByRole("button", { name: "Suspender IA" }))
    const dialogo = await screen.findByRole("dialog", { name: "Suspender a IA da Loja Beta?" })
    expect(dialogo).toHaveTextContent("A IA para de responder, e a equipe segue atendendo.")
    await userEvent.click(within(dialogo).getByRole("button", { name: "Suspender" }))

    await waitFor(() => expect(mocks.recarregarLojas).toHaveBeenCalledTimes(1))
    expect(mocks.POST).toHaveBeenCalledWith("/admin/lojas/{id}/suspender", { params: { path: { id: ID_B } } })
  })
})

describe("PaginaLojas: redefinir senha do dono", () => {
  it("pede confirmação e mostra a nova senha provisória uma vez, com copiar", async () => {
    mocks.POST.mockResolvedValue(ok({ email: "alfa@exemplo.com", senha_provisoria: "Prov-Senha-123" }))
    const usuario = userEvent.setup()
    const copiar = vi.spyOn(navigator.clipboard, "writeText").mockResolvedValue()
    render(<PaginaLojas />)

    await usuario.click(linha("Loja Alfa").getByRole("button", { name: "Redefinir senha" }))
    const confirmar = await screen.findByRole("dialog", { name: "Redefinir a senha do dono da Loja Alfa?" })
    expect(confirmar).toHaveTextContent("Desconecta o dono")
    expect(mocks.POST).not.toHaveBeenCalled()
    await usuario.click(within(confirmar).getByRole("button", { name: "Redefinir senha" }))

    const senha = await screen.findByRole("dialog", { name: "Nova senha provisória" })
    expect(senha).toHaveTextContent("alfa@exemplo.com")
    expect(senha).toHaveTextContent("Prov-Senha-123")
    expect(senha).toHaveTextContent("só aparece agora")
    expect(mocks.POST).toHaveBeenCalledWith("/admin/lojas/{id}/redefinir-senha", { params: { path: { id: ID_A } } })
    expect(mocks.recarregarLojas).toHaveBeenCalledTimes(1)

    await usuario.click(within(senha).getByRole("button", { name: "Copiar senha" }))
    await waitFor(() => expect(copiar).toHaveBeenCalledWith("Prov-Senha-123"))

    await usuario.click(within(senha).getAllByRole("button", { name: "Fechar" })[0])
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull())
    expect(screen.queryByText("Prov-Senha-123")).toBeNull()
  })

  it("loja sem dono (404 loja_sem_dono) mostra a mensagem", async () => {
    mocks.POST.mockResolvedValue(
      falha(404, { erros: [{ caminho: "loja_id", mensagem: "A loja ainda não tem um login de dono." }], codigo: "loja_sem_dono" }),
    )
    render(<PaginaLojas />)

    await userEvent.click(linha("Loja Alfa").getByRole("button", { name: "Redefinir senha" }))
    await userEvent.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Redefinir senha" }))

    expect(await screen.findByRole("alert")).toHaveTextContent("A loja ainda não tem um login de dono.")
    expect(screen.queryByRole("dialog", { name: "Nova senha provisória" })).toBeNull()
  })
})
