"use client"

import { useState } from "react"

import { Button } from "@/components/ui/button"
import { Campo } from "@/components/ui/campo"
import { Checkbox } from "@/components/ui/checkbox"
import { Input } from "@/components/ui/input"
import { useToast } from "@/components/ui/toast"

import { CartaoAjustes, ERRO_CAMPOS, ERRO_REDE } from "./followup-cartao"
import type { ConfigFollowup } from "./use-config-followup"

const PRAZO = "A IA volta a atender depois de (minutos)"

/** Cartão "Se o vendedor não responder": o prazo para a IA voltar a atender, com o próprio Salvar. */
export function RetornoIa({ config }: { config: ConfigFollowup }) {
  // Enquanto carrega (ou se falhar), o cartão do follow-up já mostra o estado.
  if (config.salvo === null) return null
  return <RetornoIaPronto config={config} />
}

function RetornoIaPronto({ config }: { config: ConfigFollowup }) {
  const toast = useToast()
  const { salvo, salvando, salvar } = config
  const [minutos, setMinutos] = useState(salvo!.retorno_ia_minutos)
  const [nunca, setNunca] = useState(salvo!.ia_nunca_volta)
  const [erro, setErro] = useState<string | undefined>()
  const [gerais, setGerais] = useState<string[]>([])

  async function salvarRetorno() {
    setGerais([])
    const r = await salvar({ retorno_ia_minutos: minutos, ia_nunca_volta: nunca })
    if (r.ok) {
      setErro(undefined)
      toast.sucesso("Retorno da IA: salvo.")
      return
    }
    if (r.rede) {
      toast.erro(ERRO_REDE)
      return
    }
    setErro(r.erros.retorno_ia_minutos)
    setGerais(r.gerais)
    toast.erro(ERRO_CAMPOS)
  }

  return (
    <CartaoAjustes titulo="Se o vendedor não responder" descricao="A IA volta a atender depois de um tempo.">
      <div className="flex flex-col gap-3 sm:max-w-md">
        <Campo
          label={PRAZO}
          dica="De 2 a 60 minutos."
          ajuda="De 2 a 60 minutos, contados da primeira mensagem do cliente que ficou sem resposta do vendedor."
          erro={erro}
        >
          {(p) => (
            <Input
              {...p}
              type="number"
              inputMode="numeric"
              min={2}
              max={60}
              disabled={nunca}
              value={minutos}
              onChange={(e) => {
                setMinutos(e.target.value)
                setErro(undefined)
              }}
            />
          )}
        </Campo>
        <Checkbox
          rotulo="A IA nunca volta sozinha"
          descricao="Fica com o vendedor até alguém devolver a conversa à IA."
          checked={nunca}
          onCheckedChange={(marcada) => {
            setNunca(marcada)
            setErro(undefined)
          }}
        />
      </div>
      {gerais.length > 0 ? (
        <div role="alert" className="flex flex-col gap-1 text-sm text-danger">
          {gerais.map((g, i) => (
            <p key={i}>{g}</p>
          ))}
        </div>
      ) : null}
      <div>
        <Button onClick={() => void salvarRetorno()} disabled={salvando}>
          {salvando ? "Salvando…" : "Salvar retorno"}
        </Button>
      </div>
    </CartaoAjustes>
  )
}
