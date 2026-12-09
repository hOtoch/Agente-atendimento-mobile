import { cn } from "@/lib/utils"

/**
 * Passos numerados ligados por uma linha (em coluna no celular, em fila de `sm` para cima).
 * `apagada` mostra a sequência esmaecida (ex.: o recurso está desligado).
 */
export function SequenciaPassos({
  passos,
  rotulo,
  apagada = false,
  className,
}: {
  passos: string[]
  rotulo: string
  apagada?: boolean
  className?: string
}) {
  return (
    <ol
      data-slot="sequencia-passos"
      data-apagada={apagada ? "true" : "false"}
      aria-label={rotulo}
      className={cn(
        "flex min-w-0 flex-col gap-3 sm:flex-row sm:flex-wrap sm:items-center sm:gap-0",
        apagada && "opacity-50",
        className,
      )}
    >
      {passos.map((passo, i) => (
        <li key={`${i}-${passo}`} className="flex min-w-0 items-center gap-2 sm:gap-0">
          {i > 0 ? (
            <span
              aria-hidden="true"
              className="hidden h-px w-6 shrink-0 bg-border sm:block"
            />
          ) : null}
          <span
            aria-hidden="true"
            className="flex size-6 shrink-0 items-center justify-center rounded-full bg-muted text-xs font-semibold text-foreground tabular-nums sm:mr-2 sm:ml-0"
          >
            {i + 1}
          </span>
          <span className="min-w-0 text-sm text-foreground">{passo}</span>
        </li>
      ))}
    </ol>
  )
}
