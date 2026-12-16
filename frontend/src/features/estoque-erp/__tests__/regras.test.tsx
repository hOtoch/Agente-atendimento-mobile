import { render, screen, waitFor, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import type { ReactNode } from "react"
import { describe, expect, it, vi } from "vitest"

import { criarCliente } from "@/lib/api"

import { RegrasEstoqueErp } from "../regras"

vi.mock("next/link", () => ({
  default: ({ href, children, ...resto }: { href: string; children: ReactNode }) => (
    <a href={href} {...resto}>
      {children}
    </a>
  ),
}))

const LOJA = "00000000-0000-4000-8000-00000000de49"
const BASE = `/lojas/${LOJA}/cadastro-erp`

type Chamada = { metodo: string; caminho: string; corpo: unknown }

function json(corpo: unknown, status = 200) {
  return new Response(JSON.stringify(corpo), { status, headers: { "Content-Type": "application/json" } })
}

const VISTOS = {
  tipos: [
    { texto: "Celular", quantidade: 40, parecem_celular: 40, exemplos: ["iPhone 12", "Galaxy A14"], situacao: "celular" },
    { texto: "Capinha", quantidade: 12, parecem_celular: 0, exemplos: ["Capa azul"], situacao: "nao_classificado" },
  ],
  disponibilidades: [
    { texto: "Disponível", quantidade: 30, parecem_celular: 30, exemplos: ["iPhone 12"], situacao: "a_venda" },
    { texto: "Reservado", quantidade: 5, parecem_celular: 5, exemplos: ["Moto G"], situacao: "nao_classificado" },
  ],
}

function resumo(sobrescrever: Record<string, unknown> = {}) {
  return {
    ultima_sincronizacao_em: "2026-12-15T12:00:00Z",
    ultimo_status: "ok",
    regras: {
      tipos_celular: ["Celular"],
      tipos_fora: [],
      disponiveis: ["Disponível"],
      indisponiveis: [],
      ignorados: [{ erp_produto_id: 7, descricao: "Capinha transparente" }],
    },
    vistos: VISTOS,
    pendentes: [{ erp_produto_id: 1, sku: "MP-1" }],
    alertas: [],
    marcas: [],
    capacidades_gb: [],
    modelos_conhecidos: [],
    ...sobrescrever,
  }
}

function montar(responder: (c: Chamada) => Response | undefined) {
  const chamadas: Chamada[] = []
  const fetchFalso = vi.fn(async (req: Request) => {
    const url = new URL(req.url)
    const texto = req.method === "GET" ? "" : await req.text()
    const chamada: Chamada = { metodo: req.method, caminho: url.pathname, corpo: texto ? JSON.parse(texto) : undefined }
    chamadas.push(chamada)
    return responder(chamada) ?? json({}, 404)
  })
  const cliente = criarCliente("http://api.local", fetchFalso)
  render(<RegrasEstoqueErp cliente={cliente} lojaId={LOJA} />)
  return { chamadas }
}

describe("RegrasEstoqueErp", () => {
  it("lista os tipos e as disponibilidades vistos, com a situação e os exemplos", async () => {
    montar((c) => (c.caminho === BASE ? json(resumo()) : undefined))
    expect(await screen.findByText("Capinha")).toBeInTheDocument()
    expect(screen.getByText("Capa azul")).toBeInTheDocument()
    expect(screen.getByText(/iPhone 12, Galaxy A14/)).toBeInTheDocument()
    expect(screen.getByText("Reservado")).toBeInTheDocument()
    expect(screen.getAllByText("Sem classificação")).toHaveLength(2)
  })

  it("trocar a classificação de um tipo chama classificar e mostra o resultado", async () => {
    const { chamadas } = montar((c) => {
      if (c.caminho === `${BASE}/classificar`) return json({ entraram: 12, pendentes: 3, descartados: 0 })
      if (c.caminho === BASE) return json(resumo())
      return undefined
    })
    await screen.findByText("Capinha")
    const grupo = screen.getByRole("radiogroup", { name: "Tipo Capinha" })
    await userEvent.click(within(grupo).getByRole("radio", { name: "É celular" }))
    await waitFor(() =>
      expect(chamadas.find((c) => c.caminho === `${BASE}/classificar`)?.corpo).toEqual({
        campo: "tipo",
        texto: "Capinha",
        valor: true,
      }),
    )
    const aviso = await screen.findByRole("status")
    expect(aviso).toHaveTextContent("12")
    expect(aviso).toHaveTextContent("3")
    // recarregou o resumo
    expect(chamadas.filter((c) => c.metodo === "GET" && c.caminho === BASE).length).toBeGreaterThanOrEqual(2)
  })

  it("a disponibilidade usa 'Fora de venda' e manda o campo certo", async () => {
    const { chamadas } = montar((c) => {
      if (c.caminho === `${BASE}/classificar`) return json({ entraram: 0, pendentes: 0, descartados: 5 })
      if (c.caminho === BASE) return json(resumo())
      return undefined
    })
    await screen.findByText("Reservado")
    const grupo = screen.getByRole("radiogroup", { name: "Disponibilidade Reservado" })
    await userEvent.click(within(grupo).getByRole("radio", { name: "Fora de venda" }))
    await waitFor(() =>
      expect(chamadas.find((c) => c.caminho === `${BASE}/classificar`)?.corpo).toEqual({
        campo: "disponibilidade",
        texto: "Reservado",
        valor: false,
      }),
    )
  })

  it("'Voltar para a fila' chama voltar e o item some dos marcados", async () => {
    let voltou = false
    const { chamadas } = montar((c) => {
      if (c.caminho === `${BASE}/ignorados/7/voltar`) {
        voltou = true
        return new Response(null, { status: 204 })
      }
      if (c.caminho === BASE) {
        return json(resumo(voltou ? { regras: { ...resumo().regras, ignorados: [] } } : {}))
      }
      return undefined
    })
    expect(await screen.findByText("Capinha transparente")).toBeInTheDocument()
    await userEvent.click(screen.getByRole("button", { name: "Voltar para a fila" }))
    await waitFor(() => expect(screen.queryByText("Capinha transparente")).not.toBeInTheDocument())
    expect(chamadas.some((c) => c.metodo === "POST" && c.caminho === `${BASE}/ignorados/7/voltar`)).toBe(true)
  })

  it("'Sincronizar agora' sincroniza e recarrega o resumo", async () => {
    const { chamadas } = montar((c) => {
      if (c.caminho === `/lojas/${LOJA}/config/erp/sincronizar`) return json({ ultimo_status: "ok" })
      if (c.caminho === BASE) return json(resumo())
      return undefined
    })
    await screen.findByText("Capinha")
    const antes = chamadas.filter((c) => c.caminho === BASE).length
    await userEvent.click(screen.getByRole("button", { name: "Sincronizar agora" }))
    await waitFor(() => expect(chamadas.filter((c) => c.caminho === BASE).length).toBe(antes + 1))
    expect(chamadas.some((c) => c.metodo === "POST" && c.caminho === `/lojas/${LOJA}/config/erp/sincronizar`)).toBe(true)
  })

  it("sem conexão com o ERP mostra o convite para conectar", async () => {
    montar(() => json({ erros: [{ caminho: "erp", mensagem: "Conecte o ERP." }], codigo: "sem_conexao_erp" }, 409))
    expect(await screen.findByText("Conecte o ERP em Ajustes")).toBeInTheDocument()
    expect(screen.getByRole("link", { name: /Ajustes/ })).toHaveAttribute("href", "/configuracoes?ajuste=erp")
  })

  it("sem nada visto ainda pede para sincronizar", async () => {
    montar((c) => (c.caminho === BASE ? json(resumo({ vistos: null })) : undefined))
    expect(await screen.findByText("Sincronize para ver o que o ERP mandou")).toBeInTheDocument()
  })

  it("erro ao carregar mostra o aviso", async () => {
    montar(() => json({}, 500))
    expect(await screen.findByRole("alert")).toHaveTextContent("Não foi possível carregar o cadastro do ERP.")
  })
})
