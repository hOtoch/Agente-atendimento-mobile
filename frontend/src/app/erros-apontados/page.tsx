"use client"

import { ErrosApontados } from "@/features/apontamentos/erros-apontados"
import { useSessao } from "@/lib/sessao"

export default function Page() {
  const { lojaId } = useSessao()
  return (
    <section>
      <ErrosApontados lojaId={lojaId} />
    </section>
  )
}
