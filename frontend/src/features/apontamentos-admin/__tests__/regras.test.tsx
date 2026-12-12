import { render, screen, waitFor, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { beforeEach, describe, expect, it, vi } from "vitest"

import { Apontamentos } from "../apontamentos"
import { LOJA_A, regra, regras } from "../fixtures"
import { preparar } from "./servidor"

const mocks = vi.hoisted(() => ({
  GET: vi.fn(),
  POST: vi.fn(),
  PUT: vi.fn(),
  DELETE: vi.fn(),
  toast: { erro: vi.fn(), sucesso: vi.fn() },
}))

vi.mock("@/lib/api", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/lib/api")>()),
  api: { GET: mocks.GET, POST: mocks.POST, PUT: mocks.PUT, DELETE: mocks.DELETE },
}))
vi.mock("@/components/ui/toast", () => ({ toast: mocks.toast }))

beforeEach(() => {
  for (const m of [mocks.GET, mocks.POST, mocks.PUT, mocks.DELETE, mocks.toast.erro, mocks.toast.sucesso]) m.mockReset()
})

async function abrirEditor() {
  render(<Apontamentos />)
  await userEvent.click(await screen.findByRole("combobox", { name: "Loja" }))
  await userEvent.click(await screen.findByRole("option", { name: "Loja Alfa" }))
  await userEvent.click(await screen.findByRole("button", { name: "Regras da loja" }))
  return await screen.findByRole("dialog")
}

describe("Editor de regras da loja", () => {
  it("lista as regras e o total de 30", async () => {
    preparar(mocks, { regras: { [LOJA_A]: [regra(), regra({ id: "r2", texto: "Sempre diga o prazo." })] } })
    const editor = await abrirEditor()
    expect(await within(editor).findByText("Nunca prometa garantia além de 90 dias.")).toBeInTheDocument()
    expect(within(editor).getByText("Sempre diga o prazo.")).toBeInTheDocument()
    expect(within(editor).getByText("2 de 30 regras")).toBeInTheDocument()
  })

  it("cria uma regra", async () => {
    const estado = preparar(mocks)
    const editor = await abrirEditor()
    await userEvent.type(await within(editor).findByRole("textbox", { name: "Nova regra" }), "Não fale de preço sem consultar.")
    await userEvent.click(within(editor).getByRole("button", { name: "Adicionar regra" }))
    expect(await within(editor).findByText("Não fale de preço sem consultar.")).toBeInTheDocument()
    expect(mocks.POST).toHaveBeenCalledWith("/admin/lojas/{id}/regras-equipe", {
      params: { path: { id: LOJA_A } },
      body: { texto: "Não fale de preço sem consultar." },
    })
    expect(estado.regras[LOJA_A]).toHaveLength(1)
    expect(within(editor).getByRole("textbox", { name: "Nova regra" })).toHaveValue("")
  })

  it("nova regra aceita até 300 caracteres", async () => {
    preparar(mocks)
    const editor = await abrirEditor()
    expect(await within(editor).findByRole("textbox", { name: "Nova regra" })).toHaveAttribute("maxlength", "300")
  })

  it("edita uma regra", async () => {
    preparar(mocks, { regras: { [LOJA_A]: [regra()] } })
    const editor = await abrirEditor()
    await userEvent.click(await within(editor).findByRole("button", { name: /^Editar regra/ }))
    const campo = within(editor).getByRole("textbox", { name: "Editar regra" })
    await userEvent.clear(campo)
    await userEvent.type(campo, "Garantia de 90 dias, sempre.")
    await userEvent.click(within(editor).getByRole("button", { name: "Salvar" }))
    expect(await within(editor).findByText("Garantia de 90 dias, sempre.")).toBeInTheDocument()
    expect(mocks.PUT).toHaveBeenCalledWith("/admin/lojas/{id}/regras-equipe/{regra_id}", {
      params: { path: { id: LOJA_A, regra_id: "00000000-0000-4000-8000-0000000000e1" } },
      body: { texto: "Garantia de 90 dias, sempre." },
    })
  })

  it("apaga uma regra depois de confirmar", async () => {
    const estado = preparar(mocks, { regras: { [LOJA_A]: [regra()] } })
    const editor = await abrirEditor()
    await userEvent.click(await within(editor).findByRole("button", { name: /^Apagar regra/ }))
    const confirmacao = (await screen.findAllByRole("dialog")).at(-1)!
    expect(mocks.DELETE).not.toHaveBeenCalled()
    await userEvent.click(within(confirmacao).getByRole("button", { name: "Apagar" }))
    await waitFor(() => expect(estado.regras[LOJA_A]).toHaveLength(0))
    expect(await within(editor).findByText("Nenhuma regra nesta loja")).toBeInTheDocument()
  })

  it("com 30 regras avisa e não deixa adicionar", async () => {
    preparar(mocks, { regras: { [LOJA_A]: regras(30) } })
    const editor = await abrirEditor()
    expect(await within(editor).findByText("30 de 30 regras")).toBeInTheDocument()
    expect(within(editor).getByText("A loja já tem 30 regras. Apague uma antes.")).toBeInTheDocument()
    expect(within(editor).getByRole("button", { name: "Adicionar regra" })).toBeDisabled()
  })

  it("erro do servidor ao criar aparece na tela", async () => {
    const estado = preparar(mocks)
    estado.falhaRegra = { codigo: "limite_regras", caminho: "regra", mensagem: "Limite." }
    const editor = await abrirEditor()
    await userEvent.type(await within(editor).findByRole("textbox", { name: "Nova regra" }), "Uma regra.")
    await userEvent.click(within(editor).getByRole("button", { name: "Adicionar regra" }))
    expect(await within(editor).findByRole("alert")).toHaveTextContent("A loja já tem 30 regras. Apague uma antes.")
  })

  it("texto maior que 300 recusado pelo servidor (422) mostra a mensagem", async () => {
    const estado = preparar(mocks)
    estado.falhaRegra = { caminho: "texto", mensagem: "A regra deve ter até 300 caracteres." }
    const editor = await abrirEditor()
    await userEvent.type(await within(editor).findByRole("textbox", { name: "Nova regra" }), "Uma regra.")
    await userEvent.click(within(editor).getByRole("button", { name: "Adicionar regra" }))
    expect(await within(editor).findByRole("alert")).toHaveTextContent("A regra deve ter até 300 caracteres.")
  })
})
