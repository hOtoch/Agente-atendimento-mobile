import { useId, type ReactNode } from "react"

import { cn } from "@/lib/utils"

import { AjudaBotao, AjudaTexto, useAjuda } from "./ajuda-campo"

export type CartaoPerguntaControle = {
  "aria-labelledby": string
  "aria-invalid"?: true
  "aria-describedby"?: string
}

/**
 * Cartão de uma pergunta: título, dica opcional, conteúdo e erro.
 * `dica` é uma frase curta; a explicação longa vai em `ajuda`, atrás do "?" ao lado do título.
 * `children` pode ser uma função que recebe as props de acessibilidade para espalhar no controle.
 */
export function CartaoPergunta({
  titulo,
  dica,
  ajuda,
  erro,
  className,
  children,
}: {
  titulo: string
  dica?: string
  /** Explicação longa: aparece só depois do clique no "?" ao lado do título. */
  ajuda?: ReactNode
  erro?: string
  className?: string
  children: ReactNode | ((controle: CartaoPerguntaControle) => ReactNode)
}) {
  const base = useId()
  const tituloId = `${base}-titulo`
  const dicaId = `${base}-dica`
  const erroId = `${base}-erro`
  const { aberta, textoId, alternar } = useAjuda()
  const descritoPor =
    [erro ? erroId : null, dica ? dicaId : null, ajuda && aberta ? textoId : null].filter(Boolean).join(" ") || undefined
  const controle: CartaoPerguntaControle = {
    "aria-labelledby": tituloId,
    "aria-invalid": erro ? true : undefined,
    "aria-describedby": descritoPor,
  }
  return (
    <section
      role="group"
      data-slot="cartao-pergunta"
      aria-labelledby={tituloId}
      aria-describedby={descritoPor}
      className={cn("flex flex-col gap-3 rounded-xl bg-card p-4 text-card-foreground ring-1 ring-foreground/10 sm:p-5", className)}
    >
      <div className="flex flex-col gap-1">
        <div className="flex items-center gap-2">
          <h3 id={tituloId} className="font-heading text-base font-semibold">
            {titulo}
          </h3>
          {ajuda ? <AjudaBotao rotulo={titulo} aberta={aberta} textoId={textoId} aoAlternar={alternar} /> : null}
        </div>
        {ajuda ? (
          <AjudaTexto id={textoId} aberta={aberta}>
            {ajuda}
          </AjudaTexto>
        ) : null}
        {dica ? (
          <p id={dicaId} className="text-sm text-muted-foreground">
            {dica}
          </p>
        ) : null}
      </div>
      {typeof children === "function" ? children(controle) : children}
      {erro ? (
        <p id={erroId} className="text-sm text-danger">
          {erro}
        </p>
      ) : null}
    </section>
  )
}
