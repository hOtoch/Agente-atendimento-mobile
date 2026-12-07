"use client"

import { Eye } from "lucide-react"
import { useRouter } from "next/navigation"

import { Button } from "@/components/ui/button"
import { useSessao } from "@/lib/sessao"

/**
 * Faixa no topo do painel enquanto o admin olha uma loja: lembra de quem são os dados e que ele só consulta
 * (conversas, kanban e WhatsApp ficam sem ação). "Sair da loja" volta para a lista de lojas.
 */
export function FaixaAdmin() {
  const { admin, lojaId, lojaNome, escolherLoja } = useSessao()
  const router = useRouter()
  if (!admin || !lojaId) return null

  function sairDaLoja() {
    escolherLoja(null)
    router.push("/lojas")
  }

  return (
    <div
      role="status"
      className="mb-4 flex flex-wrap items-center gap-x-4 gap-y-2 rounded-lg border border-border bg-card p-3 text-sm"
    >
      <Eye aria-hidden className="size-4 shrink-0 text-muted-foreground" />
      <p className="flex-1 basis-60 text-foreground">
        Vendo como admin: <strong className="font-semibold">{lojaNome}</strong>
      </p>
      <Button variant="outline" size="sm" onClick={sairDaLoja}>
        Sair da loja
      </Button>
    </div>
  )
}
