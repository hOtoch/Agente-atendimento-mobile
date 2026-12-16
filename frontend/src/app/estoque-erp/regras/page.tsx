"use client"

import { RegrasEstoqueErp } from "@/features/estoque-erp/regras"
import { api } from "@/lib/api"
import { useSessao } from "@/lib/sessao"

export default function Page() {
  const { lojaId } = useSessao()
  return (
    <section>
      <RegrasEstoqueErp cliente={api} lojaId={lojaId} />
    </section>
  )
}
