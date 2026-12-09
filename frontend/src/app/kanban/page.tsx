"use client"

import { useRouter } from "next/navigation"
import { useEffect } from "react"

/** O Kanban virou a visão Quadro de Conversas; o endereço antigo continua valendo. */
export default function Page() {
  const router = useRouter()

  useEffect(() => {
    router.replace("/conversas?visao=quadro")
  }, [router])

  return null
}
