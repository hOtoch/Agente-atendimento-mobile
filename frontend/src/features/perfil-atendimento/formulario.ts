import { errosDoCorpo } from "@/features/onboarding/grades"
import { lerCaminhoApi } from "@/features/onboarding/erros"

import { TAMANHO_ARQUIVO_MAX } from "./rotulos"
import type { Cliente, EnvioPerfil, RespostasAtendimento } from "./tipos"

export type CampoPerfil = "tom" | "emoji" | "ritmo" | "diferenciais" | "diferenciais_extras" | "expressoes"

/** O questionário em edição: as três perguntas de escolha começam sem resposta. */
export type FormPerfil = {
  tom: string | null
  emoji: string | null
  ritmo: string | null
  diferenciais: string[]
  diferenciais_extras: string[]
  expressoes: string[]
}

export const FORM_VAZIO: FormPerfil = {
  tom: null,
  emoji: null,
  ritmo: null,
  diferenciais: [],
  diferenciais_extras: [],
  expressoes: [],
}

export function formDe(respostas?: RespostasAtendimento | null): FormPerfil {
  if (!respostas) return FORM_VAZIO
  return {
    tom: respostas.tom,
    emoji: respostas.emoji,
    ritmo: respostas.ritmo,
    diferenciais: respostas.diferenciais ?? [],
    diferenciais_extras: respostas.diferenciais_extras ?? [],
    expressoes: respostas.expressoes ?? [],
  }
}

/** Uma conversa escolhida para envio: o arquivo, quem fala nele e quem o dono marcou como loja. */
export type ConversaEscolhida = {
  id: string
  arquivo: File
  participantes: string[]
  loja: string | null
}

export type ErrosPerfil = {
  campos: Partial<Record<CampoPerfil, string>>
  /** Erro do conjunto de conversas (ex.: mais de 5). */
  conversas?: string
  /** Erro de uma conversa, pelo índice na lista. */
  porConversa: Record<number, string>
  consentimento?: string
  gerais: string[]
}

export const SEM_ERROS: ErrosPerfil = { campos: {}, porConversa: {}, gerais: [] }

const CAMPOS: CampoPerfil[] = ["tom", "emoji", "ritmo", "diferenciais", "diferenciais_extras", "expressoes"]

export function temErros(e: ErrosPerfil): boolean {
  return (
    Object.keys(e.campos).length > 0 ||
    Object.keys(e.porConversa).length > 0 ||
    Boolean(e.conversas || e.consentimento) ||
    e.gerais.length > 0
  )
}

/** Confere no navegador o que dá para conferir antes de enviar (o backend valida de novo). */
export function validar(
  f: FormPerfil,
  conversas: ConversaEscolhida[],
  consentimento: boolean,
): ErrosPerfil {
  const erros: ErrosPerfil = { campos: {}, porConversa: {}, gerais: [] }
  for (const campo of ["tom", "emoji", "ritmo"] as const) {
    if (!f[campo]) erros.campos[campo] = "Escolha uma opção."
  }
  conversas.forEach((c, i) => {
    if (c.arquivo.size > TAMANHO_ARQUIVO_MAX) erros.porConversa[i] = "Arquivo maior que 1 MB."
    else if (!c.loja) erros.porConversa[i] = "Marque quem é a loja nesta conversa."
  })
  if (conversas.length > 0 && !consentimento) {
    erros.consentimento = "Confirme que você pode compartilhar estas conversas."
  }
  return erros
}

/** O JSON do campo `respostas`: textos aparados, itens em branco descartados. */
export function corpoRespostas(f: FormPerfil): RespostasAtendimento {
  const limpar = (lista: string[]) => lista.map((t) => t.trim()).filter(Boolean)
  return {
    tom: f.tom as RespostasAtendimento["tom"],
    emoji: f.emoji as RespostasAtendimento["emoji"],
    ritmo: f.ritmo as RespostasAtendimento["ritmo"],
    diferenciais: f.diferenciais as RespostasAtendimento["diferenciais"],
    diferenciais_extras: limpar(f.diferenciais_extras),
    expressoes: limpar(f.expressoes),
  }
}

/** Distribui os erros 422 da API (`{ erros: [{ caminho, mensagem }] }`) pelos campos da tela. */
export function distribuirErros(corpo: unknown): ErrosPerfil {
  const erros: ErrosPerfil = { campos: {}, porConversa: {}, gerais: [] }
  const lista = errosDoCorpo(corpo)
  if (!lista) return { ...erros, gerais: ["Não foi possível enviar. Tente de novo."] }
  for (const { caminho, mensagem } of lista) {
    const campo = caminho.replace(/^respostas\./, "") as CampoPerfil
    const posicao = lerCaminhoApi(caminho)
    if (CAMPOS.includes(campo)) erros.campos[campo] ??= mensagem
    else if (posicao && (posicao.lista === "arquivos" || posicao.lista === "participantes")) {
      erros.porConversa[posicao.indice] ??= mensagem
    } else if (caminho === "arquivos" || caminho === "participantes") erros.conversas ??= mensagem
    else if (caminho === "consentimento") erros.consentimento ??= mensagem
    else erros.gerais.push(mensagem)
  }
  return erros
}

export type ResultadoEnvio = { ok: true; envio: EnvioPerfil } | { ok: false; erros: ErrosPerfil }

/**
 * `POST /perfil-atendimento/versoes` (multipart): o questionário e, se houver, as conversas com a
 * loja marcada em cada uma. Os arquivos só saem do navegador aqui.
 */
export async function enviarVersao(
  cliente: Cliente,
  lojaId: string,
  f: FormPerfil,
  conversas: ConversaEscolhida[],
  consentimento: boolean,
): Promise<ResultadoEnvio> {
  const corpo = new FormData()
  corpo.append("respostas", JSON.stringify(corpoRespostas(f)))
  for (const c of conversas) {
    corpo.append("arquivos", c.arquivo)
    corpo.append("participantes", c.loja ?? "")
  }
  corpo.append("consentimento", consentimento ? "true" : "false")
  try {
    const { data, error, response } = await cliente.POST("/lojas/{loja_id}/perfil-atendimento/versoes", {
      params: { path: { loja_id: lojaId } },
      body: { respostas: "", consentimento },
      bodySerializer: () => corpo,
    })
    if (response.ok && data) return { ok: true, envio: data }
    if (response.status === 422) return { ok: false, erros: distribuirErros(error) }
    return { ok: false, erros: { ...SEM_ERROS, gerais: ["Não foi possível enviar. Tente de novo."] } }
  } catch {
    return {
      ok: false,
      erros: { ...SEM_ERROS, gerais: ["Não foi possível enviar. Verifique a conexão e tente de novo."] },
    }
  }
}
