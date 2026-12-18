import { render, screen } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { describe, expect, it } from "vitest"

import { EscolhaDoModo } from "./escolha-do-modo"

describe("EscolhaDoModo", () => {
  it("com planilha: oferece as duas escolhas e começa preenchendo na grade", () => {
    render(<EscolhaDoModo planilha={<p>área da planilha</p>} preencher={<p>área da grade</p>} />)
    expect(screen.getAllByRole("radio")).toHaveLength(2)
    expect(screen.getByRole("radio", { name: /enviar a planilha/i })).toBeInTheDocument()
    expect(screen.getByRole("radio", { name: /preencher na grade/i })).toBeChecked()
    expect(screen.queryByRole("radio", { name: /reunião/i })).not.toBeInTheDocument()
    expect(screen.getByText("área da grade")).toBeInTheDocument()
    expect(screen.queryByText("área da planilha")).not.toBeInTheDocument()
  })

  it("escolher a planilha troca a área; voltar para a grade traz a grade de novo", async () => {
    render(<EscolhaDoModo planilha={<p>área da planilha</p>} preencher={<p>área da grade</p>} />)
    await userEvent.click(screen.getByRole("radio", { name: /enviar a planilha/i }))
    expect(screen.getByText("área da planilha")).toBeInTheDocument()
    expect(screen.queryByText("área da grade")).not.toBeInTheDocument()
    await userEvent.click(screen.getByRole("radio", { name: /preencher na grade/i }))
    expect(screen.getByText("área da grade")).toBeInTheDocument()
  })

  it("sem planilha (WhatsApp, estoque do ERP): mostra direto o conteúdo, sem a pergunta", () => {
    render(<EscolhaDoModo preencher={<p>conexão pelo QR</p>} />)
    expect(screen.getByText("conexão pelo QR")).toBeInTheDocument()
    expect(screen.queryByRole("radio")).not.toBeInTheDocument()
    expect(screen.queryByText(/como você prefere fazer isto/i)).not.toBeInTheDocument()
  })
})
