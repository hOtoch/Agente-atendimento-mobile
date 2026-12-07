import { mensagemDeErro } from "@/lib/api"

/** Erro de uma operação da tela Lojas, já traduzido (o corpo da API traz `codigo` estável ao lado de `erros`). */
export type ErroOperacao = {
  status: number
  /** `sem_envio`, `email_ja_cadastrado`, `aprovacao_bloqueada`, `transicao_invalida`...; `null` se a API não mandou. */
  codigo: string | null
  mensagem: string
  /** `aprovacao_bloqueada`: os casos que o teste automático reprovou. */
  casos: string[]
}

export type Resultado<T> = { ok: true; dados: T } | { ok: false; erro: ErroOperacao }

type RespostaApi<T> = { data?: T; error?: unknown; response: Response }

export const MENSAGEM_REDE = "Não foi possível falar com o servidor. Tente novamente."

function lerCorpo(erro: unknown, status: number): ErroOperacao {
  const corpo = typeof erro === "object" && erro !== null ? (erro as Record<string, unknown>) : {}
  const codigo = typeof corpo.codigo === "string" ? corpo.codigo : null
  const casos = Array.isArray(corpo.casos) ? corpo.casos.filter((c): c is string => typeof c === "string") : []
  const temMensagem = Array.isArray(corpo.erros) && corpo.erros.length > 0
  return {
    status,
    codigo,
    mensagem: temMensagem ? mensagemDeErro(erro) : "Não foi possível concluir a ação. Nada foi alterado.",
    casos,
  }
}

/** Roda uma chamada da API e devolve `ok`/`erro` tipados; falha de rede vira mensagem clara (nunca lança). */
export async function executar<T>(chamada: () => Promise<RespostaApi<T>>): Promise<Resultado<T>> {
  try {
    const { data, error, response } = await chamada()
    if (data !== undefined && response.ok) return { ok: true, dados: data }
    return { ok: false, erro: lerCorpo(error, response.status) }
  } catch {
    return { ok: false, erro: { status: 0, codigo: null, mensagem: MENSAGEM_REDE, casos: [] } }
  }
}
