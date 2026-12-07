import type { Metadata } from "next"

// As páginas desta rota são client components e não exportam `metadata`; o título vem daqui.
// O sufixo " · EquAItor" é o template do layout raiz.
export const metadata: Metadata = { title: "Qualidade da IA" }

export default function Layout({ children }: { children: React.ReactNode }) {
  return children
}
