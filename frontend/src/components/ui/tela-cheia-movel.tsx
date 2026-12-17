"use client"

import { useEffect, useRef, type ComponentProps, type ReactNode, type Ref } from "react"

import { cn } from "@/lib/utils"

/**
 * Faz a área visível da tela (já sem o teclado do celular) mandar na altura e no topo da `TelaCheiaMovel`:
 * `100dvh` não encolhe com o teclado, e no iOS o navegador ainda rola a página para achar o campo.
 * Grava só variáveis CSS no elemento; sem `visualViewport` vale o `100dvh` do CSS.
 */
function useAreaVisivel(ref: React.RefObject<HTMLElement | null>) {
  useEffect(() => {
    const el = ref.current
    const vv = typeof window === "undefined" ? undefined : window.visualViewport
    if (!el || !vv) return
    const aplicar = () => {
      el.style.setProperty("--tela-cheia-altura", `${vv.height}px`)
      el.style.setProperty("--tela-cheia-topo", `${vv.offsetTop}px`)
    }
    aplicar()
    vv.addEventListener("resize", aplicar)
    vv.addEventListener("scroll", aplicar)
    return () => {
      vv.removeEventListener("resize", aplicar)
      vv.removeEventListener("scroll", aplicar)
      el.style.removeProperty("--tela-cheia-altura")
      el.style.removeProperty("--tela-cheia-topo")
    }
  }, [ref])
}

type Props = Omit<ComponentProps<"section">, "children"> & {
  /** Fixo no alto: seta de voltar, título e ações. */
  cabecalho: ReactNode
  /** Fixo embaixo, sempre visível (campo de resposta). Opcional. */
  rodape?: ReactNode
  /** O meio: é a única parte que rola, e só na vertical. */
  children: ReactNode
  /** Classes do meio (espaçamento, direção). */
  classeCorpo?: string
  classeCabecalho?: string
  classeRodape?: string
  /** Acesso ao elemento que rola (para ir ao fim da conversa). */
  corpoRef?: Ref<HTMLDivElement>
}

/**
 * Abaixo de `lg` o conteúdo cobre a tela inteira (`100dvh`, com as áreas seguras do celular): cabeçalho no alto,
 * corpo que rola no meio e rodapé sempre visível, mesmo com o teclado aberto. Nada da página fica por cima e não há
 * rolagem lateral. A partir de `lg` volta ao fluxo normal da página (um cartão na grade).
 */
export function TelaCheiaMovel({
  cabecalho,
  rodape,
  children,
  classeCorpo,
  classeCabecalho,
  classeRodape,
  corpoRef,
  className,
  ...props
}: Props) {
  const raiz = useRef<HTMLElement>(null)
  useAreaVisivel(raiz)
  return (
    <section
      ref={raiz}
      {...props}
      className={cn(
        "fixed inset-x-0 top-[var(--tela-cheia-topo,0px)] z-45 flex h-[var(--tela-cheia-altura,100dvh)] min-w-0 flex-col overflow-hidden bg-background",
        "pt-[env(safe-area-inset-top)] pr-[env(safe-area-inset-right)] pb-[env(safe-area-inset-bottom)] pl-[env(safe-area-inset-left)]",
        "lg:static lg:inset-auto lg:z-auto lg:h-auto lg:p-0",
        className,
      )}
    >
      <header className={cn("shrink-0", classeCabecalho)}>{cabecalho}</header>
      <div
        ref={corpoRef}
        className={cn("min-h-0 min-w-0 flex-1 overflow-x-hidden overflow-y-auto overscroll-contain", classeCorpo)}
      >
        {children}
      </div>
      {rodape ? <footer className={cn("shrink-0", classeRodape)}>{rodape}</footer> : null}
    </section>
  )
}
