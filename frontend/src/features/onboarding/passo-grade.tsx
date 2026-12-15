"use client"

import Link from "next/link"
import { useCallback, useEffect, useState, type ReactNode } from "react"

import { AjudaCampo } from "@/components/ui/ajuda-campo"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import {
  DataGrid,
  errosDeCelulas,
  type DataGridErrors,
  type DataGridRow,
} from "@/components/ui/data-grid"
import { Checkbox } from "@/components/ui/checkbox"
import { Skeleton } from "@/components/ui/skeleton"
import { useToast } from "@/components/ui/toast"
import { formatarData } from "@/features/configuracoes/erp"

import { somaPercentuais } from "./conversores"
import { type Cliente, type DefinicaoGrade, type SomenteLeitura } from "./grades"
import { ImportarPlanilha } from "./importar-planilha"
import { useRegistrarSalvar, type RegistrarSalvar } from "./salvar-aba"

function formatarPercentual(n: number): string {
  return String(n).replace(".", ",")
}

function SomaPercentuais({ linhas }: { linhas: DataGridRow[] }) {
  const soma = somaPercentuais(linhas)
  const resta = Math.round((100 - soma) * 100) / 100
  return (
    <p className="text-sm">
      <span className={soma === 100 ? "font-medium text-success" : "font-medium"}>
        Soma: {formatarPercentual(soma)}%
      </span>{" "}
      {resta > 0 ? (
        <span className="text-muted-foreground">faltam {formatarPercentual(resta)}%</span>
      ) : null}
      {resta < 0 ? (
        <span className="text-danger">passou {formatarPercentual(-resta)}%</span>
      ) : null}
    </p>
  )
}

function OrigemDaGrade({ leitura, avisos }: { leitura: SomenteLeitura | null; avisos: string[] }) {
  if (!leitura && avisos.length === 0) return null
  return (
    <div className="flex flex-col gap-2">
      {leitura ? (
        <>
          <div className="flex flex-wrap items-center gap-2">
            <Badge variant="secondary">{leitura.selo}</Badge>
            {leitura.atualizadaEm ? (
              <span className="text-sm text-muted-foreground">
                Atualizadas em {formatarData(leitura.atualizadaEm)}
              </span>
            ) : null}
          </div>
          <p className="text-sm text-muted-foreground">{leitura.comoEditar}</p>
          <Link href="/configuracoes?ajuste=erp" className="text-sm font-medium text-primary underline-offset-4 hover:underline">
            Abrir a conexão com o ERP
          </Link>
        </>
      ) : null}
      {avisos.length > 0 ? (
        <ul className="list-disc pl-5 text-sm text-muted-foreground">
          {avisos.map((aviso) => (
            <li key={aviso}>{aviso}</li>
          ))}
        </ul>
      ) : null}
    </div>
  )
}

/** Um passo do onboarding em forma de grade editável: carrega, edita, valida e salva. */
export function PassoGrade({
  definicao,
  cliente,
  lojaId,
  aoSalvar,
  mostrarSoma = false,
  acoes,
  registrarSalvar,
}: {
  definicao: DefinicaoGrade
  cliente: Cliente
  lojaId: string
  /** Chamado depois de salvar/importar (ex.: atualizar o checklist). */
  aoSalvar: () => void
  mostrarSoma?: boolean
  /** Ações extras do passo (ex.: importar do ERP); recebem `recarregar` para atualizar a grade. */
  acoes?: (recarregar: () => void) => ReactNode
  /** No onboarding em abas o rodapé salva (some o botão Salvar do passo). */
  registrarSalvar?: RegistrarSalvar
}) {
  const toast = useToast()
  const [linhas, setLinhas] = useState<DataGridRow[] | null>(null)
  const [falhaAoCarregar, setFalhaAoCarregar] = useState<string | null>(null)
  const [erros, setErros] = useState<DataGridErrors>({})
  const [gerais, setGerais] = useState<string[]>([])
  const [salvando, setSalvando] = useState(false)
  const [versao, setVersao] = useState(0)
  // Grade que o dono ainda não mexeu desde a última carga/gravação.
  const [alterada, setAlterada] = useState(false)
  // Caixa que acompanha a grade (se a definição tem); `caixaMexida` é o que decide mandar o valor no PUT.
  const [caixa, setCaixa] = useState(false)
  const [caixaMexida, setCaixaMexida] = useState(false)
  // Grade cujos valores vêm de fora (ex.: taxas do ERP): só leitura, e os avisos da última leitura.
  const [leitura, setLeitura] = useState<SomenteLeitura | null>(null)
  const [avisos, setAvisos] = useState<string[]>([])

  useEffect(() => {
    let ativo = true
    definicao
      .carregar(cliente, lojaId)
      .then((dados) => {
        if (!ativo) return
        setLinhas(dados.linhas)
        setCaixa(dados.caixa ?? false)
        setCaixaMexida(false)
        setLeitura(dados.somenteLeitura ?? null)
        setAvisos(dados.avisos ?? [])
        setFalhaAoCarregar(null)
        setErros({})
        setGerais([])
        setAlterada(false)
      })
      .catch((e: unknown) => {
        if (ativo) setFalhaAoCarregar(e instanceof Error ? e.message : "Erro ao carregar.")
      })
    return () => {
      ativo = false
    }
  }, [definicao, cliente, lojaId, versao])

  const recarregar = useCallback(() => {
    setVersao((v) => v + 1)
    aoSalvar()
  }, [aoSalvar])

  async function salvar(): Promise<boolean> {
    // Grade só leitura não tem o que salvar (o servidor recusaria).
    if (!linhas || leitura) return true
    // Pelo rodapé, grade vazia e intocada não tem o que salvar (o servidor não precisa ouvir falar dela).
    if (registrarSalvar && !alterada && linhas.length === 0) return true
    const local = definicao.validarLocal?.(linhas) ?? null
    if (local) {
      setErros({})
      setGerais([local])
      return false
    }
    setSalvando(true)
    try {
      const r = await definicao.salvar(cliente, lojaId, linhas, caixaMexida ? caixa : undefined)
      if (r.ok) {
        setErros({})
        setGerais([])
        setAlterada(false)
        setCaixaMexida(false)
        toast.sucesso(`${definicao.titulo}: salvo.`)
        aoSalvar()
        return true
      }
      setErros(errosDeCelulas(r.celulas))
      setGerais(r.gerais)
      toast.erro("Corrija os campos destacados e salve de novo.")
      return false
    } catch {
      toast.erro("Não foi possível salvar. Verifique a conexão e tente de novo.")
      return false
    } finally {
      setSalvando(false)
    }
  }

  useRegistrarSalvar(registrarSalvar, definicao.id, salvar)

  return (
    <Card>
      <CardHeader>
        <CardTitle>{definicao.titulo}</CardTitle>
        {definicao.descricao ? <CardDescription>{definicao.descricao}</CardDescription> : null}
        {definicao.ajuda ? <AjudaCampo rotulo={definicao.titulo}>{definicao.ajuda}</AjudaCampo> : null}
      </CardHeader>
      <CardContent className="flex flex-col gap-4">
        {definicao.importar && !leitura ? (
          <ImportarPlanilha
            tipo={definicao.importar}
            lojaId={lojaId}
            cliente={cliente}
            aoAplicar={recarregar}
          />
        ) : null}

        {acoes && !leitura ? acoes(recarregar) : null}

        <OrigemDaGrade leitura={leitura} avisos={avisos} />

        {falhaAoCarregar ? (
          <p role="alert" className="text-sm text-danger">
            {falhaAoCarregar}
          </p>
        ) : linhas === null ? (
          <div aria-busy="true" className="flex flex-col gap-2">
            <Skeleton className="h-8 w-full" />
            <Skeleton className="h-8 w-full" />
            <Skeleton className="h-8 w-full" />
          </div>
        ) : (
          <>
            {definicao.caixa && !leitura ? (
              <Checkbox
                rotulo={definicao.caixa.rotulo}
                descricao={definicao.caixa.descricao}
                checked={caixa}
                onCheckedChange={(marcada) => {
                  setCaixa(marcada)
                  setCaixaMexida(true)
                  setAlterada(true)
                }}
              />
            ) : null}
            <DataGrid
              aria-label={definicao.rotuloGrade}
              columns={leitura ? definicao.colunas.map((c) => ({ ...c, readOnly: true })) : definicao.colunas}
              rows={linhas}
              pageSize={definicao.porPagina}
              filterable={definicao.porPagina !== undefined}
              errors={erros}
              onChange={({ rowIndex, columnKey, row }) => {
                setLinhas((atual) => atual?.map((l, i) => (i === rowIndex ? row : l)) ?? atual)
                setAlterada(true)
                setErros((atual) => {
                  if (!atual[rowIndex]?.[columnKey]) return atual
                  const resto = { ...atual[rowIndex] }
                  delete resto[columnKey]
                  return { ...atual, [rowIndex]: resto }
                })
              }}
              onAddRow={
                leitura
                  ? undefined
                  : () => {
                      setLinhas((atual) => [...(atual ?? []), definicao.linhaVazia()])
                      setAlterada(true)
                    }
              }
              onRemoveRow={
                leitura
                  ? undefined
                  : (i) => {
                      setLinhas((atual) => atual?.filter((_, j) => j !== i) ?? atual)
                      setAlterada(true)
                      setErros({})
                    }
              }
              addRowLabel={definicao.rotuloAdicionar}
              emptyMessage={
                leitura ? "Nenhuma linha por aqui." : "Nenhuma linha ainda. Adicione ou importe uma planilha."
              }
            />
            {mostrarSoma ? <SomaPercentuais linhas={linhas} /> : null}
            {gerais.length > 0 ? (
              <div role="alert" className="flex flex-col gap-1 text-sm text-danger">
                {gerais.map((g, i) => (
                  <p key={i}>{g}</p>
                ))}
              </div>
            ) : null}
            {registrarSalvar || leitura ? null : (
              <div>
                <Button onClick={() => void salvar()} disabled={salvando}>
                  {salvando ? "Salvando…" : "Salvar"}
                </Button>
              </div>
            )}
          </>
        )}
      </CardContent>
    </Card>
  )
}
