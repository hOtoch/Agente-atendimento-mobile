"use client"

import Link from "next/link"
import { usePathname } from "next/navigation"
import { TriangleAlert } from "lucide-react"
import { useEffect, useState } from "react"

import { buttonVariants } from "@/components/ui/button"
import { Progresso } from "@/components/ui/progresso"
import { api } from "@/lib/api"
import { useSessao } from "@/lib/sessao"

type Cliente = Pick<typeof api, "GET">

const TEXTOS = {
  aguardando_onboarding: "Complete o onboarding da sua loja",
  aguardando_liberacao: "Aguardando liberação: a IA começa a atender depois da reunião com a nossa equipe",
  suspenso: "O atendimento da IA está pausado. Fale com a equipe EquAItor",
} as const

/**
 * Faixa no topo do painel com a situação da IA da loja: onboarding pendente (com progresso e atalho),
 * aguardando liberação ou suspensa. Loja liberada não mostra nada. Cor de estado (`warning`), nunca a da IA.
 */
export function AvisoSituacao({ cliente = api }: { cliente?: Cliente }) {
  const { situacaoAgente, admin } = useSessao()
  // o aviso é para o lojista agir; o admin cuida da liberação na tela Lojas
  if (admin) return null
  if (situacaoAgente !== "aguardando_onboarding" && situacaoAgente !== "aguardando_liberacao" && situacaoAgente !== "suspenso") {
    return null
  }
  return (
    <div
      role="status"
      className="mb-4 flex flex-wrap items-center gap-x-4 gap-y-2 rounded-lg border border-border bg-card p-3 text-sm text-muted-foreground"
    >
      <TriangleAlert aria-hidden className="size-4 shrink-0 text-warning" />
      <p className="flex-1 basis-60 text-foreground">{TEXTOS[situacaoAgente]}</p>
      {situacaoAgente === "aguardando_onboarding" ? <ProgressoOnboarding cliente={cliente} /> : null}
    </div>
  )
}

function ProgressoOnboarding({ cliente }: { cliente: Cliente }) {
  const { lojaId } = useSessao()
  const pathname = usePathname()
  const naOnboarding = pathname === "/onboarding"
  const [progresso, setProgresso] = useState<{ concluidas: number; total: number } | null>(null)

  // busca de novo a cada mudança de rota: o aviso mora no layout e fica montado na navegação
  useEffect(() => {
    if (naOnboarding) return
    let ativo = true
    cliente
      .GET("/lojas/{loja_id}/onboarding", { params: { path: { loja_id: lojaId } } })
      .then(({ data }) => {
        if (ativo && data) setProgresso({ concluidas: data.concluidas, total: data.total })
      })
      .catch(() => {
        // sem o progresso o aviso continua útil
      })
    return () => {
      ativo = false
    }
  }, [cliente, lojaId, pathname, naOnboarding])

  // o cabeçalho do onboarding já mostra o progresso e o botão Continuar não faz sentido lá
  if (naOnboarding) return null

  return (
    <>
      {progresso ? (
        <Progresso
          atual={progresso.concluidas}
          total={progresso.total}
          rotulo="Progresso do onboarding"
          className="w-40"
        />
      ) : null}
      <Link href="/onboarding" className={buttonVariants()}>
        Continuar
      </Link>
    </>
  )
}
