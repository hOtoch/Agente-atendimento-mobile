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

const EM_USO = {
  numero: 3,
  situacao: "aprovado",
  respostas: { tom: "descontraido", emoji: "poucos", ritmo: "direto", rapport: true },
  motivo_recusa: null,
  texto_prompt: "VOZ DA LOJA\n- Tom de partida: descontraído",
  criado_em: "2026-12-05T15:00:00Z",
  enviado_por_email: "alfa@exemplo.com",
  aceite_em: "2026-12-05T15:00:00Z",
  aceite_texto: "Entendo que as frases são responsabilidade da loja.",
  aprovado_em: "2026-12-05T15:00:00Z",
}

function perfil(versao: Record<string, unknown> = EM_USO) {
  return { data: versao, response: new Response(null, { status: 200 }) }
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

async function abrirDialogo() {
  render(<PaginaLojas />)
  const linha = within(screen.getByRole("listitem", { name: "Loja Alfa" }))
  await userEvent.click(linha.getByRole("button", { name: "Derrubar perfil" }))
  return screen.findByRole("dialog", { name: "Derrubar perfil: Loja Alfa" })
}

describe("PaginaLojas: derrubar perfil", () => {
  it("mostra a versão em uso, quem enviou e o aceite", async () => {
    const dialogo = await abrirDialogo()

    expect(await within(dialogo).findByText("Versão 3")).toBeInTheDocument()
    expect(mocks.GET).toHaveBeenCalledWith("/admin/lojas/{id}/perfil", { params: { path: { id: ID_A } } })
    expect(dialogo).toHaveTextContent("Enviado por alfa@exemplo.com")
    expect(dialogo).toHaveTextContent("Aceite em 05/12/2026")
    expect(within(dialogo).getByRole("region", { name: "Texto que a IA recebe" })).toHaveTextContent(
      "Tom de partida: descontraído",
    )
    expect(within(dialogo).getByRole("button", { name: "Derrubar perfil" })).toBeInTheDocument()
  })

  it("não oferece aprovar nem fala de teste ou análise", async () => {
    const dialogo = await abrirDialogo()
    await within(dialogo).findByText("Versão 3")

    expect(within(dialogo).queryByRole("button", { name: /Aprovar|Recusar/ })).toBeNull()
    expect(dialogo.textContent).not.toMatch(/teste|análise|tentativa/i)
  })

  it("versão sem aceite (anterior à regra) avisa isso", async () => {
    mocks.GET.mockResolvedValue(perfil({ ...EM_USO, enviado_por_email: null, aceite_em: null, aceite_texto: null }))
    const dialogo = await abrirDialogo()

    expect(await within(dialogo).findByText("Versão 3")).toBeInTheDocument()
    expect(dialogo).toHaveTextContent("Sem aceite (versão anterior à regra)")
  })

  it("loja sem perfil em uso (404) mostra o aviso e não oferece derrubar", async () => {
    mocks.GET.mockResolvedValue(
      falha(404, { erros: [{ caminho: "perfil", mensagem: "Sem perfil em uso." }], codigo: "sem_perfil_em_uso" }),
    )
    const dialogo = await abrirDialogo()

    expect(await within(dialogo).findByText("Esta loja não tem perfil em uso.")).toBeInTheDocument()
    expect(within(dialogo).queryByRole("button", { name: "Derrubar perfil" })).toBeNull()
  })

  it("falha ao carregar mostra a mensagem e permite tentar de novo", async () => {
    mocks.GET.mockResolvedValueOnce(falha(500, {})).mockResolvedValueOnce(perfil())
    const dialogo = await abrirDialogo()

    expect(await within(dialogo).findByRole("alert")).toHaveTextContent("Não foi possível carregar o perfil")
    await userEvent.click(within(dialogo).getByRole("button", { name: "Tentar de novo" }))
    expect(await within(dialogo).findByText("Versão 3")).toBeInTheDocument()
  })

  it("sem motivo (vazio ou só espaços) o botão não confirma e a API não é chamada", async () => {
    const dialogo = await abrirDialogo()
    await within(dialogo).findByText("Versão 3")

    const confirmar = within(dialogo).getByRole("button", { name: "Derrubar perfil" })
    expect(confirmar).toBeDisabled()
    await userEvent.type(within(dialogo).getByLabelText("Motivo"), "   ")
    expect(confirmar).toBeDisabled()
    await userEvent.click(confirmar)

    expect(mocks.POST).not.toHaveBeenCalled()
  })

  it("com motivo envia o motivo, fecha e recarrega a lista", async () => {
    mocks.POST.mockResolvedValue(ok({ ativo: true, vigente: null, recusada: null, texto_aceite: "x" }))
    const dialogo = await abrirDialogo()
    await within(dialogo).findByText("Versão 3")

    await userEvent.type(within(dialogo).getByLabelText("Motivo"), "frase ofensiva")
    await userEvent.click(within(dialogo).getByRole("button", { name: "Derrubar perfil" }))

    await waitFor(() => expect(mocks.recarregarLojas).toHaveBeenCalledTimes(1))
    expect(mocks.POST).toHaveBeenCalledTimes(1)
    expect(mocks.POST).toHaveBeenCalledWith("/admin/lojas/{id}/perfil/recusar", {
      params: { path: { id: ID_A } },
      body: { motivo: "frase ofensiva" },
    })
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull())
  })

  it("perfil que já caiu (404 ao derrubar) mostra a mensagem e nada muda", async () => {
    mocks.POST.mockResolvedValue(
      falha(404, { erros: [{ caminho: "perfil", mensagem: "Sem perfil em uso." }], codigo: "sem_perfil_em_uso" }),
    )
    const dialogo = await abrirDialogo()
    await within(dialogo).findByText("Versão 3")

    await userEvent.type(within(dialogo).getByLabelText("Motivo"), "frase ofensiva")
    await userEvent.click(within(dialogo).getByRole("button", { name: "Derrubar perfil" }))

    expect(await within(dialogo).findByRole("alert")).toHaveTextContent("Esta loja não tem perfil em uso.")
    expect(mocks.recarregarLojas).not.toHaveBeenCalled()
  })

  it("Cancelar fecha sem chamar a API", async () => {
    const dialogo = await abrirDialogo()
    await within(dialogo).findByText("Versão 3")

    await userEvent.click(within(dialogo).getByRole("button", { name: "Cancelar" }))

    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull())
    expect(mocks.POST).not.toHaveBeenCalled()
  })
})
