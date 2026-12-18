import { render, screen, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { describe, expect, it, vi } from "vitest"

import { TrilhaEtapas, type GrupoTrilha } from "./trilha-etapas"

const GRUPOS: GrupoTrilha[] = [
  {
    titulo: "Sua loja",
    itens: [
      { id: "negocio", rotulo: "Negócio", estado: "feita" },
      { id: "loja", rotulo: "Loja", estado: "feita" },
    ],
  },
  {
    titulo: "Seus preços",
    itens: [
      { id: "vendedores", rotulo: "Vendedores", estado: "agora" },
      { id: "taxas", rotulo: "Taxas", estado: "falta" },
      { id: "entrega", rotulo: "Entrega", estado: "falta", opcional: true },
    ],
  },
]

function montar(extra: Partial<Parameters<typeof TrilhaEtapas>[0]> = {}) {
  const aoEscolher = vi.fn()
  render(
    <TrilhaEtapas
      grupos={GRUPOS}
      progresso={{ atual: 7, total: 10 }}
      aoEscolher={aoEscolher}
      rotulo="Etapas do cadastro"
      {...extra}
    />,
  )
  return { aoEscolher }
}

describe("TrilhaEtapas", () => {
  it("mostra os títulos dos grupos e, em cada item, o rótulo e a palavra do estado", () => {
    montar()
    expect(screen.getByText("Sua loja")).toBeInTheDocument()
    expect(screen.getByText("Seus preços")).toBeInTheDocument()
    const nav = screen.getByRole("navigation", { name: "Etapas do cadastro" })
    const negocio = within(nav).getByRole("button", { name: /Negócio/ })
    expect(negocio).toHaveTextContent("Feita")
    expect(within(nav).getByRole("button", { name: /^Vendedores/ })).toHaveTextContent("Agora")
    expect(within(nav).getByRole("button", { name: /Taxas/ })).toHaveTextContent("Falta")
    expect(within(nav).queryByText("Na reunião")).not.toBeInTheDocument()
    expect(within(nav).getByRole("button", { name: /Entrega/ })).toHaveTextContent("Falta")
  })

  it("só o item agora leva aria-current=step", () => {
    montar()
    const atuais = screen.getAllByRole("button", { current: "step" })
    expect(atuais).toHaveLength(1)
    expect(atuais[0]).toHaveTextContent("Vendedores")
  })

  it("item opcional mostra o selo opcional", () => {
    montar()
    expect(within(screen.getByRole("button", { name: /Entrega/ })).getByText("opcional")).toBeInTheDocument()
    expect(within(screen.getByRole("button", { name: /Negócio/ })).queryByText("opcional")).toBeNull()
  })

  it("clicar num item chama aoEscolher com o id", async () => {
    const user = userEvent.setup()
    const { aoEscolher } = montar()
    await user.click(screen.getByRole("button", { name: /Taxas/ }))
    expect(aoEscolher).toHaveBeenCalledWith("taxas")
  })

  it("mostra o progresso 7 de 10 prontas, com a barra", () => {
    montar()
    expect(screen.getByText("7 de 10 prontas")).toBeInTheDocument()
    const barra = screen.getByRole("progressbar")
    expect(barra).toHaveAttribute("aria-valuenow", "7")
    expect(barra).toHaveAttribute("aria-valuemax", "10")
  })

  it("no celular, o botão Etapa N de M com o rótulo da atual abre e fecha a lista", async () => {
    const user = userEvent.setup()
    montar()
    const botao = screen.getByRole("button", { name: "Etapa 3 de 5 · Vendedores" })
    expect(botao).toHaveAttribute("aria-expanded", "false")
    const lista = document.getElementById(botao.getAttribute("aria-controls") ?? "")
    expect(lista).not.toBeNull()
    expect(lista).toHaveAttribute("data-aberta", "false")
    await user.click(botao)
    expect(botao).toHaveAttribute("aria-expanded", "true")
    expect(lista).toHaveAttribute("data-aberta", "true")
    await user.click(botao)
    expect(botao).toHaveAttribute("aria-expanded", "false")
  })

  it("escolher um item fecha a lista no celular", async () => {
    const user = userEvent.setup()
    const { aoEscolher } = montar()
    const botao = screen.getByRole("button", { name: /^Etapa 3 de 5/ })
    await user.click(botao)
    await user.click(screen.getByRole("button", { name: /Loja/ }))
    expect(aoEscolher).toHaveBeenCalledWith("loja")
    expect(botao).toHaveAttribute("aria-expanded", "false")
  })
})
