"use client"

import { Flag } from "lucide-react"
import { useState } from "react"

import { Button } from "@/components/ui/button"
import { useEhVendedor, usePodeAgir } from "@/lib/sessao"
import { cn } from "@/lib/utils"

import { AcoesApontamento } from "./acoes-apontamento"
import { FormularioApontamento } from "./formulario-apontamento"
import { SeloApontamento } from "./selo-apontamento"
import { estaPendente } from "./tipos"
import type { ControleApontamentos } from "./use-apontamentos"

type Props = {
  controle: ControleApontamentos
  mensagemId: string
  /** O que a IA escreveu nesta mensagem. */
  texto?: string | null
  /** Lado do balão, para o selo ficar embaixo dele. */
  alinhar?: "direita" | "esquerda"
  className?: string
}

/**
 * Embaixo de uma mensagem da IA: o botão "Apontar erro" e, para cada apontamento da mensagem,
 * o selo da situação com a resposta certa e a nota da equipe. Só o login da loja aponta; editar e retirar é do gerente.
 */
export function ApontamentosDaMensagem({ controle, mensagemId, texto, alinhar = "direita", className }: Props) {
  const podeAgir = usePodeAgir()
  const ehVendedor = useEhVendedor()
  // editar e retirar são rotas do gerente: a API recusa o vendedor (e o 403 o mandaria para o login)
  const podeEditar = podeAgir && !ehVendedor
  const [aberto, setAberto] = useState(false)
  const apontamentos = controle.porMensagem.get(mensagemId) ?? []

  if (apontamentos.length === 0 && !podeAgir) return null

  return (
    <div
      data-slot="apontamentos-da-mensagem"
      className={cn("flex min-w-0 flex-col gap-1", alinhar === "direita" ? "items-end" : "items-start", className)}
    >
      {apontamentos.map((a) => (
        <div
          key={a.id}
          data-situacao={a.situacao}
          className="flex max-w-[85%] min-w-0 flex-col gap-1 rounded-md border border-border bg-card px-2 py-1.5 text-xs"
        >
          <SeloApontamento situacao={a.situacao} />
          <p className="break-words whitespace-pre-wrap text-muted-foreground">Resposta certa: {a.correcao}</p>
          {a.nota_equipe ? <p className="break-words whitespace-pre-wrap text-foreground">Equipe: {a.nota_equipe}</p> : null}
          {podeEditar && estaPendente(a) ? (
            <AcoesApontamento
              apontamento={a}
              textoOriginal={texto}
              onEditar={controle.editar}
              onRetirar={controle.retirar}
            />
          ) : null}
        </div>
      ))}
      {podeAgir ? (
        <Button size="xs" variant="ghost" onClick={() => setAberto(true)}>
          <Flag aria-hidden data-icon="inline-start" />
          Apontar erro
        </Button>
      ) : null}
      {podeAgir ? (
        <FormularioApontamento
          aberto={aberto}
          onFechar={() => setAberto(false)}
          textoOriginal={texto}
          onEnviar={(correcao, motivo) => controle.apontar(mensagemId, correcao, motivo)}
        />
      ) : null}
    </div>
  )
}
