"use client"

import { Lock } from "lucide-react"

import { EmptyState } from "@/components/ui/empty-state"
import { PageHeader } from "@/components/ui/page-header"
import { useSessao } from "@/lib/sessao"

import { Qualidade } from "./qualidade"

/**
 * Página `/qualidade`: só o login de admin vê a tela. A API do admin nem é chamada para os outros
 * (ela responderia 403, que o cliente trata como sessão inválida); o controle real é o 403 do servidor.
 */
export function PaginaQualidade() {
  const { admin } = useSessao()
  if (!admin) {
    return (
      <div className="flex flex-col gap-6">
        <PageHeader title="Qualidade da IA" />
        <EmptyState
          icon={Lock}
          title="Acesso só para o admin"
          description="Esta tela é do admin da plataforma. O desempenho da IA na sua loja está em Desempenho."
        />
      </div>
    )
  }
  return <Qualidade />
}
