import { cn } from "@/lib/utils"

type TamanhoSimbolo = "xs" | "sm" | "md" | "lg"
type TomSimbolo = "marca" | "ia" | "atual"

// 16 px no menor tamanho: o traço de 2,4 (em 24) fica com 1,6 px e continua legível.
const TAMANHO_SIMBOLO: Record<TamanhoSimbolo, string> = {
  xs: "size-4",
  sm: "size-5",
  md: "size-6",
  lg: "size-8",
}

const TOM_SIMBOLO: Record<TomSimbolo, string | undefined> = {
  marca: "text-brand",
  ia: "text-ia",
  atual: undefined,
}

/**
 * Globo cortado pelo equador. Decorativo por padrão (`aria-hidden`); com `titulo`,
 * vira `role="img"` com `<title>`. O traço é `currentColor`: a cor vem do tom.
 */
export function SimboloEquador({
  tamanho = "md",
  tom = "marca",
  titulo,
  className,
}: {
  tamanho?: TamanhoSimbolo
  tom?: TomSimbolo
  titulo?: string
  className?: string
}) {
  return (
    <svg
      data-slot="simbolo-equador"
      xmlns="http://www.w3.org/2000/svg"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={2.4}
      strokeLinecap="round"
      {...(titulo ? { role: "img" } : { "aria-hidden": true, focusable: false })}
      className={cn("shrink-0", TAMANHO_SIMBOLO[tamanho], TOM_SIMBOLO[tom], className)}
    >
      {titulo ? <title>{titulo}</title> : null}
      <circle cx="12" cy="12" r="9.5" />
      <line x1="1.5" y1="12" x2="22.5" y2="12" />
    </svg>
  )
}

const TAMANHO_LOGOTIPO: Record<"sm" | "md" | "lg", { simbolo: TamanhoSimbolo; texto: string }> = {
  sm: { simbolo: "sm", texto: "text-base" },
  md: { simbolo: "md", texto: "text-xl" },
  lg: { simbolo: "lg", texto: "text-3xl" },
}

/**
 * Símbolo + "EquAItor", com o "AI" em destaque. `compacto` = só o símbolo, mantendo
 * o nome acessível "EquAItor". O nome fica num único `role="img"`; o resto é decorativo.
 */
export function Logotipo({
  compacto = false,
  tamanho = "md",
  className,
}: {
  compacto?: boolean
  tamanho?: "sm" | "md" | "lg"
  className?: string
}) {
  const { simbolo, texto } = TAMANHO_LOGOTIPO[tamanho]
  return (
    <span
      data-slot="logotipo"
      role="img"
      aria-label="EquAItor"
      className={cn("inline-flex items-center gap-2", className)}
    >
      <SimboloEquador tamanho={simbolo} tom="marca" />
      {compacto ? null : (
        <span
          aria-hidden="true"
          className={cn("font-heading font-semibold tracking-tight text-brand", texto)}
        >
          Equ
          <span data-slot="ia" className="font-bold text-ia">
            AI
          </span>
          tor
        </span>
      )}
    </span>
  )
}

/** Selo "feito com EquAItor" (hoje só aparece na vitrine do design system). */
export function SeloEquaitor({ className }: { className?: string }) {
  return (
    <span
      data-slot="selo-equaitor"
      className={cn("inline-flex items-center gap-1.5 text-xs text-muted-foreground", className)}
    >
      <span>feito com</span>
      <Logotipo tamanho="sm" className="gap-1" />
    </span>
  )
}
