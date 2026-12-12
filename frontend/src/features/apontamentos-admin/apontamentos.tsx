"use client"

import { ChevronLeft, ChevronRight, MessageSquareWarning } from "lucide-react"
import { useState } from "react"

import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Campo } from "@/components/ui/campo"
import { EmptyState } from "@/components/ui/empty-state"
import { PageHeader } from "@/components/ui/page-header"
import { SeletorCampo } from "@/components/ui/seletor-campo"
import { Skeleton } from "@/components/ui/skeleton"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { cn } from "@/lib/utils"

import { formatarInteiro } from "../desempenho/formatar"
import { DetalheApontamento } from "./detalhe-apontamento"
import { EditorRegras } from "./editor-regras"
import { formatarData, ROTULO_SITUACAO, SITUACOES, type Situacao } from "./formatar"
import { useFila, useLojas, type ItemFila } from "./use-apontamentos-admin"

const TODAS = "todas"

/**
 * Tela "Erros apontados" (só admin): a fila das mensagens da IA que as lojas marcaram como erradas.
 * Abre pelos pendentes (os mais antigos primeiro); filtros por loja e situação. Com uma loja escolhida
 * dá para editar as regras dela.
 */
export function Apontamentos() {
  const [lojaId, setLojaId] = useState<string | null>(null)
  const [situacao, setSituacao] = useState<Situacao | null>("pendente")
  const [pagina, setPagina] = useState(1)
  const [aberto, setAberto] = useState<ItemFila | null>(null)
  const [editandoRegras, setEditandoRegras] = useState(false)

  const lojas = useLojas()
  const fila = useFila({ lojaId, situacao }, pagina)

  const itensDeLojas = [
    { value: TODAS, label: "Todas as lojas" },
    ...(lojas.dados ?? []).map((l) => ({ value: l.id, label: l.nome })),
  ]
  const itensDeSituacao = [
    { value: TODAS, label: "Todas" },
    ...SITUACOES.map((s) => ({ value: s, label: s === "pendente" ? "Pendentes" : ROTULO_SITUACAO[s] })),
  ]
  const nomeDaLoja = lojas.dados?.find((l) => l.id === lojaId)?.nome ?? ""

  return (
    <div className="flex flex-col gap-6">
      <PageHeader title="Erros apontados" description="Mensagens da IA que as lojas marcaram como erradas." />
      <div className="flex flex-wrap items-end gap-x-4 gap-y-3">
        <Campo label="Loja" className="w-full sm:w-64">
          {(controle) => (
            <SeletorCampo
              controle={controle}
              valor={lojaId ?? TODAS}
              itens={itensDeLojas}
              aoMudar={(v) => {
                setLojaId(v === TODAS ? null : v)
                setPagina(1)
              }}
            />
          )}
        </Campo>
        <Campo label="Situação" className="w-full sm:w-56">
          {(controle) => (
            <SeletorCampo
              controle={controle}
              valor={situacao ?? TODAS}
              itens={itensDeSituacao}
              aoMudar={(v) => {
                setSituacao(v === TODAS ? null : (v as Situacao))
                setPagina(1)
              }}
            />
          )}
        </Campo>
        {lojaId ? (
          <Button variant="outline" onClick={() => setEditandoRegras(true)}>
            Regras da loja
          </Button>
        ) : null}
      </div>

      {fila.status === "carregando" ? (
        <Skeleton aria-label="Carregando erros apontados" className="h-48" />
      ) : fila.status === "erro" || fila.dados === null ? (
        <EmptyState
          icon={MessageSquareWarning}
          title="Não foi possível carregar os erros apontados"
          description="Verifique a conexão e tente de novo."
          action={<Button onClick={fila.recarregar}>Tentar de novo</Button>}
        />
      ) : fila.dados.total === 0 ? (
        <EmptyState
          icon={MessageSquareWarning}
          title="Nenhum erro apontado"
          description="Nada neste filtro por enquanto."
        />
      ) : (
        <div aria-busy={fila.atualizando} className={cn("flex flex-col gap-3 transition-opacity", fila.atualizando && "opacity-60")}>
          <div className="rounded-lg border border-border">
            <Table aria-label="Erros apontados">
              <TableHeader>
                <TableRow>
                  <TableHead>Data</TableHead>
                  <TableHead>Loja</TableHead>
                  <TableHead>Situação</TableHead>
                  <TableHead>O que a IA disse</TableHead>
                  <TableHead>
                    <span className="sr-only">Ações</span>
                  </TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {fila.dados.itens.map((a) => (
                  <TableRow key={a.id}>
                    <TableCell className="whitespace-nowrap">{formatarData(a.criado_em)}</TableCell>
                    <TableCell>{a.loja_nome}</TableCell>
                    <TableCell>
                      <Badge variant={a.situacao === "pendente" ? "warning" : "secondary"}>{ROTULO_SITUACAO[a.situacao]}</Badge>
                    </TableCell>
                    <TableCell className="min-w-56 whitespace-normal">
                      <span className="line-clamp-2">{a.texto_original}</span>
                    </TableCell>
                    <TableCell>
                      <Button size="xs" variant="outline" aria-label={`Abrir apontamento de ${a.loja_nome}`} onClick={() => setAberto(a)}>
                        Abrir
                      </Button>
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>
          <Paginacao pagina={fila.dados.pagina} porPagina={fila.dados.por_pagina} total={fila.dados.total} aoMudar={setPagina} />
        </div>
      )}

      <DetalheApontamento
        item={aberto}
        aoFechar={() => setAberto(null)}
        aoDecidir={() => {
          setAberto(null)
          fila.recarregar()
        }}
        aoAtualizar={fila.recarregar}
      />
      <EditorRegras lojaId={editandoRegras ? lojaId : null} lojaNome={nomeDaLoja} aoFechar={() => setEditandoRegras(false)} />
    </div>
  )
}

function Paginacao({
  pagina,
  porPagina,
  total,
  aoMudar,
}: {
  pagina: number
  porPagina: number
  total: number
  aoMudar: (pagina: number) => void
}) {
  const totalPaginas = Math.max(1, Math.ceil(total / porPagina))
  return (
    <div className="flex flex-wrap items-center justify-between gap-2 text-sm text-muted-foreground">
      <p>{`${formatarInteiro(total)} ${total === 1 ? "apontamento" : "apontamentos"}`}</p>
      <div className="flex items-center gap-2">
        <Button size="icon-sm" variant="outline" aria-label="Página anterior" disabled={pagina <= 1} onClick={() => aoMudar(pagina - 1)}>
          <ChevronLeft aria-hidden />
        </Button>
        <span aria-live="polite">{`Página ${pagina} de ${totalPaginas}`}</span>
        <Button size="icon-sm" variant="outline" aria-label="Próxima página" disabled={pagina >= totalPaginas} onClick={() => aoMudar(pagina + 1)}>
          <ChevronRight aria-hidden />
        </Button>
      </div>
    </div>
  )
}
