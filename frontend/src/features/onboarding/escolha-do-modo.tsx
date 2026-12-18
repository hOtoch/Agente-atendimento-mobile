"use client"

import { useState, type ReactNode } from "react"

import { CartaoPergunta } from "@/components/ui/cartao-pergunta"
import { GrupoOpcoes, type OpcaoGrupo } from "@/components/ui/grupo-opcoes"

type Modo = "planilha" | "preencher"

const OPCOES: OpcaoGrupo[] = [
  { valor: "planilha", rotulo: "Enviar a planilha modelo" },
  { valor: "preencher", rotulo: "Preencher na grade" },
]

/**
 * Taxas e Troca: o dono escolhe entre enviar a planilha modelo e preencher na grade (a escolha só muda a área
 * abaixo, nada é gravado). Sem planilha (WhatsApp, estoque do ERP) não há o que escolher: mostra direto o conteúdo.
 */
export function EscolhaDoModo({
  planilha,
  preencher,
}: {
  /** Conteúdo de "enviar a planilha"; sem ele não há pergunta e o conteúdo de `preencher` aparece direto. */
  planilha?: ReactNode
  /** Conteúdo de "preencher na grade" (ou a conexão do WhatsApp, o quadro do ERP). */
  preencher: ReactNode
}) {
  const [modo, setModo] = useState<Modo>("preencher")

  if (!planilha) return <div className="flex flex-col gap-4">{preencher}</div>

  return (
    <div className="flex flex-col gap-4">
      <CartaoPergunta titulo="Como você prefere fazer isto?">
        {(p) => (
          <GrupoOpcoes {...p} modo="unica" opcoes={OPCOES} valor={modo} onChange={(v) => setModo(v as Modo)} />
        )}
      </CartaoPergunta>
      {modo === "planilha" ? planilha : preencher}
    </div>
  )
}
