import { estadoDaAba, passoPorId, type EstadoOnboarding, type IdPasso } from "./passos"

/** Mesma forma de `ItemCapitulo` de `@/components/ui/capitulos` (o cabeçalho de capítulos). */
export type ItemCapitulo = {
  id: string
  titulo: string
  estado: "pronto" | "agora" | "a-seguir"
  detalhe?: string
}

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
