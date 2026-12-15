import { render, screen } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { Clock } from "lucide-react"
import { describe, expect, it, vi } from "vitest"

import { BlocoAjuste } from "./bloco-ajuste"

describe("BlocoAjuste", () => {
  it("é um botão com o nome e o estado no nome acessível; clicar chama onAbrir", async () => {
    const user = userEvent.setup()
    const onAbrir = vi.fn()
    render(<BlocoAjuste icone={Clock} nome="Follow-up automático" estado="Ligado" onAbrir={onAbrir} />)
    const botao = screen.getByRole("button", { name: "Follow-up automático, Ligado" })
    expect(screen.getByText("Follow-up automático")).toBeInTheDocument()
    expect(screen.getByText("Ligado")).toBeInTheDocument()
    await user.click(botao)
    expect(onAbrir).toHaveBeenCalledTimes(1)
  })

  it("com tom diferente de neutro o estado tem bolinha + palavra (nunca só cor)", () => {
    const { container } = render(<BlocoAjuste icone={Clock} nome="ERP" estado="Com erro" tom="erro" onAbrir={() => {}} />)
    const selo = container.querySelector("[data-slot='selo']")
    expect(selo).not.toBeNull()
    expect(selo).toHaveAttribute("data-tom", "perigo")
    expect(selo).toHaveTextContent("Com erro")
    expect(selo!.querySelector("span[aria-hidden='true']")).not.toBeNull()
  })

  it("mapeia ok e atencao para os tons de sucesso e aviso", () => {
    const { container, rerender } = render(<BlocoAjuste icone={Clock} nome="ERP" estado="Conectado" tom="ok" onAbrir={() => {}} />)
    expect(container.querySelector("[data-slot='selo']")).toHaveAttribute("data-tom", "sucesso")
    rerender(<BlocoAjuste icone={Clock} nome="ERP" estado="Atenção" tom="atencao" onAbrir={() => {}} />)
    expect(container.querySelector("[data-slot='selo']")).toHaveAttribute("data-tom", "aviso")
  })

  it("sem tom (neutro) o estado é só texto, sem bolinha", () => {
    const { container } = render(<BlocoAjuste icone={Clock} nome="Horário da IA" estado="24h" onAbrir={() => {}} />)
    expect(container.querySelector("[data-slot='selo']")).toBeNull()
    expect(screen.getByText("24h")).toBeInTheDocument()
  })

  it("com estado null mostra o esqueleto e o nome acessível é só o nome", () => {
    const { container } = render(<BlocoAjuste icone={Clock} nome="Regras da equipe" estado={null} onAbrir={() => {}} />)
    expect(container.querySelector("[data-slot='skeleton']")).not.toBeNull()
    expect(screen.getByRole("button", { name: "Regras da equipe" })).toBeInTheDocument()
  })
})
