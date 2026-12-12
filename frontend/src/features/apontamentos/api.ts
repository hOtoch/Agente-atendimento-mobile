import { api, type criarCliente } from "@/lib/api"

import type { Apontamento, PaginaApontamentos, RegraEquipe, ResultadoAcao, SituacaoApontamento } from "./tipos"

export type Cliente = ReturnType<typeof criarCliente>

const POR_PAGINA_MAX_LOOP = 50

/** Busca uma página da lista da loja (`null` em falha). */
export async function listarApontamentos(
  lojaId: string,
  filtros: { situacao?: SituacaoApontamento | null; conversaId?: string | null; pagina?: number } = {},
  cliente: Cliente = api,
): Promise<PaginaApontamentos | null> {
  const { data } = await cliente.GET("/lojas/{loja_id}/apontamentos", {
    params: {
      path: { loja_id: lojaId },
      query: { situacao: filtros.situacao ?? undefined, conversa_id: filtros.conversaId ?? undefined, pagina: filtros.pagina ?? 1 },
    },
  })
  return data && Array.isArray(data.itens) ? data : null
}

/** Todos os apontamentos de uma conversa (a API pagina de 20 em 20); `null` em falha. */
export async function listarDaConversa(
  lojaId: string,
  conversaId: string,
  cliente: Cliente = api,
): Promise<Apontamento[] | null> {
  const todos: Apontamento[] = []
  for (let pagina = 1; pagina <= POR_PAGINA_MAX_LOOP; pagina++) {
    const resposta = await listarApontamentos(lojaId, { conversaId, pagina }, cliente)
    if (!resposta) return null
    todos.push(...resposta.itens)
    if (resposta.itens.length === 0 || todos.length >= resposta.total) break
  }
  return todos
}

export async function lerRegrasEquipe(lojaId: string, cliente: Cliente = api): Promise<RegraEquipe[] | null> {
  const { data } = await cliente.GET("/lojas/{loja_id}/regras-equipe", { params: { path: { loja_id: lojaId } } })
  return Array.isArray(data) ? data : null
}

type CorpoDeErro = { erros?: { caminho?: string; mensagem?: string }[]; codigo?: string }

/** Lê o corpo de erro uniforme da API (`{ erros: [{ caminho, mensagem }], codigo? }`). */
export function falhaDaApi(erro: unknown): Extract<ResultadoAcao, { ok: false }> {
  const corpo: CorpoDeErro = typeof erro === "object" && erro !== null ? (erro as CorpoDeErro) : {}
  const erros = Array.isArray(corpo.erros) ? corpo.erros : []
  const campos: { correcao?: string; motivo?: string } = {}
  for (const e of erros) {
    if ((e.caminho === "correcao" || e.caminho === "motivo") && e.mensagem) campos[e.caminho] ??= e.mensagem
  }
  return {
    ok: false,
    campos,
    mensagem: erros[0]?.mensagem ?? "Erro inesperado.",
    travado: corpo.codigo === "apontamento_travado",
  }
}

export type RespostaApontamento = { resultado: ResultadoAcao; apontamento?: Apontamento }

async function protegida(chamar: () => Promise<RespostaApontamento>): Promise<RespostaApontamento> {
  try {
    return await chamar()
  } catch {
    return { resultado: { ok: false, campos: {}, mensagem: "Sem conexão. Tente de novo.", travado: false } }
  }
}

export function apontar(
  lojaId: string,
  mensagemId: string,
  correcao: string,
  motivo: string | null,
  cliente: Cliente = api,
): Promise<RespostaApontamento> {
  return protegida(async () => {
    const { data, error } = await cliente.POST("/lojas/{loja_id}/apontamentos", {
      params: { path: { loja_id: lojaId } },
      body: { mensagem_id: mensagemId, correcao, motivo },
    })
    return data ? { resultado: { ok: true }, apontamento: data } : { resultado: falhaDaApi(error) }
  })
}

export function editar(
  lojaId: string,
  apontamentoId: string,
  correcao: string,
  motivo: string | null,
  cliente: Cliente = api,
): Promise<RespostaApontamento> {
  return protegida(async () => {
    const { data, error } = await cliente.PATCH("/lojas/{loja_id}/apontamentos/{apontamento_id}", {
      params: { path: { loja_id: lojaId, apontamento_id: apontamentoId } },
      body: { correcao, motivo },
    })
    return data ? { resultado: { ok: true }, apontamento: data } : { resultado: falhaDaApi(error) }
  })
}

export function retirar(lojaId: string, apontamentoId: string, cliente: Cliente = api): Promise<RespostaApontamento> {
  return protegida(async () => {
    const { response, error } = await cliente.DELETE("/lojas/{loja_id}/apontamentos/{apontamento_id}", {
      params: { path: { loja_id: lojaId, apontamento_id: apontamentoId } },
    })
    return response.ok ? { resultado: { ok: true } } : { resultado: falhaDaApi(error) }
  })
}
