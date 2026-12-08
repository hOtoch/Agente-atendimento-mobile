import { render, screen, within } from "@testing-library/react"
import { describe, expect, it, vi } from "vitest"

import { CARD_JOAO, DETALHE_M13, DETALHE_MARIA, detalhe } from "./fixtures"
import { PainelFicha } from "./painel-ficha"

const sessao = vi.hoisted(() => ({ podeAgir: true }))
vi.mock("@/lib/sessao", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/lib/sessao")>()),
  usePodeAgir: () => sessao.podeAgir,
}))

const SECOES_NOVAS = ["Orçamento e uso", "Entrega ou retirada", "Recontato", "Indicações"]

describe("PainelFicha: seções do M13", () => {
  it("mostra registro, perfil e tratamento do cliente", () => {
    render(<PainelFicha detalhe={DETALHE_M13} />)

    const perfil = screen.getByRole("group", { name: "Perfil do cliente" })
    expect(within(perfil).getByText("Tom informal")).toBeInTheDocument()
    expect(within(perfil).getByText("Perfil direto")).toBeInTheDocument()
    expect(within(perfil).getByText("Tratamento: você")).toBeInTheDocument()
  })

  it("mostra orçamento e uso", () => {
    render(<PainelFicha detalhe={DETALHE_M13} />)

    const secao = screen.getByRole("region", { name: "Orçamento e uso" })
    expect(within(secao).getByText(/3\.500,00/)).toBeInTheDocument()
    expect(within(secao).getByText("fotos e redes sociais")).toBeInTheDocument()
  })

  it("mostra a retirada na loja com dia e horário", () => {
    render(<PainelFicha detalhe={DETALHE_M13} />)

    const secao = screen.getByRole("region", { name: "Entrega ou retirada" })
    expect(within(secao).getByText("Retirada na loja")).toBeInTheDocument()
    expect(within(secao).getByText("sábado, 28/11, às 10h")).toBeInTheDocument()
    expect(within(secao).queryByText("Endereço da entrega")).not.toBeInTheDocument()
  })

  it("mostra a entrega por motoboy com o endereço e o horário a combinar", () => {
    const motoboy = detalhe({
      card: CARD_JOAO,
      retirada: {
        modo: "motoboy",
        descricao: "Entrega por motoboy: dia e horário a combinar com o vendedor, em Rua A, 10",
        quando: "dia e horário a combinar com o vendedor",
        a_combinar: true,
        data: null,
        hora: null,
        periodo: null,
        endereco: "Rua A, 10",
        horario_a_confirmar: false,
      },
    })
    render(<PainelFicha detalhe={motoboy} />)

    const secao = screen.getByRole("region", { name: "Entrega ou retirada" })
    expect(within(secao).getByText("Entrega por motoboy")).toBeInTheDocument()
    expect(within(secao).getByText("dia e horário a combinar com o vendedor")).toBeInTheDocument()
    expect(within(secao).getByText("Rua A, 10")).toBeInTheDocument()
  })

  it("mostra o recontato com data, motivo e decisor", () => {
    render(<PainelFicha detalhe={DETALHE_M13} />)

    const secao = screen.getByRole("region", { name: "Recontato" })
    expect(within(secao).getByText("15/12/2026")).toBeInTheDocument()
    expect(within(secao).getByText("Pediu para falar depois")).toBeInTheDocument()
    expect(within(secao).getByText("Não, outra pessoa decide")).toBeInTheDocument()
    expect(within(secao).queryByText(/prevista pela data da compra/)).not.toBeInTheDocument()
  })

  it("indica quando a data do recontato foi derivada da compra futura", () => {
    const derivado = detalhe({ card: CARD_JOAO, recontato_em: "2027-01-15", data_retorno: null })
    render(<PainelFicha detalhe={derivado} />)

    const secao = screen.getByRole("region", { name: "Recontato" })
    expect(within(secao).getByText("15/01/2027")).toBeInTheDocument()
    expect(within(secao).getByText(/prevista pela data da compra/)).toBeInTheDocument()
  })

  it("lista as indicações com nome e telefone formatado", () => {
    render(<PainelFicha detalhe={DETALHE_M13} />)

    const secao = screen.getByRole("region", { name: "Indicações" })
    const itens = within(secao).getAllByRole("listitem")
    expect(itens).toHaveLength(2)
    expect(itens[0]).toHaveTextContent("Carlos Lima")
    expect(itens[0]).toHaveTextContent("(11) 98888-7777")
    expect(itens[1]).toHaveTextContent("Dani")
    expect(itens[1]).toHaveTextContent("(21) 3333-4444")
  })

  it("lead antigo sem os campos novos: nenhuma seção nova aparece e nada quebra", () => {
    render(<PainelFicha detalhe={DETALHE_MARIA} />)

    for (const nome of SECOES_NOVAS) {
      expect(screen.queryByRole("region", { name: nome })).not.toBeInTheDocument()
    }
    expect(screen.queryByRole("group", { name: "Perfil do cliente" })).not.toBeInTheDocument()
    expect(screen.getByText("Ficha")).toBeInTheDocument()
  })

  it("campo ausente: só aparecem as seções com dados", () => {
    const soIndicacao = detalhe({ card: CARD_JOAO, indicacoes: [{ nome: "Carlos", telefone: "11988887777" }] })
    render(<PainelFicha detalhe={soIndicacao} />)

    expect(screen.getByRole("region", { name: "Indicações" })).toBeInTheDocument()
    expect(screen.queryByRole("region", { name: "Recontato" })).not.toBeInTheDocument()
    expect(screen.queryByRole("region", { name: "Entrega ou retirada" })).not.toBeInTheDocument()
    expect(screen.queryByRole("region", { name: "Orçamento e uso" })).not.toBeInTheDocument()
  })

  it("decisor desconhecido e perfil indefinido não viram seção nem badge", () => {
    const vazio = detalhe({ card: CARD_JOAO, decisor: "desconhecido", perfil_cliente: "indefinido" })
    render(<PainelFicha detalhe={vazio} />)

    expect(screen.queryByRole("region", { name: "Recontato" })).not.toBeInTheDocument()
    expect(screen.queryByRole("group", { name: "Perfil do cliente" })).not.toBeInTheDocument()
  })

  it("sem lojaId não oferece o rastro", () => {
    render(<PainelFicha detalhe={DETALHE_M13} />)

    expect(screen.queryByRole("button", { name: "Ver rastro" })).not.toBeInTheDocument()
  })
})

describe("PainelFicha: resumo do handoff", () => {
  it("o título leva o símbolo em gradiente (tom marca) e 'Preparado pela IA'", () => {
    render(
      <PainelFicha detalhe={{ ...structuredClone(DETALHE_MARIA), handoff_solicitado: true, motivo_handoff: "x" }} />,
    )
    const resumo = screen.getByRole("region", { name: "Resumo do handoff" })
    expect(within(resumo).getByText("Preparado pela IA")).toBeInTheDocument()
    const simbolo = resumo.querySelector('[data-slot="simbolo-equador"]')
    expect(simbolo).not.toBeNull()
    expect(simbolo).not.toHaveClass("text-ia")
    expect(simbolo?.querySelector("linearGradient")).not.toBeNull()
  })
})

describe("PainelFicha: resetar conversa", () => {
  it("o lojista vê 'Resetar conversa'; o admin (só leitura) não", () => {
    sessao.podeAgir = true
    const { unmount } = render(<PainelFicha detalhe={DETALHE_MARIA} onResetar={() => {}} />)
    expect(screen.getByRole("button", { name: "Resetar conversa" })).toBeInTheDocument()
    unmount()

    sessao.podeAgir = false
    render(<PainelFicha detalhe={DETALHE_MARIA} onResetar={() => {}} />)
    expect(screen.queryByRole("button", { name: "Resetar conversa" })).not.toBeInTheDocument()
    expect(screen.getByText("Ficha")).toBeInTheDocument()
    sessao.podeAgir = true
  })
})
