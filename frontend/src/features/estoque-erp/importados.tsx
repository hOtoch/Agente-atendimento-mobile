"use client"

import { PackageSearch } from "lucide-react"
import Link from "next/link"
import { useState } from "react"

import { buttonVariants, Button } from "@/components/ui/button"
import { EmptyState } from "@/components/ui/empty-state"
import { Input } from "@/components/ui/input"
import { Selo } from "@/components/ui/selo"
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from "@/components/ui/sheet"
import { Skeleton } from "@/components/ui/skeleton"
import { toast } from "@/components/ui/toast"
import type { Cliente } from "@/features/onboarding/grades"
import { api } from "@/lib/api"
import { cn } from "@/lib/utils"

import { CabecalhoEstoqueErp } from "./cabecalho-estoque-erp"
import { FormularioAparelho, type DadosAparelho } from "./formulario-aparelho"
import { useCadastroErp, useImportados, type DadosCorrecao, type Importado } from "./use-cadastro-erp"

const ROTULO_ESTADO = { novo: "Novo", seminovo: "Seminovo" } as const

const FORMATO_PRECO = new Intl.NumberFormat("pt-BR", { style: "currency", currency: "BRL" })

function preco(valor: string): string {
  return FORMATO_PRECO.format(Number(valor))
}

function paraCorrecao(dados: DadosAparelho): DadosCorrecao {
  const correcao: DadosCorrecao = {}
  if (dados.modelo !== undefined) correcao.modelo = dados.modelo
  if (dados.marca !== undefined) correcao.marca = dados.marca
  if (dados.capacidadeGb !== undefined) correcao.capacidade_gb = dados.capacidadeGb
  if (dados.condicao !== undefined) correcao.condicao = dados.condicao
  if (dados.cor !== undefined) correcao.cor = dados.cor
  return correcao
}

function unicosOrdenados<T extends string | number>(lista: T[], extra: T): T[] {
  const todos = [...new Set([...lista, extra])]
  return typeof extra === "number" ? (todos as number[]).sort((a, b) => a - b) as T[] : todos
}

/** Aparelhos que a sincronização trouxe do ERP: busca, e correção de modelo, marca, capacidade, estado e cor. */
export function Importados({ lojaId, cliente = api }: { lojaId: string; cliente?: Cliente }) {
  const [busca, setBusca] = useState("")
  const [sincronizando, setSincronizando] = useState(false)
  const [editando, setEditando] = useState<Importado | null>(null)
  const [erroCorrecao, setErroCorrecao] = useState<string | null>(null)
  const cadastro = useCadastroErp(cliente, lojaId)
  const importados = useImportados(cliente, lojaId, busca)

  async function sincronizar() {
    setSincronizando(true)
    try {
      const { data, response } = await cliente.POST("/lojas/{loja_id}/config/erp/sincronizar", {
        params: { path: { loja_id: lojaId } },
      })
      if (response.ok && data?.ultimo_status === "ok") toast.sucesso("Estoque sincronizado.")
      else toast.erro("Não foi possível sincronizar agora.")
    } catch {
      toast.erro("Não foi possível sincronizar agora.")
    } finally {
      setSincronizando(false)
    }
    await Promise.all([cadastro.recarregar(), importados.recarregar()])
  }

  function fechar() {
    setEditando(null)
    setErroCorrecao(null)
  }

  async function salvar(item: Importado, dados: DadosAparelho) {
    const correcao = paraCorrecao(dados)
    if (Object.keys(correcao).length === 0) {
      fechar()
      return
    }
    const r = await importados.corrigir(item.sku, correcao)
    if (r.ok) fechar()
    else setErroCorrecao(r.mensagem)
  }

  const resumo = cadastro.resumo

  const cabecalho = (
    <CabecalhoEstoqueErp
      abaAtiva="importados"
      pendentes={resumo?.pendentes.length ?? 0}
      ultimaSincronizacao={resumo?.ultima_sincronizacao_em ?? null}
      sincronizando={sincronizando}
      aoSincronizar={() => void sincronizar()}
    />
  )

  if (cadastro.semConexao) {
    return (
      <div>
        {cabecalho}
        <EmptyState
          icon={PackageSearch}
          title="Conecte o ERP em Ajustes"
          action={
            <Link href="/configuracoes?ajuste=erp" className={buttonVariants({ variant: "outline" })}>
              Abrir Ajustes
            </Link>
          }
        />
      </div>
    )
  }

  return (
    <div>
      {cabecalho}
      {cadastro.erro ? (
        <p role="alert" className="mb-4 text-sm text-danger">
          {cadastro.erro}
        </p>
      ) : null}
      <Input
        type="search"
        aria-label="Buscar por modelo ou marca"
        placeholder="Buscar por modelo ou marca"
        value={busca}
        onChange={(e) => setBusca(e.target.value)}
        className="mb-4 sm:max-w-sm"
      />
      {importados.carregando ? (
        <div className="flex flex-col gap-2" aria-busy="true">
          <Skeleton className="h-16 w-full" />
          <Skeleton className="h-16 w-full" />
        </div>
      ) : importados.erro ? (
        <p role="alert" className="text-sm text-danger">
          {importados.erro}
        </p>
      ) : importados.itens.length === 0 ? (
        <EmptyState
          icon={PackageSearch}
          title={busca.trim() ? "Nada encontrado" : "Nenhum aparelho importado ainda"}
        />
      ) : (
        <ul className="flex flex-col divide-y divide-border rounded-lg border border-border">
          {importados.itens.map((item) => (
            <li key={item.sku} className="flex flex-wrap items-center justify-between gap-3 px-4 py-3">
              <div className="min-w-0">
                <p className="flex flex-wrap items-center gap-2 font-medium">
                  <span>{item.modelo}</span>
                  {item.corrigido ? <Selo tom="neutro">Corrigido</Selo> : null}
                </p>
                <p className="text-sm text-muted-foreground">
                  {item.marca} · {item.capacidade_gb} GB · {item.cor} · {ROTULO_ESTADO[item.condicao]}
                </p>
                <p className="text-sm">
                  {preco(item.preco_pix)} · {item.quantidade} un
                </p>
              </div>
              <Button type="button" variant="outline" size="sm" onClick={() => setEditando(item)}>
                Corrigir
              </Button>
            </li>
          ))}
        </ul>
      )}

      <Sheet open={editando !== null} onOpenChange={(aberto) => (aberto ? undefined : fechar())}>
        <SheetContent className={cn("w-full gap-0 overflow-y-auto sm:max-w-md")}>
          {editando ? (
            <>
              <SheetHeader>
                <SheetTitle>Corrigir aparelho</SheetTitle>
                <SheetDescription>Preço e quantidade vêm do ERP.</SheetDescription>
              </SheetHeader>
              <div className="flex flex-col gap-4 p-4">
                <dl className="grid grid-cols-2 gap-2 rounded-lg bg-muted p-3 text-sm">
                  <dt className="text-muted-foreground">Preço</dt>
                  <dd className="text-right">{preco(editando.preco_pix)}</dd>
                  <dt className="text-muted-foreground">Quantidade</dt>
                  <dd className="text-right">{editando.quantidade} un</dd>
                </dl>
                {erroCorrecao ? (
                  <p role="alert" className="text-sm text-danger">
                    {erroCorrecao}
                  </p>
                ) : null}
                <FormularioAparelho
                  key={editando.sku}
                  inicial={{
                    modelo: editando.modelo,
                    marca: editando.marca,
                    capacidadeGb: editando.capacidade_gb,
                    condicao: editando.condicao,
                    cor: editando.cor,
                  }}
                  marcas={unicosOrdenados(resumo?.marcas ?? [], editando.marca)}
                  capacidadesGb={unicosOrdenados(resumo?.capacidades_gb ?? [], editando.capacidade_gb)}
                  modelosConhecidos={resumo?.modelos_conhecidos ?? []}
                  exigeTudo={false}
                  aoSalvar={(dados) => salvar(editando, dados)}
                  aoCancelar={fechar}
                />
              </div>
            </>
          ) : null}
        </SheetContent>
      </Sheet>
    </div>
  )
}
