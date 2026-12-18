import { render, screen } from "@testing-library/react"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

import { LOJA, apiFalsa } from "./api-falsa"
import { QuadroEstoqueErp } from "./quadro-estoque-erp"

const CADASTRO = `GET /lojas/${LOJA}/cadastro-erp`

function resumo(extra: Record<string, unknown> = {}) {
  return {
    alertas: [],
    capacidades_gb: [],
    marcas: [],
    modelos_conhecidos: [],
    pendentes: [],
    regras: {},
    ultima_sincronizacao_em: "2026-12-17T22:10:00Z", // 19h10 em Brasília
    ultimo_status: "ok",
    vistos: null,
    ...extra,
  }
}

function montar(corpo: unknown, quantidade = 54, status = 200) {
  const { cliente } = apiFalsa({ [CADASTRO]: { status, corpo } })
  return render(<QuadroEstoqueErp cliente={cliente} lojaId={LOJA} quantidade={quantidade} />)
}

beforeEach(() => {
  vi.useFakeTimers({ toFake: ["Date"] })
  vi.setSystemTime(new Date("2026-12-17T23:30:00Z")) // 20h30 em Brasília
})

afterEach(() => {
  vi.useRealTimers()
})

describe("QuadroEstoqueErp", () => {
  it("mostra a contagem e a última sincronização de hoje no fuso de Brasília", async () => {
    montar(resumo())
    expect(screen.getByText("54 aparelhos no estoque")).toBeInTheDocument()
    expect(await screen.findByText("Última sincronização: hoje às 19h10")).toBeInTheDocument()
    expect(screen.queryByText(/esperam você|espera você/)).not.toBeInTheDocument()
    expect(screen.queryByText("A última sincronização falhou")).not.toBeInTheDocument()
  })

  it("usa o singular com 1 aparelho", async () => {
    montar(resumo(), 1)
    expect(screen.getByText("1 aparelho no estoque")).toBeInTheDocument()
    await screen.findByText(/Última sincronização/)
  })

  it("sincronização de outro dia mostra a data", async () => {
    montar(resumo({ ultima_sincronizacao_em: "2026-12-15T13:05:00Z" })) // 10h05 em Brasília
    expect(await screen.findByText("Última sincronização: 15/12 às 10h05")).toBeInTheDocument()
  })

  it("sincronização de ontem diz ontem", async () => {
    montar(resumo({ ultima_sincronizacao_em: "2026-12-16T20:00:00Z" }))
    expect(await screen.findByText("Última sincronização: ontem às 17h00")).toBeInTheDocument()
  })

  it("com falha mostra o aviso e o link para a conexão com o ERP", async () => {
    montar(resumo({ ultimo_status: "erro" }))
    expect(await screen.findByText("A última sincronização falhou")).toBeInTheDocument()
    const link = screen.getByRole("link", { name: "Ver a conexão com o ERP" })
    expect(link).toHaveAttribute("href", "/configuracoes?ajuste=erp")
  })

  it("chave recusada também conta como falha", async () => {
    montar(resumo({ ultimo_status: "chave_recusada" }))
    expect(await screen.findByText("A última sincronização falhou")).toBeInTheDocument()
  })

  it("sem data mostra 'Ainda não sincronizou'", async () => {
    montar(resumo({ ultima_sincronizacao_em: null, ultimo_status: null }))
    expect(await screen.findByText("Ainda não sincronizou")).toBeInTheDocument()
  })

  it("mostra os pendentes só quando existem", async () => {
    montar(resumo({ pendentes: [{ erp_id: "1" }, { erp_id: "2" }, { erp_id: "3" }] }))
    expect(await screen.findByText("3 aparelhos esperam você")).toBeInTheDocument()
  })

  it("pendentes em texto legível nos dois temas: muted-foreground, nunca warning-foreground (avaliação local de 2026-12-17)", async () => {
    // No tema escuro, `warning-foreground` (texto para fundo amarelo) sumia sobre o cartão (DESIGN.md: aviso em texto
    // usa muted-foreground com o ícone em text-warning).
    montar(resumo({ pendentes: [{ erp_id: "1" }, { erp_id: "2" }] }))
    const linha = (await screen.findByText(/2 aparelhos esperam você/)).closest("p")
    expect(linha).toHaveClass("text-muted-foreground")
    expect(linha).not.toHaveClass("text-warning-foreground")
  })

  it("1 pendente: 'espera você'", async () => {
    montar(resumo({ pendentes: [{ erp_id: "1" }] }))
    expect(await screen.findByText("1 aparelho espera você")).toBeInTheDocument()
  })

  it("o botão 'Abrir o Estoque' leva a /estoque-erp", async () => {
    montar(resumo())
    await screen.findByText(/Última sincronização/)
    expect(screen.getByRole("link", { name: "Abrir o Estoque" })).toHaveAttribute("href", "/estoque-erp")
  })

  it("se só o cadastro do ERP falhar, mostra a contagem e esconde sincronização e pendentes", async () => {
    montar({ erros: [{ caminho: "x", mensagem: "falhou" }] }, 54, 500)
    expect(screen.getByText("54 aparelhos no estoque")).toBeInTheDocument()
    expect(screen.getByRole("link", { name: "Abrir o Estoque" })).toBeInTheDocument()
    await vi.waitFor(() => expect(screen.queryByText(/Última sincronização|Ainda não sincronizou/)).not.toBeInTheDocument())
    expect(screen.queryByText(/esperam você|espera você/)).not.toBeInTheDocument()
    expect(screen.queryByText("A última sincronização falhou")).not.toBeInTheDocument()
  })
})
