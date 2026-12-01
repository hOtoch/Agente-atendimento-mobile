import type { Metadata } from "next"
import { Geist_Mono, Inter, Sora } from "next/font/google"

import { AppShell } from "@/components/layout/app-shell"
import { Toaster } from "@/components/ui/toast"
import { SessaoProvider } from "@/lib/sessao"

import "./globals.css"

const inter = Inter({ variable: "--font-inter", subsets: ["latin"] })
const sora = Sora({ variable: "--font-sora", subsets: ["latin"] })
const geistMono = Geist_Mono({ variable: "--font-geist-mono", subsets: ["latin"] })

export const metadata: Metadata = {
  title: { template: "%s · EquAItor", default: "EquAItor" },
  description:
    "EquAItor: o painel do atendimento da loja, com a IA conversando e o vendedor decidindo.",
}

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html
      lang="pt-BR"
      className={`${inter.variable} ${sora.variable} ${geistMono.variable} h-full antialiased`}
    >
      <body className="min-h-full">
        <SessaoProvider>
          <AppShell>{children}</AppShell>
        </SessaoProvider>
        <Toaster />
      </body>
    </html>
  )
}
