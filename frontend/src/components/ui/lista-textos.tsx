"use client"

import { Plus, X } from "lucide-react"
import { useEffect, useRef } from "react"

import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { cn } from "@/lib/utils"

/**
 * Lista de textos curtos (até `max` itens): um campo por item, com botão para remover e para
 * adicionar. Itens em branco ficam na lista; quem salva decide se os descarta.
 */
export function ListaTextos({
  rotulo,
  rotuloAdicionar,
  valor,
  onChange,
  max,
  tamanhoMax,
  placeholder,
  desabilitado,
  somenteLeitura,
  className,
  ...aria
}: {
  /** Nome de cada campo, no singular (ex.: "Expressão" vira "Expressão 1", "Expressão 2"...). */
  rotulo: string
  rotuloAdicionar: string
  valor: string[]
  onChange: (valor: string[]) => void
  max: number
  tamanhoMax: number
  placeholder?: string
  desabilitado?: boolean
  somenteLeitura?: boolean
  className?: string
  "aria-describedby"?: string
}) {
  const campos = useRef<(HTMLInputElement | null)[]>([])
  const focarNovo = useRef(false)

  useEffect(() => {
    if (!focarNovo.current) return
    focarNovo.current = false
    campos.current[valor.length - 1]?.focus()
  }, [valor.length])

  function mudar(i: number, texto: string) {
    onChange(valor.map((v, j) => (j === i ? texto : v)))
  }

  return (
    <div data-slot="lista-textos" className={cn("flex flex-col gap-2", className)}>
      {valor.map((texto, i) => (
        <div key={i} className="flex items-center gap-2">
          <Input
            ref={(el) => {
              campos.current[i] = el
            }}
            aria-label={`${rotulo} ${i + 1}`}
            aria-describedby={aria["aria-describedby"]}
            value={texto}
            maxLength={tamanhoMax}
            placeholder={placeholder}
            readOnly={somenteLeitura}
            disabled={desabilitado}
            onChange={(e) => mudar(i, e.target.value)}
          />
          {somenteLeitura ? null : (
            <Button
              type="button"
              variant="ghost"
              size="icon"
              aria-label={`Remover ${rotulo.toLowerCase()} ${i + 1}`}
              disabled={desabilitado}
              onClick={() => onChange(valor.filter((_, j) => j !== i))}
            >
              <X aria-hidden />
            </Button>
          )}
        </div>
      ))}
      {valor.length < max && !somenteLeitura ? (
        <div>
          <Button
            type="button"
            variant="outline"
            disabled={desabilitado}
            onClick={() => {
              focarNovo.current = true
              onChange([...valor, ""])
            }}
          >
            <Plus aria-hidden data-icon="inline-start" />
            {rotuloAdicionar}
          </Button>
        </div>
      ) : null}
    </div>
  )
}
