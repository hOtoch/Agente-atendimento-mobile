import { render, screen, waitFor } from "@testing-library/react"
import { beforeEach, describe, expect, it, vi } from "vitest"

import { AvisoSituacao } from "./aviso-situacao"

const mocks = vi.hoisted(() => ({
  situacao: "liberado" as string,
  admin: false,
  pathname: "/kanban",
  GET: vi.fn(),
}))

vi.mock("next/navigation", () => ({ usePathname: () => mocks.pathname }))
vi.mock("next/link", () => ({
  default: ({ href, children, ...resto }: { href: string; children: React.ReactNode }) => (
    <a href={href} {...resto}>
      {children}
    </a>
  ),
}))
vi.mock("@/lib/sessao", () => ({
  useSessao: () => ({ lojaId: "loja-1", situacaoAgente: mocks.situacao, admin: mocks.admin }),
}))

const cliente = { GET: mocks.GET }

beforeEach(() => {
  mocks.situacao = "liberado"
  mocks.admin = false
  mocks.pathname = "/kanban"
  mocks.GET.mockReset()
  mocks.GET.mockResolvedValue({ data: { concluidas: 3, total: 8 }, response: new Response(null, { status: 200 }) })
})

describe("AvisoSituacao", () => {
  it("o admin não vê o aviso, mesmo com a loja escolhida aguardando onboarding", () => {
    mocks.admin = true
    mocks.situacao = "aguardando_onboarding"
    const { container } = render(<AvisoSituacao cliente={cliente as never} />)
    expect(container).toBeEmptyDOMElement()
    expect(mocks.GET).not.toHaveBeenCalled()
  })

  it("aguardando onboarding: texto, progresso e botão Continuar", async () => {
    mocks.situacao = "aguardando_onboarding"
    render(<AvisoSituacao cliente={cliente as never} />)

    expect(screen.getByText("Complete o onboarding da sua loja")).toBeInTheDocument()
    expect(await screen.findByRole("progressbar")).toHaveAttribute("aria-valuenow", "3")
    expect(screen.getByRole("progressbar")).toHaveAttribute("aria-valuemax", "8")
    expect(screen.getByRole("link", { name: "Continuar" })).toHaveAttribute("href", "/onboarding")
    expect(mocks.GET).toHaveBeenCalledWith("/lojas/{loja_id}/onboarding", {
      params: { path: { loja_id: "loja-1" } },
    })
  })

  it("aguardando onboarding na própria /onboarding: sem barra, sem botão e sem buscar o progresso", async () => {
    mocks.situacao = "aguardando_onboarding"
    mocks.pathname = "/onboarding"
    render(<AvisoSituacao cliente={cliente as never} />)

    expect(screen.getByText("Complete o onboarding da sua loja")).toBeInTheDocument()
    expect(screen.queryByRole("progressbar")).toBeNull()
    expect(screen.queryByRole("link", { name: "Continuar" })).toBeNull()
    expect(mocks.GET).not.toHaveBeenCalled()
  })

  it("trocar de rota busca o progresso de novo e atualiza a barra", async () => {
    mocks.situacao = "aguardando_onboarding"
    const { rerender } = render(<AvisoSituacao cliente={cliente as never} />)
    expect(await screen.findByRole("progressbar")).toHaveAttribute("aria-valuenow", "3")

    mocks.GET.mockResolvedValue({ data: { concluidas: 5, total: 8 }, response: new Response(null, { status: 200 }) })
    mocks.pathname = "/estoque"
    rerender(<AvisoSituacao cliente={cliente as never} />)

    await waitFor(() => expect(screen.getByRole("progressbar")).toHaveAttribute("aria-valuenow", "5"))
    expect(mocks.GET).toHaveBeenCalledTimes(2)
  })

  it("falha ao buscar o progresso: mantém o aviso sem a barra", async () => {
    mocks.situacao = "aguardando_onboarding"
    mocks.GET.mockRejectedValue(new Error("rede"))
    render(<AvisoSituacao cliente={cliente as never} />)

    await waitFor(() => expect(mocks.GET).toHaveBeenCalled())
    expect(screen.getByText("Complete o onboarding da sua loja")).toBeInTheDocument()
    expect(screen.queryByRole("progressbar")).toBeNull()
  })

  it("aguardando liberação: avisa da reunião e não busca o progresso", () => {
    mocks.situacao = "aguardando_liberacao"
    render(<AvisoSituacao cliente={cliente as never} />)

    expect(
      screen.getByText("Aguardando liberação: a IA começa a atender depois da reunião com a nossa equipe"),
    ).toBeInTheDocument()
    expect(mocks.GET).not.toHaveBeenCalled()
    expect(screen.queryByRole("link", { name: "Continuar" })).toBeNull()
  })

  it("suspenso: avisa que o atendimento está pausado", () => {
    mocks.situacao = "suspenso"
    render(<AvisoSituacao cliente={cliente as never} />)
    expect(screen.getByText("O atendimento da IA está pausado. Fale com a equipe EquAItor")).toBeInTheDocument()
  })

  it("liberado com a garantia cadastrada: nenhum aviso", async () => {
    mocks.GET.mockResolvedValue({
      data: { concluidas: 8, total: 8, abas: [{ aba: "loja", pendencias: [] }] },
      response: new Response(null, { status: 200 }),
    })
    const { container } = render(<AvisoSituacao cliente={cliente as never} />)
    await waitFor(() => expect(mocks.GET).toHaveBeenCalled())
    expect(container).toBeEmptyDOMElement()
  })

  it("liberado sem garantia: faixa com o atalho para o perfil da loja", async () => {
    mocks.GET.mockResolvedValue({
      data: { concluidas: 7, total: 8, abas: [{ aba: "loja", pendencias: ["Garantia"] }] },
      response: new Response(null, { status: 200 }),
    })
    render(<AvisoSituacao cliente={cliente as never} />)

    expect(await screen.findByText("Cadastre a garantia da loja")).toBeInTheDocument()
    expect(screen.getByRole("link", { name: "Cadastrar" })).toHaveAttribute("href", "/onboarding?passo=loja")
    expect(mocks.GET).toHaveBeenCalledWith("/lojas/{loja_id}/onboarding", {
      params: { path: { loja_id: "loja-1" } },
    })
  })

  it("liberado: falha ao consultar o onboarding não mostra aviso", async () => {
    mocks.GET.mockRejectedValue(new Error("rede"))
    const { container } = render(<AvisoSituacao cliente={cliente as never} />)
    await waitFor(() => expect(mocks.GET).toHaveBeenCalled())
    expect(container).toBeEmptyDOMElement()
  })

  it("admin com a loja liberada sem garantia: nenhum aviso", () => {
    mocks.admin = true
    const { container } = render(<AvisoSituacao cliente={cliente as never} />)
    expect(container).toBeEmptyDOMElement()
    expect(mocks.GET).not.toHaveBeenCalled()
  })
})
