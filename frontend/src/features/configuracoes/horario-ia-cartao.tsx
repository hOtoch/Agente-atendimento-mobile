"use client"

import { useState } from "react"

import { Button } from "@/components/ui/button"
import { GradeSemanal } from "@/components/ui/grade-semanal"
import { GrupoOpcoes } from "@/components/ui/grupo-opcoes"
import { useToast } from "@/components/ui/toast"
import type { Cliente } from "@/features/onboarding/grades"
import { usePodeAgir } from "@/lib/sessao"

import { CarregandoConfig, CartaoAjustes, ERRO_CAMPOS, ERRO_REDE } from "./followup-cartao"
import { type DiaForm, type ErrosHorarioIa, type FormHorarioIa, type ModoHorarioIa } from "./horario-ia"
import { useConfigHorarioIa, type ConfigHorarioIa } from "./use-config-horario-ia"

const TITULO = "Horário da IA"
const LINHA = "Escolha quando a IA atende."
/** Explicação do "?" (o título do painel a mostra ao lado do nome). */
export const AJUDA_HORARIO_IA =
  "Fora deste horário a IA não responde; o vendedor é avisado e a IA retoma ao abrir."
const OPCOES = [
  { valor: "24h", rotulo: "IA atende 24h" },
  { valor: "proprio", rotulo: "Horário próprio" },
]

type Props = { cliente: Cliente; lojaId: string; onSalvo?: () => void }

/** Cartão "Horário da IA" em Ajustes: 24h (padrão) ou uma faixa por dia da semana. */
export function HorarioIa({ cliente, lojaId }: Props) {
  const config = useConfigHorarioIa(cliente, lojaId)
  return (
    <CartaoAjustes titulo={TITULO} descricao={LINHA} ajuda={AJUDA_HORARIO_IA}>
      {config.salvo === null ? <CarregandoConfig falha={config.falha} /> : <HorarioIaPronto config={config} />}
    </CartaoAjustes>
  )
}

/** Painel do ajuste (sem cartão nem título): a escolha 24h/próprio e a grade por dia. */
export function HorarioIaPainel({ cliente, lojaId, onSalvo }: Props) {
  const config = useConfigHorarioIa(cliente, lojaId)
  if (config.salvo === null) return <CarregandoConfig falha={config.falha} />
  return (
    <div className="flex flex-col gap-4">
      <HorarioIaPronto config={config} onSalvo={onSalvo} />
    </div>
  )
}

function HorarioIaPronto({ config, onSalvo }: { config: ConfigHorarioIa; onSalvo?: () => void }) {
  const toast = useToast()
  const podeAgir = usePodeAgir()
  const { salvo, salvando, salvar } = config
  const [form, setForm] = useState<FormHorarioIa>(salvo!)
  const [erros, setErros] = useState<ErrosHorarioIa>({ porDia: {} })
  const [gerais, setGerais] = useState<string[]>([])

  function mudarModo(modo: string) {
    setForm((atual) => ({ ...atual, modo: modo as ModoHorarioIa }))
    setErros({ porDia: {} })
    setGerais([])
  }

  function mudarDia(i: number, parcial: Partial<DiaForm>) {
    setForm((atual) => ({ ...atual, dias: atual.dias.map((d, j) => (j === i ? { ...d, ...parcial } : d)) }))
    setErros((atual) => {
      const porDia = { ...atual.porDia }
      delete porDia[i]
      return { porDia }
    })
  }

  async function aoSalvar() {
    setGerais([])
    const r = await salvar(form)
    if (r.ok) {
      setErros({ porDia: {} })
      toast.sucesso("Horário da IA: salvo.")
      onSalvo?.()
      return
    }
    if (r.rede) {
      toast.erro(ERRO_REDE)
      return
    }
    setErros(r.erros)
    setGerais(r.gerais)
    toast.erro(ERRO_CAMPOS)
  }

  return (
    <>
      <GrupoOpcoes
        modo="unica"
        rotulo="Quando a IA atende"
        opcoes={OPCOES}
        valor={form.modo}
        onChange={mudarModo}
        somenteLeitura={!podeAgir}
      />
      {form.modo === "proprio" ? (
        <div className="flex flex-col gap-1">
          <GradeSemanal
            rotulo="Horário por dia"
            dias={form.dias}
            erros={erros.porDia}
            somenteLeitura={!podeAgir}
            prefixo="horario-ia"
            aoMudarDia={mudarDia}
          />
          {erros.dias ? (
            <p role="alert" className="text-sm text-danger">
              {erros.dias}
            </p>
          ) : null}
        </div>
      ) : null}
      {gerais.length > 0 ? (
        <div role="alert" className="flex flex-col gap-1 text-sm text-danger">
          {gerais.map((g, i) => (
            <p key={i}>{g}</p>
          ))}
        </div>
      ) : null}
      {podeAgir ? (
        <div>
          <Button onClick={() => void aoSalvar()} disabled={salvando}>
            {salvando ? "Salvando…" : "Salvar horário"}
          </Button>
        </div>
      ) : null}
    </>
  )
}
