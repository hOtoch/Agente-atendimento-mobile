/** Formatação do rastro de turnos para o painel (só apresentação; o backend já mascarou o cartão). */

const LIMITE_RESUMO = 240

const USD = new Intl.NumberFormat("pt-BR", {
  style: "currency",
  currency: "USD",
  minimumFractionDigits: 2,
  maximumFractionDigits: 4,
})
const INTEIRO = new Intl.NumberFormat("pt-BR")
const DATA_HORA = new Intl.DateTimeFormat("pt-BR", {
  day: "2-digit",
  month: "2-digit",
  hour: "2-digit",
  minute: "2-digit",
})

/** Valor qualquer em uma linha curta: texto puro como veio, o resto em JSON, cortado com "…". */
export function resumirValor(valor: unknown, limite: number = LIMITE_RESUMO): string {
  if (valor === null || valor === undefined) return "—"
  const texto = typeof valor === "string" ? valor : JSON.stringify(valor)
  return texto.length > limite ? `${texto.slice(0, limite)}…` : texto
}

/** "0.0123" -> "US$ 0,0123"; sem custo, null. */
export function formatarCustoUsd(valor: string | null | undefined): string | null {
  if (valor === null || valor === undefined || valor === "") return null
  const n = Number(valor)
  return Number.isFinite(n) ? USD.format(n) : null
}

export function formatarTokens(n: number | null | undefined): string | null {
  return n === null || n === undefined ? null : INTEIRO.format(n)
}

export function formatarQuando(iso: string): string {
  const d = new Date(iso)
  return Number.isNaN(d.getTime()) ? iso : DATA_HORA.format(d)
}

const EVENTOS: Record<string, string> = {
  saida_corrigida: "Resposta corrigida",
  resposta_descartada: "Resposta descartada (o cliente escreveu de novo)",
  sem_resposta: "Rodada sem resposta",
  faq_acrescentada: "Resposta do FAQ acrescentada",
  entrada_dado_cartao: "Dado de cartão ocultado",
  entrada_manipulacao: "Tentativa de manipulação",
  limite_iteracoes: "Limite de passos do agente",
  handoff: "Vendedor chamado",
}

/** Rótulo do evento; o detalhe do payload (ex.: o tipo da correção) vai entre parênteses. */
export function descreverEvento(tipo: string, payload: unknown): string {
  const rotulo = EVENTOS[tipo] ?? tipo.replace(/_/g, " ")
  if (payload && typeof payload === "object" && !Array.isArray(payload)) {
    const detalhe = (payload as Record<string, unknown>).tipo ?? (payload as Record<string, unknown>).motivo
    if (typeof detalhe === "string" && detalhe) return `${rotulo} (${detalhe.replace(/_/g, " ")})`
  }
  return rotulo
}
