import { AlertTriangle } from "lucide-react"

import { AjudaBotao, AjudaTexto, useAjuda } from "@/components/ui/ajuda-campo"
import { CartaoGrafico } from "@/components/ui/cartao-grafico"
import { GraficoSerie } from "@/components/ui/graficos"
import { StatTile } from "@/components/ui/stat-tile"

import { formatarDecimal, formatarInteiro } from "../desempenho/formatar"
import {
  DICA_METRICA,
  formatarPercentualQualidade,
  METRICAS,
  ROTULO_METRICA,
  variacaoEmPontos,
} from "./formatar"
import type { PontoDia, ResumoQualidade } from "./use-qualidade"

function dataCurta(dia: string): string {
  const [, mes, d] = dia.split("-")
  return `${d}/${mes}`
}

/** Aviso de custo sem base de comparação: o "?" explica o efeito na Eficiência. */
function AvisoCustoSemBase() {
  const { aberta, textoId, alternar } = useAjuda()
  return (
    <div
      role="status"
      className="flex flex-col gap-2 rounded-lg border border-warning/50 bg-warning/20 px-3 py-2 text-sm text-foreground"
    >
      <div className="flex items-center gap-2">
        <AlertTriangle aria-hidden className="size-4 shrink-0" />
        <p className="flex-1">Custo sem base de comparação em parte das conversas.</p>
        <AjudaBotao rotulo="Custo sem base" aberta={aberta} textoId={textoId} aoAlternar={alternar} />
      </div>
      <AjudaTexto id={textoId} aberta={aberta}>
        Sem histórico para medir se o custo ficou alto, então a Eficiência pode estar incompleta.
      </AjudaTexto>
    </div>
  )
}

/** Os 4 cartões de métrica, o "Tom da loja" (em breve), o total analisado e o aviso de custo. */
export function Cartoes({ resumo }: { resumo: ResumoQualidade }) {
  return (
    <section aria-labelledby="qualidade-resumo" className="flex flex-col gap-3">
      <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
        <h2 id="qualidade-resumo" className="text-base font-semibold">
          Resumo do período
        </h2>
        <p className="text-sm text-muted-foreground">
          {formatarInteiro(resumo.analisadas)} {resumo.analisadas === 1 ? "conversa analisada" : "conversas analisadas"}
        </p>
      </div>
      {resumo.custo_sem_base ? (
        <AvisoCustoSemBase />
      ) : null}
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-5">
        {METRICAS.map((metrica) => {
          const m = resumo.metricas.find((x) => x.metrica === metrica)
          return (
            <StatTile
              key={metrica}
              rotulo={ROTULO_METRICA[metrica]}
              dica={DICA_METRICA[metrica]}
              valor={m && m.percentual !== null ? formatarPercentualQualidade(m.percentual) : null}
              dicaSemValor="Nenhuma conversa analisada"
              variacao={variacaoEmPontos(m?.variacao ?? null)}
            />
          )
        })}
        <StatTile
          rotulo="Tom da loja"
          dica="A IA falou do jeito que a loja pediu? Entra numa próxima versão."
          valor="Em breve"
          className="text-muted-foreground"
        />
      </div>
    </section>
  )
}

const SERIES = [
  { chave: "regras", rotulo: ROTULO_METRICA.regras, cor: "chart-1" },
  { chave: "ferramenta", rotulo: ROTULO_METRICA.ferramenta, cor: "chart-2" },
  { chave: "fala_fiel", rotulo: ROTULO_METRICA.fala_fiel, cor: "chart-3" },
  { chave: "eficiencia", rotulo: ROTULO_METRICA.eficiencia, cor: "chart-4" },
] as const

/** Evolução diária das 4 métricas e das conversas analisadas; dia sem análise é lacuna (nunca 0). */
export function Graficos({ serie }: { serie: PontoDia[] }) {
  const pct = (v: number | null) => formatarPercentualQualidade(v)
  const percentuais = serie.map((p) => ({
    dia: p.dia,
    regras: p.sem_analise ? null : p.metricas.regras,
    ferramenta: p.sem_analise ? null : p.metricas.ferramenta,
    fala_fiel: p.sem_analise ? null : p.metricas.fala_fiel,
    eficiencia: p.sem_analise ? null : p.metricas.eficiencia,
  }))
  const volume = serie.map((p) => ({ dia: p.dia, analisadas: p.sem_analise ? null : p.analisadas }))

  return (
    <section aria-labelledby="qualidade-graficos" className="flex flex-col gap-3">
      <h2 id="qualidade-graficos" className="text-base font-semibold">
        Dia a dia
      </h2>
      <div className="grid gap-4 lg:grid-cols-2">
        <CartaoGrafico
          titulo="Percentual por dia"
          ajuda="Conversas sem violação, por métrica. Dia sem análise fica em branco, não é zero."
          tabela={{
            colunas: ["Dia", ...SERIES.map((s) => s.rotulo)],
            linhas: serie.map((p, i) => [
              dataCurta(p.dia),
              ...SERIES.map((s) => (p.sem_analise ? null : pct(percentuais[i][s.chave]))),
            ]),
          }}
        >
          <GraficoSerie
            rotulo="Gráfico de linhas: percentual de conversas sem violação nas 4 métricas, por dia"
            dados={percentuais}
            chaveX="dia"
            formatarX={dataCurta}
            formatarValor={pct}
            formatarEixo={(v) => `${formatarDecimal(v, 0)}%`}
            series={[...SERIES]}
          />
        </CartaoGrafico>
        <CartaoGrafico
          titulo="Conversas analisadas por dia"
          descricao="Quantas conversas entraram na conta de cada dia."
          tabela={{
            colunas: ["Dia", "Conversas analisadas"],
            linhas: serie.map((p) => [dataCurta(p.dia), p.sem_analise ? null : p.analisadas]),
          }}
        >
          <GraficoSerie
            rotulo="Gráfico de área: conversas analisadas por dia"
            dados={volume}
            chaveX="dia"
            formatarX={dataCurta}
            formatarValor={(v) => formatarInteiro(v)}
            series={[{ chave: "analisadas", rotulo: "Conversas analisadas", cor: "chart-5" }]}
          />
        </CartaoGrafico>
      </div>
    </section>
  )
}
