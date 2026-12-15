"use client"

import { ArrowLeftIcon, XIcon } from "lucide-react"
import type { ReactNode } from "react"

import { AjudaBotao, AjudaTexto, useAjuda } from "@/components/ui/ajuda-campo"
import { Button } from "@/components/ui/button"
import { Sheet, SheetClose, SheetContent, SheetHeader, SheetTitle } from "@/components/ui/sheet"

/**
 * O painel de um ajuste: à direita a partir de `md`; abaixo de `md` ocupa a tela toda, com "Voltar" no topo.
 * Título, "?" opcional, `Esc`, Voltar e Fechar fecham; o foco fica preso (Sheet).
 */
export function PainelAjuste({
  aberto,
  aoFechar,
  titulo,
  ajuda,
  children,
}: {
  aberto: boolean
  aoFechar: () => void
  titulo: string
  /** Texto longo do "?" ao lado do título. */
  ajuda?: ReactNode
  children: ReactNode
}) {
  const { aberta, textoId, alternar } = useAjuda()
  return (
    <Sheet open={aberto} onOpenChange={(aberto) => !aberto && aoFechar()}>
      <SheetContent
        showCloseButton={false}
        className="data-[side=right]:w-full data-[side=right]:sm:max-w-none data-[side=right]:md:max-w-xl gap-0 overflow-y-auto"
      >
        <SheetHeader className="gap-3 border-b border-border p-4">
          <SheetClose
            render={<Button variant="ghost" size="sm" className="-ml-2 self-start md:hidden" />}
          >
            <ArrowLeftIcon aria-hidden="true" />
            Voltar
          </SheetClose>
          <div className="flex items-center gap-2 pr-10">
            <SheetTitle className="text-lg">{titulo}</SheetTitle>
            {ajuda ? (
              <AjudaBotao rotulo={titulo} aberta={aberta} textoId={textoId} aoAlternar={alternar} />
            ) : null}
          </div>
          {ajuda ? <AjudaTexto id={textoId} aberta={aberta}>{ajuda}</AjudaTexto> : null}
          <SheetClose
            render={<Button variant="ghost" size="icon-sm" className="absolute top-3 right-3 max-md:hidden" />}
          >
            <XIcon aria-hidden="true" />
            <span className="sr-only">Fechar</span>
          </SheetClose>
        </SheetHeader>
        <div className="flex flex-col gap-4 p-4">{children}</div>
      </SheetContent>
    </Sheet>
  )
}
