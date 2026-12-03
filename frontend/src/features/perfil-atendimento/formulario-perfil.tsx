"use client"

import { useState } from "react"

import { Button } from "@/components/ui/button"
import { CartaoPergunta } from "@/components/ui/cartao-pergunta"

import { EnvioConversas } from "./envio-conversas"
import {
  SEM_ERROS,
  enviarVersao,
  formDe,
  temErros,
  validar,
  type ConversaEscolhida,
  type ErrosPerfil,
  type FormPerfil,
} from "./formulario"
import { QuestionarioAtendimento } from "./questionario"
import type { Cliente, EnvioPerfil, RespostasAtendimento } from "./tipos"

/**
 * Questionário + conversas + envio: cria uma versão do perfil (vai para a revisão da equipe).
 * `inicial` preenche o questionário ao refazer; os arquivos nunca ficam guardados, então as
 * conversas precisam ser escolhidas de novo.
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
  const [conversas, setConversas] = useState<ConversaEscolhida[]>([])
  const [consentimento, setConsentimento] = useState(false)
  const [erros, setErros] = useState<ErrosPerfil>(SEM_ERROS)
  const [enviando, setEnviando] = useState(false)

  function mudarForm(proximo: FormPerfil) {
    setForm(proximo)
    setErros((atual) => {
      const campos = { ...atual.campos }
      for (const k of Object.keys(campos) as (keyof FormPerfil)[]) {
        if (proximo[k] !== form[k]) delete campos[k]
      }
      return { ...atual, campos }
    })
  }

  function mudarConversas(proximas: ConversaEscolhida[]) {
    setConversas(proximas)
    setErros((atual) => ({ ...atual, conversas: undefined, porConversa: {}, gerais: [] }))
  }

  async function enviar() {
    const locais = validar(form, conversas, consentimento)
    if (temErros(locais)) {
      setErros(locais)
      return
    }
    setErros(SEM_ERROS)
    setEnviando(true)
    const r = await enviarVersao(cliente, lojaId, form, conversas, consentimento)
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

      <CartaoPergunta
        titulo="Conversas de vendas da sua loja"
        dica="Opcional: a IA aprende o jeito da sua equipe com até 5 conversas exportadas do WhatsApp."
      >
        <EnvioConversas
          conversas={conversas}
          onChange={mudarConversas}
          consentimento={consentimento}
          onConsentimentoChange={(v) => {
            setConsentimento(v)
            setErros((atual) => ({ ...atual, consentimento: undefined }))
          }}
          erros={erros}
          desabilitado={enviando}
        />
      </CartaoPergunta>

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
