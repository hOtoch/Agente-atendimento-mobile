"use client"

import { useCallback } from "react"

import { AjudaBotao, AjudaTexto, useAjuda } from "@/components/ui/ajuda-campo"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Skeleton } from "@/components/ui/skeleton"
import { lerRegrasEquipe, type Cliente } from "@/features/apontamentos/api"
import { useCarga } from "@/features/qualidade/use-carga"

/** Explicação do "?" (o título do painel a mostra ao lado do nome). */
export const AJUDA_REGRAS_EQUIPE =
  "Quando um erro que você aponta vira regra, ela entra aqui. A sua IA passa a segui-la na próxima mensagem. Só a equipe EquAItor edita esta lista."

/** Lista das regras da equipe (só leitura); `children` do cartão e do painel. */
function ListaRegras({ lojaId, cliente }: { lojaId: string; cliente?: Cliente }) {
  const buscar = useCallback(() => lerRegrasEquipe(lojaId, cliente), [lojaId, cliente])
  const regras = useCarga(buscar, lojaId)

  if (regras.status === "erro") {
    return (
      <p role="alert" className="text-sm text-danger">
        Não foi possível carregar as regras.
      </p>
    )
  }
  if (regras.status === "carregando") {
    return <Skeleton aria-busy="true" aria-label="Carregando regras" className="h-16 w-full" />
  }
  if (!regras.dados || regras.dados.length === 0) {
    return <p className="text-sm text-muted-foreground">A equipe ainda não escreveu regras.</p>
  }
  return (
    <ol className="flex list-decimal flex-col gap-2 pl-5 text-sm text-foreground">
      {regras.dados.map((r) => (
        <li key={r.id} className="break-words whitespace-pre-wrap">
          {r.texto}
        </li>
      ))}
    </ol>
  )
}

/** Painel do ajuste (sem cartão nem título): as regras que a equipe escreveu, só leitura. `onSalvo` não é usado (nada se grava aqui). */
export function RegrasPainel({
  lojaId,
  cliente,
}: {
  lojaId: string
  cliente?: Cliente
  onSalvo?: () => void
}) {
  return <ListaRegras lojaId={lojaId} cliente={cliente} />
}

/** Cartão antigo, até a página de Ajustes trocar pelo painel. */
export function RegrasEquipe({ lojaId, cliente }: { lojaId: string; cliente?: Cliente }) {
  const ajuda = useAjuda()
  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex flex-wrap items-center gap-2">
          <h2>Regras da equipe</h2>
          <AjudaBotao
            rotulo="Regras da equipe"
            aberta={ajuda.aberta}
            textoId={ajuda.textoId}
            aoAlternar={ajuda.alternar}
          />
        </CardTitle>
        <AjudaTexto id={ajuda.textoId} aberta={ajuda.aberta}>
          {AJUDA_REGRAS_EQUIPE}
        </AjudaTexto>
        <CardDescription>O que a equipe pediu para a sua IA seguir.</CardDescription>
      </CardHeader>
      <CardContent>
        <ListaRegras lojaId={lojaId} cliente={cliente} />
      </CardContent>
    </Card>
  )
}
