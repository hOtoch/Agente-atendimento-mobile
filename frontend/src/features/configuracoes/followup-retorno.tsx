"use client"

import { useState } from "react"

import { Button } from "@/components/ui/button"
import { Campo } from "@/components/ui/campo"
import { Checkbox } from "@/components/ui/checkbox"
import { Input } from "@/components/ui/input"
import { useToast } from "@/components/ui/toast"
import type { Cliente } from "@/features/onboarding/grades"

import { CarregandoConfig, CartaoAjustes, ERRO_CAMPOS, ERRO_REDE } from "./followup-cartao"
import { useConfigFollowup, type ConfigFollowup } from "./use-config-followup"

const PRAZO = "A IA volta a atender depois de (minutos)"
const PRAZO_CALADO = "A IA retoma depois de (minutos)"

/** Cartão "Se o vendedor não responder": o prazo para a IA voltar a atender, com o próprio Salvar. */
export function RetornoIa({ config }: { config: ConfigFollowup }) {
  // Enquanto carrega (ou se falhar), o cartão do follow-up já mostra o estado.
  if (config.salvo === null) return null
  return (
    <CartaoAjustes titulo="Se o vendedor não responder" descricao="A IA volta a atender depois de um tempo.">
      <CorpoRetorno config={config} />
    </CartaoAjustes>
  )
}

/** Painel do ajuste (sem cartão nem título): prazo da volta da IA, opções e o Salvar. */
export function RetornoPainel({
  cliente,
  lojaId,
  onSalvo,
}: {
  cliente: Cliente
  lojaId: string
  onSalvo?: () => void
}) {
  const config = useConfigFollowup(cliente, lojaId)
  if (config.salvo === null) return <CarregandoConfig falha={config.falha} />
  return (
    <div className="flex flex-col gap-4">
      <CorpoRetorno config={config} onSalvo={onSalvo} />
    </div>
  )
}

function CorpoRetorno({ config, onSalvo }: { config: ConfigFollowup; onSalvo?: () => void }) {
  const toast = useToast()
  const { salvo, salvando, salvar } = config
  const [minutos, setMinutos] = useState(salvo!.retorno_ia_minutos)
  const [nunca, setNunca] = useState(salvo!.ia_nunca_volta)
  const [erro, setErro] = useState<string | undefined>()
  const [aposFala, setAposFala] = useState(salvo!.retorno_apos_fala_vendedor)
  const [calado, setCalado] = useState(salvo!.retorno_cliente_calado)
  const [minutosCalado, setMinutosCalado] = useState(salvo!.retorno_calado_minutos)
  const [erroCalado, setErroCalado] = useState<string | undefined>()
  const [gerais, setGerais] = useState<string[]>([])

  async function salvarRetorno() {
    setGerais([])
    const r = await salvar({
      retorno_ia_minutos: minutos,
      ia_nunca_volta: nunca,
      retorno_apos_fala_vendedor: aposFala,
      retorno_cliente_calado: calado,
      retorno_calado_minutos: minutosCalado,
    })
    if (r.ok) {
      setErro(undefined)
      setErroCalado(undefined)
      toast.sucesso("Retorno da IA: salvo.")
      onSalvo?.()
      return
    }
    if (r.rede) {
      toast.erro(ERRO_REDE)
      return
    }
    setErro(r.erros.retorno_ia_minutos)
    setErroCalado(r.erros.retorno_calado_minutos)
    setGerais(r.gerais)
    toast.erro(ERRO_CAMPOS)
  }

  return (
    <>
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
      <div className="flex flex-col gap-3 border-t border-border pt-4 sm:max-w-md">
        {nunca ? (
          <p className="text-sm text-muted-foreground">
            Com “nunca volta” marcada, as opções ficam inativas.
          </p>
        ) : null}
        <Checkbox
          rotulo="A IA volta mesmo que o vendedor já tenha falado"
          descricao="Cada mensagem sem resposta reabre o prazo."
          disabled={nunca}
          checked={aposFala}
          onCheckedChange={setAposFala}
        />
        <Checkbox
          rotulo="A IA retoma se o cliente ficou esperando calado"
          descricao="Passado o prazo, a IA avisa e segue o atendimento."
          disabled={nunca}
          checked={calado}
          onCheckedChange={(marcada) => {
            setCalado(marcada)
            setErroCalado(undefined)
          }}
        />
        <Campo
          label={PRAZO_CALADO}
          dica="Só retoma no horário da loja, uma vez por transferência."
          ajuda="De 5 a 120 minutos, contados da transferência, quando o vendedor não falou e o cliente não escreveu mais."
          erro={erroCalado}
        >
          {(p) => (
            <Input
              {...p}
              type="number"
              inputMode="numeric"
              min={5}
              max={120}
              disabled={nunca || !calado}
              value={minutosCalado}
              onChange={(e) => {
                setMinutosCalado(e.target.value)
                setErroCalado(undefined)
              }}
            />
          )}
        </Campo>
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
    </>
  )
}
