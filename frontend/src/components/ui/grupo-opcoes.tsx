"use client"

import { Check } from "lucide-react"
import { useId, useRef, type KeyboardEvent } from "react"

import { Input } from "@/components/ui/input"
import { cn } from "@/lib/utils"

export type OpcaoGrupo = {
  valor: string
  rotulo: string
  desabilitada?: boolean
  /** Opção com texto livre (ex.: "Outro: qual?"): o campo aparece quando a opção está marcada. */
  campoTexto?: { rotulo: string; placeholder?: string }
}

type Comum = {
  /** Nome acessível do grupo (a pergunta). Alternativa: `aria-labelledby`. */
  rotulo?: string
  "aria-labelledby"?: string
  "aria-describedby"?: string
  "aria-invalid"?: boolean
  opcoes: OpcaoGrupo[]
  /** Texto digitado nas opções com `campoTexto`, por valor da opção. */
  textos?: Record<string, string>
  onTextoChange?: (valor: string, texto: string) => void
  desabilitado?: boolean
  /** Mostra as escolhas, mas não deixa mudar (foco e setas continuam funcionando). */
  somenteLeitura?: boolean
  erro?: string
  className?: string
}

export type GrupoOpcoesProps =
  | (Comum & { modo: "unica"; valor: string | null; onChange: (valor: string) => void })
  | (Comum & { modo: "varias"; valor: string[]; onChange: (valores: string[]) => void })

const TECLAS_PROXIMA = ["ArrowDown", "ArrowRight"]
const TECLAS_ANTERIOR = ["ArrowUp", "ArrowLeft"]

/**
 * Opções prontas em botões grandes: escolha única (`radiogroup`) ou várias (`group` de checkboxes).
 * Teclado: Tab entra, setas movem o foco (e, na escolha única, a marcação), espaço marca.
 */
export function GrupoOpcoes(props: GrupoOpcoesProps) {
  const {
    opcoes,
    textos,
    onTextoChange,
    desabilitado,
    somenteLeitura,
    erro,
    rotulo,
    className,
    "aria-labelledby": rotuloPor,
    "aria-describedby": descritoPorFora,
    "aria-invalid": invalidoFora,
  } = props
  const base = useId()
  const erroId = `${base}-erro`
  const raiz = useRef<HTMLDivElement>(null)
  const unica = props.modo === "unica"
  const marcada = (valor: string) => (props.modo === "unica" ? props.valor === valor : props.valor.includes(valor))
  const bloqueado = Boolean(desabilitado || somenteLeitura)

  function alternar(valor: string) {
    if (bloqueado) return
    if (props.modo === "unica") {
      props.onChange(valor)
    } else {
      props.onChange(
        props.valor.includes(valor) ? props.valor.filter((v) => v !== valor) : [...props.valor, valor],
      )
    }
  }

  function aoTeclar(e: KeyboardEvent<HTMLDivElement>) {
    const alvo = e.target as HTMLElement
    if (!alvo.hasAttribute("data-opcao")) return
    const proxima = TECLAS_PROXIMA.includes(e.key)
    if (!proxima && !TECLAS_ANTERIOR.includes(e.key)) return
    const botoes = Array.from(raiz.current?.querySelectorAll<HTMLButtonElement>("button[data-opcao]:not(:disabled)") ?? [])
    const i = botoes.indexOf(alvo as HTMLButtonElement)
    if (i < 0 || botoes.length === 0) return
    e.preventDefault()
    const destino = botoes[(i + (proxima ? 1 : -1) + botoes.length) % botoes.length]
    destino.focus()
    if (unica) alternar(destino.dataset.opcao ?? "")
  }

  // Escolha única: só uma opção entra na ordem do Tab (a marcada, ou a primeira habilitada).
  const primeiraHabilitada = opcoes.find((o) => !o.desabilitada)?.valor
  const alvoDoTab = unica ? (opcoes.find((o) => marcada(o.valor) && !o.desabilitada)?.valor ?? primeiraHabilitada) : null

  const descritoPor = [descritoPorFora, erro ? erroId : null].filter(Boolean).join(" ") || undefined
  // `aria-invalid` só vale no radiogroup; no grupo de checkboxes o erro chega pelo `aria-describedby`.
  const invalido = unica && (erro || invalidoFora) ? true : undefined

  return (
    <div
      ref={raiz}
      data-slot="grupo-opcoes"
      role={unica ? "radiogroup" : "group"}
      aria-label={rotuloPor ? undefined : rotulo}
      aria-labelledby={rotuloPor}
      aria-describedby={descritoPor}
      aria-invalid={invalido}
      aria-readonly={somenteLeitura && unica ? true : undefined}
      onKeyDown={aoTeclar}
      className={cn("flex flex-col gap-2", className)}
    >
      <div className="flex flex-wrap gap-2">
        {opcoes.map((o) => {
          const ligada = marcada(o.valor)
          const idCampo = `${base}-texto-${o.valor}`
          const botaoDesabilitado = Boolean(desabilitado || o.desabilitada)
          return (
            <div key={o.valor} className="flex max-w-full flex-col gap-2">
              <button
                type="button"
                role={unica ? "radio" : "checkbox"}
                aria-checked={ligada}
                data-opcao={o.valor}
                data-slot="opcao"
                data-state={ligada ? "marcada" : "desmarcada"}
                disabled={botaoDesabilitado}
                tabIndex={unica ? (o.valor === alvoDoTab ? 0 : -1) : 0}
                onClick={() => alternar(o.valor)}
                className={cn(
                  "flex min-h-11 max-w-full items-center gap-2 rounded-lg border border-input bg-card px-4 py-2 text-left text-sm font-medium text-card-foreground transition-colors outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50 disabled:cursor-not-allowed disabled:opacity-50",
                  !bloqueado && !botaoDesabilitado && "cursor-pointer hover:bg-muted",
                  somenteLeitura && "cursor-default",
                  ligada && "border-primary bg-accent text-accent-foreground ring-1 ring-primary",
                )}
              >
                <span
                  aria-hidden
                  className={cn(
                    "flex size-4 shrink-0 items-center justify-center border border-input bg-background",
                    unica ? "rounded-full" : "rounded-sm",
                    ligada && "border-primary bg-primary text-primary-foreground",
                  )}
                >
                  {ligada ? <Check className="size-3" /> : null}
                </span>
                <span className="min-w-0 break-words">{o.rotulo}</span>
              </button>
              {o.campoTexto && ligada ? (
                <div className="flex flex-col gap-1">
                  <label htmlFor={idCampo} className="text-sm font-medium">
                    {o.campoTexto.rotulo}
                  </label>
                  <Input
                    id={idCampo}
                    value={textos?.[o.valor] ?? ""}
                    placeholder={o.campoTexto.placeholder}
                    readOnly={somenteLeitura}
                    disabled={desabilitado}
                    onChange={(e) => onTextoChange?.(o.valor, e.target.value)}
                  />
                </div>
              ) : null}
            </div>
          )
        })}
      </div>
      {erro ? (
        <p id={erroId} className="text-sm text-danger">
          {erro}
        </p>
      ) : null}
    </div>
  )
}
