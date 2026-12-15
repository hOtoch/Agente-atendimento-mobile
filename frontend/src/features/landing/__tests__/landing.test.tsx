import { render, screen, within } from "@testing-library/react"
import { describe, expect, it } from "vitest"

import { Landing } from "../landing"

const PASSOS = [
  ["Atende na hora", "Responde no WhatsApp assim que o cliente chama."],
  ["Entende e calcula", "Descobre o que o cliente quer e já passa o valor."],
  ["Fecha a venda", "O vendedor recebe a conversa pronta para fechar."],
]

const CARTOES = [
  ["Conversas", "Todas as conversas da loja num lugar só."],
  ["Funil de vendas", "Cada cliente na etapa certa, do contato à venda."],
  ["Preço certo", "Preço, troca e parcelas saem das suas tabelas."],
  ["Follow-up", "A IA retoma o cliente que parou de responder."],
  ["Desempenho", "Veja quanto a IA atendeu e quanto virou venda."],
  ["Do seu jeito", "A IA fala com o tom e as regras da sua loja."],
]

describe("Landing", () => {
  it("tem um único h1 e o main em escopo escuro", () => {
    const { container } = render(<Landing />)
    const titulos = screen.getAllByRole("heading", { level: 1 })
    expect(titulos).toHaveLength(1)
    expect(titulos[0]).toHaveTextContent("A IA atende. Seu vendedor fecha.")
    expect(container.querySelector("main")).toHaveClass("dark")
  })

  it("mostra a linha de abertura e a frase de apoio", () => {
    render(<Landing />)
    expect(screen.getByText("Atendimento no WhatsApp")).toBeInTheDocument()
    expect(
      screen.getByText("Do primeiro oi no WhatsApp até a venda pronta para fechar."),
    ).toBeInTheDocument()
  })

  it("leva ao login pelo topo, pela abertura e pelo fecho", () => {
    render(<Landing />)
    expect(screen.getByRole("link", { name: "Entrar" })).toHaveAttribute("href", "/login")
    const entrar = screen.getAllByRole("link", { name: "Entrar no painel" })
    expect(entrar).toHaveLength(2)
    for (const link of entrar) expect(link).toHaveAttribute("href", "/login")
  })

  it("liga as âncoras às seções que existem", () => {
    const { container } = render(<Landing />)
    expect(screen.getByRole("link", { name: "Como funciona" })).toHaveAttribute("href", "#como-funciona")
    expect(screen.getByRole("link", { name: "Ver como funciona" })).toHaveAttribute(
      "href",
      "#como-funciona",
    )
    expect(screen.getByRole("link", { name: "O painel" })).toHaveAttribute("href", "#painel")
    expect(container.querySelector("section#como-funciona")).not.toBeNull()
    expect(container.querySelector("section#painel")).not.toBeNull()
  })

  it("mostra os três passos, dois da IA e um do time", () => {
    const { container } = render(<Landing />)
    const secao = container.querySelector("section#como-funciona") as HTMLElement
    const passos = within(secao).getAllByRole("listitem")
    expect(passos).toHaveLength(3)
    PASSOS.forEach(([titulo, frase], i) => {
      expect(within(passos[i]).getByText(titulo)).toBeInTheDocument()
      expect(within(passos[i]).getByText(frase)).toBeInTheDocument()
    })
    expect(within(secao).getAllByText("IA")).toHaveLength(2)
    expect(within(passos[2]).getByText("Seu time")).toBeInTheDocument()
    expect(within(passos[0]).getByText("IA")).toBeInTheDocument()
    expect(within(passos[1]).getByText("IA")).toBeInTheDocument()
  })

  it("mostra os seis cartões do painel", () => {
    const { container } = render(<Landing />)
    const secao = container.querySelector("section#painel") as HTMLElement
    expect(within(secao).getAllByRole("listitem")).toHaveLength(6)
    for (const [titulo, frase] of CARTOES) {
      expect(within(secao).getByText(titulo)).toBeInTheDocument()
      expect(within(secao).getByText(frase)).toBeInTheDocument()
    }
  })

  it("fecha com a frase da marca e o rodapé", () => {
    render(<Landing />)
    expect(
      screen.getByRole("heading", { level: 2, name: "Inteligência de negócio através de IA." }),
    ).toBeInTheDocument()
    expect(screen.queryByText("Inteligência no seu eixo.")).not.toBeInTheDocument()
    expect(screen.getByText("© 2026 EquAItor")).toBeInTheDocument()
  })

  it("o logo do topo leva o ® e o do rodapé não", () => {
    const { container } = render(<Landing />)
    const registros = container.querySelectorAll('[data-slot="registro"]')
    expect(registros).toHaveLength(1)
    expect(container.querySelector("header")?.contains(registros[0])).toBe(true)
    expect(container.querySelector("footer")?.querySelector('[data-slot="registro"]')).toBeNull()
  })

  it("o arco do fecho usa o traço fino, como na prévia aprovada", () => {
    const { container } = render(<Landing />)
    expect(container.querySelector('[data-slot="horizonte"] path')).toHaveAttribute("stroke-width", "2")
  })

  it("deixa os enfeites fora da leitura de tela", () => {
    const { container } = render(<Landing />)
    const enfeites = container.querySelectorAll(
      '[data-slot="linha-eixo"], [data-slot="horizonte"], [data-slot="simbolo-equador"]',
    )
    expect(enfeites.length).toBeGreaterThan(0)
    for (const el of enfeites) expect(el).toHaveAttribute("aria-hidden", "true")
    // Nenhum desenho solto fica exposto: só o texto do logo (role="img") é lido.
    for (const svg of container.querySelectorAll("svg")) {
      expect(svg).toHaveAttribute("aria-hidden", "true")
    }
  })
})
