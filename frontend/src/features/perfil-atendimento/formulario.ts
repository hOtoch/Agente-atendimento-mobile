import { errosDoCorpo } from "@/features/onboarding/grades"

import type { Cliente, EnvioPerfil, RespostasAtendimento } from "./tipos"

export type CampoPerfil =
  | "tom"
  | "emoji"
  | "ritmo"
  | "diferenciais"
  | "diferenciais_extras"
  | "expressoes"
  | "cumprimentos"
  | "despedidas"
  | "frases"

/**
 * O questionário em edição: as três perguntas de escolha começam sem resposta; o rapport
 * (a IA se adapta ao jeito do cliente) começa ligado, que é a recomendação.
 */
export type FormPerfil = {
  tom: string | null
  emoji: string | null
  ritmo: string | null
  diferenciais: string[]
  diferenciais_extras: string[]
  expressoes: string[]
  cumprimentos: string[]
  despedidas: string[]
  frases: string[]
  rapport: boolean
}

export const FORM_VAZIO: FormPerfil = {
  tom: null,
  emoji: null,
  ritmo: null,
  diferenciais: [],
  diferenciais_extras: [],
  expressoes: [],
  cumprimentos: [],
  despedidas: [],
  frases: [],
  rapport: true,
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
    cumprimentos: respostas.cumprimentos ?? [],
    despedidas: respostas.despedidas ?? [],
    frases: respostas.frases ?? [],
    rapport: respostas.rapport ?? true,
  }
}

export type ErrosPerfil = {
  campos: Partial<Record<CampoPerfil, string>>
  gerais: string[]
}

export const SEM_ERROS: ErrosPerfil = { campos: {}, gerais: [] }

const CAMPOS: CampoPerfil[] = [
  "tom",
  "emoji",
  "ritmo",
  "diferenciais",
  "diferenciais_extras",
  "expressoes",
  "cumprimentos",
  "despedidas",
  "frases",
]

export function temErros(e: ErrosPerfil): boolean {
  return Object.keys(e.campos).length > 0 || e.gerais.length > 0
}

/** Confere no navegador o que dá para conferir antes de enviar (o backend valida de novo). */
export function validar(f: FormPerfil): ErrosPerfil {
  const erros: ErrosPerfil = { campos: {}, gerais: [] }
  for (const campo of ["tom", "emoji", "ritmo"] as const) {
    if (!f[campo]) erros.campos[campo] = "Escolha uma opção."
  }
  return erros
}

/** O corpo do envio: textos aparados, itens em branco descartados. */
export function corpoRespostas(f: FormPerfil): RespostasAtendimento {
  const limpar = (lista: string[]) => lista.map((t) => t.trim()).filter(Boolean)
  return {
    tom: f.tom as RespostasAtendimento["tom"],
    emoji: f.emoji as RespostasAtendimento["emoji"],
    ritmo: f.ritmo as RespostasAtendimento["ritmo"],
    diferenciais: f.diferenciais as RespostasAtendimento["diferenciais"],
    diferenciais_extras: limpar(f.diferenciais_extras),
    expressoes: limpar(f.expressoes),
    cumprimentos: limpar(f.cumprimentos),
    despedidas: limpar(f.despedidas),
    frases: limpar(f.frases),
    rapport: f.rapport,
  }
}

/**
 * Distribui os erros 422 e 429 da API (`{ erros: [{ caminho, mensagem }] }`) pelos campos da tela.
 * O caminho de um item de lista (`frases.1`) vale para o campo inteiro (`frases`); o que não é de
 * um campo (ex.: `limite`) vira mensagem geral.
 */
export function distribuirErros(corpo: unknown): ErrosPerfil {
  const erros: ErrosPerfil = { campos: {}, gerais: [] }
  const lista = errosDoCorpo(corpo)
  if (!lista) return { ...erros, gerais: ["Não foi possível enviar. Tente de novo."] }
  for (const { caminho, mensagem } of lista) {
    const campo = caminho.split(".")[0] as CampoPerfil
    if (CAMPOS.includes(campo)) erros.campos[campo] ??= mensagem
    else erros.gerais.push(mensagem)
  }
  return erros
}

export type ResultadoEnvio = { ok: true; envio: EnvioPerfil } | { ok: false; erros: ErrosPerfil }

/**
 * `POST /perfil-atendimento/versoes` (JSON): a versão nasce "em teste" e o teste automático
 * começa sozinho. 422 = formulário inválido; 429 = limite de 3 envios por dia.
 */
export async function enviarVersao(
  cliente: Cliente,
  lojaId: string,
  f: FormPerfil,
): Promise<ResultadoEnvio> {
  try {
    const { data, error, response } = await cliente.POST(
      "/lojas/{loja_id}/perfil-atendimento/versoes",
      {
        params: { path: { loja_id: lojaId } },
        body: corpoRespostas(f),
      },
    )
    if (response.ok && data) return { ok: true, envio: data }
    if (response.status === 422 || response.status === 429) {
      return { ok: false, erros: distribuirErros(error) }
    }
    return {
      ok: false,
      erros: {
        ...SEM_ERROS,
        gerais: ["Não foi possível enviar. Tente de novo."],
      },
    }
  } catch {
    return {
      ok: false,
      erros: {
        ...SEM_ERROS,
        gerais: ["Não foi possível enviar. Verifique a conexão e tente de novo."],
      },
    }
  }
}
