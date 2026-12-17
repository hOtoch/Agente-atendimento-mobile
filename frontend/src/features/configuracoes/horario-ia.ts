import { NOMES_DIAS, type DiaGrade } from "@/components/ui/grade-semanal"
import type { components } from "@/lib/api/schema"

export type CorpoHorarioIa = components["schemas"]["HorarioIaSchema-Input"]
export type RespostaHorarioIa = components["schemas"]["HorarioIaSchema-Output"]
export type ModoHorarioIa = CorpoHorarioIa["modo"]

/** Posição 0 = segunda, como `date.weekday()` no backend. */
export const DIAS_SEMANA = NOMES_DIAS

export type DiaForm = DiaGrade
export type FormHorarioIa = { modo: ModoHorarioIa; dias: DiaForm[] }

/** Erros por campo: `dias` (a grade toda) e `[índice do dia]` com início/fim. */
export type ErrosHorarioIa = {
  dias?: string
  porDia: Record<number, { inicio?: string; fim?: string }>
}

export const INICIO_PADRAO = "09:00"
export const FIM_PADRAO = "18:00"

export const ERRO_VAZIO = "Informe o horário."
export const ERRO_FIM = "O fim deve ser depois do início."
export const ERRO_NENHUM_DIA = "Deixe ao menos um dia aberto."

const HORA = /^\d{2}:\d{2}$/

/** "HH:MM:SS" (se a API mandar segundos) vira "HH:MM". */
export function hora(valor: string | null | undefined, padrao: string): string {
  return valor ? valor.slice(0, 5) : padrao
}

/** A resposta só vale com o modo e os 7 dias; senão a tela mostra a falha de carga. */
export function respostaValida(r: unknown): r is RespostaHorarioIa {
  if (typeof r !== "object" || r === null) return false
  const { modo, dias } = r as { modo?: unknown; dias?: unknown }
  return (modo === "24h" || modo === "proprio") && Array.isArray(dias) && dias.length === DIAS_SEMANA.length
}

export function corpoParaForm(corpo: RespostaHorarioIa): FormHorarioIa {
  return {
    modo: corpo.modo,
    dias: (corpo.dias ?? []).map((d) => ({
      aberto: d.aberto,
      inicio: hora(d.inicio, INICIO_PADRAO),
      fim: hora(d.fim, FIM_PADRAO),
    })),
  }
}

/**
 * Corpo completo do PUT. Em 24h o backend ignora `dias`: manda a grade do último salvo (`base`),
 * que está sempre válida, em vez de edições pendentes que podem estar incompletas.
 */
export function formParaCorpo(form: FormHorarioIa, base: FormHorarioIa): CorpoHorarioIa {
  const dias = form.modo === "24h" ? base.dias : form.dias
  return {
    modo: form.modo,
    dias: dias.map((d) =>
      d.aberto ? { aberto: true, inicio: d.inicio, fim: d.fim } : { aberto: false, inicio: null, fim: null },
    ),
  }
}

/** Regras do backend para uma grade: fim depois do início no mesmo dia e ao menos um dia aberto. */
export function validarDias(dias: DiaForm[]): ErrosHorarioIa {
  const erros: ErrosHorarioIa = { porDia: {} }
  dias.forEach((d, i) => {
    if (!d.aberto) return
    const dia: { inicio?: string; fim?: string } = {}
    if (!HORA.test(d.inicio)) dia.inicio = ERRO_VAZIO
    if (!HORA.test(d.fim)) dia.fim = ERRO_VAZIO
    // "HH:MM" compara certo como texto.
    else if (!dia.inicio && d.fim <= d.inicio) dia.fim = ERRO_FIM
    if (dia.inicio || dia.fim) erros.porDia[i] = dia
  })
  if (!dias.some((d) => d.aberto)) erros.dias = ERRO_NENHUM_DIA
  return erros
}

/** Mesmas regras do backend; em 24h a grade não vale e não é conferida. */
export function validarForm(form: FormHorarioIa): ErrosHorarioIa {
  return form.modo === "24h" ? { porDia: {} } : validarDias(form.dias)
}

export function temErros(e: ErrosHorarioIa): boolean {
  return Boolean(e.dias) || Object.keys(e.porDia).length > 0
}

/** Distribui os erros 422 (`dias`, `dias[N].inicio`, `dias[N].fim`); o resto vira mensagem geral. */
export function distribuirErros(erros: { caminho: string; mensagem: string }[]): {
  erros: ErrosHorarioIa
  gerais: string[]
} {
  const saida: ErrosHorarioIa = { porDia: {} }
  const gerais: string[] = []
  for (const e of erros) {
    const dia = /^dias\[(\d+)\]\.(inicio|fim)$/.exec(e.caminho)
    if (dia) {
      const i = Number(dia[1])
      const campo = dia[2] as "inicio" | "fim"
      saida.porDia[i] = { ...saida.porDia[i], [campo]: e.mensagem }
    } else if (e.caminho === "dias" && !saida.dias) saida.dias = e.mensagem
    else gerais.push(e.mensagem)
  }
  return { erros: saida, gerais }
}
