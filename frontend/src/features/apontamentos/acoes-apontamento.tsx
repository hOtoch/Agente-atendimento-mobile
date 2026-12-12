"use client"

import { Pencil, Trash2 } from "lucide-react"
import { useState } from "react"

import { Button } from "@/components/ui/button"
import { useToast } from "@/components/ui/toast"

import { FormularioApontamento } from "./formulario-apontamento"
import type { Apontamento, ResultadoAcao } from "./tipos"

type Props = {
  apontamento: Apontamento
  /** O que a IA disse na mensagem (mostrado na janela de edição). */
  textoOriginal?: string | null
  onEditar: (id: string, correcao: string, motivo: string | null) => Promise<ResultadoAcao>
  onRetirar: (id: string) => Promise<ResultadoAcao>
}

/** Editar e Retirar de um apontamento pendente (depois da decisão da equipe, nada disso existe). */
export function AcoesApontamento({ apontamento, textoOriginal, onEditar, onRetirar }: Props) {
  const toast = useToast()
  const [editando, setEditando] = useState(false)
  const [retirando, setRetirando] = useState(false)

  async function retirar() {
    setRetirando(true)
    try {
      const r = await onRetirar(apontamento.id)
      if (r.ok) toast.sucesso("Apontamento retirado.")
      else if (r.travado) toast.aviso("A equipe já decidiu este apontamento.")
      else toast.erro(r.mensagem)
    } finally {
      setRetirando(false)
    }
  }

  return (
    <div className="flex items-center gap-1">
      <Button size="xs" variant="ghost" aria-label="Editar apontamento" onClick={() => setEditando(true)}>
        <Pencil aria-hidden data-icon="inline-start" />
        Editar
      </Button>
      <Button size="xs" variant="ghost" aria-label="Retirar apontamento" disabled={retirando} onClick={() => void retirar()}>
        <Trash2 aria-hidden data-icon="inline-start" />
        Retirar
      </Button>
      <FormularioApontamento
        aberto={editando}
        onFechar={() => setEditando(false)}
        textoOriginal={textoOriginal ?? apontamento.texto_original}
        inicial={{ correcao: apontamento.correcao, motivo: apontamento.motivo }}
        titulo="Editar apontamento"
        rotuloEnviar="Salvar"
        onEnviar={(correcao, motivo) => onEditar(apontamento.id, correcao, motivo)}
      />
    </div>
  )
}
