import { act, renderHook, waitFor } from "@testing-library/react"
import { describe, expect, it, vi } from "vitest"

import { criarCliente } from "@/lib/api"

import { useAlertasCadastro, useCadastroErp, useImportados } from "./use-cadastro-erp"

const LOJA = "00000000-0000-4000-8000-00000000de49"
const BASE = `/lojas/${LOJA}/cadastro-erp`

const RESUMO = {
  ultima_sincronizacao_em: "2026-12-15T12:00:00Z",
  ultimo_status: "ok",
  regras: { tipos_celular: ["celular"], tipos_fora: [], disponiveis: [], indisponiveis: [], ignorados: [] },
  vistos: null,
  pendentes: [{ erp_produto_id: 1, sku: "MP-1" }],
  alertas: [],
  marcas: ["Apple"],
  capacidades_gb: [64, 128],
  modelos_conhecidos: [],
}

const CONFIRMACAO = { modelo: "Redmi Note 12", marca: "Xiaomi", capacidade_gb: 128, condicao: "seminovo" as const }

type Chamada = { metodo: string; caminho: string; busca: string; corpo: unknown }

function json(corpo: unknown, status = 200) {
  return new Response(JSON.stringify(corpo), { status, headers: { "Content-Type": "application/json" } })
}

function apiFalsa(responder: (c: Chamada) => Response | undefined) {
  const chamadas: Chamada[] = []
  const fetchFalso = vi.fn(async (req: Request) => {
    const url = new URL(req.url)
    const texto = req.method === "GET" ? "" : await req.text()
    const chamada: Chamada = {
      metodo: req.method,
      caminho: url.pathname,
      busca: url.search,
      corpo: texto ? JSON.parse(texto) : undefined,
    }
    chamadas.push(chamada)
    return responder(chamada) ?? json({}, 404)
  })
  return { cliente: criarCliente("http://api.local", fetchFalso), chamadas }
}

const resumos = (c: Chamada[]) => c.filter((x) => x.metodo === "GET" && x.caminho === BASE).length

describe("useCadastroErp", () => {
  it("carrega o resumo", async () => {
    const { cliente } = apiFalsa((c) => (c.caminho === BASE ? json(RESUMO) : undefined))
    const { result } = renderHook(() => useCadastroErp(cliente, LOJA))
    expect(result.current.carregando).toBe(true)
    await waitFor(() => expect(result.current.resumo).toEqual(RESUMO))
    expect(result.current.carregando).toBe(false)
    expect(result.current.erro).toBeNull()
    expect(result.current.semConexao).toBe(false)
  })

  it("sem conexão com o ERP marca semConexao", async () => {
    const { cliente } = apiFalsa(() =>
      json({ erros: [{ caminho: "erp", mensagem: "Conecte o ERP." }], codigo: "sem_conexao_erp" }, 409),
    )
    const { result } = renderHook(() => useCadastroErp(cliente, LOJA))
    await waitFor(() => expect(result.current.semConexao).toBe(true))
    expect(result.current.resumo).toBeNull()
    expect(result.current.carregando).toBe(false)
    expect(result.current.erro).toBeNull()
  })

  it("falha de rede vira erro", async () => {
    const { cliente } = apiFalsa(() => json({}, 500))
    const { result } = renderHook(() => useCadastroErp(cliente, LOJA))
    await waitFor(() => expect(result.current.erro).toBe("Não foi possível carregar o cadastro do ERP."))
    expect(result.current.semConexao).toBe(false)
  })

  it("classificar envia o corpo e recarrega o resumo", async () => {
    const { cliente, chamadas } = apiFalsa((c) => {
      if (c.caminho === BASE) return json(RESUMO)
      if (c.caminho === `${BASE}/classificar`) return json({ entraram: 2, descartados: 0, pendentes: 1 })
    })
    const { result } = renderHook(() => useCadastroErp(cliente, LOJA))
    await waitFor(() => expect(result.current.resumo).not.toBeNull())

    let r: Awaited<ReturnType<typeof result.current.classificar>> | undefined
    await act(async () => {
      r = await result.current.classificar("tipo", "ANDROID", true)
    })

    expect(r).toEqual({ ok: true, dados: { entraram: 2, descartados: 0, pendentes: 1 } })
    expect(chamadas.find((c) => c.caminho === `${BASE}/classificar`)?.corpo).toEqual({
      campo: "tipo",
      texto: "ANDROID",
      valor: true,
    })
    expect(resumos(chamadas)).toBe(2)
  })

  it("confirmar manda o aparelho e recarrega", async () => {
    const { cliente, chamadas } = apiFalsa((c) => {
      if (c.caminho === BASE) return json(RESUMO)
      if (c.caminho === `${BASE}/pendentes/1/confirmar`) return json({ entraram: 1, descartados: 0, pendentes: 0 })
    })
    const { result } = renderHook(() => useCadastroErp(cliente, LOJA))
    await waitFor(() => expect(result.current.resumo).not.toBeNull())

    await act(async () => {
      await result.current.confirmar(1, CONFIRMACAO)
    })

    expect(chamadas.find((c) => c.metodo === "POST")?.corpo).toEqual(CONFIRMACAO)
    expect(resumos(chamadas)).toBe(2)
  })

  it("confirmação incompleta devolve o código e os motivos, e o resumo é recarregado", async () => {
    const { cliente, chamadas } = apiFalsa((c) => {
      if (c.caminho === BASE) return json(RESUMO)
      return json(
        {
          erros: [{ caminho: "confirmacao", mensagem: "O item ainda ficaria pendente." }],
          codigo: "confirmacao_incompleta",
          motivos: ["tipo_nao_classificado"],
        },
        422,
      )
    })
    const { result } = renderHook(() => useCadastroErp(cliente, LOJA))
    await waitFor(() => expect(result.current.resumo).not.toBeNull())

    let r: Awaited<ReturnType<typeof result.current.confirmar>> | undefined
    await act(async () => {
      r = await result.current.confirmar(1, CONFIRMACAO)
    })

    expect(r).toEqual({
      ok: false,
      codigo: "confirmacao_incompleta",
      mensagem: "O item ainda ficaria pendente.",
      motivos: ["tipo_nao_classificado"],
    })
    expect(resumos(chamadas)).toBe(2)
  })

  it("já resolvido devolve o código e recarrega a fila", async () => {
    const { cliente, chamadas } = apiFalsa((c) => {
      if (c.caminho === BASE) return json(RESUMO)
      return json({ erros: [{ caminho: "erp_produto_id", mensagem: "Já saiu da fila." }], codigo: "ja_resolvido" }, 409)
    })
    const { result } = renderHook(() => useCadastroErp(cliente, LOJA))
    await waitFor(() => expect(result.current.resumo).not.toBeNull())

    let r: Awaited<ReturnType<typeof result.current.naoCelular>> | undefined
    await act(async () => {
      r = await result.current.naoCelular(1)
    })

    expect(r).toMatchObject({ ok: false, codigo: "ja_resolvido", motivos: [] })
    expect(chamadas.some((c) => c.caminho === `${BASE}/pendentes/1/nao-celular`)).toBe(true)
    expect(resumos(chamadas)).toBe(2)
  })

  it("confirmarSugestoes manda os ids e devolve o lote", async () => {
    const { cliente, chamadas } = apiFalsa((c) => {
      if (c.caminho === BASE) return json(RESUMO)
      if (c.caminho === `${BASE}/pendentes/confirmar-sugestoes`) return json({ entraram: 2, ignorados: [3] })
    })
    const { result } = renderHook(() => useCadastroErp(cliente, LOJA))
    await waitFor(() => expect(result.current.resumo).not.toBeNull())

    let r: Awaited<ReturnType<typeof result.current.confirmarSugestoes>> | undefined
    await act(async () => {
      r = await result.current.confirmarSugestoes([1, 2, 3])
    })

    expect(r).toEqual({ ok: true, dados: { entraram: 2, ignorados: [3] } })
    expect(chamadas.find((c) => c.metodo === "POST")?.corpo).toEqual({ erp_ids: [1, 2, 3] })
    expect(resumos(chamadas)).toBe(2)
  })

  it("voltar para a fila usa 204 e recarrega", async () => {
    const { cliente, chamadas } = apiFalsa((c) => {
      if (c.caminho === BASE) return json(RESUMO)
      if (c.caminho === `${BASE}/ignorados/9/voltar`) return new Response(null, { status: 204 })
    })
    const { result } = renderHook(() => useCadastroErp(cliente, LOJA))
    await waitFor(() => expect(result.current.resumo).not.toBeNull())

    let r: Awaited<ReturnType<typeof result.current.voltar>> | undefined
    await act(async () => {
      r = await result.current.voltar(9)
    })

    expect(r?.ok).toBe(true)
    expect(resumos(chamadas)).toBe(2)
  })

  it("erro sem corpo conhecido ganha mensagem padrão", async () => {
    const { cliente } = apiFalsa((c) => (c.caminho === BASE ? json(RESUMO) : new Response("", { status: 500 })))
    const { result } = renderHook(() => useCadastroErp(cliente, LOJA))
    await waitFor(() => expect(result.current.resumo).not.toBeNull())

    let r: Awaited<ReturnType<typeof result.current.voltar>> | undefined
    await act(async () => {
      r = await result.current.voltar(9)
    })

    expect(r).toEqual({ ok: false, codigo: null, mensagem: "Não foi possível salvar. Tente de novo.", motivos: [] })
  })
})

const IMPORTADO = {
  sku: "MP-7",
  erp_produto_id: 7,
  modelo: "Galaxy A07",
  marca: "Samsung",
  capacidade_gb: 128,
  cor: "Preto",
  condicao: "seminovo",
  preco_pix: "1500.00",
  quantidade: 2,
  bateria_pct: 90,
  corrigido: false,
}

describe("useImportados", () => {
  it("lista e busca pelo texto (recarrega ao mudar a busca)", async () => {
    const { cliente, chamadas } = apiFalsa((c) => (c.caminho === `${BASE}/importados` ? json([IMPORTADO]) : undefined))
    const { result, rerender } = renderHook(({ busca }) => useImportados(cliente, LOJA, busca), {
      initialProps: { busca: "" },
    })
    await waitFor(() => expect(result.current.itens).toEqual([IMPORTADO]))
    expect(chamadas[0].busca).toBe("")

    rerender({ busca: "moto" })
    await waitFor(() => expect(chamadas.at(-1)?.busca).toBe("?busca=moto"))
  })

  it("corrigir manda só o que mudou e recarrega a lista", async () => {
    let corrigido = false
    const { cliente, chamadas } = apiFalsa((c) => {
      if (c.metodo === "PUT") {
        corrigido = true
        return json({ ...IMPORTADO, cor: "Azul", corrigido: true })
      }
      if (c.caminho === `${BASE}/importados`) return json([{ ...IMPORTADO, corrigido }])
    })
    const { result } = renderHook(() => useImportados(cliente, LOJA, ""))
    await waitFor(() => expect(result.current.itens).toHaveLength(1))

    let r: Awaited<ReturnType<typeof result.current.corrigir>> | undefined
    await act(async () => {
      r = await result.current.corrigir("MP-7", { cor: "Azul" })
    })

    expect(r?.ok).toBe(true)
    const put = chamadas.find((c) => c.metodo === "PUT")
    expect(put?.caminho).toBe(`${BASE}/importados/MP-7`)
    expect(put?.corpo).toEqual({ cor: "Azul" })
    await waitFor(() => expect(result.current.itens[0].corrigido).toBe(true))
  })

  it("item que não é do ERP volta o código item_nao_importado", async () => {
    const { cliente } = apiFalsa((c) => {
      if (c.metodo === "PUT")
        return json({ erros: [{ caminho: "sku", mensagem: "Não é do ERP." }], codigo: "item_nao_importado" }, 404)
      return json([])
    })
    const { result } = renderHook(() => useImportados(cliente, LOJA, ""))
    await waitFor(() => expect(result.current.carregando).toBe(false))

    let r: Awaited<ReturnType<typeof result.current.corrigir>> | undefined
    await act(async () => {
      r = await result.current.corrigir("X", { cor: "Azul" })
    })

    expect(r).toMatchObject({ ok: false, codigo: "item_nao_importado" })
  })
})

describe("useAlertasCadastro", () => {
  it("traz alertas e pendentes e recarrega sob demanda", async () => {
    let corpo = { alertas: ["nada_importado"], pendentes: 3 }
    const { cliente } = apiFalsa((c) => (c.caminho === `${BASE}/alertas` ? json(corpo) : undefined))
    const { result } = renderHook(() => useAlertasCadastro(cliente, LOJA))
    expect(result.current.alertas).toEqual([])
    expect(result.current.pendentes).toBe(0)
    await waitFor(() => expect(result.current.alertas).toEqual(["nada_importado"]))
    expect(result.current.pendentes).toBe(3)

    corpo = { alertas: [], pendentes: 0 }
    act(() => result.current.recarregar())
    await waitFor(() => expect(result.current.alertas).toEqual([]))
  })

  it("falha da API não quebra: sem alertas", async () => {
    const { cliente } = apiFalsa(() => json({}, 500))
    const { result } = renderHook(() => useAlertasCadastro(cliente, LOJA))
    await waitFor(() => expect(result.current.alertas).toEqual([]))
    expect(result.current.pendentes).toBe(0)
  })
})
