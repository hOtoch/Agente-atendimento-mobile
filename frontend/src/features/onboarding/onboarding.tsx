"use client"

import { usePathname, useRouter, useSearchParams } from "next/navigation"
import { useCallback, useEffect, useState, type ReactNode } from "react"

import { AjudaBotao, AjudaCampo, AjudaTexto, useAjuda } from "@/components/ui/ajuda-campo"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Skeleton } from "@/components/ui/skeleton"
import { TrilhaEtapas } from "@/components/ui/trilha-etapas"
import { api } from "@/lib/api"

import { AbaAtendimento } from "./aba-atendimento"
import { AbaNegocio } from "./aba-negocio"
import { AdiarReuniao } from "./adiar-reuniao"
import {
  GRADE_ESTOQUE,
  GRADE_TAXAS,
  GRADE_TROCA,
  GRADE_VENDEDORES,
  type Cliente,
} from "./grades"
import { FotosEstoque } from "./fotos-estoque"
import { ImportarPlanilha } from "./importar-planilha"
import { ImportarVendedoresErp } from "./importar-vendedores-erp"
import { PassoGrade } from "./passo-grade"
import { PassoPagamento } from "./passo-pagamento"
import { PassoPerfil } from "./passo-perfil"
import { PassoPreco } from "./passo-preco"
import { PassoWhatsapp } from "./passo-whatsapp"
import { QuadroEstoqueErp } from "./quadro-estoque-erp"
import { itensDaTrilha, proximaQueFalta, vizinhas } from "./capitulos"
import {
  estadoDaAba,
  passoPorId,
  primeiroPendente,
  type EstadoOnboarding,
  type IdPasso,
  type Passo,
} from "./passos"
import { RevisaoEnvio } from "./revisao-envio"
import { RodapeAba } from "./rodape-aba"
import type { RegistrarSalvar, SalvarAba } from "./salvar-aba"
import { useOnboarding } from "./use-onboarding"

type Contexto = {
  cliente: Cliente
  lojaId: string
  estado: EstadoOnboarding
  /** Depois de salvar uma grade ou formulário: busca o estado de novo. */
  aoSalvar: () => void
  /** Estado devolvido por um PUT/POST. */
  aplicar: (estado: EstadoOnboarding) => void
  /** Os passos com formulário/grade entregam o salvar ao rodapé "Salvar e continuar". */
  registrarSalvar: RegistrarSalvar
}

function PlanilhaDaAba({
  titulo,
  tipo,
  c,
}: {
  titulo: string
  tipo: "taxas" | "troca" | "estoque"
  c: Contexto
}) {
  return (
    <Card>
      <CardHeader>
        <CardTitle>{titulo}</CardTitle>
        <CardDescription>Baixe o modelo, preencha no Excel e envie.</CardDescription>
        <AjudaCampo rotulo={titulo}>Conferimos tudo antes de gravar.</AjudaCampo>
      </CardHeader>
      <CardContent>
        <ImportarPlanilha tipo={tipo} lojaId={c.lojaId} cliente={c.cliente} aoAplicar={c.aoSalvar} />
      </CardContent>
    </Card>
  )
}

function Adiavel({
  passo,
  c,
  planilha,
  preencher,
  rotuloPreencher,
}: {
  passo: Passo
  c: Contexto
  planilha?: ReactNode
  preencher: ReactNode
  rotuloPreencher?: string
}) {
  return (
    <AdiarReuniao
      aba={passo.id}
      estado={c.estado}
      cliente={c.cliente}
      lojaId={c.lojaId}
      aoAtualizar={c.aplicar}
      planilha={planilha}
      preencher={preencher}
      rotuloPreencher={rotuloPreencher}
    />
  )
}

type EstoqueDaEtapa = { origem: "erp" | "loja"; quantidade: number }

/**
 * Estoque e fotos: a loja com ERP tem o estoque regravado pela sincronização, então a grade e a planilha
 * dão lugar ao quadro do ERP. A origem vem de `GET /config/estoque`.
 */
function EtapaEstoque({
  passo,
  c,
  grade,
}: {
  passo: Passo
  c: Contexto
  grade: (definicao: Parameters<typeof PassoGrade>[0]["definicao"]) => ReactNode
}) {
  const { cliente, lojaId } = c
  const [estoque, setEstoque] = useState<EstoqueDaEtapa | null>(null)
  const [falhou, setFalhou] = useState(false)
  const [tentativa, setTentativa] = useState(0)

  useEffect(() => {
    let ativo = true
    async function buscar() {
      try {
        const { data, response } = await cliente.GET("/lojas/{loja_id}/config/estoque", {
          params: { path: { loja_id: lojaId } },
        })
        if (!ativo) return
        if (response.ok && data) setEstoque({ origem: data.origem, quantidade: data.estoque.length })
        else setFalhou(true)
      } catch {
        if (ativo) setFalhou(true)
      }
    }
    void buscar()
    return () => {
      ativo = false
    }
  }, [cliente, lojaId, tentativa])

  if (falhou) {
    return (
      <div role="alert" className="flex flex-col items-start gap-2">
        <p className="text-sm text-danger">Não foi possível carregar o estoque</p>
        <Button
          variant="outline"
          size="sm"
          onClick={() => {
            setFalhou(false)
            setTentativa((n) => n + 1)
          }}
        >
          Tentar de novo
        </Button>
      </div>
    )
  }
  if (!estoque) return <Skeleton className="h-40 w-full" />

  if (estoque.origem === "erp") {
    return (
      <Adiavel
        passo={passo}
        c={c}
        rotuloPreencher="Ver o estoque do ERP"
        preencher={
          <div className="flex flex-col gap-6">
            <QuadroEstoqueErp cliente={cliente} lojaId={lojaId} quantidade={estoque.quantidade} />
            <FotosEstoque cliente={cliente} lojaId={lojaId} />
          </div>
        }
      />
    )
  }
  return (
    <Adiavel
      passo={passo}
      c={c}
      planilha={<PlanilhaDaAba titulo="Planilha de estoque" tipo="estoque" c={c} />}
      preencher={
        <div className="flex flex-col gap-6">
          {grade(GRADE_ESTOQUE)}
          <FotosEstoque cliente={cliente} lojaId={lojaId} />
        </div>
      }
    />
  )
}

/** O que cada aba mostra; os passos de configuração (perfil, preço, pagamento, grades) seguem iguais. */
function ConteudoDaAba({
  passo,
  c,
  aoIrParaAba,
}: {
  passo: Passo
  c: Contexto
  aoIrParaAba: (aba: IdPasso) => void
}) {
  const { cliente, lojaId, aoSalvar, registrarSalvar } = c
  const grade = (definicao: Parameters<typeof PassoGrade>[0]["definicao"]) => (
    <PassoGrade
      definicao={definicao}
      cliente={cliente}
      lojaId={lojaId}
      aoSalvar={aoSalvar}
      registrarSalvar={registrarSalvar}
    />
  )
  switch (passo.id) {
    case "negocio":
      return null // renderizado em `Aba`, com o próprio rodapé
    case "loja":
      return (
        <PassoPerfil
          cliente={cliente}
          lojaId={lojaId}
          aoSalvar={aoSalvar}
          registrarSalvar={registrarSalvar}
        />
      )
    case "vendedores":
      return (
        <PassoGrade
          definicao={GRADE_VENDEDORES}
          cliente={cliente}
          lojaId={lojaId}
          aoSalvar={aoSalvar}
          registrarSalvar={registrarSalvar}
          mostrarSoma
          acoes={(recarregar) => (
            <ImportarVendedoresErp cliente={cliente} lojaId={lojaId} aoImportar={recarregar} />
          )}
        />
      )
    case "preco":
      return (
        <PassoPreco
          cliente={cliente}
          lojaId={lojaId}
          aoSalvar={aoSalvar}
          registrarSalvar={registrarSalvar}
        />
      )
    case "pagamento":
      return (
        <PassoPagamento
          cliente={cliente}
          lojaId={lojaId}
          aoSalvar={aoSalvar}
          registrarSalvar={registrarSalvar}
        />
      )
    case "taxas":
      return (
        <Adiavel
          passo={passo}
          c={c}
          planilha={<PlanilhaDaAba titulo="Planilha de taxas" tipo="taxas" c={c} />}
          preencher={grade(GRADE_TAXAS)}
        />
      )
    case "troca":
      return (
        <Adiavel
          passo={passo}
          c={c}
          planilha={<PlanilhaDaAba titulo="Planilha da tabela de troca" tipo="troca" c={c} />}
          preencher={grade(GRADE_TROCA)}
        />
      )
    case "estoque":
      return <EtapaEstoque passo={passo} c={c} grade={grade} />
    case "whatsapp":
      return (
        <Adiavel
          passo={passo}
          c={c}
          preencher={<PassoWhatsapp cliente={cliente} lojaId={lojaId} />}
          rotuloPreencher="Conectar agora pelo QR"
        />
      )
    case "atendimento":
      return <AbaAtendimento cliente={cliente} lojaId={lojaId} aoEnviado={aoSalvar} />
    case "revisao":
      return (
        <RevisaoEnvio
          estado={c.estado}
          cliente={cliente}
          lojaId={lojaId}
          aoAtualizar={c.aplicar}
          aoIrParaAba={aoIrParaAba}
        />
      )
  }
}

/** Título da etapa com o "?" ao lado: o texto de apoio só aparece quando o dono abre a ajuda. */
function TituloDaEtapa({ passo }: { passo: Passo }) {
  const { aberta, textoId, alternar } = useAjuda()
  return (
    <>
      <div className="flex items-center gap-2">
        <h2 className="text-lg font-semibold">{passo.titulo}</h2>
        <AjudaBotao rotulo={passo.titulo} aberta={aberta} textoId={textoId} aoAlternar={alternar} />
      </div>
      <AjudaTexto id={textoId} aberta={aberta} className="mt-1">
        {passo.descricao}
      </AjudaTexto>
    </>
  )
}

/** O que falta na etapa: uma pendência aparece inteira; várias viram "Faltam N itens" com a lista no "?". */
function Pendencias({ itens }: { itens: string[] }) {
  if (itens.length === 0) return null
  if (itens.length === 1) return <p className="mt-1 text-xs text-warning-foreground">{itens[0]}</p>
  return (
    <div className="mt-1 flex flex-col gap-1">
      <p className="text-xs text-warning-foreground">Faltam {itens.length} itens nesta etapa.</p>
      <AjudaCampo rotulo="O que falta nesta etapa">
        <ul className="list-disc pl-4">
          {itens.map((item) => (
            <li key={item}>{item}</li>
          ))}
        </ul>
      </AjudaCampo>
    </div>
  )
}

/** Onboarding guiado: a trilha das 11 etapas à esquerda (no celular, a barra "Etapa N de 11"), a etapa aberta à direita. */
export function Onboarding({ lojaId, cliente = api }: { lojaId: string; cliente?: Cliente }) {
  const pathname = usePathname()
  const router = useRouter()
  const passoDaUrl = passoPorId(useSearchParams().get("passo"))?.id ?? null
  const { estado, falha, recarregar, aplicar } = useOnboarding(cliente, lojaId)
  const [escolhida, setEscolhida] = useState<IdPasso | null>(passoDaUrl)
  const [urlVista, setUrlVista] = useState(passoDaUrl)
  // Salvar de cada passo montado (grades, perfil, preço, pagamento): o rodapé salva todos e só avança se todos deram certo.
  const [salvadores, setSalvadores] = useState<Record<string, SalvarAba>>({})
  const [salvandoRodape, setSalvandoRodape] = useState(false)

  const registrarSalvar = useCallback<RegistrarSalvar>((id, salvar) => {
    setSalvadores((atual) => {
      if (!salvar) {
        if (!(id in atual)) return atual
        const resto = { ...atual }
        delete resto[id]
        return resto
      }
      return { ...atual, [id]: salvar }
    })
  }, [])

  // `?passo=` mudou por fora (ex.: link do aviso no topo): acompanha.
  if (passoDaUrl !== urlVista) {
    setUrlVista(passoDaUrl)
    if (passoDaUrl) setEscolhida(passoDaUrl)
  }
  // Sem `?passo=`: abre a primeira pendente uma vez só (salvar não pode "pular" a aba sozinho).
  if (!escolhida && estado) setEscolhida(primeiroPendente(estado).id)

  const irPara = useCallback(
    (id: IdPasso) => {
      setEscolhida(id)
      router.replace(`${pathname}?passo=${id}`, { scroll: false })
      recarregar()
    },
    [pathname, router, recarregar],
  )

  if (!estado) {
    return falha ? (
      <p role="alert" className="text-sm text-danger">
        Não foi possível carregar o progresso do onboarding. Recarregue a página.
      </p>
    ) : (
      <Skeleton className="h-40 w-full" />
    )
  }

  const passo = passoPorId(escolhida) ?? primeiroPendente(estado)
  // A ordem é a dos capítulos, não a de `PASSOS` (o servidor põe Atendimento depois do WhatsApp).
  const { anterior } = vizinhas(passo.id)
  const estadoAba = estadoDaAba(estado, passo.id)
  const pendencias = estadoAba && !estadoAba.completa && !estadoAba.adiada ? estadoAba.pendencias : []
  const contexto: Contexto = { cliente, lojaId, estado, aoSalvar: recarregar, aplicar, registrarSalvar }
  const voltar = anterior ? () => irPara(anterior) : undefined
  // Continuar leva à próxima etapa que ainda falta (não à vizinha); a Revisão é o fim da trilha.
  const continuar = passo.id === "revisao" ? undefined : () => irPara(proximaQueFalta(estado, passo.id))
  const pularOpcional = passo.opcional && !estadoAba?.completa
  const funcoesSalvar = Object.values(salvadores)
  const temSalvar = funcoesSalvar.length > 0

  const rotuloContinuar = temSalvar ? "Salvar e continuar" : pularOpcional ? "Pular por agora" : "Continuar"

  async function salvarEContinuar() {
    setSalvandoRodape(true)
    try {
      const resultados = await Promise.all(funcoesSalvar.map((salvar) => salvar()))
      if (resultados.every(Boolean)) continuar?.()
    } finally {
      setSalvandoRodape(false)
    }
  }

  return (
    <div className="flex flex-col gap-5 lg:flex-row lg:items-start lg:gap-8">
      <TrilhaEtapas
        grupos={itensDaTrilha(estado, passo.id)}
        progresso={{ atual: estado.concluidas, total: estado.total }}
        aoEscolher={(id) => irPara(id as IdPasso)}
        rotulo="Etapas do onboarding"
        className="lg:sticky lg:top-4 lg:shrink-0"
      />

      <section aria-label={passo.titulo} className="flex min-w-0 flex-1 flex-col gap-4">
        <div>
          <TituloDaEtapa key={passo.id} passo={passo} />
          <Pendencias itens={passo.id === "negocio" ? [] : pendencias} />
        </div>

        {passo.id === "negocio" ? (
          <AbaNegocio
            key={passo.id}
            cliente={cliente}
            lojaId={lojaId}
            negocio={estado.negocio}
            editavel={estado.negocio_editavel}
            aoSalvar={aplicar}
            aoContinuar={() => continuar?.()}
            aoVoltar={voltar}
          />
        ) : (
          <>
            <ConteudoDaAba key={passo.id} passo={passo} c={contexto} aoIrParaAba={irPara} />
            <RodapeAba
              aoVoltar={voltar}
              aoContinuar={temSalvar ? () => void salvarEContinuar() : continuar}
              rotuloContinuar={rotuloContinuar}
              salvando={salvandoRodape}
            />
          </>
        )}
      </section>
    </div>
  )
}
