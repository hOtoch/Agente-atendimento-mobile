import type { components } from "@/lib/api/schema"

export type CorpoFollowup = components["schemas"]["FollowupSchema-Input"]

/** Etapas em que a IA faz follow-up (as demais são do vendedor). Ordem = ordem do funil. */
export const ETAPAS_FOLLOWUP = [
  { chave: "novo_contato", rotulo: "Novo contato" },
  { chave: "interesse_identificado", rotulo: "Interesse identificado" },
  { chave: "interesse_qualificado", rotulo: "Interesse qualificado" },
] as const

export type ChaveEtapa = (typeof ETAPAS_FOLLOWUP)[number]["chave"]

/** Sequência do método para quem parou de responder: uma mensagem por tentativa. */
export const ETAPAS_TEXTO = [
  { chave: "reabordagem", rotulo: "Reabordagem (1ª tentativa)" },
  { chave: "preocupacao", rotulo: "Preocupação (2ª tentativa)" },
  { chave: "encerramento", rotulo: "Encerramento (última tentativa)" },
] as const

export type ChaveTexto = (typeof ETAPAS_TEXTO)[number]["chave"]

export const MAX_TENTATIVAS = 5
export const TEXTO_ETAPA_MAX = 500
export const ANTECEDENCIA_MAX_DIAS = 30
export const RETORNO_IA_MIN_MINUTOS = 2
export const RETORNO_IA_MAX_MINUTOS = 60
export const RETORNO_CALADO_MIN_MINUTOS = 5
export const RETORNO_CALADO_MAX_MINUTOS = 120
const RETORNO_IA_PADRAO = "5"
const RETORNO_CALADO_PADRAO = 15

export type FormFollowup = {
  ligado: "sim" | "nao"
  horas: Record<ChaveEtapa, string>
  max_tentativas: string
  intervalo_horas: string
  hora_inicio: string
  hora_fim: string
  max_dias_parado: string
  /** Texto fixo de cada etapa da sequência; vazio = a IA redige sozinha. */
  textos: Record<ChaveTexto, string>
  recontato_antecedencia_dias: string
  /** Minutos de silêncio do vendedor até a IA voltar a atender (2 a 60). */
  retorno_ia_minutos: string
  /** Marcada = `null` na API: a IA nunca volta sozinha (o prazo digitado é ignorado). */
  ia_nunca_volta: boolean
  /** Opção A: a IA volta mesmo que o vendedor já tenha falado. */
  retorno_apos_fala_vendedor: boolean
  /** Opção B: a IA retoma se o cliente ficou esperando calado. */
  retorno_cliente_calado: boolean
  /** Minutos de espera da opção B (5 a 120). */
  retorno_calado_minutos: string
}

export type ErrosFollowup = Partial<
  Record<
    | "horas_por_etapa"
    | "max_tentativas"
    | "intervalo_horas"
    | "hora_inicio"
    | "hora_fim"
    | "max_dias_parado"
    | "recontato_antecedencia_dias"
    | "retorno_ia_minutos"
    | "retorno_calado_minutos"
    | `textos_etapas.${ChaveTexto}`,
    string
  >
>

const hhmm = (hora: string) => hora.slice(0, 5)

export function corpoParaForm(c: CorpoFollowup): FormFollowup {
  const horas = (chave: ChaveEtapa) => {
    const h = c.horas_por_etapa?.[chave]
    return h === undefined ? "" : String(h)
  }
  const texto = (chave: ChaveTexto) => c.textos_etapas?.[chave] ?? ""
  return {
    ligado: c.ligado ? "sim" : "nao",
    horas: {
      novo_contato: horas("novo_contato"),
      interesse_identificado: horas("interesse_identificado"),
      interesse_qualificado: horas("interesse_qualificado"),
    },
    max_tentativas: String(c.max_tentativas),
    intervalo_horas: String(c.intervalo_horas),
    hora_inicio: hhmm(c.hora_inicio),
    hora_fim: hhmm(c.hora_fim),
    max_dias_parado: String(c.max_dias_parado),
    textos: {
      reabordagem: texto("reabordagem"),
      preocupacao: texto("preocupacao"),
      encerramento: texto("encerramento"),
    },
    recontato_antecedencia_dias: String(c.recontato_antecedencia_dias),
    retorno_ia_minutos: String(c.retorno_ia_minutos ?? RETORNO_IA_PADRAO),
    ia_nunca_volta: c.retorno_ia_minutos === null,
    retorno_apos_fala_vendedor: c.retorno_apos_fala_vendedor,
    retorno_cliente_calado: c.retorno_cliente_calado,
    retorno_calado_minutos: String(c.retorno_calado_minutos),
  }
}

/** Inteiro de `min` a `max` ou `null`. */
function inteiroEntre(texto: string, min: number, max: number): number | null {
  if (!/^\d+$/.test(texto.trim())) return null
  const n = Number(texto)
  return n >= min && n <= max ? n : null
}

/** Inteiro positivo ou `null` (vazio, fracionado, negativo, zero ou lixo). */
function inteiro(texto: string): number | null {
  if (!/^\d+$/.test(texto.trim())) return null
  const n = Number(texto)
  return n >= 1 ? n : null
}

/** Inteiro de 0 a `max` ou `null`. */
function inteiroAte(texto: string, max: number): number | null {
  if (!/^\d+$/.test(texto.trim())) return null
  const n = Number(texto)
  return n <= max ? n : null
}

export function formParaCorpo(f: FormFollowup): CorpoFollowup {
  const horas: Record<string, number> = {}
  for (const { chave } of ETAPAS_FOLLOWUP) {
    const h = inteiro(f.horas[chave])
    if (h !== null) horas[chave] = h
  }
  const textos: Record<string, string> = {}
  for (const { chave } of ETAPAS_TEXTO) {
    if (f.textos[chave].trim() !== "") textos[chave] = f.textos[chave].trim()
  }
  return {
    ligado: f.ligado === "sim",
    horas_por_etapa: horas,
    max_tentativas: Number(f.max_tentativas),
    intervalo_horas: Number(f.intervalo_horas),
    hora_inicio: f.hora_inicio,
    hora_fim: f.hora_fim,
    max_dias_parado: Number(f.max_dias_parado),
    textos_etapas: Object.keys(textos).length > 0 ? textos : null,
    recontato_antecedencia_dias: Number(f.recontato_antecedencia_dias),
    retorno_ia_minutos: f.ia_nunca_volta ? null : Number(f.retorno_ia_minutos),
    retorno_apos_fala_vendedor: f.retorno_apos_fala_vendedor,
    retorno_cliente_calado: f.retorno_cliente_calado,
    // Opção desligada ou "nunca": o campo fica travado e pode ter lixo; a API exige 5..120.
    retorno_calado_minutos:
      inteiroEntre(f.retorno_calado_minutos, RETORNO_CALADO_MIN_MINUTOS, RETORNO_CALADO_MAX_MINUTOS) ??
      RETORNO_CALADO_PADRAO,
  }
}

export function validarForm(f: FormFollowup): ErrosFollowup {
  const erros: ErrosFollowup = {}
  const tentativas = inteiro(f.max_tentativas)
  if (tentativas === null || tentativas > MAX_TENTATIVAS) {
    erros.max_tentativas = `Informe um número entre 1 e ${MAX_TENTATIVAS}.`
  }
  if (inteiro(f.intervalo_horas) === null) erros.intervalo_horas = "Informe as horas (número inteiro, 1 ou mais)."
  if (inteiro(f.max_dias_parado) === null) erros.max_dias_parado = "Informe os dias (número inteiro, 1 ou mais)."
  if (inteiroAte(f.recontato_antecedencia_dias, ANTECEDENCIA_MAX_DIAS) === null) {
    erros.recontato_antecedencia_dias = `Informe os dias (número inteiro entre 0 e ${ANTECEDENCIA_MAX_DIAS}).`
  }
  if (!f.ia_nunca_volta) {
    const m = f.retorno_ia_minutos.trim()
    const minutos = /^\d+$/.test(m) ? Number(m) : null
    if (minutos === null || minutos < RETORNO_IA_MIN_MINUTOS || minutos > RETORNO_IA_MAX_MINUTOS) {
      erros.retorno_ia_minutos = `Informe os minutos (número inteiro entre ${RETORNO_IA_MIN_MINUTOS} e ${RETORNO_IA_MAX_MINUTOS}).`
    }
  }
  if (!f.ia_nunca_volta && f.retorno_cliente_calado) {
    if (inteiroEntre(f.retorno_calado_minutos, RETORNO_CALADO_MIN_MINUTOS, RETORNO_CALADO_MAX_MINUTOS) === null) {
      erros.retorno_calado_minutos = `Informe os minutos (número inteiro entre ${RETORNO_CALADO_MIN_MINUTOS} e ${RETORNO_CALADO_MAX_MINUTOS}).`
    }
  }
  for (const { chave } of ETAPAS_TEXTO) {
    if (f.textos[chave].trim().length > TEXTO_ETAPA_MAX) {
      erros[`textos_etapas.${chave}`] = `No máximo ${TEXTO_ETAPA_MAX} caracteres.`
    }
  }
  if (!f.hora_inicio) erros.hora_inicio = "Informe o horário de início."
  if (!f.hora_fim) erros.hora_fim = "Informe o horário de fim."
  if (f.hora_inicio && f.hora_fim && f.hora_inicio >= f.hora_fim) {
    erros.hora_inicio = "O início precisa ser antes do fim."
  }
  const preenchidas = ETAPAS_FOLLOWUP.map(({ chave }) => f.horas[chave])
  if (preenchidas.some((h) => h.trim() !== "" && inteiro(h) === null)) {
    erros.horas_por_etapa = "As horas devem ser um número inteiro de 1 ou mais (ou vazio para não fazer follow-up)."
  } else if (f.ligado === "sim" && preenchidas.every((h) => h.trim() === "")) {
    erros.horas_por_etapa = "Informe as horas de ao menos uma etapa."
  }
  return erros
}

/** Campos do bloco "Ajustar detalhes": tudo menos o interruptor e o retorno da IA, que salvam à parte. */
export type DetalhesFollowup = Omit<
  FormFollowup,
  | "ligado"
  | "retorno_ia_minutos"
  | "ia_nunca_volta"
  | "retorno_apos_fala_vendedor"
  | "retorno_cliente_calado"
  | "retorno_calado_minutos"
>

export function detalhesDe(f: FormFollowup): DetalhesFollowup {
  return {
    horas: f.horas,
    max_tentativas: f.max_tentativas,
    intervalo_horas: f.intervalo_horas,
    hora_inicio: f.hora_inicio,
    hora_fim: f.hora_fim,
    max_dias_parado: f.max_dias_parado,
    textos: f.textos,
    recontato_antecedencia_dias: f.recontato_antecedencia_dias,
  }
}

/** O erro é de um campo que fica dentro de "Ajustar detalhes"? */
export function erroDeDetalhes(chave: string): boolean {
  return chave !== "retorno_ia_minutos" && chave !== "retorno_calado_minutos"
}
