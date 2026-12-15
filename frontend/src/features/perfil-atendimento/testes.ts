import { vi } from "vitest"

import { json } from "@/features/onboarding/api-falsa"
import { criarCliente } from "@/lib/api"
import type { components } from "@/lib/api/schema"

type Versao = components["schemas"]["VersaoPerfilSchema"]
type Estado = components["schemas"]["EstadoPerfilSchema"]

export const TEXTO_ACEITE =
  "Entendo que as frases e expressões que escrevi serão usadas pela IA com os meus clientes como estão, e que elas são responsabilidade da loja."

export const RESPOSTAS: Versao["respostas"] = {
  tom: "descontraido",
  emoji: "poucos",
  ritmo: "direto",
  diferenciais: ["entrega_mesmo_dia"],
  diferenciais_extras: ["Troca em 7 dias"],
  expressoes: ["show"],
  cumprimentos: ["Opa, tudo certo?"],
  despedidas: ["Qualquer coisa chama aqui"],
  frases: ["Esse aqui tá saindo muito"],
  rapport: true,
}

export function versao(extra: Partial<Versao> = {}): Versao {
  return {
    numero: 1,
    situacao: "aprovado",
    respostas: RESPOSTAS,
    motivo_recusa: null,
    texto_prompt: "VOZ DA LOJA\n- Tom de partida: descontraído",
    criado_em: "2026-12-03T10:00:00Z",
    enviado_por_email: "dono@loja.com",
    aceite_em: "2026-12-03T10:00:00Z",
    aceite_texto: TEXTO_ACEITE,
    aprovado_em: "2026-12-03T10:00:00Z",
    ...extra,
  }
}

export function estado(extra: Partial<Estado> = {}): Estado {
  return { ativo: false, vigente: null, recusada: null, texto_aceite: TEXTO_ACEITE, ...extra }
}

type Resposta = { status?: number; corpo: unknown }

/**
 * Cliente de API falso para o envio do formulário: guarda o JSON de cada POST (em `corpos`, na
 * ordem) e as chamadas no formato "MÉTODO /caminho".
 */
export function apiEnvio(rotas: Record<string, Resposta>) {
  const chamadas: string[] = []
  const corpos: unknown[] = []
  const fetchFalso = vi.fn(async (req: Request) => {
    const chave = `${req.method} ${new URL(req.url).pathname}`
    chamadas.push(chave)
    if (req.method === "POST")
      corpos.push(
        await req
          .clone()
          .json()
          .catch(() => null),
      )
    const r = rotas[chave]
    return r ? json(r.corpo, r.status ?? 200) : json({ erros: [] }, 404)
  })
  return {
    cliente: criarCliente("http://api.local", fetchFalso),
    chamadas,
    corpos,
  }
}
