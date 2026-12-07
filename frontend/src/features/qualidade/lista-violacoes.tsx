import { ChevronLeft, ChevronRight, ShieldCheck } from "lucide-react"

import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { EmptyState } from "@/components/ui/empty-state"
import { Skeleton } from "@/components/ui/skeleton"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"

import { formatarInteiro } from "../desempenho/formatar"
import { formatarDia, ROTULO_METRICA } from "./formatar"
import type { ItemViolacao, PaginaViolacoes } from "./use-qualidade"

/** Tabela das violações do período (já com a marcação "não é erro" aplicada), paginada. */
export function ListaViolacoes({
  status,
  pagina,
  itens,
  aoMudarPagina,
  aoAbrir,
  aoTentarDeNovo,
}: {
  status: "carregando" | "pronto" | "erro"
  pagina: PaginaViolacoes | null
  itens: ItemViolacao[]
  aoMudarPagina: (pagina: number) => void
  aoAbrir: (id: string) => void
  aoTentarDeNovo: () => void
}) {
  if (status === "carregando") return <Skeleton aria-label="Carregando violações" className="h-48" />
  if (status === "erro" || pagina === null) {
    return (
      <EmptyState
        title="Não foi possível carregar as violações"
        description="Verifique a conexão e tente de novo."
        action={<Button onClick={aoTentarDeNovo}>Tentar de novo</Button>}
      />
    )
  }
  if (pagina.total === 0) {
    return (
      <EmptyState
        icon={ShieldCheck}
        title="Nenhuma violação no período"
        description="Nenhuma conversa analisada quebrou uma checagem neste filtro."
      />
    )
  }

  const totalPaginas = Math.max(1, Math.ceil(pagina.total / pagina.por_pagina))
  return (
    <div className="flex flex-col gap-3">
      <div className="rounded-lg border border-border">
        <Table aria-label="Violações">
          <TableHeader>
            <TableRow>
              <TableHead>Data</TableHead>
              <TableHead>Loja</TableHead>
              <TableHead>Métrica</TableHead>
              <TableHead className="hidden md:table-cell">Checagem</TableHead>
              <TableHead>Motivo</TableHead>
              <TableHead>Marcação</TableHead>
              <TableHead>
                <span className="sr-only">Ações</span>
              </TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {itens.map((v) => (
              <TableRow key={v.id}>
                <TableCell className="whitespace-nowrap">{formatarDia(v.dia)}</TableCell>
                <TableCell>{v.loja_nome}</TableCell>
                <TableCell>{ROTULO_METRICA[v.metrica]}</TableCell>
                <TableCell className="hidden font-mono text-xs md:table-cell">{v.checagem}</TableCell>
                <TableCell className="min-w-56 whitespace-normal">{v.motivo}</TableCell>
                <TableCell>{v.nao_e_erro ? <Badge variant="secondary">Não é erro</Badge> : null}</TableCell>
                <TableCell>
                  <Button size="xs" variant="outline" aria-label={`Ver detalhe: ${v.checagem}`} onClick={() => aoAbrir(v.id)}>
                    Detalhe
                  </Button>
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </div>
      <div className="flex flex-wrap items-center justify-between gap-2 text-sm text-muted-foreground">
        <p>{formatarInteiro(pagina.total)} {pagina.total === 1 ? "violação" : "violações"}</p>
        <div className="flex items-center gap-2">
          <Button
            size="icon-sm"
            variant="outline"
            aria-label="Página anterior"
            disabled={pagina.pagina <= 1}
            onClick={() => aoMudarPagina(pagina.pagina - 1)}
          >
            <ChevronLeft aria-hidden />
          </Button>
          <span aria-live="polite">{`Página ${pagina.pagina} de ${totalPaginas}`}</span>
          <Button
            size="icon-sm"
            variant="outline"
            aria-label="Próxima página"
            disabled={pagina.pagina >= totalPaginas}
            onClick={() => aoMudarPagina(pagina.pagina + 1)}
          >
            <ChevronRight aria-hidden />
          </Button>
        </div>
      </div>
    </div>
  )
}
