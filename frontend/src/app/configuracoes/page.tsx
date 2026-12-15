"use client"

import { Suspense } from "react"

import { Configuracoes } from "@/features/configuracoes/configuracoes"
import { useSessao } from "@/lib/sessao"

export default function Page() {
  const { lojaId } = useSessao()
  return (
    <section>
      <Suspense fallback={null}>
        <Configuracoes lojaId={lojaId} />
      </Suspense>
    </section>
  )
}
