"use client"

import { useCallback } from "react"

import { AjudaBotao, AjudaTexto, useAjuda } from "@/components/ui/ajuda-campo"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Skeleton } from "@/components/ui/skeleton"
import { lerRegrasEquipe, type Cliente } from "@/features/apontamentos/api"
import { useCarga } from "@/features/qualidade/use-carga"

/** Regras que a equipe EquAItor escreveu para a IA desta loja: só leitura (quem edita é o admin). */
export function RegrasEquipe({ lojaId, cliente }: { lojaId: string; cliente?: Cliente }) {
  const ajuda = useAjuda()
  const buscar = useCallback(() => lerRegrasEquipe(lojaId, cliente), [lojaId, cliente])
  const regras = useCarga(buscar, lojaId)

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
          Quando um erro que você aponta vira regra, ela entra aqui. A sua IA passa a segui-la
          na próxima mensagem. Só a equipe EquAItor edita esta lista.
        </AjudaTexto>
        <CardDescription>O que a equipe pediu para a sua IA seguir.</CardDescription>
      </CardHeader>
      <CardContent>
        {regras.status === "erro" ? (
          <p role="alert" className="text-sm text-danger">
            Não foi possível carregar as regras.
          </p>
        ) : regras.status === "carregando" ? (
          <Skeleton aria-busy="true" aria-label="Carregando regras" className="h-16 w-full" />
        ) : !regras.dados || regras.dados.length === 0 ? (
          <p className="text-sm text-muted-foreground">A equipe ainda não escreveu regras.</p>
        ) : (
          <ol className="flex list-decimal flex-col gap-2 pl-5 text-sm text-foreground">
            {regras.dados.map((r) => (
              <li key={r.id} className="break-words whitespace-pre-wrap">
                {r.texto}
              </li>
            ))}
          </ol>
        )}
      </CardContent>
    </Card>
  )
}
