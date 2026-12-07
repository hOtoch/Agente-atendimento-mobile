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
  /** Só aparece para o login da equipe (o acesso de verdade é negado pela API). */
  somenteEquipe?: boolean
}

const TODOS: readonly NavItem[] = [
  { label: "Kanban", href: "/kanban", icon: Columns3 },
  { label: "Conversas", href: "/conversas", icon: MessageSquare },
  { label: "Onboarding", href: "/onboarding", icon: Rocket },
  { label: "Simulador", href: "/simulador", icon: MessagesSquare },
  { label: "Desempenho", href: "/desempenho", icon: ChartNoAxesCombined },
  { label: "Qualidade da IA", href: "/qualidade", icon: Gauge, somenteEquipe: true },
  { label: "Configurações", href: "/configuracoes", icon: Settings },
]

/** Itens do menu de qualquer login de loja (sem os da equipe). */
export const NAV_ITEMS: readonly NavItem[] = TODOS.filter((i) => !i.somenteEquipe)

/** Itens do menu conforme o login: a equipe vê também "Qualidade da IA". */
export function itensDoMenu(equipe: boolean): readonly NavItem[] {
  return equipe ? TODOS : NAV_ITEMS
}
