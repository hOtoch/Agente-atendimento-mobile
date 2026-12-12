"use client"

import { useRouter } from "next/navigation"
import { useEffect } from "react"

import { useSessao } from "@/lib/sessao"

/** Entrada do painel (a raiz `/` agora é a landing pública): o admin abre a lista de lojas; o cliente que ainda não enviou o onboarding abre nele; os demais vão para o Hoje. */
export default function Home() {
  const router = useRouter()
  const { situacaoAgente, admin } = useSessao()

  useEffect(() => {
    if (admin) router.replace("/lojas")
    else router.replace(situacaoAgente === "aguardando_onboarding" ? "/onboarding" : "/hoje")
  }, [router, situacaoAgente, admin])

  return null
}
