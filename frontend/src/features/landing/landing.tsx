import Link from "next/link"

import { buttonVariants } from "@/components/ui/button"

/** Landing pública da raiz `/`: sempre no tema escuro. A onda 2 preenche as seções. */
export function Landing() {
  return (
    <main className="dark min-h-screen bg-background text-foreground">
      <h1>A IA atende. Seu vendedor fecha.</h1>
      <Link href="/login" className={buttonVariants()}>
        Entrar no painel
      </Link>
    </main>
  )
}
