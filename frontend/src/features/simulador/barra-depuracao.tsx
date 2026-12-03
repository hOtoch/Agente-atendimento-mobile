"use client"

import { Copy, RefreshCw } from "lucide-react"

import { EtapaBadge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { EmptyState } from "@/components/ui/empty-state"
import { Skeleton } from "@/components/ui/skeleton"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { useToast } from "@/components/ui/toast"
import { PainelFicha } from "@/features/inbox/painel-ficha"
import { CartaoTurno } from "@/features/inbox/rastro"

import type { Depuracao } from "./api"
import { formatarCustoResumo, formatarRodadas, formatarTokensResumo } from "./resumo-depuracao"
import type { StatusDepuracao } from "./use-depuracao"

type Props = {
  status: StatusDepuracao
  dados: Depuracao | null
  /** Busca de novo (botões Atualizar e Tentar de novo). */
  onAtualizar: () => void
}

function Resumo({ dados }: { dados: Depuracao }) {
  const { resumo, detalhe } = dados
  return (
    <div role="group" aria-label="Resumo" className="flex flex-col gap-2 rounded-lg border border-border bg-card p-3">
      <div className="flex items-center justify-between gap-2">
        <span className="text-base font-semibold text-foreground">{formatarCustoResumo(resumo)}</span>
        {detalhe ? <EtapaBadge etapa={detalhe.card.etapa} /> : null}
      </div>
      <p className="text-xs text-muted-foreground">{formatarTokensResumo(resumo)}</p>
      <p className="text-xs text-muted-foreground">{formatarRodadas(resumo.rodadas)}</p>
    </div>
  )
}

function Rastro({ dados }: { dados: Depuracao }) {
  if (dados.turnos.length === 0) {
    return <EmptyState title="Sem rodadas registradas" />
  }
  return (
    <div className="flex flex-col gap-3">
      {dados.turnos.map((turno, i) => (
        // A chave inclui a posição: quando uma rodada nova chega, a antiga remonta recolhida.
        <CartaoTurno key={`${turno.id}-${i === 0}`} turno={turno} recolhido={i !== 0} />
      ))}
    </div>
  )
}

function Estado({ dados }: { dados: Depuracao }) {
  const toast = useToast()
  const texto = JSON.stringify(dados.estado ?? {}, null, 2)

  async function copiar() {
    try {
      await navigator.clipboard.writeText(texto)
      toast.sucesso("Estado copiado.")
    } catch {
      toast.erro("Não foi possível copiar o estado.")
    }
  }

  return (
    <div className="flex flex-col gap-2">
      <div className="flex justify-end">
        <Button variant="outline" size="sm" onClick={() => void copiar()}>
          <Copy aria-hidden data-icon="inline-start" />
          Copiar
        </Button>
      </div>
      <pre className="max-h-[60dvh] overflow-auto rounded-md bg-muted p-3 font-mono text-xs text-foreground">
        {texto}
      </pre>
    </div>
  )
}

/** Barra de depuração do Simulador: resumo da conversa e abas Rastro / Ficha / Estado (JSON). Só leitura. */
export function BarraDepuracao({ status, dados, onAtualizar }: Props) {
  return (
    <div className="flex flex-col gap-3">
      <div className="flex items-center justify-between gap-2">
        <h2 className="font-heading text-base font-semibold text-foreground">Depuração</h2>
        <Button variant="outline" size="sm" onClick={onAtualizar}>
          <RefreshCw aria-hidden data-icon="inline-start" />
          Atualizar
        </Button>
      </div>

      {status === "vazio" ? (
        <EmptyState
          title="Aguardando a primeira resposta"
          description="O rastro, a ficha e o estado aparecem aqui assim que a IA responder."
        />
      ) : null}

      {status === "carregando" ? (
        <div role="status" aria-label="Carregando a depuração" className="flex flex-col gap-3">
          <Skeleton className="h-20 w-full" />
          <Skeleton className="h-32 w-full" />
        </div>
      ) : null}

      {status === "erro" ? (
        <div role="alert" className="flex flex-col items-start gap-2">
          <p className="text-sm text-foreground">Não foi possível carregar</p>
          <Button variant="outline" size="sm" onClick={onAtualizar}>
            Tentar de novo
          </Button>
        </div>
      ) : null}

      {status === "pronto" && dados ? (
        <>
          <Resumo dados={dados} />
          <Tabs defaultValue="rastro">
            <TabsList className="w-full">
              <TabsTrigger value="rastro">Rastro</TabsTrigger>
              <TabsTrigger value="ficha">Ficha</TabsTrigger>
              <TabsTrigger value="estado">Estado (JSON)</TabsTrigger>
            </TabsList>
            <TabsContent value="rastro">
              <Rastro dados={dados} />
            </TabsContent>
            <TabsContent value="ficha">
              {dados.detalhe ? (
                <PainelFicha detalhe={dados.detalhe} />
              ) : (
                <EmptyState title="Ficha indisponível" />
              )}
            </TabsContent>
            <TabsContent value="estado">
              <Estado dados={dados} />
            </TabsContent>
          </Tabs>
        </>
      ) : null}
    </div>
  )
}
