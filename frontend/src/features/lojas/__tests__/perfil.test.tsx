import { render, screen, waitFor, within } from "@testing-library/react"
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
}))

vi.mock("@/lib/api", async (importOriginal) => {
  const real = await importOriginal<typeof import("@/lib/api")>()
  return { ...real, api: { GET: mocks.GET, POST: mocks.POST } }
})

vi.mock("@/lib/sessao", () => ({
  useSessao: () => ({
    admin: true,
    lojasDoAdmin: lojasFicticias(),
    escolherLoja: mocks.escolherLoja,
    recarregarLojas: mocks.recarregarLojas,
  }),
}))

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: mocks.push }),
  useSearchParams: () => ({ get: () => null }),
}))

const EM_ANALISE = { versao: 3, tentativas: 2, falha: "controle do juiz falhou", testado: true }

function perfil(emAnalise: typeof EM_ANALISE | null = EM_ANALISE) {
  return { data: { em_analise: emAnalise, vigente_versao: 2 }, response: new Response(null, { status: 200 }) }
}

function ok(data: unknown) {
  return { data, response: new Response(null, { status: 200 }) }
}

function falha(status: number, corpo: Record<string, unknown>) {
  return { error: corpo, response: new Response(null, { status }) }
}

beforeEach(() => {
  for (const m of [mocks.GET, mocks.POST, mocks.push, mocks.escolherLoja, mocks.recarregarLojas]) m.mockReset()
  mocks.recarregarLojas.mockResolvedValue(undefined)
  mocks.GET.mockResolvedValue(perfil())
})

async function abrirPerfil() {
  render(<PaginaLojas />)
  const linha = within(screen.getByRole("listitem", { name: "Loja Alfa" }))
  await userEvent.click(linha.getByRole("button", { name: "Revisar perfil" }))
  return screen.findByRole("dialog", { name: "Perfil em análise: Loja Alfa" })
}

describe("PaginaLojas: perfil em análise", () => {
  it("mostra versão, tentativas e a falha do teste automático", async () => {
    const dialogo = await abrirPerfil()

    expect(await within(dialogo).findByText("Versão 3")).toBeInTheDocument()
    expect(mocks.GET).toHaveBeenCalledWith("/admin/lojas/{id}/perfil", { params: { path: { id: ID_A } } })
    expect(dialogo).toHaveTextContent("Tentativas do teste: 2")
    expect(dialogo).toHaveTextContent("controle do juiz falhou")
    expect(within(dialogo).getByRole("button", { name: "Aprovar" })).toBeInTheDocument()
    expect(within(dialogo).getByRole("button", { name: "Recusar" })).toBeInTheDocument()
  })

  it("versão sem resultado do teste avisa que não foi testada", async () => {
    mocks.GET.mockResolvedValue(perfil({ versao: 4, tentativas: 3, falha: "sem resultado (erro do testador)", testado: false }))
    const dialogo = await abrirPerfil()

    expect(await within(dialogo).findByText("Versão 4")).toBeInTheDocument()
    expect(dialogo).toHaveTextContent("Ainda sem resultado do teste")
  })

  it("sem versão em análise mostra o aviso e não oferece aprovar", async () => {
    mocks.GET.mockResolvedValue(perfil(null))
    const dialogo = await abrirPerfil()

    expect(await within(dialogo).findByText("Nenhuma versão em análise")).toBeInTheDocument()
    expect(within(dialogo).queryByRole("button", { name: "Aprovar" })).toBeNull()
  })

  it("falha ao carregar mostra a mensagem e permite tentar de novo", async () => {
    mocks.GET.mockResolvedValueOnce(falha(500, {})).mockResolvedValueOnce(perfil())
    const dialogo = await abrirPerfil()

    expect(await within(dialogo).findByRole("alert")).toHaveTextContent("Não foi possível carregar o perfil")
    await userEvent.click(within(dialogo).getByRole("button", { name: "Tentar de novo" }))
    expect(await within(dialogo).findByText("Versão 3")).toBeInTheDocument()
  })

  it("aprovar chama a API sem forcar, fecha e recarrega a lista", async () => {
    mocks.POST.mockResolvedValue(ok({ versao: 3, situacao: "aprovado" }))
    const dialogo = await abrirPerfil()
    await within(dialogo).findByText("Versão 3")

    await userEvent.click(within(dialogo).getByRole("button", { name: "Aprovar" }))

    await waitFor(() => expect(mocks.recarregarLojas).toHaveBeenCalledTimes(1))
    expect(mocks.POST).toHaveBeenCalledWith("/admin/lojas/{id}/perfil/aprovar", {
      params: { path: { id: ID_A } },
      body: { forcar: false },
    })
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull())
  })

  it("aprovação bloqueada (409) mostra os casos e pede confirmação extra; confirmando aprova com forcar", async () => {
    mocks.POST.mockResolvedValueOnce(
      falha(409, { erros: [{ caminho: "perfil", mensagem: "bloqueada" }], codigo: "aprovacao_bloqueada", casos: ["caso_7", "caso_9"] }),
    ).mockResolvedValueOnce(ok({ versao: 3, situacao: "aprovado" }))
    const dialogo = await abrirPerfil()
    await within(dialogo).findByText("Versão 3")

    await userEvent.click(within(dialogo).getByRole("button", { name: "Aprovar" }))

    const extra = await screen.findByRole("dialog", { name: "Aprovar mesmo assim?" })
    expect(extra).toHaveTextContent("caso_7")
    expect(extra).toHaveTextContent("caso_9")
    expect(mocks.recarregarLojas).not.toHaveBeenCalled()

    await userEvent.click(within(extra).getByRole("button", { name: "Aprovar mesmo assim" }))

    await waitFor(() => expect(mocks.recarregarLojas).toHaveBeenCalledTimes(1))
    expect(mocks.POST).toHaveBeenLastCalledWith("/admin/lojas/{id}/perfil/aprovar", {
      params: { path: { id: ID_A } },
      body: { forcar: true },
    })
  })

  it("sem versão em análise no servidor (404) mostra a mensagem e nada muda", async () => {
    mocks.POST.mockResolvedValue(
      falha(404, { erros: [{ caminho: "perfil", mensagem: "Não há versão em análise." }], codigo: "sem_versao_em_analise" }),
    )
    const dialogo = await abrirPerfil()
    await within(dialogo).findByText("Versão 3")

    await userEvent.click(within(dialogo).getByRole("button", { name: "Aprovar" }))

    expect(await within(dialogo).findByRole("alert")).toHaveTextContent("Não há versão em análise.")
    expect(mocks.recarregarLojas).not.toHaveBeenCalled()
  })

  it("recusar exige o motivo: vazio mostra o erro e não chama a API", async () => {
    const dialogo = await abrirPerfil()
    await within(dialogo).findByText("Versão 3")

    await userEvent.click(within(dialogo).getByRole("button", { name: "Recusar" }))
    await userEvent.click(within(dialogo).getByRole("button", { name: "Confirmar recusa" }))

    expect(within(dialogo).getByText("Informe o motivo da recusa")).toBeInTheDocument()
    expect(mocks.POST).not.toHaveBeenCalled()
  })

  it("recusar com motivo envia o motivo, fecha e recarrega a lista", async () => {
    mocks.POST.mockResolvedValue(ok({ versao: 3, situacao: "recusado" }))
    const dialogo = await abrirPerfil()
    await within(dialogo).findByText("Versão 3")

    await userEvent.click(within(dialogo).getByRole("button", { name: "Recusar" }))
    await userEvent.type(within(dialogo).getByLabelText("Motivo da recusa"), "tom agressivo")
    await userEvent.click(within(dialogo).getByRole("button", { name: "Confirmar recusa" }))

    await waitFor(() => expect(mocks.recarregarLojas).toHaveBeenCalledTimes(1))
    expect(mocks.POST).toHaveBeenCalledWith("/admin/lojas/{id}/perfil/recusar", {
      params: { path: { id: ID_A } },
      body: { motivo: "tom agressivo" },
    })
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull())
  })
})
