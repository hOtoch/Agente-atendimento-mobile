import { render, screen, waitFor, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { beforeEach, describe, expect, it, vi } from "vitest"

import { lojasFicticias } from "../fixtures"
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

beforeEach(() => {
  for (const m of [mocks.GET, mocks.POST, mocks.push, mocks.escolherLoja, mocks.recarregarLojas]) m.mockReset()
  mocks.recarregarLojas.mockResolvedValue(undefined)
})

async function abrirEPreencher(nome: string, email: string) {
  render(<PaginaLojas />)
  await userEvent.click(screen.getByRole("button", { name: "Nova loja" }))
  const dialogo = await screen.findByRole("dialog", { name: "Nova loja" })
  if (nome) await userEvent.type(within(dialogo).getByLabelText("Nome da loja"), nome)
  if (email) await userEvent.type(within(dialogo).getByLabelText("E-mail do dono"), email)
  return dialogo
}

describe("PaginaLojas: nova loja", () => {
  it("cria a loja e mostra a senha provisória uma vez, com copiar; depois recarrega a lista", async () => {
    mocks.POST.mockResolvedValue({
      data: { loja_id: "x", email: "dono@x.com", senha_provisoria: "Prov-Nova-456" },
      response: new Response(null, { status: 201 }),
    })
    const usuario = userEvent.setup()
    const copiar = vi.spyOn(navigator.clipboard, "writeText").mockResolvedValue()
    render(<PaginaLojas />)
    await usuario.click(screen.getByRole("button", { name: "Nova loja" }))
    const form = await screen.findByRole("dialog", { name: "Nova loja" })
    await usuario.type(within(form).getByLabelText("Nome da loja"), "Loja X")
    await usuario.type(within(form).getByLabelText("E-mail do dono"), "dono@x.com")
    await usuario.click(within(form).getByRole("button", { name: "Criar loja" }))

    const senha = await screen.findByRole("dialog", { name: "Loja criada" })
    expect(mocks.POST).toHaveBeenCalledWith("/admin/lojas", { body: { nome: "Loja X", email: "dono@x.com" } })
    expect(senha).toHaveTextContent("dono@x.com")
    expect(senha).toHaveTextContent("Prov-Nova-456")
    expect(senha).toHaveTextContent("só aparece agora")
    expect(senha).not.toHaveTextContent("primeiro acesso")
    await usuario.click(within(senha).getByRole("button", { name: "Ajuda: Senha provisória" }))
    expect(senha).toHaveTextContent("No primeiro acesso ele escolhe uma nova")
    expect(mocks.recarregarLojas).toHaveBeenCalledTimes(1)
    expect(mocks.escolherLoja).not.toHaveBeenCalled()

    await usuario.click(within(senha).getByRole("button", { name: "Copiar senha" }))
    await waitFor(() => expect(copiar).toHaveBeenCalledWith("Prov-Nova-456"))

    await usuario.click(within(senha).getAllByRole("button", { name: "Fechar" })[0])
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull())
    expect(screen.queryByText("Prov-Nova-456")).toBeNull()
  })

  it("e-mail repetido mostra 'E-mail já cadastrado' e não recarrega nem mostra senha", async () => {
    mocks.POST.mockResolvedValue({
      error: { erros: [{ caminho: "email", mensagem: "Já existe um login com esse e-mail." }], codigo: "email_ja_cadastrado" },
      response: new Response(null, { status: 409 }),
    })
    const dialogo = await abrirEPreencher("Loja X", "dono@x.com")
    await userEvent.click(within(dialogo).getByRole("button", { name: "Criar loja" }))

    expect(await within(dialogo).findByText("E-mail já cadastrado")).toBeInTheDocument()
    expect(mocks.recarregarLojas).not.toHaveBeenCalled()
    expect(screen.queryByRole("dialog", { name: "Loja criada" })).toBeNull()
  })

  it("nome e e-mail vazios mostram o erro dos campos sem chamar a API", async () => {
    const dialogo = await abrirEPreencher("", "")
    await userEvent.click(within(dialogo).getByRole("button", { name: "Criar loja" }))

    expect(within(dialogo).getByText("Informe o nome da loja")).toBeInTheDocument()
    expect(within(dialogo).getByText("Informe o e-mail do dono")).toBeInTheDocument()
    expect(mocks.POST).not.toHaveBeenCalled()
  })

  it("e-mail sem formato válido é recusado antes de chamar a API", async () => {
    const dialogo = await abrirEPreencher("Loja X", "isso-nao-e-email")
    await userEvent.click(within(dialogo).getByRole("button", { name: "Criar loja" }))

    expect(within(dialogo).getByText("Informe um e-mail válido")).toBeInTheDocument()
    expect(mocks.POST).not.toHaveBeenCalled()
  })

  it("422 do servidor mostra a mensagem do campo", async () => {
    mocks.POST.mockResolvedValue({
      error: { erros: [{ caminho: "email", mensagem: "Informe um e-mail válido." }] },
      response: new Response(null, { status: 422 }),
    })
    const dialogo = await abrirEPreencher("Loja X", "a@b.co")
    await userEvent.click(within(dialogo).getByRole("button", { name: "Criar loja" }))

    expect(await within(dialogo).findByRole("alert")).toHaveTextContent("Informe um e-mail válido.")
  })
})
