"use client"

import { ArrowLeft } from "lucide-react"
import Link from "next/link"

import { AjudaCampo } from "@/components/ui/ajuda-campo"
import { buttonVariants } from "@/components/ui/button"
import { PageHeader } from "@/components/ui/page-header"
import { PerfilAtendimento } from "@/features/perfil-atendimento"
import { useSessao } from "@/lib/sessao"
import { cn } from "@/lib/utils"

export default function Page() {
  const { lojaId } = useSessao()
  return (
    <section>
      <PageHeader
        title="Como sua IA atende"
        description="A voz da sua loja sobre o método da Power."
      >
        <Link href="/configuracoes" className={cn(buttonVariants({ variant: "ghost" }))}>
          <ArrowLeft aria-hidden data-icon="inline-start" />
          Ajustes
        </Link>
      </PageHeader>
      <AjudaCampo rotulo="Como sua IA atende" className="mb-4">
        A voz da sua loja vai por cima do método de vendas da Power. Você acompanha e a equipe aprova. O método e as
        regras de preço não mudam.
      </AjudaCampo>
      <PerfilAtendimento lojaId={lojaId} />
    </section>
  )
}
