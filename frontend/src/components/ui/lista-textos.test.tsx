import { render, screen } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { useState } from "react"
import { describe, expect, it } from "vitest"

import { ListaTextos } from "./lista-textos"

function Exemplo({ inicial = [] as string[], max = 3 }) {
  const [valor, setValor] = useState(inicial)
  return (
    <ListaTextos
      rotulo="Expressão"
      rotuloAdicionar="Adicionar expressão"
      valor={valor}
      onChange={setValor}
      max={max}
      tamanhoMax={30}
    />
  )
}

describe("ListaTextos", () => {
  it("começa só com o botão de adicionar e cria um campo por clique", async () => {
    const user = userEvent.setup()
    render(<Exemplo />)
    expect(screen.queryByRole("textbox")).not.toBeInTheDocument()
    await user.click(screen.getByRole("button", { name: "Adicionar expressão" }))
    await user.type(screen.getByRole("textbox", { name: "Expressão 1" }), "show")
    expect(screen.getByRole("textbox", { name: "Expressão 1" })).toHaveValue("show")
  })

  it("some com o botão ao chegar no máximo e respeita o tamanho", async () => {
    const user = userEvent.setup()
    render(<Exemplo inicial={["a", "b"]} max={3} />)
    await user.click(screen.getByRole("button", { name: "Adicionar expressão" }))
    expect(screen.queryByRole("button", { name: "Adicionar expressão" })).not.toBeInTheDocument()
    expect(screen.getByRole("textbox", { name: "Expressão 3" })).toHaveAttribute("maxlength", "30")
  })

  it("remove um item e volta a oferecer o botão", async () => {
    const user = userEvent.setup()
    render(<Exemplo inicial={["a", "b", "c"]} />)
    await user.click(screen.getByRole("button", { name: "Remover expressão 2" }))
    expect(screen.getAllByRole("textbox")).toHaveLength(2)
    expect(screen.getByRole("button", { name: "Adicionar expressão" })).toBeInTheDocument()
  })
})
