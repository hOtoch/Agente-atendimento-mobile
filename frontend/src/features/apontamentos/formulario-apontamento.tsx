"use client"

import { useState, type FormEvent } from "react"

import { Button } from "@/components/ui/button"
import { Campo } from "@/components/ui/campo"
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { Textarea } from "@/components/ui/textarea"
import { useToast } from "@/components/ui/toast"

import { LIMITE_CORRECAO, LIMITE_MOTIVO, type ResultadoAcao } from "./tipos"

type Valores = { correcao: string; motivo: string }

type Props = {
  aberto: boolean
  onFechar: () => void
  /** O que a IA disse (some quando a mensagem não tem texto, como um áudio). */
  textoOriginal?: string | null
  /** Preenchido ao editar um apontamento pendente. */
  inicial?: { correcao: string; motivo: string | null }
  titulo?: string
  rotuloEnviar?: string
  onEnviar: (correcao: string, motivo: string | null) => Promise<ResultadoAcao>
}

function Formulario({
  onFechar,
  textoOriginal,
  inicial,
  titulo = "Apontar erro",
  rotuloEnviar = "Enviar",
  onEnviar,
}: Omit<Props, "aberto">) {
  const toast = useToast()
  const [valores, setValores] = useState<Valores>({ correcao: inicial?.correcao ?? "", motivo: inicial?.motivo ?? "" })
  const [erros, setErros] = useState<{ correcao?: string; motivo?: string }>({})
  const [enviando, setEnviando] = useState(false)

  async function enviar(e: FormEvent) {
    e.preventDefault()
    if (enviando) return
    const correcao = valores.correcao.trim()
    if (!correcao) {
      setErros({ correcao: "Escreva a resposta certa" })
      return
    }
    setErros({})
    setEnviando(true)
    try {
      const motivo = valores.motivo.trim()
      const resultado = await onEnviar(correcao, motivo || null)
      if (resultado.ok) {
        toast.sucesso(inicial ? "Apontamento atualizado." : "Erro apontado. A equipe vai analisar.")
        onFechar()
      } else if (resultado.campos.correcao || resultado.campos.motivo) {
        setErros(resultado.campos)
      } else if (resultado.travado) {
        toast.aviso("A equipe já decidiu este apontamento.")
        onFechar()
      } else {
        toast.erro(resultado.mensagem)
      }
    } finally {
      setEnviando(false)
    }
  }

  return (
    <form onSubmit={(e) => void enviar(e)} className="flex flex-col gap-4" noValidate>
      <DialogHeader>
        <DialogTitle>{titulo}</DialogTitle>
        <DialogDescription>Escreva como a IA deveria ter respondido.</DialogDescription>
      </DialogHeader>
      {textoOriginal ? (
        <blockquote className="max-h-32 overflow-y-auto rounded-md border-l-2 border-ia bg-muted px-3 py-2 text-sm break-words whitespace-pre-wrap text-foreground">
          {textoOriginal}
        </blockquote>
      ) : null}
      <Campo label="Resposta certa" erro={erros.correcao} dica={`${valores.correcao.length}/${LIMITE_CORRECAO}`}>
        {(controle) => (
          <Textarea
            {...controle}
            rows={3}
            maxLength={LIMITE_CORRECAO}
            value={valores.correcao}
            onChange={(e) => setValores((v) => ({ ...v, correcao: e.target.value }))}
          />
        )}
      </Campo>
      <Campo label="Por que está errada? (opcional)" erro={erros.motivo} dica={`${valores.motivo.length}/${LIMITE_MOTIVO}`}>
        {(controle) => (
          <Textarea
            {...controle}
            rows={2}
            maxLength={LIMITE_MOTIVO}
            value={valores.motivo}
            onChange={(e) => setValores((v) => ({ ...v, motivo: e.target.value }))}
          />
        )}
      </Campo>
      <DialogFooter>
        <Button type="button" variant="outline" onClick={onFechar}>
          Cancelar
        </Button>
        <Button type="submit" disabled={enviando}>
          {rotuloEnviar}
        </Button>
      </DialogFooter>
    </form>
  )
}

/** Janela para apontar (ou editar) o erro de uma mensagem da IA: resposta certa obrigatória, motivo opcional. */
export function FormularioApontamento({ aberto, onFechar, ...resto }: Props) {
  return (
    <Dialog open={aberto} onOpenChange={(a) => !a && onFechar()}>
      <DialogContent>
        <Formulario onFechar={onFechar} {...resto} />
      </DialogContent>
    </Dialog>
  )
}
