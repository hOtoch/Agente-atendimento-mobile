"use client"

import { useState } from "react"

import { Button } from "@/components/ui/button"
import { Campo } from "@/components/ui/campo"
import { GradeSemanal, type DiaGrade } from "@/components/ui/grade-semanal"
import { Input } from "@/components/ui/input"
import { useToast } from "@/components/ui/toast"
import type { Cliente } from "@/features/onboarding/grades"
import { usePodeAgir } from "@/lib/sessao"

import { CarregandoConfig, ERRO_CAMPOS, ERRO_REDE } from "./followup-cartao"
import { semErros, type ErrosHorarioLoja, type FormHorarioLoja } from "./horario-loja"
import { useConfigHorarioLoja, type ConfigHorarioLoja } from "./use-config-horario-loja"

/** Explicação do "?" do painel. */
export const AJUDA_HORARIO_LOJA =
  "A IA usa este horário para informar o cliente e saber se a loja está aberta. O Desempenho também."

/** O aviso quando o texto antigo do horário não pôde ser convertido na grade. */
export function avisoTextoAntigo(texto: string): string {
  return `Não conseguimos ler o horário antigo ("${texto}"). Preencha a grade para a IA e o Desempenho usarem o horário certo.`
}

/**
 * Grade do horário da loja e a observação, controladas por quem usa (o painel de Ajustes e o passo do
 * perfil no Onboarding). Os erros chegam prontos; o que o usuário mexe limpa o erro do campo (em `aoMudar`).
 */
export function CamposHorarioLoja({
  form,
  erros,
  gerais = [],
  textoAntigo,
  somenteLeitura,
  aoMudarDia,
  aoMudarObservacao,
}: {
  form: FormHorarioLoja
  erros: ErrosHorarioLoja
  gerais?: string[]
  textoAntigo: string | null
  somenteLeitura: boolean
  aoMudarDia: (indice: number, parcial: Partial<DiaGrade>) => void
  aoMudarObservacao: (texto: string) => void
}) {
  return (
    <div className="flex flex-col gap-4">
      {textoAntigo ? (
        <p role="status" className="rounded-lg border border-border bg-muted p-3 text-sm text-foreground">
          {avisoTextoAntigo(textoAntigo)}
        </p>
      ) : null}
      <div className="flex flex-col gap-1">
        <GradeSemanal
          rotulo="Horário de funcionamento por dia"
          dias={form.dias}
          erros={erros.porDia}
          somenteLeitura={somenteLeitura}
          prefixo="horario-loja"
          aoMudarDia={aoMudarDia}
        />
        {erros.dias ? (
          <p role="alert" className="text-sm text-danger">
            {erros.dias}
          </p>
        ) : null}
      </div>
      <Campo label="Observação" dica="Ex.: Feriados: fechado." erro={erros.observacao}>
        {(p) => (
          <Input
            {...p}
            value={form.observacao}
            readOnly={somenteLeitura}
            onChange={(e) => aoMudarObservacao(e.target.value)}
          />
        )}
      </Campo>
      {gerais.length > 0 ? (
        <div role="alert" className="flex flex-col gap-1 text-sm text-danger">
          {gerais.map((g, i) => (
            <p key={i}>{g}</p>
          ))}
        </div>
      ) : null}
    </div>
  )
}

/** Atualiza um dia da grade e tira o erro dele. */
export function mudarDiaForm(form: FormHorarioLoja, i: number, parcial: Partial<DiaGrade>): FormHorarioLoja {
  return { ...form, dias: form.dias.map((d, j) => (j === i ? { ...d, ...parcial } : d)) }
}

/** Tira do conjunto de erros o do dia `i` (o usuário mexeu nele) e o da grade inteira. */
export function limparErroDia(erros: ErrosHorarioLoja, i: number): ErrosHorarioLoja {
  const porDia = { ...erros.porDia }
  delete porDia[i]
  return { ...erros, porDia, dias: undefined }
}

export function HorarioLojaPainel({
  cliente,
  lojaId,
  onSalvo,
}: {
  cliente: Cliente
  lojaId: string
  onSalvo?: () => void
}) {
  const config = useConfigHorarioLoja(cliente, lojaId)
  if (config.salvo === null) return <CarregandoConfig falha={config.falha} />
  return (
    <div className="flex flex-col gap-4">
      <HorarioLojaPronto config={config} onSalvo={onSalvo} />
    </div>
  )
}

function HorarioLojaPronto({ config, onSalvo }: { config: ConfigHorarioLoja; onSalvo?: () => void }) {
  const toast = useToast()
  const podeAgir = usePodeAgir()
  const { salvo, textoAntigo, salvando, salvar } = config
  const [form, setForm] = useState<FormHorarioLoja>(salvo!)
  const [erros, setErros] = useState<ErrosHorarioLoja>(semErros())
  const [gerais, setGerais] = useState<string[]>([])

  async function aoSalvar() {
    setGerais([])
    const r = await salvar(form)
    if (r.ok) {
      setErros(semErros())
      toast.sucesso("Horário da loja: salvo.")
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
      <CamposHorarioLoja
        form={form}
        erros={erros}
        gerais={gerais}
        textoAntigo={textoAntigo}
        somenteLeitura={!podeAgir}
        aoMudarDia={(i, parcial) => {
          setForm((atual) => mudarDiaForm(atual, i, parcial))
          setErros((atual) => limparErroDia(atual, i))
        }}
        aoMudarObservacao={(observacao) => {
          setForm((atual) => ({ ...atual, observacao }))
          setErros((atual) => ({ ...atual, observacao: undefined }))
        }}
      />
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
