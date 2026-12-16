"use client"

import { Pendentes } from "@/features/estoque-erp/pendentes"
import { useSessao } from "@/lib/sessao"

export default function Page() {
  const { lojaId } = useSessao()
  return <Pendentes lojaId={lojaId} />
}
