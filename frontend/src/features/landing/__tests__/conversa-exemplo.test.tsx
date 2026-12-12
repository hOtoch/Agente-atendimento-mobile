import { render, screen, within } from "@testing-library/react"
import { describe, expect, it } from "vitest"

import { ConversaExemplo } from "../conversa-exemplo"

describe("ConversaExemplo", () => {
  it("mostra o rótulo e a marca da IA", () => {
    render(<ConversaExemplo />)
    expect(screen.getByText("Conversa no WhatsApp")).toBeInTheDocument()
    expect(screen.getByText("IA atendendo")).toBeInTheDocument()
  })

  it("tem as quatro falas, cliente e IA alternados", () => {
    render(<ConversaExemplo />)
    const falas = within(screen.getByRole("list")).getAllByRole("listitem")
    expect(falas.map((f) => f.textContent)).toEqual([
      "Oi, tem iPhone 15 de 128?",
      "Tem sim. No Pix sai por R$ 4.299,00. Quer dar seu usado na troca?",
      "Tenho um iPhone 12, com a tela boa.",
      "Com o seu iPhone 12 na troca, fica R$ 2.899,00 no Pix.",
    ])
    expect(falas.map((f) => f.getAttribute("data-lado"))).toEqual(["cliente", "ia", "cliente", "ia"])
  })

  it("mostra o valor final com a troca e nunca o valor do usado", () => {
    const { container } = render(<ConversaExemplo />)
    const texto = container.textContent ?? ""
    expect(texto).toContain("fica R$ 2.899,00 no Pix")
    expect(texto.match(/R\$ [\d.]+,\d{2}/g)).toEqual(["R$ 4.299,00", "R$ 2.899,00"])
  })

  it("termina com o cartão de passagem para o vendedor", () => {
    render(<ConversaExemplo />)
    expect(screen.getByText("Passamos este cliente para você")).toBeInTheDocument()
    expect(screen.getByText("Venda pronta para o vendedor fechar")).toBeInTheDocument()
  })
})
