import { Button } from "@/components/ui/button"
import { cn } from "@/lib/utils"

export type OpcaoPeriodo = { dias: number; rotulo: string }

/** Grupo de botões para escolher o período (em dias), com a opção atual marcada. */
export function SeletorPeriodo({
  opcoes,
  valor,
  aoMudar,
  className,
}: {
  opcoes: readonly OpcaoPeriodo[]
  valor: number
  aoMudar: (dias: number) => void
  className?: string
}) {
  return (
    <div role="group" aria-label="Período" data-slot="seletor-periodo" className={cn("flex flex-wrap gap-1.5", className)}>
      {opcoes.map((p) => (
        <Button
          key={p.dias}
          size="xs"
          variant={p.dias === valor ? "default" : "outline"}
          aria-pressed={p.dias === valor}
          onClick={() => aoMudar(p.dias)}
        >
          {p.rotulo}
        </Button>
      ))}
    </div>
  )
}
