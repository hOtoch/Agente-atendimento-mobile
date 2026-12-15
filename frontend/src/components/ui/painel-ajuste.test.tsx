import { render, screen, waitFor } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { describe, expect, it, vi } from "vitest"

import { PainelAjuste } from "./painel-ajuste"

describe("PainelAjuste", () => {
  it("fechado, não mostra nada", () => {
    render(
      <PainelAjuste aberto={false} aoFechar={() => {}} titulo="Horário da IA">
        <p>conteúdo</p>
      </PainelAjuste>,
    )
    expect(screen.queryByRole("dialog")).toBeNull()
    expect(screen.queryByText("conteúdo")).toBeNull()
  })

  it("aberto, mostra o título e o conteúdo num diálogo nomeado pelo título", () => {
    render(
      <PainelAjuste aberto aoFechar={() => {}} titulo="Horário da IA">
        <p>conteúdo</p>
      </PainelAjuste>,
    )
    expect(screen.getByRole("dialog", { name: "Horário da IA" })).toBeInTheDocument()
    expect(screen.getByRole("heading", { name: "Horário da IA" })).toBeInTheDocument()
    expect(screen.getByText("conteúdo")).toBeInTheDocument()
  })

  it("Esc chama aoFechar", async () => {
    const user = userEvent.setup()
    const aoFechar = vi.fn()
    render(
      <PainelAjuste aberto aoFechar={aoFechar} titulo="Horário da IA">
        <button type="button">dentro</button>
      </PainelAjuste>,
    )
    await user.keyboard("{Escape}")
    expect(aoFechar).toHaveBeenCalled()
  })

  it("o botão Voltar (celular) chama aoFechar", async () => {
    const user = userEvent.setup()
    const aoFechar = vi.fn()
    render(
      <PainelAjuste aberto aoFechar={aoFechar} titulo="Horário da IA">
        <p>conteúdo</p>
      </PainelAjuste>,
    )
    await user.click(screen.getByRole("button", { name: "Voltar" }))
    expect(aoFechar).toHaveBeenCalled()
  })

  it("o botão Fechar (a partir de md) chama aoFechar", async () => {
    const user = userEvent.setup()
    const aoFechar = vi.fn()
    render(
      <PainelAjuste aberto aoFechar={aoFechar} titulo="Horário da IA">
        <p>conteúdo</p>
      </PainelAjuste>,
    )
    await user.click(screen.getByRole("button", { name: "Fechar" }))
    expect(aoFechar).toHaveBeenCalled()
  })

  it("em tela estreita ocupa a largura toda (e limita a largura só a partir de md)", () => {
    render(
      <PainelAjuste aberto aoFechar={() => {}} titulo="Horário da IA">
        <p>conteúdo</p>
      </PainelAjuste>,
    )
    const painel = screen.getByRole("dialog")
    expect(painel.className).toContain("data-[side=right]:w-full")
    expect(painel.className).toContain("data-[side=right]:sm:max-w-none")
    expect(painel.className).toMatch(/data-\[side=right\]:md:max-w-/)
    expect(screen.getByRole("button", { name: "Voltar" }).className).toContain("md:hidden")
  })

  it("o foco entra no painel", async () => {
    render(
      <PainelAjuste aberto aoFechar={() => {}} titulo="Horário da IA">
        <button type="button">dentro</button>
      </PainelAjuste>,
    )
    const painel = screen.getByRole("dialog")
    await waitFor(() => expect(painel.contains(document.activeElement)).toBe(true))
  })

  it("sem ajuda, não mostra o '?'; com ajuda, o '?' abre e fecha o texto", async () => {
    const user = userEvent.setup()
    const { rerender } = render(
      <PainelAjuste aberto aoFechar={() => {}} titulo="Horário da IA">
        <p>conteúdo</p>
      </PainelAjuste>,
    )
    expect(screen.queryByRole("button", { name: /^Ajuda/ })).toBeNull()
    rerender(
      <PainelAjuste aberto aoFechar={() => {}} titulo="Horário da IA" ajuda={<span>explicação longa</span>}>
        <p>conteúdo</p>
      </PainelAjuste>,
    )
    const botao = screen.getByRole("button", { name: "Ajuda: Horário da IA" })
    expect(botao).toHaveAttribute("aria-expanded", "false")
    expect(screen.queryByText("explicação longa")).toBeNull()
    await user.click(botao)
    expect(botao).toHaveAttribute("aria-expanded", "true")
    expect(screen.getByText("explicação longa")).toBeInTheDocument()
    await user.click(botao)
    expect(screen.queryByText("explicação longa")).toBeNull()
  })
})
