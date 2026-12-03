import type { Metadata } from "next"

// A página é client component e não exporta `metadata`; o título vem daqui.
export const metadata: Metadata = { title: "Como sua IA atende" }

export default function Layout({ children }: { children: React.ReactNode }) {
  return children
}
