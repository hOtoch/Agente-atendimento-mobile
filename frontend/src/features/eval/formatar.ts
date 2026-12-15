import type { components } from "@/lib/api/schema"

import { formatarPercentual, formatarUsd } from "../desempenho/formatar"

type Schemas = components["schemas"]
export type SituacaoRodada = Schemas["SituacaoRodada"]
export type SituacaoCuradoria = Schemas["SituacaoCuradoria"]
export type SituacaoCaso = Schemas["SituacaoCaso"]
export type Gravidade = Schemas["Gravidade"]

export const TRACO = "—"

export const ROTULO_RODADA: Record<SituacaoRodada, string> = {
  na_fila: "Na fila",
  rodando: "Rodando",
  concluida: "Concluída",
  parcial: "Parcial",
  falhou: "Falhou",
}

export const TOM_RODADA: Record<SituacaoRodada, "neutro" | "aviso" | "sucesso" | "perigo"> = {
  na_fila: "neutro",
  rodando: "aviso",
  concluida: "sucesso",
  parcial: "aviso",
  falhou: "perigo",
}

export const ROTULO_CURADORIA: Record<SituacaoCuradoria, string> = {
  aprovado: "Aprovado",
  ajustar: "Ajustar",
  arquivado: "Arquivado",
  pendente: "Pendente",
  pendente_mudou: "Pendente: o caso mudou",
}

export const ROTULO_SITUACAO_EVAL: Record<string, string> = {
  aprovado: "aprovado",
  reprovado: "reprovado",
  falha_esperada: "falha esperada",
  xpass: "passou sem esperar",
  nao_executado: "não executado",
}

export const MOTIVO_RECUSA: Record<string, string> = {
  em_andamento: "Já há uma rodada em andamento",
  limite_diario: "Limite de 3 rodadas por dia",
}

export const ROTULO_GRAVIDADE: Record<Gravidade, string> = { critico: "Crítico", desejavel: "Desejável" }

export function emAndamento(situacao: SituacaoRodada): boolean {
  return situacao === "na_fila" || situacao === "rodando"
}

/** A rodada terminou com resultado (inteiro ou parcial): só ela tem aprovados e concordância. */
export function terminouComResultado(situacao: SituacaoRodada): boolean {
  return situacao === "concluida" || situacao === "parcial"
}

/** "0.92" → "92%"; sem marcação, traço. */
export function formatarTaxa(taxa: string | null): string {
  return taxa === null ? TRACO : formatarPercentual(Number(taxa), 0)
}

export { formatarUsd }

const FORMATO_DIA = new Intl.DateTimeFormat("pt-BR", { dateStyle: "short", timeZone: "America/Sao_Paulo" })
const FORMATO_DIA_HORA = new Intl.DateTimeFormat("pt-BR", {
  dateStyle: "short",
  timeStyle: "short",
  timeZone: "America/Sao_Paulo",
})

/** "14/12/2026" (Brasília). */
export function formatarDiaDaRodada(iso: string): string {
  return FORMATO_DIA.format(new Date(iso))
}

/** "14/12/2026 12:00" (Brasília). */
export function formatarDataHora(iso: string): string {
  return FORMATO_DIA_HORA.format(new Date(iso))
}

export function plural(n: number, singular: string, pluralTexto: string): string {
  return `${n} ${n === 1 ? singular : pluralTexto}`
}

export function json(valor: unknown): string {
  return typeof valor === "string" ? valor : (JSON.stringify(valor, null, 2) ?? "")
}

// --- leitura dos dicts do item (o backend manda `dict[str, Any]`; aqui vira tipo) -------------------

type Dict = Record<string, unknown>

const dict = (v: unknown): Dict => (typeof v === "object" && v !== null && !Array.isArray(v) ? (v as Dict) : {})
const lista = (v: unknown): unknown[] => (Array.isArray(v) ? v : [])
const texto = (v: unknown): string => (typeof v === "string" ? v : "")
const textoOuNulo = (v: unknown): string | null => (typeof v === "string" && v !== "" ? v : null)

export type Checagem = { nome: string; passou: boolean; aplicavel: boolean; motivo: string }
export type CriterioJuiz = { id: string; aprovado: boolean; motivo: string }
export type Juiz = { indisponivel: boolean; erro: string | null; criterios: CriterioJuiz[] }
export type Evento =
  | { tipo: "cliente" | "agente"; texto: string }
  | { tipo: "ferramenta"; nome: string; entrada: unknown; resultado: unknown; erro: boolean }
export type TentativaLida = {
  numero: number
  /** `null` = a tentativa não contou (erro de execução ou não executada). */
  passou: boolean | null
  erro: string | null
  naoExecutado: string | null
  checagens: Checagem[]
  juiz: Juiz | null
  eventos: Evento[]
}

function lerEvento(bruto: unknown): Evento | null {
  const e = dict(bruto)
  if (e.tipo === "cliente" || e.tipo === "agente") return { tipo: e.tipo, texto: texto(e.texto) }
  if (e.tipo === "ferramenta") {
    return { tipo: "ferramenta", nome: texto(e.nome), entrada: e.entrada, resultado: e.resultado, erro: e.erro === true }
  }
  return null
}

export function lerTentativas(brutas: readonly Record<string, unknown>[]): TentativaLida[] {
  return brutas.map((b, i) => {
    const juiz = b.juiz === null || b.juiz === undefined ? null : dict(b.juiz)
    return {
      numero: typeof b.tentativa === "number" ? b.tentativa : i + 1,
      passou: typeof b.passou === "boolean" ? b.passou : null,
      erro: textoOuNulo(b.erro),
      naoExecutado: textoOuNulo(b.nao_executado),
      checagens: lista(b.checagens).map((c) => {
        const x = dict(c)
        return { nome: texto(x.nome), passou: x.passou === true, aplicavel: x.aplicavel !== false, motivo: texto(x.motivo) }
      }),
      juiz:
        juiz === null
          ? null
          : {
              indisponivel: juiz.indisponivel === true,
              erro: textoOuNulo(juiz.erro),
              criterios: lista(juiz.criterios).map((k) => {
                const x = dict(k)
                return { id: texto(x.id), aprovado: x.aprovado === true, motivo: texto(x.motivo) }
              }),
            },
      eventos: lista(dict(b.transcricao).eventos)
        .map(lerEvento)
        .filter((e): e is Evento => e !== null),
    }
  })
}

export type AlvoMarcacao = Schemas["AlvoMarcacao"]
export type Alvo = { alvo: AlvoMarcacao; alvo_id: string }

/** A checagem se aplica à tentativa e reprovou: é a que o admin precisa marcar. */
export function checagemReprovada(c: Checagem): boolean {
  return c.aplicavel && !c.passou
}

/**
 * Checagens que o admin marca. Com critério do juiz ou checagem reprovada: só as que reprovaram. Sem nenhum dos
 * dois (caso sem rubrica ou juiz fora do ar, tudo passando): todas as aplicáveis, o único veredito que há.
 * A mesma regra está em `TentativaEval.alvos` no backend.
 */
export function checagensParaMarcar(t: TentativaLida): Checagem[] {
  const reprovadas = t.checagens.filter(checagemReprovada)
  if (criteriosDoJuiz(t).length > 0 || reprovadas.length > 0) return reprovadas
  return t.checagens.filter((c) => c.aplicavel)
}

function criteriosDoJuiz(t: TentativaLida) {
  return t.juiz && !t.juiz.indisponivel ? t.juiz.criterios : []
}

/** O que o admin marca numa tentativa: critérios do juiz (se ele rodou) e `checagensParaMarcar`. */
export function alvosDaTentativa(t: TentativaLida): Alvo[] {
  const criterios = criteriosDoJuiz(t).map<Alvo>((c) => ({ alvo: "criterio", alvo_id: c.id }))
  const checagens = checagensParaMarcar(t).map<Alvo>((c) => ({ alvo: "checagem", alvo_id: c.nome }))
  return [...criterios, ...checagens]
}

/** Número da tentativa que a tela abre: a primeira que reprovou; sem nenhuma, a primeira. */
export function tentativaInicial(ts: readonly TentativaLida[]): number {
  return (ts.find((t) => t.passou === false) ?? ts[0])?.numero ?? 1
}

export function chaveMarcacao(tentativa: number, alvo: AlvoMarcacao, alvoId: string): string {
  return `${tentativa}|${alvo}|${alvoId}`
}

export type CriterioRubrica = { id: string; descricao: string }

export function lerRubrica(caso: Dict): CriterioRubrica[] {
  return lista(caso.rubrica).map((k) => {
    const x = dict(k)
    return { id: texto(x.id), descricao: texto(x.descricao) }
  })
}

/**
 * O histórico do caso como eventos de chat, sem as mensagens do sistema (o estado do atendimento, longo e interno).
 * Cada chamada de ferramenta junta o pedido ao resultado que voltou depois.
 */
export function historicoComoEventos(caso: Dict): Evento[] {
  const eventos: Evento[] = []
  const chamadas = new Map<string, Extract<Evento, { tipo: "ferramenta" }>>()
  for (const m of lista(caso.historico)) {
    const msg = dict(m)
    if (msg.papel !== "user" && msg.papel !== "assistant") continue
    for (const b of lista(msg.blocos)) {
      const x = dict(b)
      if (x.tipo === "texto") {
        eventos.push({ tipo: msg.papel === "user" ? "cliente" : "agente", texto: texto(x.texto) })
      } else if (x.tipo === "chamada_ferramenta") {
        const evento: Extract<Evento, { tipo: "ferramenta" }> = {
          tipo: "ferramenta",
          nome: texto(x.nome),
          entrada: x.entrada,
          resultado: undefined,
          erro: false,
        }
        chamadas.set(texto(x.id), evento)
        eventos.push(evento)
      } else if (x.tipo === "resultado_ferramenta") {
        const resultado = typeof x.conteudo === "string" ? x.conteudo : json(x.conteudo)
        const chamada = chamadas.get(texto(x.id_chamada))
        if (chamada) {
          chamada.resultado = resultado
          chamada.erro = x.erro === true
        } else {
          eventos.push({ tipo: "ferramenta", nome: "", entrada: undefined, resultado, erro: x.erro === true })
        }
      }
    }
  }
  return eventos
}

export function lerEntrada(caso: Dict): string[] {
  return lista(caso.entrada).map(texto).filter(Boolean)
}
