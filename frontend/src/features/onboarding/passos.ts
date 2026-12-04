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
    descricao: "Conte como a loja funciona hoje. A nossa equipe lê isto antes da reunião.",
    icone: Briefcase,
  },
  {
    id: "loja",
    rotulo: "Loja",
    titulo: "Dados da loja e tom",
    descricao: "Nome, endereço, horários e o jeito de falar do atendimento.",
    icone: Store,
  },
  {
    id: "vendedores",
    rotulo: "Vendedores",
    titulo: "Vendedores e distribuição",
    descricao: "Quem recebe os leads e em que proporção.",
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
    descricao: "O que a loja aceita e a chave Pix que a IA passa ao cliente.",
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
    rotulo: "Estoque",
    titulo: "Estoque e SKU",
    descricao: "Itens à venda e o mapeamento dos códigos do ERP.",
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
    descricao:
      "Opcional: conte como a sua equipe fala com o cliente, e a IA atende com a voz da loja. Dá para pular e fazer depois em Configurações.",
    icone: UserRoundPen,
    opcional: true,
  },
  {
    id: "revisao",
    rotulo: "Revisão",
    titulo: "Revisão e envio",
    descricao: "Confira o que está pronto, teste a IA e envie as respostas para a nossa equipe.",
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
