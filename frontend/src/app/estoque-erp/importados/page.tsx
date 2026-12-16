"use client"

import { Importados } from "@/features/estoque-erp/importados"
import { useSessao } from "@/lib/sessao"

export default function Page() {
  const { lojaId } = useSessao()
  return (
    <section>
      <Importados lojaId={lojaId} />
    </section>
  )
}
