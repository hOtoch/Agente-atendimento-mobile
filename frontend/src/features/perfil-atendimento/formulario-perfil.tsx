"use client"

import { useState } from "react"

import { Button } from "@/components/ui/button"

import {
  SEM_ERROS,
  enviarVersao,
  formDe,
  temErros,
  validar,
  type CampoPerfil,
  type ErrosPerfil,
  type FormPerfil,
} from "./formulario"
import { QuestionarioAtendimento } from "./questionario"
import type { Cliente, EnvioPerfil, RespostasAtendimento } from "./tipos"

/**
 * Questionário + envio: cria uma versão do perfil, que nasce em teste (o teste automático roda
 * sozinho). `inicial` preenche o questionário ao refazer.
 */
export function FormularioPerfil({
  cliente,
  lojaId,
  inicial,
  aoEnviado,
  aoCancelar,
}: {
  cliente: Cliente
  lojaId: string
  inicial?: RespostasAtendimento | null
  aoEnviado: (envio: EnvioPerfil) => void
  aoCancelar?: () => void
}) {
  const [form, setForm] = useState<FormPerfil>(() => formDe(inicial))
  const [erros, setErros] = useState<ErrosPerfil>(SEM_ERROS)
  const [enviando, setEnviando] = useState(false)

  function mudarForm(proximo: FormPerfil) {
    setForm(proximo)
    setErros((atual) => {
      const campos = { ...atual.campos }
      for (const k of Object.keys(campos) as CampoPerfil[]) {
        if (proximo[k] !== form[k]) delete campos[k]
      }
      return { ...atual, campos }
    })
  }

  async function enviar() {
    const locais = validar(form)
    if (temErros(locais)) {
      setErros(locais)
      return
    }
    setErros(SEM_ERROS)
    setEnviando(true)
    const r = await enviarVersao(cliente, lojaId, form)
    setEnviando(false)
    if (r.ok) aoEnviado(r.envio)
    else setErros(r.erros)
  }

  return (
    <div className="flex flex-col gap-4">
      <QuestionarioAtendimento
        valor={form}
        onChange={mudarForm}
        erros={erros.campos}
        desabilitado={enviando}
      />

      {erros.gerais.length > 0 ? (
        <div role="alert" className="flex flex-col gap-1 text-sm text-danger">
          {erros.gerais.map((m) => (
            <p key={m}>{m}</p>
          ))}
        </div>
      ) : null}

      <div className="flex flex-wrap gap-2">
        <Button type="button" disabled={enviando} onClick={() => void enviar()}>
          {enviando ? "Enviando..." : "Enviar para revisão"}
        </Button>
        {aoCancelar ? (
          <Button type="button" variant="outline" disabled={enviando} onClick={aoCancelar}>
            Cancelar
          </Button>
        ) : null}
      </div>
    </div>
  )
}
