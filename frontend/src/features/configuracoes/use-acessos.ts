"use client"

import { useCallback } from "react"

import type { Cliente } from "@/features/onboarding/grades"
import { useCarga } from "@/features/qualidade/use-carga"
import type { components } from "@/lib/api/schema"

export type Acesso = components["schemas"]["AcessoSchema"]
export type VendedorLoja = components["schemas"]["VendedorSchema"]
export type DadosDarAcesso = components["schemas"]["DarAcessoIn"]

/** Acessos da loja e os vendedores ATIVOS dela (quem saiu de "Minha loja > Vendedores" não entra). */
export type Equipe = { acessos: Acesso[]; vendedores: VendedorLoja[] }

export type SituacaoAcesso = "sem" | "com" | "tirado"
export type LinhaVendedor = { vendedor: VendedorLoja; situacao: SituacaoAcesso; acesso: Acesso | null }

export async function lerEquipe(cliente: Cliente, lojaId: string): Promise<Equipe | null> {
  const path = { params: { path: { loja_id: lojaId } } }
  try {
    const [a, v] = await Promise.all([
      cliente.GET("/lojas/{loja_id}/acessos", path),
      cliente.GET("/lojas/{loja_id}/config/vendedores", path),
    ])
    if (!a.response.ok || !a.data || !v.response.ok || !v.data) return null
    return { acessos: a.data.acessos, vendedores: v.data.vendedores.filter((x) => x.ativo) }
  } catch {
    return null
  }
}

/** Cada vendedor ativo com a situação do login: ativo (`com`), só um login que foi tirado (`tirado`) ou nenhum (`sem`). */
export function linhasDosVendedores({ acessos, vendedores }: Equipe): LinhaVendedor[] {
  return vendedores.map((vendedor) => {
    const dele = acessos.filter((a) => a.vendedor_id === vendedor.id)
    const ativo = dele.find((a) => a.ativo)
    if (ativo) return { vendedor, situacao: "com", acesso: ativo }
    const tirado = dele[0] ?? null
    return { vendedor, situacao: tirado ? "tirado" : "sem", acesso: tirado }
  })
}

export function gerentesAtivos(acessos: Acesso[]): Acesso[] {
  return acessos.filter((a) => a.papel === "gerente" && a.ativo)
}

export function contarComAcesso(equipe: Equipe): { com: number; total: number } {
  const linhas = linhasDosVendedores(equipe)
  return { com: linhas.filter((l) => l.situacao === "com").length, total: linhas.length }
}

export function useEquipe(cliente: Cliente, lojaId: string) {
  const ler = useCallback(() => lerEquipe(cliente, lojaId), [cliente, lojaId])
  const carga = useCarga(ler, `acessos|${lojaId}`)
  return { equipe: carga.dados, status: carga.status, recarregar: carga.recarregar }
}

export type Resultado<T> = { ok: true; dados: T } | { ok: false; erro: string; campo?: "email" }

const ERRO_GENERICO = "Não foi possível salvar. Tente de novo."

const TEXTO_POR_CODIGO: Record<string, { erro: string; campo?: "email" }> = {
  email_ja_tem_acesso: { erro: "Este e-mail já tem acesso", campo: "email" },
  vendedor_ja_tem_acesso: { erro: "Este vendedor já tem acesso" },
  ultimo_gerente: { erro: "A loja precisa de ao menos um gerente." },
}

type CorpoErro = { codigo?: string; erros?: { caminho?: string; mensagem?: string }[] }

/** Traduz a resposta de erro da API (409 com `codigo`, 422 com `erros`, 404) num texto curto. */
function falha(status: number, corpo: unknown): { ok: false; erro: string; campo?: "email" } {
  const { codigo, erros } = (corpo ?? {}) as CorpoErro
  if (status === 409 && codigo && TEXTO_POR_CODIGO[codigo]) return { ok: false, ...TEXTO_POR_CODIGO[codigo] }
  if (status === 404) return { ok: false, erro: "Acesso não encontrado." }
  if (status === 422) {
    const primeiro = erros?.[0]
    if (primeiro?.mensagem) {
      return { ok: false, erro: primeiro.mensagem, campo: primeiro.caminho === "email" ? "email" : undefined }
    }
  }
  return { ok: false, erro: ERRO_GENERICO }
}

async function tentar<T>(chamar: () => Promise<Resultado<T>>): Promise<Resultado<T>> {
  try {
    return await chamar()
  } catch {
    return { ok: false, erro: "Não foi possível salvar. Verifique a conexão e tente de novo." }
  }
}

export function darAcesso(
  cliente: Cliente,
  lojaId: string,
  corpo: DadosDarAcesso,
): Promise<Resultado<{ acesso: Acesso; senha: string }>> {
  return tentar(async () => {
    const { data, error, response } = await cliente.POST("/lojas/{loja_id}/acessos", {
      params: { path: { loja_id: lojaId } },
      body: corpo,
    })
    if (!response.ok || !data) return falha(response.status, error)
    return { ok: true, dados: { acesso: data.acesso, senha: data.senha_provisoria } }
  })
}

export function redefinirSenha(
  cliente: Cliente,
  lojaId: string,
  usuarioId: string,
): Promise<Resultado<{ senha: string }>> {
  return tentar(async () => {
    const { data, error, response } = await cliente.POST("/lojas/{loja_id}/acessos/{usuario_id}/senha", {
      params: { path: { loja_id: lojaId, usuario_id: usuarioId } },
    })
    if (!response.ok || !data) return falha(response.status, error)
    return { ok: true, dados: { senha: data.senha_provisoria } }
  })
}

export function tirarAcesso(cliente: Cliente, lojaId: string, usuarioId: string): Promise<Resultado<null>> {
  return tentar(async () => {
    const { error, response } = await cliente.DELETE("/lojas/{loja_id}/acessos/{usuario_id}", {
      params: { path: { loja_id: lojaId, usuario_id: usuarioId } },
    })
    if (!response.ok) return falha(response.status, error)
    return { ok: true, dados: null }
  })
}
