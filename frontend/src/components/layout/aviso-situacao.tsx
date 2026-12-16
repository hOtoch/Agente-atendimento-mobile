"use client"

import Link from "next/link"
import { usePathname } from "next/navigation"
import { TriangleAlert } from "lucide-react"
import { useEffect, useRef, useState, type ReactNode } from "react"

import { buttonVariants } from "@/components/ui/button"
import { Progresso } from "@/components/ui/progresso"
import { ROTULO_ALERTA } from "@/features/estoque-erp/rotulos"
import { useAlertasCadastro } from "@/features/estoque-erp/use-cadastro-erp"
import type { Cliente as ClienteApi } from "@/features/onboarding/grades"
import { api } from "@/lib/api"
import { useSessao } from "@/lib/sessao"

type Cliente = ClienteApi

/** Texto da pendência que o backend devolve na aba `loja` (`domain/onboarding.py`). */
const PENDENCIA_GARANTIA = "Garantia"

const TEXTOS = {
  aguardando_onboarding: "Complete o onboarding da sua loja",
  aguardando_liberacao: "Aguardando liberação: a IA começa a atender depois da reunião com a nossa equipe",
  suspenso: "O atendimento da IA está pausado. Fale com a equipe EquAItor",
} as const

/**
 * Faixa no topo do painel com a situação da IA da loja: onboarding pendente (com progresso e atalho),
 * aguardando liberação ou suspensa. Loja liberada só mostra a faixa da garantia que falta cadastrar
 * (a IA diz que o vendedor confirma até lá) e a do cadastro do ERP (alerta da sincronização). Cor de estado (`warning`), nunca a da IA.
 */
export function AvisoSituacao({ cliente = api }: { cliente?: Cliente }) {
  const { situacaoAgente, admin, papel } = useSessao()
  // o aviso é para o gerente agir; o admin cuida da liberação na tela Lojas e o vendedor não abre o onboarding
  if (admin || papel === "vendedor") return null
  if (situacaoAgente === "liberado") {
    return (
      <>
        <AvisoGarantia cliente={cliente} />
        <AvisoCadastro cliente={cliente} />
      </>
    )
  }
  if (situacaoAgente !== "aguardando_onboarding" && situacaoAgente !== "aguardando_liberacao" && situacaoAgente !== "suspenso") {
    return null
  }
  return (
    <Faixa texto={TEXTOS[situacaoAgente]}>
      {situacaoAgente === "aguardando_onboarding" ? <ProgressoOnboarding cliente={cliente} /> : null}
    </Faixa>
  )
}

function Faixa({ texto, children }: { texto: string; children?: ReactNode }) {
  return (
    <div
      role="status"
      className="mb-4 flex flex-wrap items-center gap-x-4 gap-y-2 rounded-lg border border-border bg-card p-3 text-sm text-muted-foreground"
    >
      <TriangleAlert aria-hidden className="size-4 shrink-0 text-warning" />
      <p className="flex-1 basis-60 text-foreground">{texto}</p>
      {children}
    </div>
  )
}

/** Loja liberada sem garantia: continua no ar, e o aviso leva ao passo do perfil (spec 029). */
function AvisoGarantia({ cliente }: { cliente: Cliente }) {
  const { lojaId } = useSessao()
  const pathname = usePathname()
  const [semGarantia, setSemGarantia] = useState(false)

  // busca de novo a cada mudança de rota: o aviso mora no layout e some assim que a garantia é salva
  useEffect(() => {
    let ativo = true
    cliente
      .GET("/lojas/{loja_id}/onboarding", { params: { path: { loja_id: lojaId } } })
      .then(({ data }) => {
        if (!ativo || !data) return
        const loja = data.abas.find((a) => a.aba === "loja")
        setSemGarantia(loja?.pendencias.includes(PENDENCIA_GARANTIA) ?? false)
      })
      .catch(() => {
        // sem a resposta não há o que avisar
      })
    return () => {
      ativo = false
    }
  }, [cliente, lojaId, pathname])

  if (!semGarantia) return null
  return (
    <Faixa texto="Cadastre a garantia da loja">
      <Link href="/onboarding?passo=loja" className={buttonVariants()}>
        Cadastrar
      </Link>
    </Faixa>
  )
}

/** Alerta do cadastro do ERP (spec 049): a faixa leva à tela do estoque; some quando o alerta passa. */
function AvisoCadastro({ cliente }: { cliente: Cliente }) {
  const { lojaId } = useSessao()
  const pathname = usePathname()
  const { alertas, recarregar } = useAlertasCadastro(cliente, lojaId)
  const primeira = useRef(true)

  // o aviso mora no layout: busca de novo a cada mudança de rota (a primeira busca é do próprio hook)
  useEffect(() => {
    if (primeira.current) {
      primeira.current = false
      return
    }
    recarregar()
  }, [pathname, recarregar])

  const alerta = alertas[0]
  if (!alerta) return null
  return (
    <Faixa texto={ROTULO_ALERTA[alerta]}>
      <Link href="/estoque-erp" className={buttonVariants()}>
        Revisar
      </Link>
    </Faixa>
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
