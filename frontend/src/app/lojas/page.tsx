import { Suspense } from "react"

import { PaginaLojas } from "@/features/lojas/pagina"

export default function Page() {
  return (
    <section>
      <Suspense fallback={null}>
        <PaginaLojas />
      </Suspense>
    </section>
  )
}
