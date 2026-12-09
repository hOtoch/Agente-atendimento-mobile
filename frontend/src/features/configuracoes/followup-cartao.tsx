"use client"

import type { ReactNode } from "react"

import { AjudaBotao, AjudaTexto, useAjuda } from "@/components/ui/ajuda-campo"
import { Skeleton } from "@/components/ui/skeleton"
import {
  Card,
  CardAction,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card"

/**
 * Cartão dos Ajustes: título com o "?" ao lado, uma linha de apoio, `acao` à direita (ex.: interruptor)
 * e a explicação completa atrás do "?". O que vem em `children` fica abaixo.
 */
export function CartaoAjustes({
  titulo,
  descricao,
  ajuda,
  acao,
  children,
}: {
  titulo: string
  descricao?: string
  ajuda?: ReactNode
  acao?: ReactNode
  children: ReactNode
}) {
  const { aberta, textoId, alternar } = useAjuda()
  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2">
          <h2>{titulo}</h2>
          {ajuda ? <AjudaBotao rotulo={titulo} aberta={aberta} textoId={textoId} aoAlternar={alternar} /> : null}
        </CardTitle>
        {descricao ? <CardDescription>{descricao}</CardDescription> : null}
        {acao ? <CardAction>{acao}</CardAction> : null}
      </CardHeader>
      <CardContent className="flex flex-col gap-4">
        {ajuda ? (
          <AjudaTexto id={textoId} aberta={aberta}>
            {ajuda}
          </AjudaTexto>
        ) : null}
        {children}
      </CardContent>
    </Card>
  )
}

export const ERRO_REDE = "Não foi possível salvar. Verifique a conexão e tente de novo."
export const ERRO_CAMPOS = "Corrija os campos destacados e salve de novo."

export function CarregandoConfig({ falha }: { falha: string | null }) {
  return falha ? (
    <p role="alert" className="text-sm text-danger">
      {falha}
    </p>
  ) : (
    <div aria-busy="true" className="flex flex-col gap-2">
      <Skeleton className="h-8 w-full" />
      <Skeleton className="h-8 w-full" />
    </div>
  )
}
