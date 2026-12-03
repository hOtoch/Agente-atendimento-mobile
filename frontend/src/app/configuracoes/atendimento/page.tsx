"use client"

import { ArrowLeft } from "lucide-react"
import Link from "next/link"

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
        description="A voz da sua loja por cima do método de vendas da Power. Você acompanha e a equipe aprova; o método e as regras de preço não mudam."
      >
        <Link href="/configuracoes" className={cn(buttonVariants({ variant: "ghost" }))}>
          <ArrowLeft aria-hidden data-icon="inline-start" />
          Configurações
        </Link>
      </PageHeader>
      <PerfilAtendimento lojaId={lojaId} />
    </section>
  )
}
