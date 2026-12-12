"use client"

import { Bug } from "lucide-react"
import { useState } from "react"

import { Button } from "@/components/ui/button"
import { PageHeader } from "@/components/ui/page-header"
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from "@/components/ui/sheet"
import { servicoSimulador } from "@/features/simulador/api"
import { BarraDepuracao } from "@/features/simulador/barra-depuracao"
import { ChatWeb } from "@/features/simulador/chat-web"
import { useDepuracao } from "@/features/simulador/use-depuracao"
import { useSessao } from "@/lib/sessao"

export default function Page() {
  const { lojaId } = useSessao()
  const [sessao, setSessao] = useState<string | null>(null)
  const [gaveta, setGaveta] = useState(false)
  const depuracao = useDepuracao(lojaId, sessao)
  const barra = <BarraDepuracao status={depuracao.status} dados={depuracao.dados} onAtualizar={depuracao.atualizar} />

  return (
    <section>
      <PageHeader
        title="Simulador"
        description="Cada conversa nova vira um cliente no kanban."
      >
        <Button variant="outline" size="sm" className="lg:hidden" onClick={() => setGaveta(true)}>
          <Bug aria-hidden data-icon="inline-start" />
          Depuração
        </Button>
      </PageHeader>
      <div className="grid gap-6 lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
        <ChatWeb
          lojaId={lojaId}
          servico={servicoSimulador}
          onSessao={setSessao}
          onResposta={depuracao.sinalizarResposta}
          mensagensDaConversa={depuracao.dados?.detalhe?.mensagens}
          className="mx-0 h-[calc(100dvh-12rem)] min-h-96 rounded-lg border border-border"
        />
        <aside
          aria-label="Depuração"
          className="hidden h-[calc(100dvh-12rem)] min-h-96 overflow-y-auto rounded-lg border border-border p-4 lg:block"
        >
          {barra}
        </aside>
      </div>
      <Sheet open={gaveta} onOpenChange={setGaveta}>
        <SheetContent side="right" className="overflow-y-auto sm:max-w-xl lg:hidden">
          <SheetHeader>
            <SheetTitle>Depuração</SheetTitle>
            <SheetDescription>O que a IA fez na conversa: rastro, ficha, estado e custo.</SheetDescription>
          </SheetHeader>
          <div className="px-4 pb-4">{barra}</div>
        </SheetContent>
      </Sheet>
    </section>
  )
}
