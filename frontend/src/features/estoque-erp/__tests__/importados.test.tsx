import { render, screen, waitFor, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import type { ReactNode } from "react"
import { describe, expect, it, vi } from "vitest"

import { criarCliente } from "@/lib/api"

import { Importados } from "../importados"

vi.mock("next/link", () => ({
  default: ({ href, children, ...resto }: { href: string; children: ReactNode }) => (
    <a href={href} {...resto}>
      {children}
    </a>
  ),
}))

const LOJA = "00000000-0000-4000-8000-00000000de49"
const BASE = `/lojas/${LOJA}/cadastro-erp`

const RESUMO = {
  ultima_sincronizacao_em: "2026-12-15T17:30:00Z",
  ultimo_status: "ok",
  regras: { tipos_celular: [], tipos_fora: [], disponiveis: [], indisponiveis: [], ignorados: [] },
  vistos: null,
  pendentes: [
    { erp_produto_id: 1, sku: "MP-1" },
    { erp_produto_id: 2, sku: "MP-2" },
  ],
  alertas: [],
  marcas: ["Apple", "Samsung", "Xiaomi"],
  capacidades_gb: [64, 128, 256],
  modelos_conhecidos: ["iPhone 13", "Galaxy S23"],
}

type Item = {
  sku: string
  erp_produto_id: number
  modelo: string
  marca: string
  capacidade_gb: number
  condicao: "novo" | "seminovo"
  cor: string
  preco_pix: string
  quantidade: number
  bateria_pct: number | null
  corrigido: boolean
}

function item(parcial: Partial<Item> & Pick<Item, "sku" | "modelo" | "marca">): Item {
  return {
    erp_produto_id: 10,
    capacidade_gb: 128,
    condicao: "seminovo",
    cor: "Preto",
    preco_pix: "2999.90",
    quantidade: 4,
    bateria_pct: null,
    corrigido: false,
    ...parcial,
  }
}

type Chamada = { metodo: string; caminho: string; busca: string; corpo: unknown }

function json(corpo: unknown, status = 200) {
  return new Response(JSON.stringify(corpo), { status, headers: { "Content-Type": "application/json" } })
}

function apiFalsa(
  opcoes: {
    itens?: Item[]
    resumo?: Response
    corrigir?: (sku: string, corpo: Record<string, unknown>) => Response
  } = {},
) {
  const itens = opcoes.itens ?? [
    item({ sku: "MP-1", modelo: "iPhone 13", marca: "Apple" }),
    item({ sku: "MP-2", modelo: "Galaxy S23", marca: "Samsung", corrigido: true }),
  ]
  const chamadas: Chamada[] = []
  const fetchFalso = vi.fn(async (req: Request) => {
    const url = new URL(req.url)
    const texto = req.method === "GET" ? "" : await req.text()
    const corpo = texto ? JSON.parse(texto) : undefined
    chamadas.push({ metodo: req.method, caminho: url.pathname, busca: url.search, corpo })
    if (req.method === "GET" && url.pathname === BASE) return opcoes.resumo ?? json(RESUMO)
    if (req.method === "GET" && url.pathname === `${BASE}/importados`) {
      const termo = (url.searchParams.get("busca") ?? "").toLowerCase()
      return json(
        itens.filter((i) => !termo || `${i.modelo} ${i.marca}`.toLowerCase().includes(termo)),
      )
    }
    if (req.method === "PUT" && url.pathname.startsWith(`${BASE}/importados/`)) {
      const sku = decodeURIComponent(url.pathname.split("/").pop() as string)
      if (opcoes.corrigir) return opcoes.corrigir(sku, corpo)
      const alvo = itens.find((i) => i.sku === sku) as Item
      Object.assign(alvo, corpo, { corrigido: true })
      return json(alvo)
    }
    if (req.method === "POST" && url.pathname === `/lojas/${LOJA}/config/erp/sincronizar`) {
      return json({ ultimo_status: "ok" })
    }
    return json({}, 404)
  })
  return { cliente: criarCliente("http://api.local", fetchFalso), chamadas }
}

function semConexao() {
  return json({ erros: [{ mensagem: "Conecte o ERP" }], codigo: "sem_conexao_erp" }, 409)
}

async function montar(api = apiFalsa()) {
  render(<Importados lojaId={LOJA} cliente={api.cliente} />)
  return api
}

const linhaDe = (modelo: string) => screen.getByText(modelo).closest("li") as HTMLElement

describe("Importados", () => {
  it("lista os aparelhos com marca, capacidade, cor, estado, preço e quantidade", async () => {
    await montar()
    await screen.findByText("iPhone 13")
    const linha = within(linhaDe("iPhone 13"))
    expect(linha.getByText(/Apple/)).toBeInTheDocument()
    expect(linha.getByText(/128 GB/)).toBeInTheDocument()
    expect(linha.getByText(/Preto/)).toBeInTheDocument()
    expect(linha.getByText(/Seminovo/)).toBeInTheDocument()
    expect(linha.getByText(/2\.999,90/)).toBeInTheDocument()
    expect(linha.getByText(/4 un/)).toBeInTheDocument()
  })

  it("mostra o selo 'corrigido' só na linha corrigida", async () => {
    await montar()
    await screen.findByText("iPhone 13")
    expect(within(linhaDe("Galaxy S23")).getByText("Corrigido")).toBeInTheDocument()
    expect(within(linhaDe("iPhone 13")).queryByText("Corrigido")).not.toBeInTheDocument()
  })

  it("mostra a aba Importados ativa e o contador de pendentes", async () => {
    await montar()
    expect(screen.getByRole("heading", { name: "Estoque do ERP" })).toBeInTheDocument()
    expect(screen.getByRole("link", { name: "Importados" })).toHaveAttribute("aria-current", "page")
    expect(await screen.findByRole("link", { name: "Pendentes 2" })).toBeInTheDocument()
  })

  it("a busca filtra por modelo ou marca", async () => {
    const usuario = userEvent.setup()
    const api = await montar()
    await screen.findByText("iPhone 13")
    await usuario.type(screen.getByRole("searchbox", { name: /buscar/i }), "samsung")
    await waitFor(() => expect(screen.queryByText("iPhone 13")).not.toBeInTheDocument())
    expect(screen.getByText("Galaxy S23")).toBeInTheDocument()
    expect(api.chamadas.some((c) => c.busca.includes("busca=samsung"))).toBe(true)
  })

  it("corrigir o modelo chama a API só com o que mudou e atualiza a linha", async () => {
    const usuario = userEvent.setup()
    const api = await montar()
    await screen.findByText("iPhone 13")
    await usuario.click(within(linhaDe("iPhone 13")).getByRole("button", { name: /corrigir/i }))

    const campo = await screen.findByRole("textbox", { name: "Modelo" })
    expect(campo).toHaveValue("iPhone 13")
    await usuario.clear(campo)
    await usuario.type(campo, "iPhone 13 Pro")
    await usuario.click(screen.getByRole("button", { name: "Salvar" }))

    await waitFor(() => expect(screen.getByText("iPhone 13 Pro")).toBeInTheDocument())
    const put = api.chamadas.find((c) => c.metodo === "PUT")
    expect(put?.caminho).toBe(`${BASE}/importados/MP-1`)
    expect(put?.corpo).toEqual({ modelo: "iPhone 13 Pro" })
    expect(within(linhaDe("iPhone 13 Pro")).getByText("Corrigido")).toBeInTheDocument()
    await waitFor(() => expect(screen.queryByRole("textbox", { name: "Modelo" })).not.toBeInTheDocument())
  })

  it("converte capacidade e estado para o formato da API", async () => {
    const usuario = userEvent.setup()
    const api = await montar()
    await screen.findByText("iPhone 13")
    await usuario.click(within(linhaDe("iPhone 13")).getByRole("button", { name: /corrigir/i }))
    await usuario.click(await screen.findByRole("radio", { name: "Novo" }))
    await usuario.click(screen.getByRole("button", { name: "Salvar" }))
    await waitFor(() => expect(api.chamadas.some((c) => c.metodo === "PUT")).toBe(true))
    expect(api.chamadas.find((c) => c.metodo === "PUT")?.corpo).toEqual({ condicao: "novo" })
  })

  it("não chama a API quando nada mudou", async () => {
    const usuario = userEvent.setup()
    const api = await montar()
    await screen.findByText("iPhone 13")
    await usuario.click(within(linhaDe("iPhone 13")).getByRole("button", { name: /corrigir/i }))
    await usuario.click(await screen.findByRole("button", { name: "Salvar" }))
    await waitFor(() => expect(screen.queryByRole("textbox", { name: "Modelo" })).not.toBeInTheDocument())
    expect(api.chamadas.some((c) => c.metodo === "PUT")).toBe(false)
  })

  it("preço e quantidade não têm campo de edição, só a nota 'Vêm do ERP'", async () => {
    const usuario = userEvent.setup()
    await montar()
    await screen.findByText("iPhone 13")
    // Na lista, o único campo é a busca.
    expect(screen.queryAllByRole("textbox")).toHaveLength(0)
    expect(screen.getAllByRole("searchbox")).toHaveLength(1)

    await usuario.click(within(linhaDe("iPhone 13")).getByRole("button", { name: /corrigir/i }))
    const dialogo = await screen.findByRole("dialog")
    expect(within(dialogo).getByText(/vêm do erp/i)).toBeInTheDocument()
    expect(within(dialogo).queryByRole("textbox", { name: /preço/i })).not.toBeInTheDocument()
    expect(within(dialogo).queryByRole("spinbutton")).not.toBeInTheDocument()
    expect(within(dialogo).queryByLabelText(/quantidade/i)).not.toBeInTheDocument()
    // Só os campos do aparelho: modelo e cor.
    expect(within(dialogo).getAllByRole("textbox").map((e) => e.getAttribute("aria-labelledby"))).toHaveLength(2)
  })

  it("mostra o erro do servidor e mantém o formulário aberto", async () => {
    const usuario = userEvent.setup()
    await montar(
      apiFalsa({
        corrigir: () => json({ erros: [{ mensagem: "Modelo inválido." }], codigo: "modelo_invalido" }, 422),
      }),
    )
    await screen.findByText("iPhone 13")
    await usuario.click(within(linhaDe("iPhone 13")).getByRole("button", { name: /corrigir/i }))
    const campo = await screen.findByRole("textbox", { name: "Modelo" })
    await usuario.type(campo, "x")
    await usuario.click(screen.getByRole("button", { name: "Salvar" }))
    expect(await screen.findByText("Modelo inválido.")).toBeInTheDocument()
    expect(screen.getByRole("textbox", { name: "Modelo" })).toBeInTheDocument()
  })

  it("sem conexão com o ERP: convida a conectar em Ajustes", async () => {
    await montar(apiFalsa({ resumo: semConexao() }))
    expect(await screen.findByText("Conecte o ERP em Ajustes")).toBeInTheDocument()
    expect(screen.getByRole("link", { name: /ajustes/i })).toHaveAttribute("href", "/configuracoes?ajuste=erp")
    expect(screen.queryByRole("searchbox")).not.toBeInTheDocument()
  })

  it("lista vazia: 'Nenhum aparelho importado ainda'", async () => {
    await montar(apiFalsa({ itens: [] }))
    expect(await screen.findByText("Nenhum aparelho importado ainda")).toBeInTheDocument()
  })

  it("'Sincronizar agora' sincroniza e recarrega a lista", async () => {
    const usuario = userEvent.setup()
    const api = await montar()
    await screen.findByText("iPhone 13")
    const antes = api.chamadas.filter((c) => c.caminho === `${BASE}/importados`).length
    await usuario.click(screen.getByRole("button", { name: "Sincronizar agora" }))
    await waitFor(() =>
      expect(api.chamadas.filter((c) => c.caminho === `${BASE}/importados`).length).toBeGreaterThan(antes),
    )
    expect(api.chamadas.some((c) => c.metodo === "POST" && c.caminho === `/lojas/${LOJA}/config/erp/sincronizar`)).toBe(
      true,
    )
  })

  it("falha ao carregar: mostra o aviso", async () => {
    await montar(apiFalsa({ resumo: json({}, 500) }))
    expect(await screen.findByText("Não foi possível carregar o cadastro do ERP.")).toBeInTheDocument()
  })
})
