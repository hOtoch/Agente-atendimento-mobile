import type { ReactNode } from "react"

import { BlocoLeitura } from "@/components/ui/bloco-leitura"
import { Expansivel } from "@/components/ui/expansivel"
import { MessageBubble } from "@/components/ui/message-bubble"

import { json, type Evento } from "./formatar"

/** Fala num balão: o cliente à esquerda, a IA (com o símbolo) à direita. */
export function Fala({ quem, children }: { quem: "cliente" | "ia"; children: string }) {
  return quem === "ia" ? (
    <MessageBubble lado="atendente" origem="ia" tipo="texto" texto={children} />
  ) : (
    <MessageBubble lado="cliente" tipo="texto" texto={children} />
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

/** Uma ferramenta chamada: uma linha fechada com o nome; aberta mostra o que foi pedido e o que voltou. */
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
  const titulo = `${nome || "(sem nome)"}${comErro ? " (com erro)" : ""}`
  return (
    <Expansivel titulo={titulo}>
      {temEntrada ? <BlocoLeitura titulo="Pedido">{json(entrada)}</BlocoLeitura> : null}
      {temResultado ? <BlocoLeitura titulo="Resultado">{json(resultado)}</BlocoLeitura> : null}
      {!temEntrada && !temResultado ? <p className="text-sm text-muted-foreground">Sem detalhes registrados</p> : null}
    </Expansivel>
  )
}

/** Os eventos de um turno (ou de uma conversa inteira) como chat: falas em balões, ferramentas em linhas fechadas. */
export function Chat({ eventos, comCliente = true }: { eventos: readonly Evento[]; comCliente?: boolean }) {
  const visiveis = eventos.filter((e) => comCliente || e.tipo !== "cliente")
  if (visiveis.length === 0) return null
  return (
    <ul className="flex flex-col gap-2">
      {visiveis.map((e, i) => (
        <li key={i}>
          {e.tipo === "ferramenta" ? (
            <ChamadaDeFerramenta nome={e.nome} entrada={e.entrada} resultado={e.resultado} comErro={e.erro} />
          ) : (
            <Fala quem={e.tipo === "agente" ? "ia" : "cliente"}>{e.texto}</Fala>
          )}
        </li>
      ))}
    </ul>
  )
}
