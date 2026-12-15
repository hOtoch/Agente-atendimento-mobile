import type { ItemCapitulo } from "@/components/ui/capitulos"

import { estadoDaAba, passoPorId, type EstadoOnboarding, type IdPasso } from "./passos"

export type { ItemCapitulo }

export type IdCapitulo = "loja" | "regras" | "conectar"

/**
 * Agrupamento das 11 abas do servidor. A ordem daqui é a de navegação (Atendimento fecha "Sua loja");
 * `PASSOS` segue a do servidor, em que Atendimento vem depois do WhatsApp.
 */
export const CAPITULOS: { id: IdCapitulo; titulo: string; abas: IdPasso[] }[] = [
  { id: "loja", titulo: "Sua loja", abas: ["negocio", "loja", "vendedores", "atendimento"] },
  { id: "regras", titulo: "Suas regras", abas: ["preco", "pagamento", "taxas", "troca", "estoque"] },
  { id: "conectar", titulo: "Conectar", abas: ["whatsapp", "revisao"] },
]

export function capituloDaAba(aba: IdPasso): IdCapitulo {
  return (CAPITULOS.find((c) => c.abas.includes(aba)) ?? CAPITULOS[0]).id
}

/** Aba resolvida: completa, ou adiada para a reunião (conta como completa, como no servidor). */
function resolvida(estado: EstadoOnboarding, aba: IdPasso): boolean {
  const e = estadoDaAba(estado, aba)
  return !!e && (e.completa || e.adiada)
}

function obrigatorias(abas: IdPasso[]): IdPasso[] {
  return abas.filter((a) => !passoPorId(a)?.opcional)
}

export function estadoDosCapitulos(estado: EstadoOnboarding, abaAtual: IdPasso): ItemCapitulo[] {
  const atual = capituloDaAba(abaAtual)
  return CAPITULOS.map((c) => {
    if (c.id === atual) {
      return {
        id: c.id,
        titulo: c.titulo,
        estado: "agora",
        detalhe: `${c.abas.indexOf(abaAtual) + 1} de ${c.abas.length}`,
      }
    }
    const pronto = obrigatorias(c.abas).every((a) => resolvida(estado, a))
    return { id: c.id, titulo: c.titulo, estado: pronto ? "pronto" : "a-seguir" }
  })
}

/** Aba aberta ao clicar no capítulo: a primeira pendente (sem a opcional); tudo resolvido, a primeira. */
export function abaAoEscolherCapitulo(estado: EstadoOnboarding, cap: IdCapitulo): IdPasso {
  const abas = (CAPITULOS.find((c) => c.id === cap) ?? CAPITULOS[0]).abas
  return obrigatorias(abas).find((a) => !resolvida(estado, a)) ?? abas[0]
}

const SEQUENCIA: IdPasso[] = CAPITULOS.flatMap((c) => c.abas)

/** Etapas ao redor de `aba` na ordem dos capítulos (atravessa de um capítulo para o outro). */
export function vizinhas(aba: IdPasso): { anterior: IdPasso | null; proxima: IdPasso | null } {
  const i = SEQUENCIA.indexOf(aba)
  return {
    anterior: i > 0 ? SEQUENCIA[i - 1] : null,
    proxima: i >= 0 && i < SEQUENCIA.length - 1 ? SEQUENCIA[i + 1] : null,
  }
}

/*
 * Tipos da trilha. Mesma forma do contrato de `components/ui/trilha-etapas.tsx` (o TypeScript compara pela forma);
 * a tela troca estes pelo import do design system.
 */
export type EstadoEtapa = "feita" | "agora" | "adiada" | "falta"
export type ItemTrilha = {
  id: string
  rotulo: string
  estado: EstadoEtapa
  opcional?: boolean
}
export type GrupoTrilha = { titulo: string; itens: ItemTrilha[] }

function estadoDaEtapa(estado: EstadoOnboarding, aba: IdPasso, atual: IdPasso): EstadoEtapa {
  if (aba === atual) return "agora"
  const e = estadoDaAba(estado, aba)
  // O servidor marca a adiada também como completa: `adiada` vem primeiro para ela não virar "feita".
  if (e?.adiada) return "adiada"
  if (e?.completa) return "feita"
  return "falta"
}

/** Um grupo por capítulo, na ordem de `CAPITULOS`, com o estado de cada etapa para a trilha. */
export function itensDaTrilha(estado: EstadoOnboarding, atual: IdPasso): GrupoTrilha[] {
  return CAPITULOS.map((c) => ({
    titulo: c.titulo,
    itens: c.abas.map((aba) => {
      const passo = passoPorId(aba)
      return {
        id: aba,
        rotulo: passo?.rotulo ?? aba,
        estado: estadoDaEtapa(estado, aba, atual),
        ...(passo?.opcional ? { opcional: true } : {}),
      }
    }),
  }))
}

/**
 * Para onde o Continuar leva: a primeira etapa obrigatória (sem a opcional e sem a revisão) ainda não resolvida
 * depois de `atual`; sem nenhuma, a primeira não resolvida antes dela; sem nenhuma, a revisão. Nunca devolve `atual`
 * (o estado pode ainda não refletir o que acabou de ser salvo).
 */
export function proximaQueFalta(estado: EstadoOnboarding, atual: IdPasso): IdPasso {
  const i = SEQUENCIA.indexOf(atual)
  const pendente = (a: IdPasso) => a !== atual && a !== "revisao" && !passoPorId(a)?.opcional && !resolvida(estado, a)
  const depois = SEQUENCIA.slice(i + 1).find(pendente)
  if (depois) return depois
  return SEQUENCIA.slice(0, Math.max(i, 0)).find(pendente) ?? "revisao"
}

/** Posição (a partir de 1) de `atual` na sequência dos capítulos e o total de etapas. */
export function posicaoNaTrilha(atual: IdPasso): { n: number; total: number } {
  return { n: SEQUENCIA.indexOf(atual) + 1, total: SEQUENCIA.length }
}
