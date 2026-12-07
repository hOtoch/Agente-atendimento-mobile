import {
  ChartNoAxesCombined,
  Columns3,
  Gauge,
  MessageSquare,
  MessagesSquare,
  Rocket,
  Settings,
  type LucideIcon,
} from "lucide-react"

export type NavItem = {
  label: string
  href: string
  icon: LucideIcon
  /** Só aparece para o login de admin (o acesso de verdade é negado pela API). */
  somenteAdmin?: boolean
}

const TODOS: readonly NavItem[] = [
  { label: "Kanban", href: "/kanban", icon: Columns3 },
  { label: "Conversas", href: "/conversas", icon: MessageSquare },
  { label: "Onboarding", href: "/onboarding", icon: Rocket },
  { label: "Simulador", href: "/simulador", icon: MessagesSquare },
  { label: "Desempenho", href: "/desempenho", icon: ChartNoAxesCombined },
  { label: "Qualidade da IA", href: "/qualidade", icon: Gauge, somenteAdmin: true },
  { label: "Configurações", href: "/configuracoes", icon: Settings },
]

/** Itens do menu de qualquer login de loja (sem os do admin). */
export const NAV_ITEMS: readonly NavItem[] = TODOS.filter((i) => !i.somenteAdmin)

/** Itens do menu conforme o login: o admin vê também "Qualidade da IA". */
export function itensDoMenu(admin: boolean): readonly NavItem[] {
  return admin ? TODOS : NAV_ITEMS
}
