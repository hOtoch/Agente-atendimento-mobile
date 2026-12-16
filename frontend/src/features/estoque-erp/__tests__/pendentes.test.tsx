import { render, screen, waitFor, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import type { ReactNode } from "react"
import { describe, expect, it, vi } from "vitest"

import { criarCliente } from "@/lib/api"

import { Pendentes } from "../pendentes"

vi.mock("next/link", () => ({
  default: ({ href, children, ...resto }: { href: string; children: ReactNode }) => (
    <a href={href} {...resto}>
      {children}
    </a>
  ),
}))

const LOJA = "00000000-0000-4000-8000-00000000de49"
const BASE = `/lojas/${LOJA}/cadastro-erp`

const VAZIO = { modelo: null, marca: null, capacidade_gb: null, condicao: null, cor: null }

function pendente(id: number, extra: Record<string, unknown> = {}) {
  return {
    erp_produto_id: id,
    sku: `MP-${id}`,
    descricao: `Aparelho ${id}`,
    tipo: "CELULAR",
    disponibilidade: "DISPONIVEL",
    preco: "1999.90",
    quantidade: 2,
    motivos: ["modelo_incerto"],
    parcial: VAZIO,
    sugestao: {
      modelo: "Galaxy A54",
      marca: "Samsung",
      capacidade_gb: 128,
      condicao: "seminovo",
      cor: "Preto",
    },
    status_sugestao: "sugerida",
    sugestao_completa: true,
    criado_em: "2026-12-15T12:00:00Z",
    ...extra,
  }
}

function resumo(pendentes: unknown[]) {
  return {
    ultima_sincronizacao_em: "2026-12-15T12:00:00Z",
    ultimo_status: "ok",
    regras: { tipos_celular: [], tipos_fora: [], disponiveis: [], indisponiveis: [], ignorados: [] },
    vistos: null,
    pendentes,
    alertas: [],
    marcas: ["Apple", "Samsung", "Xiaomi"],
    capacidades_gb: [64, 128, 256],
    modelos_conhecidos: ["Galaxy A54"],
  }
}

type Chamada = { metodo: string; caminho: string; corpo: unknown }

function json(corpo: unknown, status = 200) {
  return new Response(JSON.stringify(corpo), { status, headers: { "Content-Type": "application/json" } })
}

/** API falsa com a fila na memória: `escrever` trata as escritas e pode tirar itens de `fila`. */
function apiFalsa(
  fila: unknown[],
  escrever: (c: Chamada, fila: unknown[]) => Response | undefined = () => undefined,
  semConexao = false,
) {
  const chamadas: Chamada[] = []
  const fetchFalso = vi.fn(async (req: Request) => {
    const url = new URL(req.url)
    const texto = req.method === "GET" ? "" : await req.text()
    const chamada: Chamada = {
      metodo: req.method,
      caminho: url.pathname,
      corpo: texto ? JSON.parse(texto) : undefined,
    }
    chamadas.push(chamada)
    if (chamada.metodo === "GET" && chamada.caminho === BASE) {
      if (semConexao) return json({ erros: [{ mensagem: "Sem ERP." }], codigo: "sem_conexao_erp" }, 409)
      return json(resumo(fila))
    }
    return escrever(chamada, fila) ?? json({}, 404)
  })
  return { cliente: criarCliente("http://api.local", fetchFalso), chamadas }
}

const resultado = { entraram: 1, descartados: 0, pendentes: 0 }

function tirar(fila: unknown[], id: number) {
  const i = fila.findIndex((p) => (p as { erp_produto_id: number }).erp_produto_id === id)
  if (i >= 0) fila.splice(i, 1)
}

async function montar(fila: unknown[], escrever?: Parameters<typeof apiFalsa>[1], semConexao = false) {
  const api = apiFalsa(fila, escrever, semConexao)
  render(<Pendentes lojaId={LOJA} cliente={api.cliente} />)
  await waitFor(() => expect(screen.queryByText("Carregando...")).not.toBeInTheDocument())
  return api
}

describe("Pendentes", () => {
  it("mostra item, motivo e sugestão", async () => {
    await montar([pendente(1)])
    const item = screen.getByRole("listitem", { name: "Aparelho 1" })
    expect(within(item).getByText("Não sabemos o modelo")).toBeInTheDocument()
    expect(within(item).getByText("Galaxy A54 · Samsung · 128 GB · Seminovo · Preto")).toBeInTheDocument()
    expect(within(item).getByText(/CELULAR/)).toBeInTheDocument()
    expect(within(item).getByText(/DISPONIVEL/)).toBeInTheDocument()
    expect(within(item).getByText(/R\$\s*1\.999,90/)).toBeInTheDocument()
    expect(within(item).getByText(/2 un/)).toBeInTheDocument()
  })

  it("sem sugestão: avisa que a IA ainda não analisou e não deixa confirmar", async () => {
    await montar([pendente(1, { sugestao: null, status_sugestao: null, sugestao_completa: false })])
    expect(screen.getByText("A IA ainda não analisou")).toBeInTheDocument()
    expect(screen.queryByRole("button", { name: "Confirmar" })).not.toBeInTheDocument()
    expect(screen.getByRole("button", { name: "Editar" })).toBeInTheDocument()
  })

  it("sugestão incompleta: Confirmar some, Editar fica", async () => {
    await montar([pendente(1, { sugestao_completa: false })])
    expect(screen.queryByRole("button", { name: "Confirmar" })).not.toBeInTheDocument()
    expect(screen.getByRole("button", { name: "Editar" })).toBeInTheDocument()
  })

  it("confirmar remove da lista", async () => {
    const { chamadas } = await montar([pendente(1), pendente(2)], (c, fila) => {
      if (c.caminho === `${BASE}/pendentes/1/confirmar`) {
        tirar(fila, 1)
        return json(resultado)
      }
    })
    const item = screen.getByRole("listitem", { name: "Aparelho 1" })
    await userEvent.click(within(item).getByRole("button", { name: "Confirmar" }))

    await waitFor(() => expect(screen.queryByRole("listitem", { name: "Aparelho 1" })).not.toBeInTheDocument())
    expect(screen.getByRole("listitem", { name: "Aparelho 2" })).toBeInTheDocument()
    const envio = chamadas.find((c) => c.caminho === `${BASE}/pendentes/1/confirmar`)
    expect(envio?.corpo).toEqual({
      modelo: "Galaxy A54",
      marca: "Samsung",
      capacidade_gb: 128,
      condicao: "seminovo",
      cor: "Preto",
    })
  })

  it("já resolvido: avisa e a fila é recarregada", async () => {
    await montar([pendente(1)], (c, fila) => {
      if (c.caminho === `${BASE}/pendentes/1/confirmar`) {
        tirar(fila, 1)
        return json({ erros: [{ mensagem: "Já saiu." }], codigo: "ja_resolvido" }, 409)
      }
    })
    await userEvent.click(screen.getByRole("button", { name: "Confirmar" }))
    expect(await screen.findByText("Este item já foi resolvido")).toBeInTheDocument()
    expect(screen.queryByRole("listitem", { name: "Aparelho 1" })).not.toBeInTheDocument()
  })

  it("Não é celular chama a rota e tira da lista", async () => {
    await montar([pendente(1)], (c, fila) => {
      if (c.caminho === `${BASE}/pendentes/1/nao-celular`) {
        tirar(fila, 1)
        return json({ ...resultado, entraram: 0 })
      }
    })
    await userEvent.click(screen.getByRole("button", { name: "Não é celular" }))
    await waitFor(() => expect(screen.queryByRole("listitem", { name: "Aparelho 1" })).not.toBeInTheDocument())
  })

  it("editar abre o formulário com a sugestão e exige o campo que falta", async () => {
    const { chamadas } = await montar(
      [pendente(1, { sugestao_completa: false, sugestao: { ...VAZIO, modelo: "Galaxy A54", marca: "Samsung" } })],
      (c, fila) => {
        if (c.caminho === `${BASE}/pendentes/1/confirmar`) {
          tirar(fila, 1)
          return json(resultado)
        }
      },
    )
    await userEvent.click(screen.getByRole("button", { name: "Editar" }))
    const formulario = await screen.findByRole("dialog")
    expect(within(formulario).getByLabelText("Modelo")).toHaveValue("Galaxy A54")

    await userEvent.click(within(formulario).getByRole("button", { name: "Salvar" }))
    expect(await within(formulario).findByText("Escolha a capacidade")).toBeInTheDocument()
    expect(within(formulario).getByText("Escolha o estado")).toBeInTheDocument()
    expect(chamadas.some((c) => c.metodo === "POST")).toBe(false)

    await userEvent.click(within(formulario).getByRole("radio", { name: "Seminovo" }))
    await userEvent.click(within(formulario).getByRole("combobox", { name: "Capacidade" }))
    await userEvent.click(await screen.findByRole("option", { name: "128 GB" }))
    await userEvent.click(within(formulario).getByRole("button", { name: "Salvar" }))

    await waitFor(() => expect(screen.queryByRole("listitem", { name: "Aparelho 1" })).not.toBeInTheDocument())
    expect(chamadas.find((c) => c.caminho === `${BASE}/pendentes/1/confirmar`)?.corpo).toMatchObject({
      modelo: "Galaxy A54",
      marca: "Samsung",
      capacidade_gb: 128,
      condicao: "seminovo",
    })
  })

  it("confirmação incompleta do servidor marca os campos no formulário", async () => {
    await montar([pendente(1, { sugestao_completa: false, sugestao: null })], (c) => {
      if (c.caminho === `${BASE}/pendentes/1/confirmar`) {
        return json({ erros: [{ mensagem: "Falta." }], codigo: "confirmacao_incompleta", motivos: ["marca_incerta"] }, 422)
      }
    })
    await userEvent.click(screen.getByRole("button", { name: "Editar" }))
    const formulario = await screen.findByRole("dialog")
    await userEvent.type(within(formulario).getByLabelText("Modelo"), "Redmi Note 12")
    await userEvent.click(within(formulario).getByRole("combobox", { name: "Marca" }))
    await userEvent.click(await screen.findByRole("option", { name: "Xiaomi" }))
    await userEvent.click(within(formulario).getByRole("combobox", { name: "Capacidade" }))
    await userEvent.click(await screen.findByRole("option", { name: "64 GB" }))
    await userEvent.click(within(formulario).getByRole("radio", { name: "Novo" }))
    await userEvent.click(within(formulario).getByRole("button", { name: "Salvar" }))

    expect(await within(formulario).findByText("Escolha a marca")).toBeInTheDocument()
  })

  it("confirmar todas mostra a lista e só grava as completas, depois do OK", async () => {
    const fila = [
      pendente(1),
      pendente(2, { descricao: "Incompleto 2", sugestao_completa: false }),
      pendente(3),
    ]
    const { chamadas } = await montar(fila, (c, f) => {
      if (c.caminho === `${BASE}/pendentes/confirmar-sugestoes`) {
        tirar(f, 1)
        tirar(f, 3)
        return json({ entraram: 2, ignorados: [] })
      }
    })
    await userEvent.click(screen.getByRole("button", { name: "Confirmar todas as sugestões completas" }))
    const dialogo = await screen.findByRole("dialog")
    expect(within(dialogo).getByText("Aparelho 1")).toBeInTheDocument()
    expect(within(dialogo).getByText("Aparelho 3")).toBeInTheDocument()
    expect(within(dialogo).queryByText("Incompleto 2")).not.toBeInTheDocument()
    expect(chamadas.some((c) => c.metodo === "POST")).toBe(false)

    await userEvent.click(within(dialogo).getByRole("button", { name: "Confirmar" }))
    expect(await screen.findByText("2 aparelhos entraram")).toBeInTheDocument()
    expect(chamadas.find((c) => c.caminho === `${BASE}/pendentes/confirmar-sugestoes`)?.corpo).toEqual({
      erp_ids: [1, 3],
    })
    expect(screen.queryByRole("listitem", { name: "Aparelho 1" })).not.toBeInTheDocument()
    expect(screen.getByRole("listitem", { name: "Incompleto 2" })).toBeInTheDocument()
  })

  it("cancelar o diálogo não grava nada", async () => {
    const { chamadas } = await montar([pendente(1)])
    await userEvent.click(screen.getByRole("button", { name: "Confirmar todas as sugestões completas" }))
    const dialogo = await screen.findByRole("dialog")
    await userEvent.click(within(dialogo).getByRole("button", { name: "Cancelar" }))
    expect(chamadas.some((c) => c.metodo === "POST")).toBe(false)
  })

  it("sem sugestão completa o botão de confirmar todas não aparece", async () => {
    await montar([pendente(1, { sugestao_completa: false })])
    expect(screen.queryByRole("button", { name: "Confirmar todas as sugestões completas" })).not.toBeInTheDocument()
  })

  it("classificar tipo no item recarrega a fila", async () => {
    const fila = [pendente(1, { tipo: "ANDROID", motivos: ["tipo_nao_classificado"] })]
    const { chamadas } = await montar(fila, (c, f) => {
      if (c.caminho === `${BASE}/classificar`) {
        tirar(f, 1)
        return json({ entraram: 1, descartados: 0, pendentes: 0 })
      }
    })
    expect(screen.getByText("ANDROID é celular?")).toBeInTheDocument()
    await userEvent.click(screen.getByRole("button", { name: "Sim" }))
    await waitFor(() => expect(screen.queryByRole("listitem", { name: "Aparelho 1" })).not.toBeInTheDocument())
    expect(chamadas.find((c) => c.caminho === `${BASE}/classificar`)?.corpo).toEqual({
      campo: "tipo",
      texto: "ANDROID",
      valor: true,
    })
  })

  it("classificar disponibilidade: Não manda valor falso", async () => {
    const fila = [pendente(1, { disponibilidade: "DISPONÍVEL.", motivos: ["disponibilidade_nao_classificada"] })]
    const { chamadas } = await montar(fila, (c) => {
      if (c.caminho === `${BASE}/classificar`) return json(resultado)
    })
    expect(screen.getByText("'DISPONÍVEL.' está à venda?")).toBeInTheDocument()
    await userEvent.click(screen.getByRole("button", { name: "Não" }))
    await waitFor(() =>
      expect(chamadas.find((c) => c.caminho === `${BASE}/classificar`)?.corpo).toEqual({
        campo: "disponibilidade",
        texto: "DISPONÍVEL.",
        valor: false,
      }),
    )
  })

  it("sincronizar agora chama a rota e recarrega a fila", async () => {
    const fila = [pendente(1)]
    const { chamadas } = await montar(fila, (c, f) => {
      if (c.caminho === `/lojas/${LOJA}/config/erp/sincronizar`) {
        f.push(pendente(9))
        return json({})
      }
    })
    await userEvent.click(screen.getByRole("button", { name: "Sincronizar agora" }))
    expect(await screen.findByRole("listitem", { name: "Aparelho 9" })).toBeInTheDocument()
    expect(chamadas.some((c) => c.metodo === "POST" && c.caminho.endsWith("/config/erp/sincronizar"))).toBe(true)
  })

  it("sem conexão mostra o convite para o ERP", async () => {
    await montar([], undefined, true)
    expect(screen.getByText("Conecte o ERP em Ajustes")).toBeInTheDocument()
    expect(screen.getByRole("link", { name: "Abrir Ajustes" })).toHaveAttribute("href", "/configuracoes?ajuste=erp")
  })

  it("lista vazia mostra que nada espera revisão", async () => {
    await montar([])
    expect(screen.getByText("Nenhum aparelho esperando revisão")).toBeInTheDocument()
  })
})
