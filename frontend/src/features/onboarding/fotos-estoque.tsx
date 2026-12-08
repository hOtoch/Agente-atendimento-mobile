"use client"

import { Trash2 } from "lucide-react"
import { useCallback, useEffect, useId, useRef, useState } from "react"

import { AjudaCampo } from "@/components/ui/ajuda-campo"
import { Button } from "@/components/ui/button"
import { Campo } from "@/components/ui/campo"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { EmptyState } from "@/components/ui/empty-state"
import { Input } from "@/components/ui/input"
import { Skeleton } from "@/components/ui/skeleton"
import { useToast } from "@/components/ui/toast"
import { mensagemDeErro } from "@/lib/api"

import type { Cliente } from "./grades"

export type FotoEstoque = {
  id: string
  modelo: string
  cor: string | null
  sku: string | null
  midia_url: string
  ordem: number
}

const LIMITE_POR_ITEM = 3
const TIPOS_ACEITOS = "image/jpeg,image/png,image/webp"

/** Para quem a foto vale: SKU, modelo + cor, ou o modelo em qualquer cor. */
export function rotuloDaFoto(f: Pick<FotoEstoque, "modelo" | "cor" | "sku">): string {
  if (f.sku) return `SKU ${f.sku} (${f.modelo})`
  if (f.cor) return `${f.modelo} · ${f.cor}`
  return `${f.modelo} (qualquer cor)`
}

function agrupar(fotos: FotoEstoque[]): { rotulo: string; fotos: FotoEstoque[] }[] {
  const grupos = new Map<string, FotoEstoque[]>()
  for (const f of fotos) {
    const rotulo = rotuloDaFoto(f)
    grupos.set(rotulo, [...(grupos.get(rotulo) ?? []), f])
  }
  return [...grupos].map(([rotulo, lista]) => ({
    rotulo,
    fotos: [...lista].sort((a, b) => a.ordem - b.ordem),
  }))
}

type Sugestoes = { modelos: string[]; cores: string[]; skus: string[] }

function unicos(valores: (string | undefined)[]): string[] {
  return [...new Set(valores.filter((v): v is string => !!v?.trim()))].sort()
}

async function carregarSugestoes(cliente: Cliente, lojaId: string): Promise<Sugestoes> {
  try {
    const { data, response } = await cliente.GET("/lojas/{loja_id}/config/estoque", {
      params: { path: { loja_id: lojaId } },
    })
    const linhas = response.ok && data ? data.estoque : []
    return {
      modelos: unicos(linhas.map((l) => l.modelo)),
      cores: unicos(linhas.map((l) => l.cor)),
      skus: unicos(linhas.map((l) => l.sku)),
    }
  } catch {
    return { modelos: [], cores: [], skus: [] }
  }
}

/**
 * Fotos dos aparelhos do estoque: o agente envia a foto do aparelho escolhido antes do preço.
 * Por modelo + cor (padrão) ou por SKU (foto real de um seminovo); até 3 por item.
 */
export function FotosEstoque({ cliente, lojaId }: { cliente: Cliente; lojaId: string }) {
  const toast = useToast()
  const idLista = useId()
  const entradaArquivo = useRef<HTMLInputElement>(null)
  const [fotos, setFotos] = useState<FotoEstoque[] | null>(null)
  const [falhaAoCarregar, setFalhaAoCarregar] = useState<string | null>(null)
  const [sugestoes, setSugestoes] = useState<Sugestoes>({ modelos: [], cores: [], skus: [] })
  const [modelo, setModelo] = useState("")
  const [cor, setCor] = useState("")
  const [sku, setSku] = useState("")
  const [arquivo, setArquivo] = useState<File | null>(null)
  const [erro, setErro] = useState<string | null>(null)
  const [enviando, setEnviando] = useState(false)
  const [removendo, setRemovendo] = useState<string | null>(null)

  const carregar = useCallback(async () => {
    try {
      const { data, response } = await cliente.GET("/lojas/{loja_id}/estoque/fotos", {
        params: { path: { loja_id: lojaId } },
      })
      if (!response.ok || !data) throw new Error("Não foi possível carregar as fotos.")
      setFotos(data.fotos)
      setFalhaAoCarregar(null)
    } catch (e) {
      setFalhaAoCarregar(e instanceof Error ? e.message : "Não foi possível carregar as fotos.")
    }
  }, [cliente, lojaId])

  useEffect(() => {
    // Carga inicial: o setState vem depois do await da API, nunca de forma síncrona.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    void carregar()
    void carregarSugestoes(cliente, lojaId).then(setSugestoes)
  }, [carregar, cliente, lojaId])

  async function enviar() {
    if (!modelo.trim()) {
      setErro("Informe o modelo do aparelho.")
      return
    }
    if (!arquivo) {
      setErro("Escolha a foto (JPEG, PNG ou WebP).")
      return
    }
    setErro(null)
    setEnviando(true)
    try {
      const corpo = new FormData()
      corpo.append("modelo", modelo.trim())
      if (cor.trim()) corpo.append("cor", cor.trim())
      if (sku.trim()) corpo.append("sku", sku.trim())
      corpo.append("arquivo", arquivo)
      const { error, response } = await cliente.POST("/lojas/{loja_id}/estoque/fotos", {
        params: { path: { loja_id: lojaId } },
        body: { arquivo: "", modelo: "" },
        bodySerializer: () => corpo,
      })
      if (!response.ok) {
        setErro(mensagemDeErro(error))
        return
      }
      toast.sucesso("Foto enviada.")
      setArquivo(null)
      if (entradaArquivo.current) entradaArquivo.current.value = ""
      await carregar()
    } catch {
      setErro("Não foi possível enviar a foto. Verifique a conexão e tente de novo.")
    } finally {
      setEnviando(false)
    }
  }

  async function remover(foto: FotoEstoque) {
    setRemovendo(foto.id)
    try {
      const { response } = await cliente.DELETE("/lojas/{loja_id}/estoque/fotos/{foto_id}", {
        params: { path: { loja_id: lojaId, foto_id: foto.id } },
      })
      if (!response.ok && response.status !== 404) {
        toast.erro("Não foi possível remover a foto.")
        return
      }
      await carregar()
    } catch {
      toast.erro("Não foi possível remover a foto.")
    } finally {
      setRemovendo(null)
    }
  }

  const grupos = fotos ? agrupar(fotos) : []

  return (
    <Card>
      <CardHeader>
        <CardTitle>Fotos dos aparelhos</CardTitle>
        <CardDescription>
          O agente envia a foto do aparelho escolhido antes de falar do preço.
        </CardDescription>
        <AjudaCampo rotulo="Fotos dos aparelhos">
          Suba até {LIMITE_POR_ITEM} fotos por modelo e cor; informe o SKU para usar a foto real de um
          seminovo específico.
        </AjudaCampo>
      </CardHeader>
      <CardContent className="flex flex-col gap-4">
        {falhaAoCarregar ? (
          <p role="alert" className="text-sm text-danger">
            {falhaAoCarregar}
          </p>
        ) : fotos === null ? (
          <div aria-busy="true" className="flex flex-col gap-2">
            <Skeleton className="h-16 w-full" />
            <Skeleton className="h-16 w-full" />
          </div>
        ) : grupos.length === 0 ? (
          <EmptyState
            title="Nenhuma foto ainda"
            description="Sem foto, o agente segue a conversa normalmente, só com texto."
          />
        ) : (
          <ul className="flex flex-col gap-3">
            {grupos.map((g) => (
              <li key={g.rotulo} className="flex flex-col gap-2 rounded-lg border border-border p-3">
                <p className="text-sm font-medium">{g.rotulo}</p>
                <div className="flex flex-wrap gap-3">
                  {g.fotos.map((f, i) => (
                    <div key={f.id} className="flex flex-col items-start gap-1">
                      {/* eslint-disable-next-line @next/next/no-img-element -- foto da própria loja, servida pela API */}
                      <img
                        src={f.midia_url}
                        alt={`Foto ${i + 1} de ${g.rotulo}`}
                        className="size-24 rounded-md border border-border object-cover"
                      />
                      <Button
                        variant="ghost"
                        size="xs"
                        disabled={removendo === f.id}
                        aria-label={`Remover foto ${i + 1} de ${g.rotulo}`}
                        onClick={() => void remover(f)}
                      >
                        <Trash2 aria-hidden="true" />
                        Remover
                      </Button>
                    </div>
                  ))}
                </div>
              </li>
            ))}
          </ul>
        )}

        <form
          className="grid gap-3 sm:grid-cols-2"
          onSubmit={(e) => {
            e.preventDefault()
            void enviar()
          }}
        >
          <Campo label="Modelo">
            {(p) => (
              <Input
                {...p}
                list={`${idLista}-modelos`}
                value={modelo}
                onChange={(e) => setModelo(e.target.value)}
                placeholder="iPhone 16"
              />
            )}
          </Campo>
          <Campo label="Cor (opcional)" dica="Sem cor, a foto vale para o modelo em qualquer cor.">
            {(p) => (
              <Input
                {...p}
                list={`${idLista}-cores`}
                value={cor}
                onChange={(e) => setCor(e.target.value)}
                placeholder="Preto"
              />
            )}
          </Campo>
          <Campo label="SKU (opcional)" dica="Só para a foto real de um aparelho específico.">
            {(p) => (
              <Input
                {...p}
                list={`${idLista}-skus`}
                value={sku}
                onChange={(e) => setSku(e.target.value)}
              />
            )}
          </Campo>
          <Campo label="Foto" dica="JPEG, PNG ou WebP.">
            {(p) => (
              <Input
                {...p}
                ref={entradaArquivo}
                type="file"
                accept={TIPOS_ACEITOS}
                onChange={(e) => setArquivo(e.target.files?.[0] ?? null)}
              />
            )}
          </Campo>
          <datalist id={`${idLista}-modelos`}>
            {sugestoes.modelos.map((m) => (
              <option key={m} value={m} />
            ))}
          </datalist>
          <datalist id={`${idLista}-cores`}>
            {sugestoes.cores.map((c) => (
              <option key={c} value={c} />
            ))}
          </datalist>
          <datalist id={`${idLista}-skus`}>
            {sugestoes.skus.map((s) => (
              <option key={s} value={s} />
            ))}
          </datalist>
          {erro ? (
            <p role="alert" className="text-sm text-danger sm:col-span-2">
              {erro}
            </p>
          ) : null}
          <div className="sm:col-span-2">
            <Button type="submit" disabled={enviando}>
              {enviando ? "Enviando…" : "Enviar foto"}
            </Button>
          </div>
        </form>
      </CardContent>
    </Card>
  )
}
