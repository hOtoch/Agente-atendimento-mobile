import { render, screen, waitFor } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { describe, expect, it, vi } from "vitest"

import { LOJA, apiFalsa, type Rotas } from "./api-falsa"
import { GRADE_TAXAS } from "./grades"
import { PassoGrade } from "./passo-grade"

vi.mock("@/lib/sessao", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/lib/sessao")>()),
  usePodeAgir: () => true,
}))

const ROTA = `/lojas/${LOJA}/config/taxas`

const BANDEIRAS = ["mastercard", "visa", "elo", "hipercard", "amex"]
const TAXAS = [
  ...BANDEIRAS.map((bandeira) => ({ chave: "debito", bandeira, taxa_pct: "1.50" })),
  ...BANDEIRAS.map((bandeira) => ({ chave: 1, bandeira, taxa_pct: "3.10" })),
]

function rotas(corpo: Record<string, unknown>, extra: Rotas = {}): Rotas {
  return { [`GET ${ROTA}`]: { corpo: { taxas: TAXAS, ...corpo } }, ...extra }
}

function montar(r: Rotas) {
  const { cliente, chamadas } = apiFalsa(r)
  render(<PassoGrade definicao={GRADE_TAXAS} cliente={cliente} lojaId={LOJA} aoSalvar={() => {}} />)
  return { chamadas }
}

describe("PassoGrade: taxas do ERP (somente leitura)", () => {
  const DO_ERP = {
    origem: "erp",
    sincronizadas_em: "2026-12-15T13:30:00Z",
    avisos: ["O ERP não tem taxa de débito."],
  }

  it("mostra o selo, a data, os avisos e o caminho para editar", async () => {
    montar(rotas(DO_ERP))
    expect(await screen.findByRole("table", { name: "Taxas" })).toBeInTheDocument()
    expect(screen.getByText("Do ERP")).toBeInTheDocument()
    expect(screen.getByText(/Atualizadas em 15\/12\/2026/)).toBeInTheDocument()
    expect(screen.getByText("O ERP não tem taxa de débito.")).toBeInTheDocument()
    expect(
      screen.getByText(/Para editar, desligue “Usar as taxas do cartão do ERP” em Ajustes/),
    ).toBeInTheDocument()
  })

  it("leva ao painel do ERP em Ajustes (/configuracoes?ajuste=erp)", async () => {
    montar(rotas(DO_ERP))
    await screen.findByRole("table", { name: "Taxas" })
    expect(screen.getByRole("link", { name: "Abrir a conexão com o ERP" })).toHaveAttribute(
      "href",
      "/configuracoes?ajuste=erp",
    )
  })

  it("não tem nenhum controle de edição: sem campos, sem adicionar, sem salvar e sem importar planilha", async () => {
    montar(rotas(DO_ERP))
    await screen.findByRole("table", { name: "Taxas" })
    expect(screen.queryByRole("textbox")).not.toBeInTheDocument()
    expect(screen.queryByRole("spinbutton")).not.toBeInTheDocument()
    expect(screen.queryByRole("button", { name: /adicionar parcela/i })).not.toBeInTheDocument()
    expect(screen.queryByRole("button", { name: /remover/i })).not.toBeInTheDocument()
    expect(screen.queryByRole("button", { name: "Salvar" })).not.toBeInTheDocument()
    expect(screen.queryByText(/planilha/i)).not.toBeInTheDocument()
    // Os valores do ERP aparecem como texto.
    expect(screen.getAllByText("3,1").length).toBeGreaterThan(0)
  })

  it("com o rodapé do onboarding, salvar não chama a API (a grade é do ERP)", async () => {
    const { cliente, chamadas } = apiFalsa(rotas(DO_ERP))
    let salvar: (() => Promise<boolean>) | null = null
    render(
      <PassoGrade
        definicao={GRADE_TAXAS}
        cliente={cliente}
        lojaId={LOJA}
        aoSalvar={() => {}}
        registrarSalvar={(_id, fn) => {
          salvar = fn
        }}
      />,
    )
    await screen.findByRole("table", { name: "Taxas" })
    await waitFor(() => expect(salvar).not.toBeNull())
    expect(await salvar!()).toBe(true)
    expect(chamadas.filter((c) => c.method === "PUT")).toHaveLength(0)
  })
})

describe("PassoGrade: taxas da planilha", () => {
  it("segue editável como hoje, sem selo do ERP", async () => {
    montar(rotas({ origem: "planilha", sincronizadas_em: null, avisos: [] }))
    await screen.findByRole("table", { name: "Taxas" })
    expect(screen.queryByText("Do ERP")).not.toBeInTheDocument()
    expect(screen.getAllByRole("textbox").length).toBeGreaterThan(0)
    expect(screen.getByRole("button", { name: /adicionar parcela/i })).toBeInTheDocument()
    expect(screen.getByRole("button", { name: "Salvar" })).toBeInTheDocument()
  })

  it("mostra os avisos da última leitura do ERP e continua editável", async () => {
    montar(
      rotas({
        origem: "planilha",
        sincronizadas_em: null,
        avisos: ["Não foi possível ler as taxas do ERP: chave recusada."],
      }),
    )
    await screen.findByRole("table", { name: "Taxas" })
    expect(screen.getByText("Não foi possível ler as taxas do ERP: chave recusada.")).toBeInTheDocument()
    expect(screen.queryByText("Do ERP")).not.toBeInTheDocument()
    expect(screen.getAllByRole("textbox").length).toBeGreaterThan(0)
    expect(screen.getByRole("button", { name: "Salvar" })).toBeInTheDocument()
  })

  it("409 taxas_do_erp ao salvar mostra a mensagem da API", async () => {
    const user = userEvent.setup()
    const mensagem = "As taxas vêm do ERP. Para editar, desligue 'Usar as taxas do cartão do ERP' em Ajustes."
    montar(
      rotas(
        { origem: "planilha", sincronizadas_em: null, avisos: [] },
        {
          [`PUT ${ROTA}`]: {
            status: 409,
            corpo: { codigo: "taxas_do_erp", mensagem, erros: [{ caminho: "taxas", mensagem }] },
          },
        },
      ),
    )
    await screen.findByRole("table", { name: "Taxas" })
    const campo = screen.getAllByRole("textbox")[0]
    await user.type(campo, "1")
    await user.click(screen.getByRole("button", { name: "Salvar" }))
    expect(await screen.findByText(mensagem)).toBeInTheDocument()
  })
})
