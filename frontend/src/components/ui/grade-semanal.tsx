"use client"

import { Input } from "@/components/ui/input"
import { Switch } from "@/components/ui/switch"

/** Posição 0 = segunda, como `date.weekday()` no backend. */
export const NOMES_DIAS = [
  "Segunda-feira",
  "Terça-feira",
  "Quarta-feira",
  "Quinta-feira",
  "Sexta-feira",
  "Sábado",
  "Domingo",
] as const

/** Um dia da grade: aberto ou fechado e, aberto, o horário "HH:MM". */
export type DiaGrade = { aberto: boolean; inicio: string; fim: string }

/** Erros por dia (a chave é o índice do dia). */
export type ErrosGrade = Record<number, { inicio?: string; fim?: string }>

type Props = {
  /** Nome acessível da lista dos 7 dias. */
  rotulo: string
  dias: DiaGrade[]
  aoMudarDia: (indice: number, parcial: Partial<DiaGrade>) => void
  erros?: ErrosGrade
  somenteLeitura?: boolean
  /** Prefixo do id do erro de cada dia (`<prefixo>-dia-<i>-erro`); útil quando há mais de uma grade na tela. */
  prefixo?: string
  /** Prefixo do `data-testid` de cada dia (`<prefixo>-<i>`). */
  prefixoTestId?: string
}

/**
 * Grade semanal: os 7 dias, cada um com o interruptor aberto/fechado e os horários de início e fim.
 * Controlada: quem usa guarda o estado e aplica o `aoMudarDia`. Usada no Horário da IA e no Horário da loja.
 */
export function GradeSemanal({
  rotulo,
  dias,
  aoMudarDia,
  erros = {},
  somenteLeitura = false,
  prefixo = "grade",
  prefixoTestId = "dia",
}: Props) {
  return (
    <ul aria-label={rotulo} className="flex flex-col gap-3">
      {dias.map((dia, i) => (
        <LinhaDia
          key={i}
          indice={i}
          dia={dia}
          erros={erros[i]}
          somenteLeitura={somenteLeitura}
          prefixo={prefixo}
          prefixoTestId={prefixoTestId}
          aoMudar={(parcial) => aoMudarDia(i, parcial)}
        />
      ))}
    </ul>
  )
}

function LinhaDia({
  indice,
  dia,
  erros,
  somenteLeitura,
  prefixo,
  prefixoTestId,
  aoMudar,
}: {
  indice: number
  dia: DiaGrade
  erros?: { inicio?: string; fim?: string }
  somenteLeitura: boolean
  prefixo: string
  prefixoTestId: string
  aoMudar: (parcial: Partial<DiaGrade>) => void
}) {
  const nome = NOMES_DIAS[indice]
  const erro = erros?.inicio ?? erros?.fim
  const erroId = `${prefixo}-dia-${indice}-erro`
  return (
    <li data-testid={`${prefixoTestId}-${indice}`} className="flex flex-col gap-1">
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
