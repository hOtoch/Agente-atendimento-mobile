"use client"

import { Gauge } from "lucide-react"
import { useMemo, useState } from "react"

import { Button } from "@/components/ui/button"
import { Campo } from "@/components/ui/campo"
import { EmptyState } from "@/components/ui/empty-state"
import { PageHeader } from "@/components/ui/page-header"
import { SeletorCampo } from "@/components/ui/seletor-campo"
import { SeletorPeriodo } from "@/components/ui/seletor-periodo"
import { Skeleton } from "@/components/ui/skeleton"
import { cn } from "@/lib/utils"

import { formatarIntervalo } from "../desempenho/formatar"
import { PERIODOS, PERIODO_PADRAO, intervaloDoPeriodo } from "../desempenho/periodo"
import { DetalheViolacao } from "./detalhe-violacao"
import { METRICAS, ROTULO_METRICA, type Metrica } from "./formatar"
import { ListaViolacoes } from "./lista-violacoes"
import { Cartoes, Graficos } from "./metricas"
import { useLojas, useNaoEErro, useResumo, useSerie, useViolacoes } from "./use-qualidade"

const TODAS = "todas"

function Carregando() {
  return (
    <div className="flex flex-col gap-6" aria-busy="true" aria-label="Carregando qualidade">
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-5">
        {Array.from({ length: 5 }, (_, i) => (
          <Skeleton key={i} className="h-24" />
        ))}
      </div>
      <div className="grid gap-4 lg:grid-cols-2">
        <Skeleton className="h-72" />
        <Skeleton className="h-72" />
      </div>
    </div>
  )
}

/**
 * Tela "Qualidade da IA" (só equipe): as 4 métricas da análise diária, o dia a dia e as violações
 * com o trecho anonimizado. `hoje` existe para testes (padrão: agora).
 */
export function Qualidade({ hoje }: { hoje?: Date }) {
  const [agora] = useState(() => hoje ?? new Date())
  const [dias, setDias] = useState<number>(PERIODO_PADRAO)
  const [lojaId, setLojaId] = useState<string | null>(null)
  const [metrica, setMetrica] = useState<Metrica | null>(null)
  const [pagina, setPagina] = useState(1)
  const [aberta, setAberta] = useState<string | null>(null)

  const { de, ate } = useMemo(() => intervaloDoPeriodo(dias, agora), [dias, agora])
  const filtros = useMemo(() => ({ de, ate, lojaId }), [de, ate, lojaId])

  const lojas = useLojas()
  const resumo = useResumo(filtros)
  const serie = useSerie(filtros)
  const violacoes = useViolacoes(filtros, metrica, pagina)

  const recarregarTudo = () => {
    resumo.recarregar()
    serie.recarregar()
    violacoes.recarregar()
  }
  const { itens, alternar, pendente } = useNaoEErro(violacoes.dados, () => {
    resumo.recarregar()
    serie.recarregar()
    violacoes.recarregar()
  })

  const itensDeLojas = [
    { value: TODAS, label: "Todas as lojas" },
    ...(lojas.dados ?? []).map((l) => ({ value: l.id, label: l.nome })),
  ]
  const itensDeMetricas = [
    { value: TODAS, label: "Todas as métricas" },
    ...METRICAS.map((m) => ({ value: m, label: ROTULO_METRICA[m] })),
  ]

  const status =
    resumo.status === "erro" || serie.status === "erro"
      ? "erro"
      : resumo.status === "carregando" || serie.status === "carregando"
        ? "carregando"
        : "pronto"
  const atualizando = resumo.atualizando || serie.atualizando

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Qualidade da IA"
        description="Como a IA está indo nas conversas reais de todas as lojas, medido todo dia."
      />
      <div className="flex flex-col gap-3">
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
          <SeletorPeriodo
            opcoes={PERIODOS}
            valor={dias}
            aoMudar={(d) => {
              setDias(d)
              setPagina(1)
            }}
          />
          <p className="text-sm text-muted-foreground">{formatarIntervalo(de, ate)}</p>
        </div>
      </div>

      {status === "carregando" ? (
        <Carregando />
      ) : status === "erro" || resumo.dados === null || serie.dados === null ? (
        <EmptyState
          icon={Gauge}
          title="Não foi possível carregar a qualidade da IA"
          description="Verifique a conexão e tente de novo."
          action={<Button onClick={recarregarTudo}>Tentar de novo</Button>}
        />
      ) : resumo.dados.analisadas === 0 ? (
        <EmptyState
          icon={Gauge}
          title="Nenhuma conversa analisada no período"
          description="A análise roda toda madrugada sobre o dia anterior. Escolha um período maior ou outra loja."
        />
      ) : (
        <div aria-busy={atualizando} className={cn("flex flex-col gap-8 transition-opacity", atualizando && "opacity-60")}>
          <Cartoes resumo={resumo.dados} />
          <Graficos serie={serie.dados} />
          <section aria-labelledby="qualidade-violacoes" className="flex flex-col gap-3">
            <div className="flex flex-wrap items-end justify-between gap-3">
              <h2 id="qualidade-violacoes" className="text-base font-semibold">
                Violações
              </h2>
              <Campo label="Métrica" className="w-full sm:w-56">
                {(controle) => (
                  <SeletorCampo
                    controle={controle}
                    valor={metrica ?? TODAS}
                    itens={itensDeMetricas}
                    aoMudar={(v) => {
                      setMetrica(v === TODAS ? null : (v as Metrica))
                      setPagina(1)
                    }}
                  />
                )}
              </Campo>
            </div>
            <ListaViolacoes
              status={violacoes.status}
              pagina={violacoes.dados}
              itens={itens}
              aoMudarPagina={setPagina}
              aoAbrir={setAberta}
              aoTentarDeNovo={violacoes.recarregar}
            />
          </section>
        </div>
      )}

      <DetalheViolacao
        item={itens.find((i) => i.id === aberta) ?? null}
        pendente={pendente === aberta}
        aoFechar={() => setAberta(null)}
        aoAlternar={(id, marcar) => void alternar(id, marcar)}
      />
    </div>
  )
}
