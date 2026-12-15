import type { Metadata } from "next"
import { Geist_Mono } from "next/font/google"
import localFont from "next/font/local"

import { AppShell } from "@/components/layout/app-shell"
import { Toaster } from "@/components/ui/toast"
import { SessaoProvider } from "@/lib/sessao"
import { SCRIPT_TEMA } from "@/lib/tema-base"

import "./globals.css"

// Fonte da marca (títulos e texto): arquivos do Drive, servidos localmente.
const axiforma = localFont({
  src: [
    { path: "./fonts/axiforma-regular.woff2", weight: "400", style: "normal" },
    { path: "./fonts/axiforma-medium.woff2", weight: "500", style: "normal" },
    { path: "./fonts/axiforma-semibold.woff2", weight: "600", style: "normal" },
    { path: "./fonts/axiforma-bold.woff2", weight: "700", style: "normal" },
  ],
  variable: "--font-axiforma",
  display: "swap",
})
const geistMono = Geist_Mono({ variable: "--font-geist-mono", subsets: ["latin"] })

// texto-longo-ok: descrição para buscadores, não aparece no painel
export const metadata: Metadata = {
  title: { template: "%s · EquAItor", default: "EquAItor" },
  description:
    "EquAItor: o painel do atendimento da loja, com a IA conversando e o vendedor decidindo.",
}

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html
      lang="pt-BR"
      suppressHydrationWarning
      className={`${axiforma.variable} ${geistMono.variable} h-full antialiased`}
    >
      <head>
        {/* Aplica o tema salvo (ou o do sistema) antes da primeira pintura, para não piscar. */}
        <script dangerouslySetInnerHTML={{ __html: SCRIPT_TEMA }} />
      </head>
      <body className="min-h-full">
        <SessaoProvider>
          <AppShell>{children}</AppShell>
        </SessaoProvider>
        <Toaster />
      </body>
    </html>
  )
}
