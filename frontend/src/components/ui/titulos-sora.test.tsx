import { render, screen } from "@testing-library/react"
import { Inbox } from "lucide-react"
import { describe, expect, it } from "vitest"

import { CartaoGrafico } from "./cartao-grafico"
import { Dialog, DialogContent, DialogDescription, DialogTitle } from "./dialog"
import { EmptyState } from "./empty-state"
import { PageHeader } from "./page-header"
import { Sheet, SheetContent, SheetDescription, SheetTitle } from "./sheet"

// Marca: Sora (`font-heading`) nos títulos do design system; o texto fica em Inter.
describe("títulos do design system usam Sora (font-heading)", () => {
  it("PageHeader: h1 em font-heading, descrição em texto normal", () => {
    render(<PageHeader title="Kanban" description="Funil de vendas" />)
    expect(screen.getByRole("heading", { level: 1, name: "Kanban" })).toHaveClass("font-heading")
    expect(screen.getByText("Funil de vendas")).not.toHaveClass("font-heading")
  })

  it("EmptyState: h3 em font-heading", () => {
    render(<EmptyState icon={Inbox} title="Nenhuma conversa" />)
    expect(screen.getByRole("heading", { name: "Nenhuma conversa" })).toHaveClass("font-heading")
  })

  it("CartaoGrafico: h3 em font-heading", () => {
    render(
      <CartaoGrafico titulo="Conversas por dia" descricao="Últimos 14 dias">
        <div />
      </CartaoGrafico>,
    )
    expect(screen.getByRole("heading", { name: "Conversas por dia" })).toHaveClass("font-heading")
  })

  it("DialogTitle e SheetTitle em font-heading", () => {
    render(
      <>
        <Dialog open>
          <DialogContent>
            <DialogTitle>Título do diálogo</DialogTitle>
            <DialogDescription>d</DialogDescription>
          </DialogContent>
        </Dialog>
        <Sheet open>
          <SheetContent>
            <SheetTitle>Título do painel</SheetTitle>
            <SheetDescription>d</SheetDescription>
          </SheetContent>
        </Sheet>
      </>,
    )
    expect(screen.getByText("Título do diálogo")).toHaveClass("font-heading")
    expect(screen.getByText("Título do painel")).toHaveClass("font-heading")
  })
})
