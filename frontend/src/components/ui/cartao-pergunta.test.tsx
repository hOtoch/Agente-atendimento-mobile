import { render, screen } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { describe, expect, it } from "vitest"

import { CartaoPergunta } from "./cartao-pergunta"

describe("CartaoPergunta", () => {
  it("nomeia o grupo pelo título e descreve por dica e erro", () => {
    render(
      <CartaoPergunta titulo="Quais formas de pagamento?" dica="Marque todas." erro="Escolha ao menos uma.">
        <p>conteúdo</p>
      </CartaoPergunta>,
    )
    const grupo = screen.getByRole("group", { name: "Quais formas de pagamento?" })
    expect(grupo).toHaveAccessibleDescription("Escolha ao menos uma. Marque todas.")
    expect(screen.getByText("conteúdo")).toBeInTheDocument()
  })

  it("sem dica nem erro não descreve nem invalida", () => {
    render(
      <CartaoPergunta titulo="Nome">
        <p>x</p>
      </CartaoPergunta>,
    )
    const grupo = screen.getByRole("group", { name: "Nome" })
    expect(grupo).not.toHaveAttribute("aria-describedby")
  })

  it("children como função recebe as props de acessibilidade", () => {
    render(
      <CartaoPergunta titulo="Pergunta" erro="Erro aqui">
        {(p) => <div data-testid="c" aria-describedby={p["aria-describedby"]} aria-invalid={p["aria-invalid"]} />}
      </CartaoPergunta>,
    )
    expect(screen.getByTestId("c")).toHaveAccessibleDescription("Erro aqui")
  })

  it("ajuda: o ? fica junto do título e o texto só aparece depois do clique", async () => {
    const user = userEvent.setup()
    render(
      <CartaoPergunta titulo="Parcelas sem juros" dica="Quantas vezes." ajuda="Explicação longa. Com detalhes.">
        <p>x</p>
      </CartaoPergunta>,
    )
    expect(screen.queryByText(/Explicação longa/)).not.toBeInTheDocument()
    const botao = screen.getByRole("button", { name: "Ajuda: Parcelas sem juros" })
    expect(botao.parentElement).toBe(screen.getByRole("heading", { name: "Parcelas sem juros" }).parentElement)
    await user.click(botao)
    expect(screen.getByText(/Explicação longa/)).toBeVisible()
    const grupo = screen.getByRole("group", { name: "Parcelas sem juros" })
    expect(grupo).toHaveAccessibleDescription(/Quantas vezes\./)
    expect(grupo).toHaveAccessibleDescription(/Explicação longa/)
    await user.click(botao)
    expect(grupo).toHaveAccessibleDescription("Quantas vezes.")
  })

  it("ajuda sozinha não cria descrição enquanto fechada", () => {
    render(
      <CartaoPergunta titulo="Nome" ajuda="Texto">
        <p>x</p>
      </CartaoPergunta>,
    )
    expect(screen.getByRole("group", { name: "Nome" })).not.toHaveAttribute("aria-describedby")
  })
})
