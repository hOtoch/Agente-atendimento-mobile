import {
  ChartNoAxesCombined,
  Gauge,
  MessageSquare,
  SlidersHorizontal,
  Store,
  Sun,
  type LucideIcon,
} from "lucide-react"

export type NavItem = {
  label: string
  href: string
  icon: LucideIcon
}

const HOJE: NavItem = { label: "Hoje", href: "/hoje", icon: Sun }
const CONVERSAS: NavItem = { label: "Conversas", href: "/conversas", icon: MessageSquare }
const DESEMPENHO: NavItem = { label: "Desempenho", href: "/desempenho", icon: ChartNoAxesCombined }
const AJUSTES: NavItem = { label: "Ajustes", href: "/configuracoes", icon: SlidersHorizontal }
const MINHA_LOJA: NavItem = { label: "Minha loja", href: "/onboarding", icon: Store }
const LOJAS: NavItem = { label: "Lojas", href: "/lojas", icon: Store }
const QUALIDADE: NavItem = { label: "Qualidade da IA", href: "/qualidade", icon: Gauge }

/** Menu do lojista com a loja liberada: o dia a dia em quatro itens. */
export const NAV_ITEMS: readonly NavItem[] = [HOJE, CONVERSAS, DESEMPENHO, AJUSTES]

/**
 * Itens do menu conforme o login (o acesso de verdade é negado pela API): lojista = os quatro itens,
 * com Minha loja no topo enquanto o onboarding não foi enviado; admin = Lojas e Qualidade da IA, mais
 * os quatro itens quando há loja escolhida (o onboarding é do lojista, então sem Minha loja).
 */
export function itensDoMenu({
  admin,
  temLoja,
  aguardandoOnboarding,
}: {
  admin: boolean
  temLoja: boolean
  aguardandoOnboarding: boolean
}): readonly NavItem[] {
  if (!admin) return aguardandoOnboarding ? [MINHA_LOJA, ...NAV_ITEMS] : NAV_ITEMS
  return temLoja ? [LOJAS, QUALIDADE, ...NAV_ITEMS] : [LOJAS, QUALIDADE]
}
