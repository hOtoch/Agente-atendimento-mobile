"use client"

import { Check } from "lucide-react"
import { usePathname, useRouter, useSearchParams } from "next/navigation"
import { useCallback, useState, type ReactNode } from "react"

import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Progresso } from "@/components/ui/progresso"
import { Skeleton } from "@/components/ui/skeleton"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { api } from "@/lib/api"

import { AbaAtendimento } from "./aba-atendimento"
import { AbaNegocio } from "./aba-negocio"
import { AdiarReuniao } from "./adiar-reuniao"
import {
  GRADE_ESTOQUE,
  GRADE_MAPEAMENTO,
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
import {
  PASSOS,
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
        <CardDescription>
          Baixe o modelo, preencha no Excel e envie. Conferimos tudo antes de gravar.
        </CardDescription>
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
      return (
        <Adiavel
          passo={passo}
          c={c}
          planilha={<PlanilhaDaAba titulo="Planilha de estoque" tipo="estoque" c={c} />}
          preencher={
            <div className="flex flex-col gap-6">
              {grade(GRADE_ESTOQUE)}
              <FotosEstoque cliente={cliente} lojaId={lojaId} />
              {grade(GRADE_MAPEAMENTO)}
            </div>
          }
        />
      )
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

function IndicadorDaAba({
  completa,
  adiada,
  opcional,
}: {
  completa: boolean
  adiada: boolean
  opcional: boolean
}) {
  return (
    <>
      {completa ? (
        <>
          <Check aria-hidden="true" className="text-success" />
          <span className="sr-only">(concluída)</span>
        </>
      ) : null}
      {adiada ? <span className="text-xs font-normal text-muted-foreground">adiada</span> : null}
      {opcional && !completa ? (
        <span className="text-xs font-normal text-muted-foreground">opcional</span>
      ) : null}
    </>
  )
}

/** Onboarding guiado: 11 abas no topo (uma opcional), barra de progresso, perguntas de opção pronta e envio. */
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
  const indice = PASSOS.findIndex((p) => p.id === passo.id)
  const anterior = indice > 0 ? PASSOS[indice - 1] : null
  const proxima = indice < PASSOS.length - 1 ? PASSOS[indice + 1] : null
  const estadoAba = estadoDaAba(estado, passo.id)
  const pendencias = estadoAba && !estadoAba.completa && !estadoAba.adiada ? estadoAba.pendencias : []
  const contexto: Contexto = { cliente, lojaId, estado, aoSalvar: recarregar, aplicar, registrarSalvar }
  const voltar = anterior ? () => irPara(anterior.id) : undefined
  const continuar = proxima ? () => irPara(proxima.id) : undefined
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
    <div className="flex flex-col gap-6">
      <div className="flex flex-col gap-3">
        <div>
          <h2 className="font-heading text-xl font-semibold">Bem-vindo! Vamos colocar a sua loja no ar</h2>
          <p className="text-sm text-muted-foreground">
            Responda com calma: o que você salva fica guardado e dá para voltar depois.
          </p>
        </div>
        <Progresso atual={estado.concluidas} total={estado.total} rotulo="Progresso do onboarding" />
      </div>

      <Tabs value={passo.id} onValueChange={(v) => irPara(v as IdPasso)}>
        <div className="-mx-1 overflow-x-auto px-1 pb-2">
          <TabsList aria-label="Abas do onboarding" className="h-auto w-max gap-1 p-1">
            {PASSOS.map((p) => {
              const e = estadoDaAba(estado, p.id)
              const Icone = p.icone
              return (
                <TabsTrigger key={p.id} value={p.id} className="h-auto flex-none gap-2 px-3 py-2">
                  <Icone aria-hidden="true" />
                  {p.rotulo}
                  <IndicadorDaAba
                    completa={e?.completa ?? false}
                    adiada={e?.adiada ?? false}
                    opcional={p.opcional ?? false}
                  />
                </TabsTrigger>
              )
            })}
          </TabsList>
        </div>

        <TabsContent value={passo.id} className="flex min-w-0 flex-col gap-4">
          <div>
            <h2 className="text-lg font-semibold">{passo.titulo}</h2>
            <p className="text-sm text-muted-foreground">{passo.descricao}</p>
            {pendencias.map((p) => (
              <p key={p} className="mt-1 text-xs text-warning-foreground">
                {p}
              </p>
            ))}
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
        </TabsContent>
      </Tabs>
    </div>
  )
}
