import { render, screen, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { describe, expect, it, vi } from "vitest"

import { Capitulos, type ItemCapitulo } from "./capitulos"

const ITENS: ItemCapitulo[] = [
  { id: "loja", titulo: "Sua loja", estado: "pronto" },
  { id: "regras", titulo: "Suas regras", estado: "agora", detalhe: "2 de 4" },
  { id: "conectar", titulo: "Conectar e enviar", estado: "a-seguir" },
]

describe("Capitulos", () => {
  it("lista ordenada de botões, nomeada pelo rótulo", () => {
    render(<Capitulos itens={ITENS} aoEscolher={() => {}} rotulo="Capítulos do onboarding" />)
    const lista = screen.getByRole("list", { name: "Capítulos do onboarding" })
    expect(lista.tagName).toBe("OL")
    expect(within(lista).getAllByRole("button")).toHaveLength(3)
  })

  it("o atual tem aria-current=step e cada estado aparece em texto", () => {
    render(<Capitulos itens={ITENS} aoEscolher={() => {}} rotulo="Capítulos" />)
    const botoes = screen.getAllByRole("button")
    expect(botoes[0]).not.toHaveAttribute("aria-current")
    expect(botoes[1]).toHaveAttribute("aria-current", "step")
    expect(botoes[2]).not.toHaveAttribute("aria-current")
    expect(within(botoes[0]).getByText("Pronto")).toBeInTheDocument()
    expect(within(botoes[1]).getByText("Agora")).toBeInTheDocument()
    expect(within(botoes[2]).getByText("A seguir")).toBeInTheDocument()
    expect(within(botoes[1]).getByText("2 de 4")).toBeInTheDocument()
  })

  it("clicar chama aoEscolher com o id", async () => {
    const user = userEvent.setup()
    const aoEscolher = vi.fn()
    render(<Capitulos itens={ITENS} aoEscolher={aoEscolher} rotulo="Capítulos" />)
    await user.click(screen.getByRole("button", { name: /Conectar e enviar/ }))
    expect(aoEscolher).toHaveBeenCalledWith("conectar")
  })

  it("quebra em vez de rolar de lado em telas estreitas", () => {
    render(<Capitulos itens={ITENS} aoEscolher={() => {}} rotulo="Capítulos" />)
    const lista = screen.getByRole("list", { name: "Capítulos" })
    expect(lista.className).toMatch(/grid/)
    expect(lista.className).not.toMatch(/overflow-x/)
    for (const li of within(lista).getAllByRole("listitem")) expect(li.className).toMatch(/min-w-0/)
  })
})
