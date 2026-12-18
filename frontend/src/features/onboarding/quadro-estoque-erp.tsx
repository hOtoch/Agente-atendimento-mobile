"use client"

import { CircleAlert } from "lucide-react"
import Link from "next/link"
import { useEffect, useState } from "react"

import { buttonVariants } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Skeleton } from "@/components/ui/skeleton"
import { cn } from "@/lib/utils"

import type { Cliente } from "./grades"

type Sincronizacao = { em: string | null; falhou: boolean; pendentes: number }

const FUSO = "America/Sao_Paulo"
const FORMATO_DIA = new Intl.DateTimeFormat("en-CA", { timeZone: FUSO })
const FORMATO_DIA_MES = new Intl.DateTimeFormat("pt-BR", { day: "2-digit", month: "2-digit", timeZone: FUSO })
const FORMATO_HORA = new Intl.DateTimeFormat("pt-BR", {
  hour: "2-digit",
  minute: "2-digit",
  hourCycle: "h23",
  timeZone: FUSO,
})

function dia(data: Date): string {
  return FORMATO_DIA.format(data)
}

/** "19h10": a hora de Brasília no jeito de falar. */
function horaDeBrasilia(data: Date): string {
  const [h, m] = FORMATO_HORA.format(data).split(":")
  return `${h}h${m}`
}

/** "hoje às 19h10", "ontem às 19h10" ou "15/12 às 10h05", sempre no fuso de Brasília. */
export function quandoSincronizou(iso: string, agora: Date = new Date()): string {
  const data = new Date(iso)
  const ontem = new Date(agora.getTime() - 24 * 60 * 60 * 1000)
  let quando = FORMATO_DIA_MES.format(data)
  if (dia(data) === dia(agora)) quando = "hoje"
  else if (dia(data) === dia(ontem)) quando = "ontem"
  return `${quando} às ${horaDeBrasilia(data)}`
}

function plural(n: number, singular: string, pluralTexto: string): string {
  return n === 1 ? singular : pluralTexto
}

/**
 * Etapa Estoque e fotos de uma loja com ERP: o estoque vem da sincronização, então em vez da grade
 * o painel mostra quantos aparelhos há, quando sincronizou, o que espera a loja, e leva à tela Estoque.
 * Se só o cadastro do ERP falhar, a contagem continua e a sincronização e os pendentes somem.
 */
export function QuadroEstoqueErp({
  cliente,
  lojaId,
  quantidade,
}: {
  cliente: Cliente
  lojaId: string
  /** Linhas do estoque da loja (`GET /config/estoque`). */
  quantidade: number
}) {
  const [carregando, setCarregando] = useState(true)
  const [sinc, setSinc] = useState<Sincronizacao | null>(null)

  useEffect(() => {
    let ativo = true
    async function buscar() {
      try {
        const { data, response } = await cliente.GET("/lojas/{loja_id}/cadastro-erp", {
          params: { path: { loja_id: lojaId } },
        })
        if (!ativo) return
        if (response.ok && data) {
          setSinc({
            em: data.ultima_sincronizacao_em,
            falhou: data.ultimo_status !== null && data.ultimo_status !== "ok",
            pendentes: data.pendentes.length,
          })
        }
      } catch {
        // sem os dados da sincronização, o quadro mostra só a contagem
      } finally {
        if (ativo) setCarregando(false)
      }
    }
    void buscar()
    return () => {
      ativo = false
    }
  }, [cliente, lojaId])

  return (
    <Card>
      <CardHeader>
        <CardTitle>Seu estoque vem do ERP</CardTitle>
        <CardDescription>
          Para mudar um aparelho, use a tela Estoque
        </CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-3">
        <p className="text-sm font-medium">
          {quantidade} {plural(quantidade, "aparelho", "aparelhos")} no estoque
        </p>
        {carregando ? <Skeleton className="h-4 w-56" /> : null}
        {sinc ? (
          <>
            {sinc.falhou ? (
              <p className="flex flex-wrap items-center gap-x-2 text-sm">
                <span className="text-danger">A última sincronização falhou</span>
                <Link
                  href="/configuracoes?ajuste=erp"
                  className="font-medium text-primary underline-offset-4 hover:underline"
                >
                  Ver a conexão com o ERP
                </Link>
              </p>
            ) : (
              <p className="text-sm text-muted-foreground">
                {sinc.em ? `Última sincronização: ${quandoSincronizou(sinc.em)}` : "Ainda não sincronizou"}
              </p>
            )}
            {sinc.pendentes > 0 ? (
              <p className="flex items-center gap-2 text-sm text-muted-foreground">
                <CircleAlert aria-hidden="true" className="size-3.5 text-warning" />
                {sinc.pendentes} {plural(sinc.pendentes, "aparelho espera", "aparelhos esperam")} você
              </p>
            ) : null}
          </>
        ) : null}
        <div>
          <Link href="/estoque-erp" className={cn(buttonVariants({ variant: "default" }))}>
            Abrir o Estoque
          </Link>
        </div>
      </CardContent>
    </Card>
  )
}
