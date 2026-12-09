"use client"

import { Hoje } from "@/features/hoje/hoje"
import { useSessao } from "@/lib/sessao"

export default function Page() {
  const { lojaId } = useSessao()
  return (
    <section>
      <Hoje lojaId={lojaId} />
    </section>
  )
}
