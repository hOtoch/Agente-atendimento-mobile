import { render, screen } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { describe, expect, it } from "vitest"

import { Campo } from "./campo"
import { Input } from "./input"

describe("Campo", () => {
  it("liga rótulo, dica e erro ao controle", () => {
    render(
      <Campo label="Nome da loja" dica="Como aparece para o cliente." erro="Informe o nome.">
        {(p) => <Input {...p} />}
      </Campo>,
    )
    const input = screen.getByLabelText("Nome da loja")
    expect(input).toHaveAttribute("aria-invalid", "true")
    expect(input).toHaveAccessibleDescription("Informe o nome. Como aparece para o cliente.")
  })

  it("sem erro nem dica o controle não fica inválido nem descrito", () => {
    render(<Campo label="Endereço">{(p) => <Input {...p} />}</Campo>)
    const input = screen.getByLabelText("Endereço")
    expect(input).not.toHaveAttribute("aria-invalid")
    expect(input).not.toHaveAttribute("aria-describedby")
  })

  it("ajuda: o ? fica junto do rótulo, fechada por padrão, e entra no aria-describedby ao abrir", async () => {
    const user = userEvent.setup()
    render(
      <Campo label="Taxa" dica="Em %." erro="Informe a taxa." ajuda="Explicação longa. Com detalhes.">
        {(p) => <Input {...p} />}
      </Campo>,
    )
    const input = screen.getByLabelText("Taxa")
    expect(screen.queryByText(/Explicação longa/)).not.toBeInTheDocument()
    expect(input).toHaveAccessibleDescription("Informe a taxa. Em %.")
    const botao = screen.getByRole("button", { name: "Ajuda: Taxa" })
    expect(botao.parentElement).toBe(screen.getByText("Taxa", { selector: "label" }).parentElement)
    await user.click(botao)
    expect(screen.getByText(/Explicação longa/)).toBeVisible()
    expect(input).toHaveAccessibleDescription(/Informe a taxa\. Em %\. Explicação longa/)
    await user.click(botao)
    expect(input).toHaveAccessibleDescription("Informe a taxa. Em %.")
  })

  it("o rótulo continua sendo o nome do controle com a ajuda presente", () => {
    render(
      <Campo label="Prazo" ajuda="Texto">
        {(p) => <Input {...p} />}
      </Campo>,
    )
    expect(screen.getByRole("textbox", { name: "Prazo" })).toBeInTheDocument()
  })
})
