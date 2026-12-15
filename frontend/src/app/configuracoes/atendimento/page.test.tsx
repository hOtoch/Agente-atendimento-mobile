import { render, screen } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { describe, expect, it, vi } from "vitest"

import { frases } from "@/test/frases"

import Page from "./page"

vi.mock("@/lib/sessao", () => ({ useSessao: () => ({ lojaId: "loja-1" }) }))
vi.mock("@/features/perfil-atendimento", () => ({ PerfilAtendimento: () => <div data-testid="perfil" /> }))

describe("/configuracoes/atendimento", () => {
  it("o link de voltar diz Ajustes e leva a /configuracoes", () => {
    render(<Page />)
    expect(screen.getByRole("link", { name: "Ajustes" })).toHaveAttribute("href", "/configuracoes")
    expect(screen.queryByRole("link", { name: "Configurações" })).not.toBeInTheDocument()
  })

  it("a descrição da página cabe em 60 caracteres e uma frase; a explicação está no ?", async () => {
    const { container } = render(<Page />)
    const descricao = container.querySelector("header p")
    const texto = descricao?.textContent ?? ""
    expect(texto.length).toBeLessThanOrEqual(60)
    expect(frases(texto)).toBeLessThanOrEqual(1)
    expect(texto).not.toContain(";")
    await userEvent.click(screen.getByRole("button", { name: "Ajuda: Como sua IA atende" }))
    expect(screen.getByText(/o método e as regras de preço não mudam/i)).toBeInTheDocument()
    expect(screen.getByText(/vale assim que você envia/i)).toBeInTheDocument()
    expect(screen.queryByText(/a equipe aprova|testa/i)).not.toBeInTheDocument()
  })
})
