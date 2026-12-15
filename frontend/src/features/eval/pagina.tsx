"use client"

import { Lock } from "lucide-react"
import { useState } from "react"

import { EmptyState } from "@/components/ui/empty-state"
import { PageHeader } from "@/components/ui/page-header"
import { useSessao } from "@/lib/sessao"

import { Caso } from "./caso"
import { Rodada } from "./rodada"
import { Rodadas } from "./rodadas"

function Tela() {
  const [rodadaId, setRodadaId] = useState<string | null>(null)
  const [itemId, setItemId] = useState<string | null>(null)
  return (
    <div className="flex flex-col gap-6">
      <PageHeader title="Eval da IA" description="Revise as respostas da IA e a nota do juiz." />
      {rodadaId === null ? (
        <Rodadas aoAbrir={setRodadaId} />
      ) : itemId === null ? (
        <Rodada rodadaId={rodadaId} aoAbrirCaso={setItemId} aoVoltar={() => setRodadaId(null)} />
      ) : (
        <Caso rodadaId={rodadaId} itemId={itemId} aoVoltar={() => setItemId(null)} />
      )}
    </div>
  )
}

/**
 * Página `/eval`: só o login de admin vê a tela. A API do admin nem é chamada para os outros
 * (o controle real é o 403 do servidor).
 */
export function PaginaEval() {
  const { admin } = useSessao()
  if (!admin) {
    return (
      <div className="flex flex-col gap-6">
        <PageHeader title="Eval da IA" />
        <EmptyState icon={Lock} title="Acesso só para o admin" description="O desempenho da sua loja está em Desempenho." />
      </div>
    )
  }
  return <Tela />
}
