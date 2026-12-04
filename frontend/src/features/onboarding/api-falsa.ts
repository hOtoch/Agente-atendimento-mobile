import { vi } from "vitest"

import { criarCliente } from "@/lib/api"
import type { components } from "@/lib/api/schema"

export const LOJA = "00000000-0000-4000-8000-00000000de30"

type Resposta = { status?: number; corpo: unknown }
export type Rotas = Record<string, Resposta | ((req: Request) => Promise<Resposta> | Resposta)>

export function json(corpo: unknown, status = 200) {
  return new Response(JSON.stringify(corpo), {
    status,
    headers: { "Content-Type": "application/json" },
  })
}

/** Cliente com fetch falso; rotas no formato "MÉTODO /caminho". Registra as chamadas. */
export function apiFalsa(rotas: Rotas) {
  const chamadas: Request[] = []
  const fetchFalso = vi.fn(async (req: Request) => {
    chamadas.push(req.clone())
    const { pathname } = new URL(req.url)
    const rota = rotas[`${req.method} ${pathname}`]
    if (!rota) return json({ erros: [{ caminho: "rota", mensagem: `sem rota ${req.method} ${pathname}` }] }, 404)
    const r = typeof rota === "function" ? await rota(req) : rota
    return json(r.corpo, r.status ?? 200)
  })
  return { cliente: criarCliente("http://api.local", fetchFalso), chamadas }
}

export type Estado = components["schemas"]["EstadoOnboardingSchema"]
type Aba = components["schemas"]["Aba"]

const ORDEM: Aba[] = [
  "negocio",
  "loja",
  "vendedores",
  "preco",
  "pagamento",
  "taxas",
  "troca",
  "estoque",
  "whatsapp",
  "atendimento",
  "revisao",
]
const ADIAVEIS: Aba[] = ["taxas", "troca", "estoque", "whatsapp"]

type OverrideAba = { completa?: boolean; adiada?: boolean; pendencias?: string[] }

/** Abas fora da conta (como no backend): nunca têm pendência e não entram em `concluidas`/`total`. */
const OPCIONAIS: Aba[] = ["atendimento"]

/** Estado do onboarding: por padrão todas as abas pendentes. `abas` ajusta abas específicas. */
export function estadoFalso(
  extra: Partial<Omit<Estado, "abas">> & { abas?: Partial<Record<Aba, OverrideAba>> } = {},
): Estado {
  const { abas: ajustes = {}, ...resto } = extra
  const abas = ORDEM.map((aba) => {
    const a = ajustes[aba] ?? {}
    const completa = a.completa ?? a.adiada ?? false
    return {
      aba,
      completa,
      adiada: a.adiada ?? false,
      adiavel: ADIAVEIS.includes(aba),
      pendencias: a.pendencias ?? (completa || OPCIONAIS.includes(aba) ? [] : ["falta preencher"]),
    }
  })
  const contadas = abas.filter((a) => !OPCIONAIS.includes(a.aba))
  const concluidas = contadas.filter((a) => a.completa).length
  const pendencias = contadas.filter((a) => !a.completa && a.aba !== "revisao").map((a) => `${a.aba}: falta`)
  return {
    situacao: "aguardando_onboarding",
    enviado_em: null,
    abas,
    concluidas,
    total: 10,
    pode_enviar: pendencias.length === 0,
    pendencias_envio: pendencias,
    negocio: {},
    negocio_editavel: true,
    ...resto,
  }
}

export const ESTADO = `/lojas/${LOJA}/onboarding`
