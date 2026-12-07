import {
  ChartNoAxesCombined,
  Columns3,
  Gauge,
  MessageSquare,
  MessagesSquare,
  Rocket,
  Settings,
  Store,
  type LucideIcon,
} from "lucide-react"

export type NavItem = {
  label: string
  href: string
  icon: LucideIcon
}

const KANBAN: NavItem = { label: "Kanban", href: "/kanban", icon: Columns3 }
const CONVERSAS: NavItem = { label: "Conversas", href: "/conversas", icon: MessageSquare }
const ONBOARDING: NavItem = { label: "Onboarding", href: "/onboarding", icon: Rocket }
const SIMULADOR: NavItem = { label: "Simulador", href: "/simulador", icon: MessagesSquare }
const DESEMPENHO: NavItem = { label: "Desempenho", href: "/desempenho", icon: ChartNoAxesCombined }
const CONFIGURACOES: NavItem = { label: "Configurações", href: "/configuracoes", icon: Settings }
const LOJAS: NavItem = { label: "Lojas", href: "/lojas", icon: Store }
const QUALIDADE: NavItem = { label: "Qualidade da IA", href: "/qualidade", icon: Gauge }

/** Menu do lojista: as telas da loja dele. */
export const NAV_ITEMS: readonly NavItem[] = [KANBAN, CONVERSAS, ONBOARDING, SIMULADOR, DESEMPENHO, CONFIGURACOES]

/** Telas da loja que o admin vê (o onboarding é do lojista; a operação do admin está em Lojas). */
const NAV_ITEMS_ADMIN_NA_LOJA: readonly NavItem[] = [KANBAN, CONVERSAS, SIMULADOR, DESEMPENHO, CONFIGURACOES]

/**
 * Itens do menu conforme o login (o acesso de verdade é negado pela API): lojista = menu da loja;
 * admin = Lojas e Qualidade da IA, mais o menu da loja quando há uma escolhida.
 */
export function itensDoMenu({ admin, temLoja }: { admin: boolean; temLoja: boolean }): readonly NavItem[] {
  if (!admin) return NAV_ITEMS
  return temLoja ? [LOJAS, QUALIDADE, ...NAV_ITEMS_ADMIN_NA_LOJA] : [LOJAS, QUALIDADE]
}
