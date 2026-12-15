import Link from "next/link"

import { buttonVariants } from "@/components/ui/button"
import { Horizonte, Logotipo, SimboloEquador } from "@/components/ui/marca"
import { cn } from "@/lib/utils"

import { ComoFunciona } from "./como-funciona"
import { ConversaExemplo } from "./conversa-exemplo"
import { PainelResumo } from "./painel-resumo"

const CONTEINER = "mx-auto w-full max-w-280 px-6"
const BOTAO = "h-12 px-6 text-base"

/** Landing pública da raiz `/`: estática, sempre no tema escuro (preto). */
export function Landing() {
  return (
    <main className="dark min-h-screen overflow-x-hidden bg-background text-foreground">
      <header className={cn(CONTEINER, "flex flex-wrap items-center justify-between gap-4 py-5")}>
        <Logotipo registro />
        <nav className="flex flex-wrap items-center gap-x-6 gap-y-2 text-base">
          <a href="#como-funciona" className="text-muted-foreground hover:text-foreground">
            Como funciona
          </a>
          <a href="#painel" className="text-muted-foreground hover:text-foreground">
            O painel
          </a>
          <Link href="/login" className={cn(buttonVariants({ variant: "outline" }), "h-11 px-5 text-base")}>
            Entrar
          </Link>
        </nav>
      </header>

      <div className={CONTEINER}>
        <section className="flex flex-wrap items-center gap-14 pt-18 pb-24">
          <div className="flex min-w-0 basis-140 grow flex-col items-start gap-6">
            <p className="text-xs font-medium tracking-[0.2em] text-muted-foreground uppercase">
              Atendimento no WhatsApp
            </p>
            <h1 className="font-heading text-4xl leading-tight font-semibold sm:text-5xl">
              <span className="lg:block">A IA atende.</span> <span className="lg:block">Seu vendedor fecha.</span>
            </h1>
            <p className="text-lg text-muted-foreground">
              Do primeiro oi no WhatsApp até a venda pronta para fechar.
            </p>
            <div className="flex flex-wrap gap-3 pt-2">
              <Link href="/login" className={cn(buttonVariants(), BOTAO)}>
                Entrar no painel
              </Link>
              <a href="#como-funciona" className={cn(buttonVariants({ variant: "outline" }), BOTAO)}>
                Ver como funciona
              </a>
            </div>
          </div>
          <div className="flex min-w-0 basis-100 grow justify-center">
            <ConversaExemplo />
          </div>
        </section>

        <ComoFunciona />
        <PainelResumo />
      </div>

      <section className="relative overflow-hidden border-t border-border">
        <div className="relative z-10 mx-auto flex max-w-280 flex-col items-center gap-6 px-6 pt-24 pb-55 text-center">
          <SimboloEquador className="w-28" />
          <h2 className="font-heading text-3xl font-semibold sm:text-4xl">
            Inteligência de negócio através de IA.
          </h2>
          <Link href="/login" className={cn(buttonVariants(), BOTAO)}>
            Entrar no painel
          </Link>
        </div>
        <Horizonte traco={2} className="pointer-events-none absolute bottom-0 left-1/2 w-[160%] max-w-none -translate-x-1/2 translate-y-[62%]" />
      </section>

      <footer className="border-t border-border">
        <div className={cn(CONTEINER, "flex flex-wrap items-center justify-between gap-3 py-6")}>
          <Logotipo tamanho="sm" />
          <p className="text-sm text-muted-foreground">© 2026 EquAItor</p>
        </div>
      </footer>
    </main>
  )
}
