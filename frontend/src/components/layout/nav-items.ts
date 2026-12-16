import {
  ChartNoAxesCombined,
  FlaskConical,
  Flag,
  Gauge,
  MessageSquare,
  MessageSquareWarning,
  PackageSearch,
  SlidersHorizontal,
  Store,
  Sun,
  type LucideIcon,
} from "lucide-react"

export type NavItem = {
  label: string
  href: string
  icon: LucideIcon
  /** Mostra ao lado do rótulo o total de apontamentos pendentes (só o item do admin). */
  contador?: true
  /** Mostra o número de conversas que precisam do login (spec 047); só o item Conversas. */
  pendenciasDeConversas?: true
}

const HOJE: NavItem = { label: "Hoje", href: "/hoje", icon: Sun }
const CONVERSAS: NavItem = { label: "Conversas", href: "/conversas", icon: MessageSquare, pendenciasDeConversas: true }
const DESEMPENHO: NavItem = { label: "Desempenho", href: "/desempenho", icon: ChartNoAxesCombined }
const ESTOQUE_ERP: NavItem = { label: "Estoque do ERP", href: "/estoque-erp", icon: PackageSearch }
const ERROS_DA_LOJA: NavItem = { label: "Erros apontados", href: "/erros-apontados", icon: Flag }
const AJUSTES: NavItem = { label: "Ajustes", href: "/configuracoes", icon: SlidersHorizontal }
const MINHA_LOJA: NavItem = { label: "Minha loja", href: "/onboarding", icon: Store }
const LOJAS: NavItem = { label: "Lojas", href: "/lojas", icon: Store }
const QUALIDADE: NavItem = { label: "Qualidade da IA", href: "/qualidade", icon: Gauge }
const EVAL: NavItem = { label: "Eval da IA", href: "/eval", icon: FlaskConical }
const ERROS_APONTADOS: NavItem = {
  label: "Erros apontados",
  href: "/apontamentos",
  icon: MessageSquareWarning,
  contador: true,
}

/** O dia a dia da loja que o admin também vê quando escolhe uma loja (os erros apontados são a fila dele). */
const DIA_A_DIA: readonly NavItem[] = [HOJE, CONVERSAS, DESEMPENHO, ESTOQUE_ERP, AJUSTES]

/** Menu do lojista com a loja liberada: o dia a dia e os erros que a loja apontou. */
export const NAV_ITEMS: readonly NavItem[] = [HOJE, CONVERSAS, DESEMPENHO, ESTOQUE_ERP, ERROS_DA_LOJA, AJUSTES]

/** Menu do vendedor: só o que ele atende. */
const ITENS_DO_VENDEDOR: readonly NavItem[] = [HOJE, CONVERSAS]

/**
 * Itens do menu conforme o login (o acesso de verdade é negado pela API): vendedor = Hoje e Conversas; gerente = o dia a dia (com o Estoque do ERP),
 * com Minha loja no topo enquanto o onboarding não foi enviado; admin = Lojas, Qualidade da IA, Eval da IA e a fila
 * de Erros apontados (com o contador de pendentes), mais os itens do dia a dia quando há loja
 * escolhida (o onboarding e a lista de erros da loja são do lojista).
 */
export function itensDoMenu({
  admin,
  temLoja,
  aguardandoOnboarding,
  papel = null,
}: {
  admin: boolean
  temLoja: boolean
  aguardandoOnboarding: boolean
  /** Login de loja: o vendedor só vê Hoje e Conversas. */
  papel?: "gerente" | "vendedor" | null
}): readonly NavItem[] {
  if (!admin && papel === "vendedor") return ITENS_DO_VENDEDOR
  if (!admin) return aguardandoOnboarding ? [MINHA_LOJA, ...NAV_ITEMS] : NAV_ITEMS
  const base = [LOJAS, QUALIDADE, EVAL, ERROS_APONTADOS]
  return temLoja ? [...base, ...DIA_A_DIA] : base
}
