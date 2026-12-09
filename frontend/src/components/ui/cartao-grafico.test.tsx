import { render, screen } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { describe, expect, it } from "vitest"

import { CartaoGrafico } from "./cartao-grafico"

describe("CartaoGrafico", () => {
  it("com ajuda e destaque: botão de ajuda, número em destaque e sem descrição", async () => {
    const user = userEvent.setup()
    const { container } = render(
      <CartaoGrafico
        titulo="Conversas por dia"
        ajuda="Conversas novas somadas no período."
        destaque={{ valor: "12", rotulo: "no período" }}
      >
        <div>grafico</div>
      </CartaoGrafico>,
    )
    const botao = screen.getByRole("button", { name: "Ajuda: Conversas por dia" })
    expect(screen.getByText("12")).toBeVisible()
    expect(screen.getByText("no período")).toBeVisible()
    expect(container.querySelector("[data-slot='card-description']")).toBeNull()
    expect(screen.queryByText(/somadas/)).not.toBeInTheDocument()
    await user.click(botao)
    expect(screen.getByText(/somadas no período/)).toBeVisible()
  })

  it("chamada antiga (só descrição) continua funcionando", () => {
    render(
      <CartaoGrafico titulo="Barras" descricao="Uma série.">
        <div />
      </CartaoGrafico>,
    )
    expect(screen.getByText("Uma série.")).toBeVisible()
    expect(screen.queryByRole("button", { name: /Ajuda/ })).not.toBeInTheDocument()
  })
})
