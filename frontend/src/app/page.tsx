"use client"

import { useRouter } from "next/navigation"
import { useEffect } from "react"

import { useSessao } from "@/lib/sessao"

/** Raiz: cliente que ainda não enviou o onboarding abre nele; os demais vão para o kanban. */
export default function Home() {
  const router = useRouter()
  const { situacaoAgente } = useSessao()

  useEffect(() => {
    router.replace(situacaoAgente === "aguardando_onboarding" ? "/onboarding" : "/kanban")
  }, [router, situacaoAgente])

  return null
}
