"use client"

import { Lock } from "lucide-react"

import { EmptyState } from "@/components/ui/empty-state"
import { PageHeader } from "@/components/ui/page-header"
import { useSessao } from "@/lib/sessao"

import { Apontamentos } from "./apontamentos"

/**
 * Página `/apontamentos`: só o login de admin vê a fila. A API do admin nem é chamada para os outros
 * (ela responderia 403, que o cliente trata como sessão inválida); o controle real é o 403 do servidor.
 */
export function PaginaApontamentos() {
  const { admin } = useSessao()
  if (!admin) {
    return (
      <div className="flex flex-col gap-6">
        <PageHeader title="Erros apontados" />
        <EmptyState
          icon={Lock}
          title="Acesso só para o admin"
          description="Os erros da sua loja ficam no menu Erros apontados."
        />
      </div>
    )
  }
  return <Apontamentos />
}
