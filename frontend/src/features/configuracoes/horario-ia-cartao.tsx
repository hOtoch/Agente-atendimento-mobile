"use client"

import { useState } from "react"

import { Button } from "@/components/ui/button"
import { GrupoOpcoes } from "@/components/ui/grupo-opcoes"
import { Input } from "@/components/ui/input"
import { Switch } from "@/components/ui/switch"
import { useToast } from "@/components/ui/toast"
import type { Cliente } from "@/features/onboarding/grades"
import { usePodeAgir } from "@/lib/sessao"

import { CarregandoConfig, CartaoAjustes, ERRO_CAMPOS, ERRO_REDE } from "./followup-cartao"
import { DIAS_SEMANA, type DiaForm, type ErrosHorarioIa, type FormHorarioIa, type ModoHorarioIa } from "./horario-ia"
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
          <ul aria-label="Horário por dia" className="flex flex-col gap-3">
            {form.dias.map((dia, i) => (
              <LinhaDia
                key={i}
                indice={i}
                dia={dia}
                erros={erros.porDia[i]}
                somenteLeitura={!podeAgir}
                aoMudar={(parcial) => mudarDia(i, parcial)}
              />
            ))}
          </ul>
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

function LinhaDia({
  indice,
  dia,
  erros,
  somenteLeitura,
  aoMudar,
}: {
  indice: number
  dia: DiaForm
  erros?: { inicio?: string; fim?: string }
  somenteLeitura: boolean
  aoMudar: (parcial: Partial<DiaForm>) => void
}) {
  const nome = DIAS_SEMANA[indice]
  const erro = erros?.inicio ?? erros?.fim
  const erroId = `horario-ia-dia-${indice}-erro`
  return (
    <li data-testid={`dia-${indice}`} className="flex flex-col gap-1">
      <div className="flex flex-wrap items-center gap-3">
        <span className="w-32 text-sm font-medium text-foreground">{nome}</span>
        <span className="inline-flex w-24 items-center gap-2">
          <Switch
            aria-label={`${nome} aberto`}
            checked={dia.aberto}
            disabled={somenteLeitura}
            onCheckedChange={(aberto) => aoMudar({ aberto })}
          />
          <span className="text-sm text-foreground">{dia.aberto ? "Aberto" : "Fechado"}</span>
        </span>
        <Input
          type="time"
          aria-label={`${nome}: início`}
          aria-invalid={erros?.inicio ? true : undefined}
          aria-describedby={erro ? erroId : undefined}
          className="w-32"
          value={dia.inicio}
          disabled={!dia.aberto}
          readOnly={somenteLeitura}
          onChange={(e) => aoMudar({ inicio: e.target.value })}
        />
        <span aria-hidden className="text-sm text-muted-foreground">
          às
        </span>
        <Input
          type="time"
          aria-label={`${nome}: fim`}
          aria-invalid={erros?.fim ? true : undefined}
          aria-describedby={erro ? erroId : undefined}
          className="w-32"
          value={dia.fim}
          disabled={!dia.aberto}
          readOnly={somenteLeitura}
          onChange={(e) => aoMudar({ fim: e.target.value })}
        />
      </div>
      {erro ? (
        <p id={erroId} className="text-xs text-danger">
          {erro}
        </p>
      ) : null}
    </li>
  )
}
