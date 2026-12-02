import { cn } from "@/lib/utils"

/** Barra de progresso "N de M" para fluxos em etapas (ex.: perguntas do onboarding). */
export function Progresso({
  atual,
  total,
  rotulo = "Progresso",
  className,
}: {
  atual: number
  total: number
  /** Nome acessível da barra. */
  rotulo?: string
  className?: string
}) {
  const maximo = Math.max(1, total)
  const valor = Math.min(maximo, Math.max(0, atual))
  const texto = `${valor} de ${maximo}`
  return (
    <div data-slot="progresso" className={cn("flex flex-col gap-1", className)}>
      <div
        role="progressbar"
        aria-label={rotulo}
        aria-valuemin={0}
        aria-valuemax={maximo}
        aria-valuenow={valor}
        aria-valuetext={texto}
        className="h-2 w-full overflow-hidden rounded-full bg-muted"
      >
        <div
          className="h-full rounded-full bg-primary transition-[width]"
          style={{ width: `${(valor / maximo) * 100}%` }}
        />
      </div>
      <p className="text-xs text-muted-foreground">{texto}</p>
    </div>
  )
}
