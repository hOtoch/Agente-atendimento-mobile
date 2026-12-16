import { renderHook, waitFor } from "@testing-library/react"
import { describe, expect, it, vi } from "vitest"

import { criarCliente } from "@/lib/api"

import {
  darAcesso,
  gerentesAtivos,
  lerEquipe,
  linhasDosVendedores,
  redefinirSenha,
  tirarAcesso,
  useEquipe,
  type Acesso,
  type Equipe,
} from "./use-acessos"
import { useResumoAcessos } from "./use-resumos"

const LOJA = "00000000-0000-4000-8000-00000000de30"

const acesso = (extra: Partial<Acesso>): Acesso => ({
  usuario_id: "u-1",
  email: "a@loja.com",
  papel: "vendedor",
  nome: null,
  vendedor_id: null,
  vendedor_nome: null,
  ativo: true,
  ultimo_login_em: null,
  ...extra,
})

const vendedor = (id: string, nome: string, ativo = true) => ({
  id,
  nome,
  ativo,
  telefone: null,
  peso_percentual: "50",
})

type Resposta = { status?: number; corpo?: unknown }

function clienteCom(respostas: Record<string, Resposta>) {
  const chamadas: { metodo: string; rota: string; corpo: unknown }[] = []
  const fetchFalso = vi.fn(async (req: Request) => {
    const rota = new URL(req.url).pathname.replace(`/lojas/${LOJA}`, "")
    const corpo = req.method === "GET" || req.method === "DELETE" ? null : await req.json().catch(() => null)
    chamadas.push({ metodo: req.method, rota, corpo })
    const r = respostas[`${req.method} ${rota}`] ?? { status: 404, corpo: {} }
    const status = r.status ?? 200
    return new Response(status === 204 ? null : JSON.stringify(r.corpo ?? {}), {
      status,
      headers: { "Content-Type": "application/json" },
    })
  })
  return { cliente: criarCliente("http://api.local", fetchFalso), chamadas }
}

const EQUIPE_API = {
  "GET /acessos": {
    corpo: {
      acessos: [
        acesso({ usuario_id: "u-ana", email: "ana@loja.com", vendedor_id: "v-ana" }),
        acesso({ usuario_id: "u-bia", email: "bia@loja.com", vendedor_id: "v-bia", ativo: false }),
        acesso({ usuario_id: "u-gil", email: "gil@loja.com", papel: "gerente", vendedor_id: "v-gil", nome: "Gil" }),
        acesso({ usuario_id: "u-ze", email: "ze@loja.com", vendedor_id: "v-saiu" }),
      ],
    },
  },
  "GET /config/vendedores": {
    corpo: {
      vendedores: [
        vendedor("v-ana", "Ana"),
        vendedor("v-bia", "Bia"),
        vendedor("v-caio", "Caio"),
        vendedor("v-gil", "Gil"),
        vendedor("v-saiu", "Saiu", false),
      ],
    },
  },
}

describe("lerEquipe e linhasDosVendedores", () => {
  it("junta acessos e vendedores ativos e dá a situação de cada vendedor", async () => {
    const { cliente } = clienteCom(EQUIPE_API)
    const equipe = (await lerEquipe(cliente, LOJA)) as Equipe
    expect(equipe.vendedores.map((v) => v.nome)).toEqual(["Ana", "Bia", "Caio", "Gil"])
    const linhas = linhasDosVendedores(equipe)
    expect(linhas.map((l) => [l.vendedor.nome, l.situacao])).toEqual([
      ["Ana", "com"],
      ["Bia", "tirado"],
      ["Caio", "sem"],
      ["Gil", "com"],
    ])
    expect(linhas[0].acesso?.email).toBe("ana@loja.com")
    expect(linhas[1].acesso?.email).toBe("bia@loja.com")
    expect(linhas[2].acesso).toBeNull()
  })

  it("falha em qualquer leitura devolve null", async () => {
    const { cliente } = clienteCom({ ...EQUIPE_API, "GET /acessos": { status: 500 } })
    expect(await lerEquipe(cliente, LOJA)).toBeNull()
  })

  it("gerentesAtivos só traz gerente com login ativo", () => {
    const lista = [
      acesso({ usuario_id: "1", papel: "gerente" }),
      acesso({ usuario_id: "2", papel: "gerente", ativo: false }),
      acesso({ usuario_id: "3", papel: "vendedor" }),
    ]
    expect(gerentesAtivos(lista).map((a) => a.usuario_id)).toEqual(["1"])
  })
})

describe("useEquipe e useResumoAcessos", () => {
  it("useEquipe carrega e recarrega", async () => {
    const { cliente } = clienteCom(EQUIPE_API)
    const { result } = renderHook(() => useEquipe(cliente, LOJA))
    expect(result.current.equipe).toBeNull()
    await waitFor(() => expect(result.current.equipe?.acessos).toHaveLength(4))
    expect(result.current.status).toBe("pronto")
  })

  it("o resumo conta vendedores ativos com acesso ativo (gerente ligado conta)", async () => {
    const { cliente } = clienteCom(EQUIPE_API)
    const { result } = renderHook(() => useResumoAcessos(cliente, LOJA))
    expect(result.current.resumo).toBeNull()
    await waitFor(() => expect(result.current.resumo).toEqual({ estado: "2 de 4 vendedores com acesso", tom: "atencao" }))
  })

  it("o resumo marca falhou quando a leitura falha", async () => {
    const { cliente } = clienteCom({})
    const { result } = renderHook(() => useResumoAcessos(cliente, LOJA))
    await waitFor(() => expect(result.current.falhou).toBe(true))
    expect(result.current.resumo).toBeNull()
  })
})

describe("ações de acesso", () => {
  const corpo409 = (codigo: string) => ({ status: 409, corpo: { erros: [{ caminho: "x", mensagem: "x" }], codigo } })

  it("darAcesso devolve o acesso e a senha provisória (201)", async () => {
    const criado = acesso({ usuario_id: "novo", email: "n@loja.com" })
    const { cliente, chamadas } = clienteCom({
      "POST /acessos": { status: 201, corpo: { acesso: criado, senha_provisoria: "Prov-123" } },
    })
    const r = await darAcesso(cliente, LOJA, { email: "n@loja.com", papel: "vendedor", vendedor_id: "v-1" })
    expect(r).toEqual({ ok: true, dados: { acesso: criado, senha: "Prov-123" } })
    expect(chamadas[0].corpo).toEqual({ email: "n@loja.com", papel: "vendedor", vendedor_id: "v-1" })
  })

  it.each([
    ["email_ja_tem_acesso", "Este e-mail já tem acesso", "email"],
    ["vendedor_ja_tem_acesso", "Este vendedor já tem acesso", undefined],
  ])("409 %s vira texto curto", async (codigo, texto, campo) => {
    const { cliente } = clienteCom({ "POST /acessos": corpo409(codigo) })
    const r = await darAcesso(cliente, LOJA, { email: "n@loja.com", papel: "gerente" })
    expect(r).toEqual({ ok: false, erro: texto, campo })
  })

  it("422 usa a mensagem do servidor, no campo do e-mail", async () => {
    const { cliente } = clienteCom({
      "POST /acessos": { status: 422, corpo: { erros: [{ caminho: "email", mensagem: "Informe um e-mail válido." }] } },
    })
    const r = await darAcesso(cliente, LOJA, { email: "x", papel: "gerente" })
    expect(r).toEqual({ ok: false, erro: "Informe um e-mail válido.", campo: "email" })
  })

  it("falha de rede ou 500 vira aviso genérico", async () => {
    const { cliente } = clienteCom({ "POST /acessos": { status: 500 } })
    const r = await darAcesso(cliente, LOJA, { email: "n@loja.com", papel: "gerente" })
    expect(r).toEqual({ ok: false, erro: "Não foi possível salvar. Tente de novo." })
  })

  it("redefinirSenha devolve a senha nova", async () => {
    const { cliente } = clienteCom({ "POST /acessos/u-1/senha": { corpo: { senha_provisoria: "Nova-1" } } })
    expect(await redefinirSenha(cliente, LOJA, "u-1")).toEqual({ ok: true, dados: { senha: "Nova-1" } })
  })

  it("tirarAcesso: 204 ok e 409 último gerente com texto curto", async () => {
    const { cliente } = clienteCom({
      "DELETE /acessos/u-1": { status: 204 },
      "DELETE /acessos/u-2": corpo409("ultimo_gerente"),
    })
    expect(await tirarAcesso(cliente, LOJA, "u-1")).toEqual({ ok: true, dados: null })
    expect(await tirarAcesso(cliente, LOJA, "u-2")).toEqual({
      ok: false,
      erro: "A loja precisa de ao menos um gerente.",
    })
  })
})
