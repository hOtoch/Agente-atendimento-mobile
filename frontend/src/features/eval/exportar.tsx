"use client"

import { Download } from "lucide-react"
import { useState } from "react"

import { Button } from "@/components/ui/button"
import { toast } from "@/components/ui/toast"

import { baixarCuradoria } from "./use-eval"

/** Baixa o arquivo com as decisões, as rubricas reescritas e as discordâncias. */
export function BotaoExportar() {
  const [baixando, setBaixando] = useState(false)
  async function exportar() {
    setBaixando(true)
    const ok = await baixarCuradoria()
    setBaixando(false)
    if (!ok) toast.erro("Não foi possível exportar a curadoria", { descricao: "Tente de novo." })
  }
  return (
    <Button variant="outline" disabled={baixando} onClick={() => void exportar()}>
      <Download aria-hidden="true" data-icon="inline-start" />
      Exportar curadoria
    </Button>
  )
}
