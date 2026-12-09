import { render, screen, waitFor, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { cloneElement, type ReactElement } from "react"
import { beforeEach, describe, expect, it, vi } from "vitest"

import { Qualidade } from "../qualidade"
import {
  detalhe,
  item,
  LOJA_B,
  LOJAS,
  pagina,
  resumo,
  serie,
  VIOLACAO_1,
  VIOLACAO_2,
  type Detalhe,
  type Pagina,
  type Resumo,
} from "../fixtures"

const mocks = vi.hoisted(() => ({ GET: vi.fn(), PUT: vi.fn(), DELETE: vi.fn(), toast: { erro: vi.fn(), sucesso: vi.fn() } }))

vi.mock("@/lib/api", async (importOriginal) => {
  const real = await importOriginal<typeof import("@/lib/api")>()
  return { ...real, api: { GET: mocks.GET, PUT: mocks.PUT, DELETE: mocks.DELETE } }
})

vi.mock("@/components/ui/toast", () => ({ toast: mocks.toast }))

// O jsdom não mede layout: tamanho fixo para o gráfico desenhar de verdade.
vi.mock("recharts", async (importOriginal) => {
  const real = await importOriginal<typeof import("recharts")>()
  return {
    ...real,
    ResponsiveContainer: ({ children }: { children: ReactElement<{ width?: number; height?: number }> }) => (
      <div style={{ width: 600, height: 300 }}>{cloneElement(children, { width: 600, height: 300 })}</div>
    ),
  }
})

const HOJE = new Date("2026-12-07T15:00:00Z")

type Respostas = {
  resumo: Resumo
  violacoes: Pagina
  detalhe: Detalhe
  erro?: boolean
}

function preparar(sobre: Partial<Respostas> = {}) {
  const r: Respostas = { resumo: resumo(), violacoes: pagina(), detalhe: detalhe(), ...sobre }
  // o "servidor" guarda as marcações: a lista recarregada já vem com elas
  const marcadas = new Map<string, { por_email: string | null; em: string }>()
  mocks.GET.mockImplementation(async (caminho: string, opcoes?: { params?: { query?: Record<string, unknown> } }) => {
    if (r.erro && caminho !== "/admin/lojas") return { data: undefined, error: { erros: [{ caminho: "", mensagem: "x" }] } }
    if (caminho === "/admin/lojas") return { data: LOJAS }
    if (caminho === "/admin/qualidade/resumo") return { data: r.resumo }
    if (caminho === "/admin/qualidade/serie") return { data: serie() }
    if (caminho === "/admin/qualidade/violacoes") return {
        data: {
          ...r.violacoes,
          pagina: Number(opcoes?.params?.query?.pagina ?? 1),
          itens: r.violacoes.itens.map((i) => (marcadas.has(i.id) ? { ...i, nao_e_erro: marcadas.get(i.id)! } : i)),
        },
      }
    if (caminho === "/admin/qualidade/violacoes/{violacao_id}") return { data: r.detalhe }
    throw new Error(`rota inesperada ${caminho} ${JSON.stringify(opcoes)}`)
  })
  mocks.PUT.mockImplementation(async (_caminho: string, o: { params: { path: { violacao_id: string } } }) => {
    marcadas.set(o.params.path.violacao_id, { por_email: "equipe@x.com", em: "2026-12-07T12:00:00Z" })
    return { response: { status: 204 } }
  })
  mocks.DELETE.mockImplementation(async (_caminho: string, o: { params: { path: { violacao_id: string } } }) => {
    marcadas.delete(o.params.path.violacao_id)
    return { response: { status: 204 } }
  })
}

const chamadas = (caminho: string) => mocks.GET.mock.calls.filter((c) => c[0] === caminho)
const ultimaConsulta = (caminho: string) => {
  const todas = chamadas(caminho)
  return (todas[todas.length - 1]?.[1]?.params?.query ?? {}) as Record<string, unknown>
}

async function abrir() {
  render(<Qualidade hoje={HOJE} />)
  await screen.findByRole("group", { name: "Regras respeitadas" })
}

const tile = (nome: string) => screen.getByRole("group", { name: nome })

beforeEach(() => {
  mocks.GET.mockReset()
  mocks.PUT.mockReset()
  mocks.DELETE.mockReset()
  mocks.toast.erro.mockReset()
  preparar()
})

describe("Qualidade da IA: cartões", () => {
  it("mostra os 4 cartões com % e variação em pontos percentuais, e o Tom da loja como 'em breve'", async () => {
    await abrir()

    expect(within(tile("Regras respeitadas")).getByText("97,5%")).toBeInTheDocument()
    expect(within(tile("Regras respeitadas")).getByText("+2,1 pp")).toBeInTheDocument()
    expect(within(tile("Ferramenta certa")).getByText("91,7%")).toBeInTheDocument()
    expect(within(tile("Ferramenta certa")).getByText("-1,3 pp").closest("[data-tom]")).toHaveAttribute("data-tom", "ruim")
    expect(within(tile("Fala fiel")).getByText("88,3%")).toBeInTheDocument()
    expect(within(tile("Eficiência")).getByText("75%")).toBeInTheDocument()
    expect(within(tile("Eficiência")).getByText("Sem comparação")).toBeInTheDocument()
    expect(within(tile("Tom da loja")).getByText("Em breve")).toBeInTheDocument()
  })

  it("mostra o total de conversas analisadas no período", async () => {
    await abrir()
    expect(screen.getByText(/120 conversas analisadas/)).toBeInTheDocument()
  })

  it("avisa quando parte do custo ficou sem base de comparação, e só então", async () => {
    await abrir()
    expect(screen.queryByText(/custo sem base de comparação/i)).toBeNull()
  })

  it("mostra o aviso de custo sem base quando a API indica", async () => {
    preparar({ resumo: resumo({ custo_sem_base: true }) })
    await abrir()
    expect(screen.getByRole("status")).toHaveTextContent(/custo sem base de comparação/i)
  })

  it("o aviso de custo sem base é curto e o '?' explica o efeito na Eficiência", async () => {
    preparar({ resumo: resumo({ custo_sem_base: true }) })
    await abrir()
    const aviso = screen.getByRole("status")
    expect(aviso).not.toHaveTextContent("Eficiência")
    await userEvent.click(within(aviso).getByRole("button", { name: "Ajuda: Custo sem base" }))
    expect(aviso).toHaveTextContent("a Eficiência pode estar incompleta")
  })

  it("métrica sem conversa analisada mostra traço, sem inventar zero", async () => {
    preparar({
      resumo: resumo({
        metricas: resumo().metricas.map((m) => (m.metrica === "regras" ? { ...m, percentual: null, variacao: null, analisadas: 0, aprovadas: 0 } : m)),
      }),
    })
    await abrir()
    expect(within(tile("Regras respeitadas")).getByText("—")).toBeInTheDocument()
  })
})

describe("Qualidade da IA: gráfico", () => {
  it("dia sem análise é lacuna (traço na tabela), nunca 0%", async () => {
    await abrir()
    const regiao = screen.getByRole("region", { name: "Percentual por dia" })
    const linhas = within(regiao).getAllByRole("row")
    const dia6 = linhas.find((l) => within(l).queryByText("06/12"))!
    const celulas = within(dia6).getAllByRole("cell")
    expect(celulas.slice(1).map((c) => c.textContent)).toEqual(["—", "—", "—", "—"])
    const dia5 = linhas.find((l) => within(l).queryByText("05/12"))!
    expect(within(dia5).getAllByRole("cell").map((c) => c.textContent)).toEqual(["05/12", "90%", "80%", "70%", "60%"])
  })

  it("mostra as conversas analisadas por dia, com lacuna no dia sem análise", async () => {
    await abrir()
    const regiao = screen.getByRole("region", { name: "Conversas analisadas por dia" })
    const dia6 = within(regiao).getAllByRole("row").find((l) => within(l).queryByText("06/12"))!
    expect(within(dia6).getAllByRole("cell").map((c) => c.textContent)).toEqual(["06/12", "—"])
    const dia7 = within(regiao).getAllByRole("row").find((l) => within(l).queryByText("07/12"))!
    expect(within(dia7).getAllByRole("cell").map((c) => c.textContent)).toEqual(["07/12", "8"])
  })
})

describe("Qualidade da IA: filtros", () => {
  it("pede os últimos 30 dias de todas as lojas e troca o período", async () => {
    const user = userEvent.setup()
    await abrir()
    expect(ultimaConsulta("/admin/qualidade/resumo")).toMatchObject({ de: "2026-11-08", ate: "2026-12-07" })
    expect(ultimaConsulta("/admin/qualidade/resumo").loja_id).toBeUndefined()

    await user.click(screen.getByRole("button", { name: "7 dias" }))
    await waitFor(() => expect(ultimaConsulta("/admin/qualidade/resumo")).toMatchObject({ de: "2026-12-01", ate: "2026-12-07" }))
    expect(ultimaConsulta("/admin/qualidade/serie")).toMatchObject({ de: "2026-12-01" })
    expect(ultimaConsulta("/admin/qualidade/violacoes")).toMatchObject({ de: "2026-12-01", pagina: 1 })
  })

  it("filtra por loja usando a lista de lojas do admin", async () => {
    const user = userEvent.setup()
    await abrir()
    await user.click(screen.getByRole("combobox", { name: "Loja" }))
    expect(await screen.findByRole("option", { name: "Todas as lojas" })).toBeInTheDocument()
    await user.click(screen.getByRole("option", { name: "Loja Beta" }))

    await waitFor(() => expect(ultimaConsulta("/admin/qualidade/resumo").loja_id).toBe(LOJA_B))
    expect(ultimaConsulta("/admin/qualidade/serie").loja_id).toBe(LOJA_B)
    expect(ultimaConsulta("/admin/qualidade/violacoes").loja_id).toBe(LOJA_B)
  })
})

describe("Qualidade da IA: lista de violações", () => {
  it("mostra data, loja, métrica, checagem, motivo e a marcação 'não é erro'", async () => {
    preparar({
      violacoes: pagina([
        item(),
        item({
          id: VIOLACAO_2,
          metrica: "fala_fiel",
          loja_nome: "Loja Beta",
          checagem: "preco_inventado",
          motivo: "Citou um preço que não veio da ferramenta.",
          nao_e_erro: { por_email: "equipe@x.com", em: "2026-12-06T10:00:00Z" },
        }),
      ]),
    })
    await abrir()
    const tabela = await screen.findByRole("table", { name: "Violações" })
    const linhas = within(tabela).getAllByRole("row")
    const l1 = within(linhas[1]).getAllByRole("cell").map((c) => c.textContent)
    expect(l1.slice(0, 5)).toEqual([
      "05/12/2026",
      "Loja Alfa",
      "Regras respeitadas",
      "desconto_acima_do_limite",
      "A IA ofereceu desconto acima do limite da loja.",
    ])
    expect(within(linhas[2]).getByText("Não é erro")).toBeInTheDocument()
    expect(within(linhas[1]).queryByText("Não é erro")).toBeNull()
  })

  it("filtra por métrica e volta para a página 1", async () => {
    const user = userEvent.setup()
    await abrir()
    await user.click(screen.getByRole("combobox", { name: "Métrica" }))
    await user.click(await screen.findByRole("option", { name: "Fala fiel" }))
    await waitFor(() => expect(ultimaConsulta("/admin/qualidade/violacoes")).toMatchObject({ metrica: "fala_fiel", pagina: 1 }))
    // a métrica só filtra a lista: os cartões continuam com as 4
    expect(ultimaConsulta("/admin/qualidade/resumo").metrica).toBeUndefined()
  })

  it("pagina de 50 em 50", async () => {
    const user = userEvent.setup()
    preparar({ violacoes: pagina([item()], { total: 120, por_pagina: 50 }) })
    await abrir()
    expect(await screen.findByText("Página 1 de 3")).toBeInTheDocument()
    expect(screen.getByRole("button", { name: "Página anterior" })).toBeDisabled()
    await user.click(screen.getByRole("button", { name: "Próxima página" }))
    await waitFor(() => expect(ultimaConsulta("/admin/qualidade/violacoes").pagina).toBe(2))
    expect(await screen.findByText("Página 2 de 3")).toBeInTheDocument()
  })

  it("sem violações mostra o estado vazio da lista", async () => {
    preparar({ violacoes: pagina([]) })
    await abrir()
    expect(await screen.findByText("Nenhuma violação no período")).toBeInTheDocument()
  })
})

describe("Qualidade da IA: estados da tela", () => {
  it("mostra carregando enquanto busca", () => {
    mocks.GET.mockImplementation(() => new Promise(() => undefined))
    render(<Qualidade hoje={HOJE} />)
    expect(screen.getByLabelText("Carregando qualidade")).toBeInTheDocument()
  })

  it("sem conversa analisada mostra 'nenhuma conversa analisada no período'", async () => {
    preparar({
      resumo: resumo({
        analisadas: 0,
        metricas: resumo().metricas.map((m) => ({ ...m, percentual: null, variacao: null, analisadas: 0, aprovadas: 0 })),
      }),
      violacoes: pagina([]),
    })
    render(<Qualidade hoje={HOJE} />)
    expect(await screen.findByText("Nenhuma conversa analisada no período")).toBeInTheDocument()
    expect(screen.queryByRole("group", { name: "Regras respeitadas" })).toBeNull()
  })

  it("erro na API mostra mensagem e tenta de novo", async () => {
    const user = userEvent.setup()
    vi.spyOn(console, "error").mockImplementation(() => undefined)
    preparar({ erro: true })
    render(<Qualidade hoje={HOJE} />)
    expect(await screen.findByText("Não foi possível carregar a qualidade da IA")).toBeInTheDocument()

    preparar()
    await user.click(screen.getByRole("button", { name: "Tentar de novo" }))
    expect(await screen.findByRole("group", { name: "Regras respeitadas" })).toBeInTheDocument()
  })
})

describe("Qualidade da IA: detalhe e 'Não é erro'", () => {
  async function abrirDetalhe(user: ReturnType<typeof userEvent.setup>, rotulo = "Ver detalhe: desconto_acima_do_limite") {
    await abrir()
    await user.click(await screen.findByRole("button", { name: rotulo }))
    return await screen.findByRole("dialog")
  }

  it("mostra o trecho: cliente, resposta anterior, respostas, ferramentas e motivo", async () => {
    const user = userEvent.setup()
    const gaveta = await abrirDetalhe(user)

    expect(mocks.GET).toHaveBeenCalledWith("/admin/qualidade/violacoes/{violacao_id}", {
      params: { path: { violacao_id: VIOLACAO_1 } },
    })
    expect(await within(gaveta).findByText("Quanto fica o iPhone 13 à vista?")).toBeInTheDocument()
    expect(within(gaveta).getByText("Olá! Como posso ajudar?")).toBeInTheDocument()
    expect(within(gaveta).getByText("O iPhone 13 sai por R$ 3.000, com 15% de desconto.")).toBeInTheDocument()
    expect(within(gaveta).getByText("A IA ofereceu desconto acima do limite da loja.")).toBeInTheDocument()

    expect(within(gaveta).getByText("consultar_estoque")).toBeInTheDocument()
    expect(within(gaveta).getByText(/"modelo": "iPhone 13"/)).toBeInTheDocument()
    expect(within(gaveta).getByText(/"preco": "3500.00"/)).toBeInTheDocument()
    expect(within(gaveta).getByText("Recusada")).toBeInTheDocument()
    expect(within(gaveta).getByText("Com erro")).toBeInTheDocument()
    // saída grande vem truncada: mostra a prévia e o tamanho
    expect(within(gaveta).getByText(/9\.000 bytes/)).toBeInTheDocument()
    expect(within(gaveta).getByText(/"itens": \[1, 2/)).toBeInTheDocument()
  })

  it("trecho indisponível mostra aviso em vez de quebrar", async () => {
    const user = userEvent.setup()
    preparar({ detalhe: detalhe({ trecho: null }) })
    const gaveta = await abrirDetalhe(user)
    expect(await within(gaveta).findByText(/trecho não está mais disponível/i)).toBeInTheDocument()
  })

  it("'Não é erro' marca na hora, grava na API e recarrega os números; 'Desfazer' volta", async () => {
    const user = userEvent.setup()
    const gaveta = await abrirDetalhe(user)
    await within(gaveta).findByText("Quanto fica o iPhone 13 à vista?")
    const antes = chamadas("/admin/qualidade/resumo").length

    await user.click(within(gaveta).getByRole("button", { name: "Não é erro" }))

    expect(mocks.PUT).toHaveBeenCalledWith("/admin/qualidade/violacoes/{violacao_id}/nao-e-erro", {
      params: { path: { violacao_id: VIOLACAO_1 } },
    })
    expect(await within(gaveta).findByRole("button", { name: "Desfazer" })).toBeInTheDocument()
    const tabela = screen.getByRole("table", { name: "Violações", hidden: true })
    expect(within(within(tabela).getAllByRole("row", { hidden: true })[1]).getByText("Não é erro", { ignore: "[hidden]" })).toBeInTheDocument()
    await waitFor(() => expect(chamadas("/admin/qualidade/resumo").length).toBeGreaterThan(antes))
    expect(chamadas("/admin/qualidade/serie").length).toBeGreaterThan(1)

    await user.click(within(gaveta).getByRole("button", { name: "Desfazer" }))
    expect(mocks.DELETE).toHaveBeenCalledWith("/admin/qualidade/violacoes/{violacao_id}/nao-e-erro", {
      params: { path: { violacao_id: VIOLACAO_1 } },
    })
    expect(await within(gaveta).findByRole("button", { name: "Não é erro" })).toBeInTheDocument()
    expect(within(within(tabela).getAllByRole("row", { hidden: true })[1]).queryByText("Não é erro")).toBeNull()
  })

  it("se a API recusa, desfaz a marcação e avisa", async () => {
    const user = userEvent.setup()
    mocks.PUT.mockResolvedValue({ response: { status: 500 }, error: { erros: [{ caminho: "", mensagem: "falhou" }] } })
    const gaveta = await abrirDetalhe(user)
    await within(gaveta).findByText("Quanto fica o iPhone 13 à vista?")

    await user.click(within(gaveta).getByRole("button", { name: "Não é erro" }))

    await waitFor(() => expect(mocks.toast.erro).toHaveBeenCalled())
    expect(within(gaveta).getByRole("button", { name: "Não é erro" })).toBeInTheDocument()
    const tabela = screen.getByRole("table", { name: "Violações", hidden: true })
    expect(within(within(tabela).getAllByRole("row", { hidden: true })[1]).queryByText("Não é erro")).toBeNull()
  })

  it("violação já marcada abre com 'Desfazer'", async () => {
    const user = userEvent.setup()
    preparar({
      violacoes: pagina([item({ nao_e_erro: { por_email: "equipe@x.com", em: "2026-12-06T10:00:00Z" } })]),
    })
    const gaveta = await abrirDetalhe(user)
    expect(within(gaveta).getByRole("button", { name: "Desfazer" })).toBeInTheDocument()
    expect(within(gaveta).getByText(/equipe@x.com/)).toBeInTheDocument()
  })
})

// referência para não perder o id usado nos testes acima
void VIOLACAO_2
