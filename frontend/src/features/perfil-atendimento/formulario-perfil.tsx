"use client"

import { useState } from "react"

import { Button } from "@/components/ui/button"
import { Checkbox } from "@/components/ui/checkbox"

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
import type { Cliente, EstadoPerfil, RespostasAtendimento } from "./tipos"

const ID_ERRO_ACEITE = "erro-aceite-perfil"

/**
 * Questionário + aceite + envio: cria uma versão do perfil que vale na hora. O envio só funciona com
 * o aceite marcado (`textoAceite` vem da API). `inicial` preenche o questionário ao refazer.
 */
export function FormularioPerfil({
  cliente,
  lojaId,
  textoAceite,
  inicial,
  aoEnviado,
  aoCancelar,
}: {
  cliente: Cliente
  lojaId: string
  textoAceite: string
  inicial?: RespostasAtendimento | null
  aoEnviado: (estado: EstadoPerfil) => void
  aoCancelar?: () => void
}) {
  const [form, setForm] = useState<FormPerfil>(() => formDe(inicial))
  const [erros, setErros] = useState<ErrosPerfil>(SEM_ERROS)
  const [aceite, setAceite] = useState(false)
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

  function mudarAceite(marcado: boolean) {
    setAceite(marcado)
    setErros((atual) => ({ ...atual, aceite: undefined }))
  }

  async function enviar() {
    if (!aceite) return
    const locais = validar(form)
    if (temErros(locais)) {
      setErros(locais)
      return
    }
    setErros(SEM_ERROS)
    setEnviando(true)
    const r = await enviarVersao(cliente, lojaId, form, aceite)
    setEnviando(false)
    if (r.ok) aoEnviado(r.estado)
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

      <div className="flex flex-col gap-1">
        <Checkbox
          checked={aceite}
          onCheckedChange={mudarAceite}
          rotulo={textoAceite}
          disabled={enviando}
          aria-invalid={erros.aceite ? true : undefined}
          aria-describedby={erros.aceite ? ID_ERRO_ACEITE : undefined}
        />
        {erros.aceite ? (
          <p id={ID_ERRO_ACEITE} className="text-sm text-danger">
            {erros.aceite}
          </p>
        ) : null}
      </div>

      <div className="flex flex-wrap gap-2">
        <Button type="button" disabled={enviando || !aceite} onClick={() => void enviar()}>
          {enviando ? "Enviando..." : "Enviar"}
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
