"use client"

import { CheckCheck } from "lucide-react"
import Link from "next/link"
import { useState } from "react"

import { Button, buttonVariants } from "@/components/ui/button"
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog"
import { EmptyState } from "@/components/ui/empty-state"
import { Selo } from "@/components/ui/selo"
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from "@/components/ui/sheet"
import { Skeleton } from "@/components/ui/skeleton"
import { toast } from "@/components/ui/toast"
import type { Cliente } from "@/features/onboarding/grades"
import { api } from "@/lib/api"

import { CabecalhoEstoqueErp } from "./cabecalho-estoque-erp"
import { FormularioAparelho, type DadosAparelho } from "./formulario-aparelho"
import { ROTULO_MOTIVO, type CodigoMotivo } from "./rotulos"
import {
  useCadastroErp,
  type CampoClassificacao,
  type DadosConfirmacao,
  type PendenteCadastro,
  type ResultadoAcao,
} from "./use-cadastro-erp"

type Sugestao = PendenteCadastro["sugestao"]

const ROTULO_CONDICAO = { novo: "Novo", seminovo: "Seminovo" } as const
const FORMATO_PRECO = new Intl.NumberFormat("pt-BR", { style: "currency", currency: "BRL" })

function formatarPreco(preco: string | null): string | null {
  if (preco === null) return null
  const valor = Number(preco)
  return Number.isFinite(valor) ? FORMATO_PRECO.format(valor) : null
}

/** "Modelo · marca · capacidade · estado · cor", só com o que a IA sugeriu. */
function textoSugestao(s: NonNullable<Sugestao>): string {
  return [
    s.modelo,
    s.marca,
    s.capacidade_gb != null ? `${s.capacidade_gb} GB` : null,
    s.condicao ? ROTULO_CONDICAO[s.condicao] : null,
    s.cor,
  ]
    .filter(Boolean)
    .join(" · ")
}

function paraConfirmacao(s: NonNullable<Sugestao>): DadosConfirmacao | null {
  if (!s.modelo || !s.marca || s.capacidade_gb == null || !s.condicao) return null
  return {
    modelo: s.modelo,
    marca: s.marca,
    capacidade_gb: s.capacidade_gb,
    condicao: s.condicao,
    ...(s.cor ? { cor: s.cor } : {}),
  }
}

/** Valor inicial do formulário: o que o código já resolveu e, no resto, o que a IA sugeriu. */
function inicialDoFormulario(p: PendenteCadastro): DadosAparelho {
  const { parcial, sugestao } = p
  return {
    modelo: parcial.modelo ?? sugestao?.modelo ?? undefined,
    marca: parcial.marca ?? sugestao?.marca ?? undefined,
    capacidadeGb: parcial.capacidade_gb ?? sugestao?.capacidade_gb ?? undefined,
    condicao: parcial.condicao ?? sugestao?.condicao ?? undefined,
    cor: parcial.cor ?? sugestao?.cor ?? undefined,
  }
}

function rotuloMotivo(codigo: string): string {
  return ROTULO_MOTIVO[codigo as CodigoMotivo] ?? codigo
}

type Pergunta = { campo: CampoClassificacao; texto: string; frase: string }

/** Pergunta de classificação do item (só quando o servidor marcou o motivo e há texto para classificar). */
function perguntasDoItem(p: PendenteCadastro): Pergunta[] {
  const perguntas: Pergunta[] = []
  if (p.motivos.includes("tipo_nao_classificado") && p.tipo) {
    perguntas.push({ campo: "tipo", texto: p.tipo, frase: `${p.tipo} é celular?` })
  }
  if (p.motivos.includes("disponibilidade_nao_classificada") && p.disponibilidade) {
    perguntas.push({
      campo: "disponibilidade",
      texto: p.disponibilidade,
      frase: `'${p.disponibilidade}' está à venda?`,
    })
  }
  return perguntas
}

function Esqueleto() {
  return (
    <div role="status" aria-label="Carregando" className="flex flex-col gap-3">
      <span className="sr-only">Carregando...</span>
      <Skeleton className="h-24 w-full" />
      <Skeleton className="h-24 w-full" />
    </div>
  )
}

type CartaoProps = {
  item: PendenteCadastro
  ocupado: boolean
  aoConfirmar: () => void
  aoEditar: () => void
  aoNaoCelular: () => void
  aoClassificar: (campo: CampoClassificacao, texto: string, valor: boolean) => void
}

function CartaoPendente({ item, ocupado, aoConfirmar, aoEditar, aoNaoCelular, aoClassificar }: CartaoProps) {
  const preco = formatarPreco(item.preco)
  const perguntas = perguntasDoItem(item)
  return (
    <li aria-label={item.descricao} className="flex flex-col gap-3 rounded-lg border border-border bg-card p-4">
      <div className="flex flex-col gap-1">
        <h3 className="font-heading text-base font-semibold">{item.descricao}</h3>
        <p className="text-sm text-muted-foreground">
          {[item.tipo, item.disponibilidade, preco, `${item.quantidade} un`].filter(Boolean).join(" · ")}
        </p>
      </div>

      <ul aria-label="Motivos" className="flex flex-wrap gap-x-4 gap-y-1">
        {item.motivos.map((m) => (
          <li key={m}>
            <Selo tom="aviso">{rotuloMotivo(m)}</Selo>
          </li>
        ))}
      </ul>

      <p className="text-sm">{item.sugestao ? textoSugestao(item.sugestao) : "A IA ainda não analisou"}</p>

      {perguntas.map((q) => (
        <div key={q.campo} className="flex flex-wrap items-center gap-2 rounded-lg bg-muted p-3">
          <span className="text-sm font-medium">{q.frase}</span>
          <Button type="button" size="sm" disabled={ocupado} onClick={() => aoClassificar(q.campo, q.texto, true)}>
            Sim
          </Button>
          <Button
            type="button"
            size="sm"
            variant="outline"
            disabled={ocupado}
            onClick={() => aoClassificar(q.campo, q.texto, false)}
          >
            Não
          </Button>
        </div>
      ))}

      <div className="flex flex-wrap gap-2">
        {item.sugestao_completa ? (
          <Button type="button" disabled={ocupado} onClick={aoConfirmar}>
            Confirmar
          </Button>
        ) : null}
        <Button type="button" variant="outline" disabled={ocupado} onClick={aoEditar}>
          Editar
        </Button>
        <Button type="button" variant="ghost" disabled={ocupado} onClick={aoNaoCelular}>
          Não é celular
        </Button>
      </div>
    </li>
  )
}

type DialogoLoteProps = {
  itens: PendenteCadastro[]
  enviando: boolean
  aoConfirmar: () => void
  aoFechar: () => void
}

function DialogoConfirmarTodas({ itens, enviando, aoConfirmar, aoFechar }: DialogoLoteProps) {
  return (
    <Dialog open onOpenChange={(aberto) => (aberto || enviando ? undefined : aoFechar())}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Confirmar sugestões completas</DialogTitle>
          <DialogDescription>Estes aparelhos entram no estoque.</DialogDescription>
        </DialogHeader>
        <ul className="flex max-h-72 flex-col gap-2 overflow-y-auto">
          {itens.map((p) => (
            <li key={p.erp_produto_id} className="text-sm">
              <span className="font-medium">{p.descricao}</span>
              {p.sugestao ? <span className="block text-muted-foreground">{textoSugestao(p.sugestao)}</span> : null}
            </li>
          ))}
        </ul>
        <DialogFooter>
          <Button type="button" variant="outline" disabled={enviando} onClick={aoFechar}>
            Cancelar
          </Button>
          <Button type="button" disabled={enviando} aria-busy={enviando} onClick={aoConfirmar}>
            Confirmar
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}

export type PendentesProps = { lojaId: string; cliente?: Cliente }

/** Aba Pendentes: aparelhos do ERP que esperam revisão, com sugestão da IA e as ações da fila. */
export function Pendentes({ lojaId, cliente = api }: PendentesProps) {
  const cadastro = useCadastroErp(cliente, lojaId)
  const { resumo, carregando, erro, semConexao } = cadastro
  const [ocupados, setOcupados] = useState<number[]>([])
  const [sincronizando, setSincronizando] = useState(false)
  const [aviso, setAviso] = useState<string | null>(null)
  const [falha, setFalha] = useState<string | null>(null)
  const [editando, setEditando] = useState<PendenteCadastro | null>(null)
  const [recusados, setRecusados] = useState<string[]>([])
  const [tentativa, setTentativa] = useState(0)
  const [loteAberto, setLoteAberto] = useState(false)
  const [enviandoLote, setEnviandoLote] = useState(false)

  const pendentes = resumo?.pendentes ?? []
  const completos = pendentes.filter((p) => p.sugestao_completa)

  /** Roda uma ação do item (botões do item desligados) e trata o erro comum. Devolve se deu certo. */
  async function agir<T>(id: number, chamada: () => Promise<ResultadoAcao<T>>): Promise<ResultadoAcao<T>> {
    setAviso(null)
    setFalha(null)
    setOcupados((o) => [...o, id])
    try {
      const r = await chamada()
      if (!r.ok) {
        if (r.codigo === "ja_resolvido") setAviso("Este item já foi resolvido")
        else if (r.codigo !== "confirmacao_incompleta") setFalha(r.mensagem)
      }
      return r
    } finally {
      setOcupados((o) => o.filter((x) => x !== id))
    }
  }

  function confirmarSugestao(p: PendenteCadastro) {
    const dados = p.sugestao ? paraConfirmacao(p.sugestao) : null
    if (!dados) return
    void agir(p.erp_produto_id, () => cadastro.confirmar(p.erp_produto_id, dados))
  }

  function abrirEdicao(p: PendenteCadastro) {
    setRecusados([])
    setTentativa((t) => t + 1)
    setEditando(p)
  }

  async function salvarEdicao(p: PendenteCadastro, d: DadosAparelho) {
    if (!d.modelo || !d.marca || d.capacidadeGb == null || !d.condicao) return
    const r = await agir(p.erp_produto_id, () =>
      cadastro.confirmar(p.erp_produto_id, {
        modelo: d.modelo as string,
        marca: d.marca as string,
        capacidade_gb: d.capacidadeGb as number,
        condicao: d.condicao as NonNullable<DadosAparelho["condicao"]>,
        ...(d.cor ? { cor: d.cor } : {}),
      }),
    )
    if (r.ok || r.codigo === "ja_resolvido") {
      setEditando(null)
    } else if (r.codigo === "confirmacao_incompleta") {
      setRecusados(r.motivos)
      setTentativa((t) => t + 1)
    } else {
      setEditando(null)
    }
  }

  async function confirmarLote() {
    setEnviandoLote(true)
    setAviso(null)
    setFalha(null)
    const r = await cadastro.confirmarSugestoes(completos.map((p) => p.erp_produto_id))
    setEnviandoLote(false)
    setLoteAberto(false)
    if (r.ok) {
      const n = r.dados.entraram
      setAviso(n === 1 ? "1 aparelho entrou" : `${n} aparelhos entraram`)
    } else {
      setFalha(r.mensagem)
    }
  }

  async function sincronizar() {
    setSincronizando(true)
    setAviso(null)
    setFalha(null)
    try {
      const { response } = await cliente.POST("/lojas/{loja_id}/config/erp/sincronizar", {
        params: { path: { loja_id: lojaId } },
      })
      if (!response.ok) toast.erro("Não foi possível sincronizar agora.")
    } catch {
      toast.erro("Não foi possível sincronizar. Tente de novo.")
    } finally {
      await cadastro.recarregar()
      setSincronizando(false)
    }
  }

  const cabecalho = (
    <CabecalhoEstoqueErp
      abaAtiva="pendentes"
      pendentes={pendentes.length}
      ultimaSincronizacao={resumo?.ultima_sincronizacao_em ?? null}
      sincronizando={sincronizando}
      aoSincronizar={() => void sincronizar()}
    />
  )

  let corpo
  if (carregando) {
    corpo = <Esqueleto />
  } else if (semConexao) {
    corpo = (
      <EmptyState
        title="Conecte o ERP em Ajustes"
        action={
          <Link href="/configuracoes?ajuste=erp" className={buttonVariants({ variant: "default" })}>
            Abrir Ajustes
          </Link>
        }
      />
    )
  } else if (erro && !resumo) {
    corpo = (
      <p role="alert" className="text-sm text-danger">
        {erro}
      </p>
    )
  } else if (pendentes.length === 0) {
    corpo = <EmptyState title="Nenhum aparelho esperando revisão" />
  } else {
    corpo = (
      <div className="flex flex-col gap-4">
        {completos.length > 0 ? (
          <div>
            <Button type="button" variant="outline" onClick={() => setLoteAberto(true)}>
              <CheckCheck aria-hidden />
              Confirmar todas as sugestões completas
            </Button>
          </div>
        ) : null}
        <ul aria-label="Aparelhos pendentes" className="flex flex-col gap-3">
          {pendentes.map((p) => (
            <CartaoPendente
              key={p.erp_produto_id}
              item={p}
              ocupado={ocupados.includes(p.erp_produto_id)}
              aoConfirmar={() => confirmarSugestao(p)}
              aoEditar={() => abrirEdicao(p)}
              aoNaoCelular={() => void agir(p.erp_produto_id, () => cadastro.naoCelular(p.erp_produto_id))}
              aoClassificar={(campo, texto, valor) =>
                void agir(p.erp_produto_id, () => cadastro.classificar(campo, texto, valor))
              }
            />
          ))}
        </ul>
      </div>
    )
  }

  return (
    <section>
      {cabecalho}
      {aviso ? (
        <p role="status" className="mb-4 text-sm font-medium">
          {aviso}
        </p>
      ) : null}
      {falha ? (
        <p role="alert" className="mb-4 text-sm text-danger">
          {falha}
        </p>
      ) : null}
      {corpo}

      {loteAberto ? (
        <DialogoConfirmarTodas
          itens={completos}
          enviando={enviandoLote}
          aoConfirmar={() => void confirmarLote()}
          aoFechar={() => setLoteAberto(false)}
        />
      ) : null}

      <Sheet open={editando !== null} onOpenChange={(aberto) => (aberto ? undefined : setEditando(null))}>
        <SheetContent className="w-full gap-0 overflow-y-auto sm:max-w-xl">
          <SheetHeader>
            <SheetTitle>Editar aparelho</SheetTitle>
            <SheetDescription>{editando?.descricao ?? ""}</SheetDescription>
          </SheetHeader>
          {editando && resumo ? (
            <div className="p-4 pt-0">
              <FormularioAparelho
                key={tentativa}
                inicial={inicialDoFormulario(editando)}
                marcas={resumo.marcas}
                capacidadesGb={resumo.capacidades_gb}
                modelosConhecidos={resumo.modelos_conhecidos}
                exigeTudo
                erroCampos={recusados}
                aoSalvar={(d) => salvarEdicao(editando, d)}
                aoCancelar={() => setEditando(null)}
              />
            </div>
          ) : null}
        </SheetContent>
      </Sheet>
    </section>
  )
}
