"use client"

import { Check } from "lucide-react"
import { usePathname, useRouter, useSearchParams } from "next/navigation"
import { useCallback, useState, type ReactNode } from "react"

import { AjudaCampo } from "@/components/ui/ajuda-campo"
import { Button } from "@/components/ui/button"
import { Capitulos } from "@/components/ui/capitulos"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Progresso } from "@/components/ui/progresso"
import { Skeleton } from "@/components/ui/skeleton"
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
  CAPITULOS,
  abaAoEscolherCapitulo,
  capituloDaAba,
  estadoDosCapitulos,
  vizinhas,
  type IdCapitulo,
} from "./capitulos"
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

/** Fileira de marcadores das etapas do capítulo atual: ✓ quando completas, "adiada"/"opcional" como na etapa. */
function MarcadoresDasEtapas({
  capitulo,
  estado,
  atual,
  aoEscolher,
}: {
  capitulo: (typeof CAPITULOS)[number]
  estado: EstadoOnboarding
  atual: IdPasso
  aoEscolher: (aba: IdPasso) => void
}) {
  return (
    <nav aria-label={`Etapas de ${capitulo.titulo}`}>
      <ol className="flex flex-wrap gap-1.5">
        {capitulo.abas.map((id) => {
          const passo = passoPorId(id)
          const e = estadoDaAba(estado, id)
          if (!passo) return null
          const completa = e?.completa ?? false
          const adiada = e?.adiada ?? false
          const opcional = (passo.opcional ?? false) && !completa
          return (
            <li key={id}>
              <Button
                type="button"
                size="sm"
                variant={id === atual ? "secondary" : "outline"}
                aria-current={id === atual ? "step" : undefined}
                onClick={() => aoEscolher(id)}
              >
                {completa ? (
                  <>
                    <Check aria-hidden="true" className="text-success" />
                    <span className="sr-only">(concluída)</span>
                  </>
                ) : null}
                {passo.rotulo}
                {adiada ? <span className="text-xs font-normal text-muted-foreground">adiada</span> : null}
                {opcional ? <span className="text-xs font-normal text-muted-foreground">opcional</span> : null}
              </Button>
            </li>
          )
        })}
      </ol>
    </nav>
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

/** Onboarding guiado: 3 capítulos no topo, marcadores das etapas do capítulo atual, barra de progresso e envio. */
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
  const { anterior, proxima } = vizinhas(passo.id)
  const capitulo = CAPITULOS.find((c) => c.id === capituloDaAba(passo.id)) ?? CAPITULOS[0]
  const estadoAba = estadoDaAba(estado, passo.id)
  const pendencias = estadoAba && !estadoAba.completa && !estadoAba.adiada ? estadoAba.pendencias : []
  const escolherCapitulo = (id: string) => irPara(abaAoEscolherCapitulo(estado, id as IdCapitulo))
  const contexto: Contexto = { cliente, lojaId, estado, aoSalvar: recarregar, aplicar, registrarSalvar }
  const voltar = anterior ? () => irPara(anterior) : undefined
  const continuar = proxima ? () => irPara(proxima) : undefined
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
    <div className="flex flex-col gap-5">
      <div className="flex flex-col gap-3">
        <Capitulos
          itens={estadoDosCapitulos(estado, passo.id)}
          aoEscolher={escolherCapitulo}
          rotulo="Capítulos do onboarding"
        />
        <div className="flex flex-col gap-1">
          <p className="text-xs font-medium text-muted-foreground">Etapas prontas</p>
          <Progresso atual={estado.concluidas} total={estado.total} rotulo="Progresso do onboarding" />
        </div>
      </div>

      <MarcadoresDasEtapas capitulo={capitulo} estado={estado} atual={passo.id} aoEscolher={irPara} />

      <section aria-label={passo.titulo} className="flex min-w-0 flex-col gap-4">
        <div>
          <h2 className="text-lg font-semibold">{passo.titulo}</h2>
          <p className="text-sm text-muted-foreground">{passo.descricao}</p>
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
