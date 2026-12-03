import type { OpcaoGrupo } from "@/components/ui/grupo-opcoes"

/** Rótulos das perguntas do questionário "Como sua loja atende" (valores = enums da API). */
export const OPCOES_TOM: OpcaoGrupo[] = [
  { valor: "formal", rotulo: "Formal" },
  { valor: "neutro", rotulo: "Neutro" },
  { valor: "descontraido", rotulo: "Descontraído" },
]

export const OPCOES_EMOJI: OpcaoGrupo[] = [
  { valor: "nenhum", rotulo: "Nenhum" },
  { valor: "poucos", rotulo: "Poucos" },
  { valor: "bastante", rotulo: "Bastante" },
]

export const OPCOES_RITMO: OpcaoGrupo[] = [
  { valor: "direto", rotulo: "Direto ao ponto" },
  { valor: "consultivo", rotulo: "Conversa mais sobre o uso" },
]

export const OPCOES_DIFERENCIAIS: OpcaoGrupo[] = [
  { valor: "garantia_propria", rotulo: "Garantia própria" },
  { valor: "assistencia_propria", rotulo: "Assistência técnica própria" },
  { valor: "entrega_mesmo_dia", rotulo: "Entrega no mesmo dia" },
  { valor: "aparelhos_revisados", rotulo: "Aparelhos revisados" },
]

/** Limites do backend (domínio do perfil). */
export const DIFERENCIAIS_EXTRAS_MAX = 3
export const DIFERENCIAL_EXTRA_TAMANHO_MAX = 60
export const EXPRESSOES_MAX = 5
export const EXPRESSAO_TAMANHO_MAX = 30
export const ARQUIVOS_MAX = 5
export const TAMANHO_ARQUIVO_MAX = 1024 * 1024

export function rotuloDe(opcoes: OpcaoGrupo[], valor: string): string {
  return opcoes.find((o) => o.valor === valor)?.rotulo ?? valor
}
