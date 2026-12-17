import { render, screen } from "@testing-library/react"
import { describe, expect, it } from "vitest"

import { SeloPendencia } from "./selo-pendencia"

const VAZIA = { nova: false, nao_vistas: 0, aguardando_sem_vendedor: false, nova_do_vendedor: false }

describe("SeloPendencia", () => {
  it("sem pendência não desenha nada", () => {
    const { container } = render(<SeloPendencia pendencia={VAZIA} />)
    expect(container).toBeEmptyDOMElement()
  })

  it("Nova: mostra o texto, nunca só a cor", () => {
    render(<SeloPendencia pendencia={{ ...VAZIA, nova: true }} />)
    expect(screen.getByText("Nova")).toBeInTheDocument()
  })

  it("contador de mensagens não vistas com nome acessível", () => {
    render(<SeloPendencia pendencia={{ ...VAZIA, nao_vistas: 3 }} />)
    expect(screen.getByLabelText("3 mensagens não vistas")).toHaveTextContent("3")
  })

  it("uma mensagem não vista fica no singular", () => {
    render(<SeloPendencia pendencia={{ ...VAZIA, nao_vistas: 1 }} />)
    expect(screen.getByLabelText("1 mensagem não vista")).toBeInTheDocument()
  })

  it("Nova do vendedor, para o gerente: 'Nova (Ana)' com o primeiro nome", () => {
    render(<SeloPendencia pendencia={{ ...VAZIA, nova_do_vendedor: true }} vendedorNome="Ana Paula" />)
    expect(screen.getByText("Nova (Ana)")).toBeInTheDocument()
  })

  it("Nova do vendedor sem nome conhecido cai em 'Nova (vendedor)'", () => {
    render(<SeloPendencia pendencia={{ ...VAZIA, nova_do_vendedor: true }} vendedorNome={null} />)
    expect(screen.getByText("Nova (vendedor)")).toBeInTheDocument()
  })

  it("aguardando sem vendedor mostra 'Sem vendedor'", () => {
    render(<SeloPendencia pendencia={{ ...VAZIA, aguardando_sem_vendedor: true }} />)
    expect(screen.getByText("Sem vendedor")).toBeInTheDocument()
  })

  it("Nova própria vence a Nova do vendedor (não repete o selo)", () => {
    render(<SeloPendencia pendencia={{ ...VAZIA, nova: true, nova_do_vendedor: true }} vendedorNome="Ana" />)
    expect(screen.getByText("Nova")).toBeInTheDocument()
    expect(screen.queryByText("Nova (Ana)")).not.toBeInTheDocument()
  })
})
