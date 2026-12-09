"use client"

import { Suspense } from "react"

import { PageHeader } from "@/components/ui/page-header"
import { Conversas } from "@/features/conversas/conversas"
import { useSessao } from "@/lib/sessao"

export default function Page() {
  const { lojaId } = useSessao()
  return (
    <section>
      <PageHeader title="Conversas" description="Seus clientes no funil, em tempo real." />
      <Suspense fallback={null}>
        <Conversas lojaId={lojaId} />
      </Suspense>
    </section>
  )
}
