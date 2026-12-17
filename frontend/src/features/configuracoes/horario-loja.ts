import type { components } from "@/lib/api/schema"

import {
  distribuirErros as distribuirErrosDias,
  FIM_PADRAO,
  hora,
  INICIO_PADRAO,
  temErros as temErrosDias,
  validarDias,
  type DiaForm,
  type ErrosHorarioIa,
} from "./horario-ia"

export type CorpoHorarioLoja = components["schemas"]["HorarioLojaEntradaSchema"]
export type RespostaHorarioLoja = components["schemas"]["HorarioLojaSchema"]

export type FormHorarioLoja = { dias: DiaForm[]; observacao: string }
export type ErrosHorarioLoja = ErrosHorarioIa & { observacao?: string }

/** Mesmo limite do backend. */
export const OBSERVACAO_MAX = 200
export const ERRO_OBSERVACAO = `A observação tem no máximo ${OBSERVACAO_MAX} caracteres.`
export { ERRO_FIM, ERRO_NENHUM_DIA, ERRO_VAZIO } from "./horario-ia"

const SEM_ERROS: ErrosHorarioLoja = { porDia: {} }
export const semErros = (): ErrosHorarioLoja => ({ ...SEM_ERROS, porDia: {} })

/** A resposta só vale com `cadastrado` e os 7 dias; senão a tela mostra a falha de carga. */
export function respostaValida(r: unknown): r is RespostaHorarioLoja {
  if (typeof r !== "object" || r === null) return false
  const { cadastrado, dias } = r as { cadastrado?: unknown; dias?: unknown }
  return typeof cadastrado === "boolean" && Array.isArray(dias) && dias.length === 7
}

export function corpoParaForm(corpo: RespostaHorarioLoja): FormHorarioLoja {
  return {
    observacao: corpo.observacao ?? "",
    dias: (corpo.dias ?? []).map((d) => ({
      aberto: d.aberto,
      inicio: hora(d.inicio, INICIO_PADRAO),
      fim: hora(d.fim, FIM_PADRAO),
    })),
  }
}

/** Corpo do PUT: dia fechado vai sem horário; a observação sem espaços nas pontas. */
export function formParaCorpo(form: FormHorarioLoja): CorpoHorarioLoja {
  return {
    dias: form.dias.map((d) =>
      d.aberto ? { aberto: true, inicio: d.inicio, fim: d.fim } : { aberto: false, inicio: null, fim: null },
    ),
    observacao: form.observacao.trim(),
  }
}

/** Mesmas regras do backend: ao menos um dia aberto, fim depois do início e observação de até 200 caracteres. */
export function validarForm(form: FormHorarioLoja): ErrosHorarioLoja {
  const erros: ErrosHorarioLoja = validarDias(form.dias)
  if (form.observacao.trim().length > OBSERVACAO_MAX) erros.observacao = ERRO_OBSERVACAO
  return erros
}

export function temErros(e: ErrosHorarioLoja): boolean {
  return temErrosDias(e) || Boolean(e.observacao)
}

/** Distribui os erros 422 (`dias`, `dias[N].inicio|fim`, `observacao`); o resto vira mensagem geral. */
export function distribuirErros(erros: { caminho: string; mensagem: string }[]): {
  erros: ErrosHorarioLoja
  gerais: string[]
} {
  const observacao = erros.find((e) => e.caminho === "observacao")?.mensagem
  const r = distribuirErrosDias(erros.filter((e) => e.caminho !== "observacao"))
  return { erros: observacao ? { ...r.erros, observacao } : r.erros, gerais: r.gerais }
}

const ABREVIACAO = ["seg", "ter", "qua", "qui", "sex", "sáb", "dom"]

/** "09:00" vira "9h"; "08:30", "8h30". */
function horaCurta(valor: string): string {
  const [h, m] = valor.split(":")
  return m === "00" ? `${Number(h)}h` : `${Number(h)}h${m}`
}

/**
 * O horário da loja em uma linha para o bloco de Ajustes: dias seguidos com o mesmo horário se juntam
 * ("Seg–sex 9h–18h, sáb 9h–13h"); dia fechado não aparece. Sem grade salva: "Não cadastrado".
 */
export function resumoHorarioLoja(cadastrado: boolean, dias: DiaForm[]): string {
  if (!cadastrado) return "Não cadastrado"
  const grupos: { de: number; ate: number; inicio: string; fim: string }[] = []
  dias.forEach((d, i) => {
    if (!d.aberto) return
    const ultimo = grupos[grupos.length - 1]
    if (ultimo && ultimo.ate === i - 1 && ultimo.inicio === d.inicio && ultimo.fim === d.fim) ultimo.ate = i
    else grupos.push({ de: i, ate: i, inicio: d.inicio, fim: d.fim })
  })
  const partes = grupos.map((g) => {
    const dia =
      g.de === g.ate
        ? ABREVIACAO[g.de]
        : g.ate === g.de + 1
          ? `${ABREVIACAO[g.de]} e ${ABREVIACAO[g.ate]}`
          : `${ABREVIACAO[g.de]}–${ABREVIACAO[g.ate]}`
    return `${dia} ${horaCurta(g.inicio)}–${horaCurta(g.fim)}`
  })
  const texto = partes.join(", ")
  return texto.charAt(0).toUpperCase() + texto.slice(1)
}
