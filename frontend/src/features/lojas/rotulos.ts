import type { LojaAdmin } from "@/lib/sessao"

type Situacao = LojaAdmin["situacao"]

export const ROTULO_SITUACAO: Record<Situacao, string> = {
  aguardando_onboarding: "Aguardando onboarding",
  aguardando_liberacao: "Aguardando liberação",
  liberado: "IA liberada",
  suspenso: "IA suspensa",
}

export const VARIANTE_SITUACAO: Record<Situacao, "success" | "warning" | "danger" | "outline"> = {
  aguardando_onboarding: "outline",
  aguardando_liberacao: "warning",
  liberado: "success",
  suspenso: "danger",
}

/** "05/12/2026" no fuso de Brasília (a API manda UTC). */
export function formatarData(iso: string): string {
  return new Intl.DateTimeFormat("pt-BR", {
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
    timeZone: "America/Sao_Paulo",
  }).format(new Date(iso))
}
