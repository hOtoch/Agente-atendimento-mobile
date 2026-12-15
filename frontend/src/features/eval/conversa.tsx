import type { ReactNode } from "react"

import { BlocoLeitura } from "@/components/ui/bloco-leitura"
import { Badge } from "@/components/ui/badge"

import { json, type Evento } from "./formatar"

/** Fala numa bolha: cliente em cinza, IA no tom da IA. */
export function Fala({ quem, children }: { quem: "cliente" | "ia"; children: string }) {
  return (
    <p
      className={
        quem === "ia"
          ? "rounded-lg border border-ia/40 bg-ia-muted px-3 py-2 text-sm whitespace-pre-wrap"
          : "rounded-lg bg-muted px-3 py-2 text-sm whitespace-pre-wrap"
      }
    >
      {children}
    </p>
  )
}

export function Bloco({ titulo, children }: { titulo: string; children: ReactNode }) {
  return (
    <div className="flex flex-col gap-2">
      <h4 className="font-heading text-sm font-semibold">{titulo}</h4>
      {children}
    </div>
  )
}

/** Uma ferramenta chamada: nome, o que foi pedido e o que voltou. */
export function ChamadaDeFerramenta({
  nome,
  entrada,
  resultado,
  comErro = false,
}: {
  nome: string
  entrada?: unknown
  resultado?: unknown
  comErro?: boolean
}) {
  const temEntrada = entrada !== null && entrada !== undefined
  const temResultado = resultado !== null && resultado !== undefined
  return (
    <li className="flex flex-col gap-2 rounded-lg border border-border p-3">
      <div className="flex flex-wrap items-center gap-2">
        <span className="font-mono text-sm font-medium">{nome || "(sem nome)"}</span>
        {comErro ? <Badge variant="danger">Com erro</Badge> : null}
      </div>
      {temEntrada ? <BlocoLeitura titulo="Pedido">{json(entrada)}</BlocoLeitura> : null}
      {temResultado ? <BlocoLeitura titulo="Resultado">{json(resultado)}</BlocoLeitura> : null}
    </li>
  )
}

/** Os eventos de um turno (ou de uma conversa inteira): falas e ferramentas na ordem em que aconteceram. */
export function Eventos({ eventos, comCliente }: { eventos: readonly Evento[]; comCliente: boolean }) {
  const visiveis = eventos.filter((e) => comCliente || e.tipo !== "cliente")
  if (visiveis.length === 0) return <p className="text-sm text-muted-foreground">Sem resposta registrada</p>
  return (
    <ul className="flex flex-col gap-2">
      {visiveis.map((e, i) =>
        e.tipo === "ferramenta" ? (
          <ChamadaDeFerramenta key={i} nome={e.nome} entrada={e.entrada} resultado={e.resultado} comErro={e.erro} />
        ) : (
          <li key={i}>
            <Fala quem={e.tipo === "agente" ? "ia" : "cliente"}>{e.texto}</Fala>
          </li>
        ),
      )}
    </ul>
  )
}
