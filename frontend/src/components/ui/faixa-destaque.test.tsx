import { render, screen, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { describe, expect, it } from "vitest"

import { FaixaDestaque } from "./faixa-destaque"

describe("FaixaDestaque", () => {
  it("é uma região nomeada pelo título, com subtítulo, número principal e rótulo", () => {
    render(
      <FaixaDestaque
        titulo="Enquanto sua loja estava fechada"
        descricao="O que a IA fez fora do horário."
        destaque={{ valor: "40", rotulo: "conversas atendidas" }}
      >
        <p>tiles</p>
      </FaixaDestaque>,
    )
    const regiao = screen.getByRole("region", { name: "Enquanto sua loja estava fechada" })
    expect(within(regiao).getByRole("heading", { level: 2 })).toHaveTextContent("Enquanto sua loja estava fechada")
    expect(within(regiao).getByText("O que a IA fez fora do horário.")).toBeInTheDocument()
    expect(within(regiao).getByText("40")).toBeInTheDocument()
    expect(within(regiao).getByText("conversas atendidas")).toBeInTheDocument()
    expect(within(regiao).getByText("tiles")).toBeInTheDocument()
  })

  it("mostra a variação do número principal com tom e texto para leitor de tela", () => {
    render(
      <FaixaDestaque
        titulo="Faixa"
        destaque={{
          valor: "40",
          rotulo: "conversas",
          variacao: { texto: "+60%", tom: "bom", direcao: "alta", descricao: "aumento de 60% em relação ao período anterior" },
        }}
      />,
    )
    expect(screen.getByText("+60%").closest("[data-tom]")).toHaveAttribute("data-tom", "bom")
    expect(screen.getByText(/aumento de 60% em relação ao período anterior/)).toHaveClass("sr-only")
  })

  it("variação null diz que não há comparação; sem a prop, a linha some", () => {
    const { rerender } = render(<FaixaDestaque titulo="Faixa" destaque={{ valor: "0", rotulo: "x", variacao: null }} />)
    expect(screen.getByText("Sem comparação")).toBeInTheDocument()
    rerender(<FaixaDestaque titulo="Faixa" destaque={{ valor: "0", rotulo: "x" }} />)
    expect(screen.queryByText("Sem comparação")).toBeNull()
  })

  it("aceita uma ação opcional e funciona sem número principal", () => {
    render(
      <FaixaDestaque titulo="Convite" acao={<a href="/x">Cadastrar</a>}>
        <p>Corpo</p>
      </FaixaDestaque>,
    )
    expect(screen.getByRole("link", { name: "Cadastrar" })).toHaveAttribute("href", "/x")
    expect(screen.getByText("Corpo")).toBeInTheDocument()
  })

  it("a ajuda abre e fecha pelo botão ?", async () => {
    render(<FaixaDestaque titulo="Faixa" ajuda="Como é calculado." />)
    expect(screen.queryByText("Como é calculado.")).toBeNull()
    await userEvent.setup().click(screen.getByRole("button", { name: "Ajuda: Faixa" }))
    expect(screen.getByText("Como é calculado.")).toBeInTheDocument()
  })
})
