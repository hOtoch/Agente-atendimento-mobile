import { vi } from "vitest"

import { json } from "@/features/onboarding/api-falsa"
import { criarCliente } from "@/lib/api"
import type { components } from "@/lib/api/schema"

type Versao = components["schemas"]["VersaoPerfilSchema"]
type Estado = components["schemas"]["EstadoPerfilSchema"]

export const RESPOSTAS: Versao["respostas"] = {
  tom: "descontraido",
  emoji: "poucos",
  ritmo: "direto",
  diferenciais: ["entrega_mesmo_dia"],
  diferenciais_extras: ["Troca em 7 dias"],
  expressoes: ["show"],
}

export function versao(extra: Partial<Versao> = {}): Versao {
  return {
    numero: 1,
    situacao: "aprovado",
    respostas: RESPOSTAS,
    voz: null,
    motivo_recusa: null,
    texto_prompt: "VOZ DA LOJA\n- Tom de partida: descontraído",
    criado_em: "2026-12-03T10:00:00Z",
    ...extra,
  }
}

export function estado(extra: Partial<Estado> = {}): Estado {
  return { ativo: false, vigente: null, em_andamento: null, ...extra }
}

/** Export fictício do WhatsApp (Android): a loja é "Loja Centro". */
export function exportFicticio(nome = "conversa.txt") {
  const linhas = [
    "12/03/2025 14:06 - Cliente Um: oi, tem iPhone 13?",
    "12/03/2025 14:07 - Loja Centro: tem sim, qual cor?",
    "12/03/2025 14:08 - Cliente Um: preto",
  ]
  return new File([linhas.join("\n")], nome, { type: "text/plain" })
}

type Resposta = { status?: number; corpo: unknown }

/**
 * Cliente de API falso para o envio multipart. O jsdom tem `File` e `FormData` próprios, que o
 * `Request` do Node não consegue reler (`req.clone()`/`formData()`); por isso os campos enviados
 * são capturados no `FormData.append` e a requisição não é clonada.
 */
export function apiEnvio(rotas: Record<string, Resposta>) {
  vi.restoreAllMocks() // o espião do teste anterior não pode empilhar
  const campos: [string, string | File][] = []
  const chamadas: string[] = []
  const append = FormData.prototype.append as (...args: unknown[]) => void
  vi.spyOn(FormData.prototype, "append").mockImplementation(function (this: FormData, ...args: unknown[]) {
    campos.push([args[0] as string, args[1] as string | File])
    return append.apply(this, args)
  } as typeof FormData.prototype.append)
  const fetchFalso = vi.fn(async (req: Request) => {
    const chave = `${req.method} ${new URL(req.url).pathname}`
    chamadas.push(chave)
    const r = rotas[chave]
    return r ? json(r.corpo, r.status ?? 200) : json({ erros: [] }, 404)
  })
  return {
    cliente: criarCliente("http://api.local", fetchFalso),
    chamadas,
    /** Valores enviados no campo, na ordem. */
    campo: (nome: string) => campos.filter(([n]) => n === nome).map(([, v]) => v),
  }
}
