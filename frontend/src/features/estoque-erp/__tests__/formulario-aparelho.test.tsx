import { render, screen } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { describe, expect, it, vi } from "vitest"

import { FormularioAparelho } from "../formulario-aparelho"

const MARCAS = ["Apple", "Samsung", "Xiaomi"]
const CAPACIDADES = [64, 128, 256]
const MODELOS = ["iPhone 13", "iPhone 13 Pro", "iPhone 14", "Galaxy S23"]

type Props = Parameters<typeof FormularioAparelho>[0]

function montar(props: Partial<Props> = {}) {
  const aoSalvar = vi.fn()
  const aoCancelar = vi.fn()
  render(
    <FormularioAparelho
      inicial={{}}
      marcas={MARCAS}
      capacidadesGb={CAPACIDADES}
      modelosConhecidos={MODELOS}
      exigeTudo={true}
      aoSalvar={aoSalvar}
      aoCancelar={aoCancelar}
      {...props}
    />,
  )
  return { aoSalvar, aoCancelar }
}

async function escolher(user: ReturnType<typeof userEvent.setup>, campo: string, opcao: string) {
  await user.click(screen.getByRole("combobox", { name: campo }))
  await user.click(await screen.findByRole("option", { name: opcao }))
}

describe("FormularioAparelho", () => {
  it("exige estado quando é o único que falta", async () => {
    const user = userEvent.setup()
    const { aoSalvar } = montar({ inicial: { modelo: "iPhone 13", marca: "Apple", capacidadeGb: 128 } })
    await user.click(screen.getByRole("button", { name: "Salvar" }))
    expect(aoSalvar).not.toHaveBeenCalled()
    expect(screen.getByText("Escolha o estado")).toBeInTheDocument()
    expect(screen.getByRole("radiogroup", { name: "Estado" })).toHaveAttribute("aria-invalid", "true")
  })

  it("aponta todos os campos que faltam", async () => {
    const user = userEvent.setup()
    const { aoSalvar } = montar()
    await user.click(screen.getByRole("button", { name: "Salvar" }))
    expect(aoSalvar).not.toHaveBeenCalled()
    expect(screen.getByText("Informe o modelo")).toBeInTheDocument()
    expect(screen.getByText("Escolha a marca")).toBeInTheDocument()
    expect(screen.getByText("Escolha a capacidade")).toBeInTheDocument()
    expect(screen.getByText("Escolha o estado")).toBeInTheDocument()
    expect(screen.getByRole("textbox", { name: "Modelo" })).toHaveAttribute("aria-invalid", "true")
    expect(screen.getByRole("textbox", { name: "Modelo" })).toHaveAccessibleDescription("Informe o modelo")
  })

  it("devolve os valores em aoSalvar quando tudo está preenchido", async () => {
    const user = userEvent.setup()
    const { aoSalvar } = montar()
    await user.type(screen.getByRole("textbox", { name: "Modelo" }), "iPhone 14")
    await escolher(user, "Marca", "Apple")
    await escolher(user, "Capacidade", "128 GB")
    await user.click(screen.getByRole("radio", { name: "Seminovo" }))
    await user.type(screen.getByRole("textbox", { name: "Cor" }), "Azul")
    await user.click(screen.getByRole("button", { name: "Salvar" }))
    expect(aoSalvar).toHaveBeenCalledWith({
      modelo: "iPhone 14",
      marca: "Apple",
      capacidadeGb: 128,
      condicao: "seminovo",
      cor: "Azul",
    })
  })

  it("parte dos valores iniciais e a cor é opcional", async () => {
    const user = userEvent.setup()
    const { aoSalvar } = montar({
      inicial: { modelo: "iPhone 13", marca: "Apple", capacidadeGb: 256, condicao: "novo" },
    })
    expect(screen.getByRole("textbox", { name: "Modelo" })).toHaveValue("iPhone 13")
    expect(screen.getByRole("radio", { name: "Novo" })).toBeChecked()
    await user.click(screen.getByRole("button", { name: "Salvar" }))
    expect(aoSalvar).toHaveBeenCalledWith({
      modelo: "iPhone 13",
      marca: "Apple",
      capacidadeGb: 256,
      condicao: "novo",
    })
  })

  it("sem exigeTudo salva só o que mudou", async () => {
    const user = userEvent.setup()
    const { aoSalvar } = montar({
      exigeTudo: false,
      inicial: { modelo: "iPhone 13", marca: "Apple", capacidadeGb: 128, condicao: "novo" },
    })
    const modelo = screen.getByRole("textbox", { name: "Modelo" })
    await user.clear(modelo)
    await user.type(modelo, "iPhone 14")
    await user.click(screen.getByRole("button", { name: "Salvar" }))
    expect(aoSalvar).toHaveBeenCalledWith({ modelo: "iPhone 14" })
  })

  it("sem exigeTudo aceita salvar com campos vazios", async () => {
    const user = userEvent.setup()
    const { aoSalvar } = montar({ exigeTudo: false, inicial: {} })
    await user.type(screen.getByRole("textbox", { name: "Cor" }), "Preto")
    await user.click(screen.getByRole("button", { name: "Salvar" }))
    expect(aoSalvar).toHaveBeenCalledWith({ cor: "Preto" })
  })

  it("sugere modelos conhecidos enquanto digita e preenche ao escolher", async () => {
    const user = userEvent.setup()
    montar()
    await user.type(screen.getByRole("textbox", { name: "Modelo" }), "iphone 13")
    expect(screen.getByRole("button", { name: "iPhone 13 Pro" })).toBeInTheDocument()
    expect(screen.queryByRole("button", { name: "Galaxy S23" })).not.toBeInTheDocument()
    await user.click(screen.getByRole("button", { name: "iPhone 13 Pro" }))
    expect(screen.getByRole("textbox", { name: "Modelo" })).toHaveValue("iPhone 13 Pro")
    expect(screen.queryByRole("button", { name: "iPhone 14" })).not.toBeInTheDocument()
  })

  it("marca os campos que o servidor recusou", () => {
    montar({
      inicial: { modelo: "iPhone 13", marca: "Apple", capacidadeGb: 128, condicao: "novo" },
      erroCampos: ["capacidade_incerta", "marca"],
    })
    expect(screen.getByText("Escolha a capacidade")).toBeInTheDocument()
    expect(screen.getByText("Escolha a marca")).toBeInTheDocument()
    expect(screen.queryByText("Informe o modelo")).not.toBeInTheDocument()
  })

  it("chama aoCancelar", async () => {
    const user = userEvent.setup()
    const { aoCancelar } = montar()
    await user.click(screen.getByRole("button", { name: "Cancelar" }))
    expect(aoCancelar).toHaveBeenCalledTimes(1)
  })
})
