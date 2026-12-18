import {
  Briefcase,
  ClipboardCheck,
  CreditCard,
  MessageCircle,
  Package,
  Percent,
  Repeat,
  Store,
  Tag,
  UserRoundPen,
  Users,
  type LucideIcon,
} from "lucide-react"

import type { components } from "@/lib/api/schema"

type Schemas = components["schemas"]

export type IdPasso = Schemas["Aba"]
export type EstadoOnboarding = Schemas["EstadoOnboardingSchema"]
export type EstadoAba = Schemas["EstadoAbaSchema"]
export type RespostasNegocio = Schemas["RespostasNegocioSchema"]

export type Passo = {
  id: IdPasso
  /** Rótulo curto da aba (o schema da API não traz rótulo). */
  rotulo: string
  /** Título do conteúdo da aba. */
  titulo: string
  descricao: string
  icone: LucideIcon
  /** Aba que o dono pode pular: nunca é pendência e não conta no progresso. */
  opcional?: boolean
}

/** As 11 abas, na ordem do onboarding (a mesma de `Aba` no backend). */
export const PASSOS: Passo[] = [
  {
    id: "negocio",
    rotulo: "Negócio",
    titulo: "Sobre o seu negócio",
    descricao: "Conte como a loja funciona hoje.",
    icone: Briefcase,
  },
  {
    id: "loja",
    rotulo: "Loja",
    titulo: "Dados da loja",
    descricao: "Nome, endereço e horários.",
    icone: Store,
  },
  {
    id: "vendedores",
    rotulo: "Vendedores",
    titulo: "Vendedores e distribuição",
    descricao: "Quem atende e a parte de cada um.",
    icone: Users,
  },
  {
    id: "preco",
    rotulo: "Preço",
    titulo: "Regras de preço",
    descricao: "Parcelamento, desconto Pix e limites de desconto.",
    icone: Tag,
  },
  {
    id: "pagamento",
    rotulo: "Pagamento",
    titulo: "Formas de pagamento",
    descricao: "O que a loja aceita e a chave Pix.",
    icone: CreditCard,
  },
  {
    id: "taxas",
    rotulo: "Taxas",
    titulo: "Taxas da maquininha",
    descricao: "Taxa por parcela e bandeira.",
    icone: Percent,
  },
  {
    id: "troca",
    rotulo: "Troca",
    titulo: "Tabela de troca",
    descricao: "Quanto a loja paga por cada aparelho usado.",
    icone: Repeat,
  },
  {
    id: "estoque",
    rotulo: "Estoque e fotos",
    titulo: "Estoque e fotos",
    descricao: "Os aparelhos à venda e as fotos que a IA manda.",
    icone: Package,
  },
  {
    id: "whatsapp",
    rotulo: "WhatsApp",
    titulo: "Conectar WhatsApp",
    descricao: "Liga o número da loja ao atendimento.",
    icone: MessageCircle,
  },
  {
    id: "atendimento",
    rotulo: "Atendimento",
    titulo: "Como sua loja atende",
    descricao: "Como a sua equipe fala com o cliente (pode pular).",
    icone: UserRoundPen,
    opcional: true,
  },
  {
    id: "revisao",
    rotulo: "Revisão",
    titulo: "Revisão e envio",
    descricao: "Confira, teste a IA e envie para a equipe.",
    icone: ClipboardCheck,
  },
]

export function passoPorId(id: string | null | undefined): Passo | undefined {
  return PASSOS.find((p) => p.id === id)
}

export function estadoDaAba(estado: EstadoOnboarding, id: IdPasso): EstadoAba | undefined {
  return estado.abas.find((a) => a.aba === id)
}

/** Aba aberta sem `?passo=`: a primeira pendente (as opcionais não contam); tudo completo, a Revisão. */
export function primeiroPendente(estado: EstadoOnboarding): Passo {
  const pendente = estado.abas.find((a) => !a.completa && !passoPorId(a.aba)?.opcional)
  return passoPorId(pendente?.aba) ?? PASSOS[PASSOS.length - 1]
}
