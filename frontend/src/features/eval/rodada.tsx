"use client"

import { ArrowLeft, FlaskConical } from "lucide-react"
import { useState } from "react"

import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Campo } from "@/components/ui/campo"
import { EmptyState } from "@/components/ui/empty-state"
import { Progresso } from "@/components/ui/progresso"
import { SeletorCampo } from "@/components/ui/seletor-campo"
import { Skeleton } from "@/components/ui/skeleton"
import { StatTile } from "@/components/ui/stat-tile"
import { Card } from "@/components/ui/card"
import { Selo } from "@/components/ui/selo"
import { cn } from "@/lib/utils"

import { BotaoExportar } from "./exportar"
import {
  formatarDataHora,
  formatarTaxa,
  formatarUsd,
  plural,
  ROTULO_CURADORIA,
  ROTULO_RODADA,
  ROTULO_SITUACAO_EVAL,
  TOM_RODADA,
  TRACO,
  emAndamento,
  type SituacaoCuradoria,
} from "./formatar"
import { useRodada, type DetalheRodada, type LinhaCaso } from "./use-eval"

const TODAS = "todas"

type FaltaProntidao = NonNullable<DetalheRodada["prontidao"]>["faltas"][number]

const VARIANTE_CURADORIA = {
  aprovado: "success",
  ajustar: "warning",
  arquivado: "secondary",
  pendente: "outline",
  pendente_mudou: "warning",
} as const satisfies Record<SituacaoCuradoria, string>

function Falta({
  falta,
  casos,
  aoAbrirCaso,
}: {
  falta: FaltaProntidao
  casos: readonly LinhaCaso[]
  aoAbrirCaso: (itemId: string) => void
}) {
  const titulo = (id: string) => casos.find((c) => c.item_id === id)?.titulo ?? id
  const links = (
    <ul className="flex flex-col items-start">
      {falta.casos.map((id) => (
        <li key={id}>
          <Button variant="link" size="sm" className="h-auto px-0 text-left whitespace-normal" onClick={() => aoAbrirCaso(id)}>
            {titulo(id)}
          </Button>
        </li>
      ))}
    </ul>
  )
  if (falta.tipo === "caso_pendente") {
    return (
      <li className="flex flex-col gap-1">
        <p className="text-sm">{`Falta aprovar ${plural(falta.casos.length, "caso", "casos")}`}</p>
        {links}
      </li>
    )
  }
  if (falta.tipo === "caso_sem_revisao") {
    return (
      <li className="flex flex-col gap-1">
        <p className="text-sm">{`${plural(falta.casos.length, "caso sem tentativa revisada", "casos sem tentativa revisada")}`}</p>
        {links}
      </li>
    )
  }
  if (falta.tipo === "concordancia_baixa") {
    return (
      <li>
        <p className="text-sm">{`Concordância de ${formatarTaxa(falta.taxa)}, abaixo de 90%`}</p>
      </li>
    )
  }
  return (
    <li>
      <p className="text-sm">Nenhuma rodada concluída</p>
    </li>
  )
}

function QuadroGolden({ detalhe, aoAbrirCaso }: { detalhe: DetalheRodada; aoAbrirCaso: (itemId: string) => void }) {
  const { prontidao } = detalhe
  return (
    <Card role="region" aria-labelledby="eval-golden" className="gap-3 px-4">
      <h3 id="eval-golden" className="font-heading text-sm font-semibold">
        Golden dataset pronto?
      </h3>
      {prontidao === null ? (
        <p className="text-sm text-muted-foreground">O quadro vale só para a última rodada</p>
      ) : (
        <>
          <p className={cn("text-2xl font-semibold", prontidao.pronto ? "text-success" : "text-danger")}>
            {prontidao.pronto ? "Sim" : "Não"}
          </p>
          {prontidao.faltas.length > 0 ? (
            <ul className="flex flex-col gap-2">
              {prontidao.faltas.map((f, i) => (
                <Falta key={i} falta={f} casos={detalhe.casos} aoAbrirCaso={aoAbrirCaso} />
              ))}
            </ul>
          ) : null}
        </>
      )}
    </Card>
  )
}

function LinhaDoCaso({ caso, aoAbrir }: { caso: LinhaCaso; aoAbrir: (itemId: string) => void }) {
  return (
    <li aria-label={caso.titulo} className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-border bg-card p-3">
      <div className="flex min-w-0 flex-1 flex-col gap-1">
        <Button
          variant="link"
          size="sm"
          className="h-auto justify-start px-0 text-left whitespace-normal"
          aria-label={`Abrir o caso ${caso.titulo}`}
          onClick={() => aoAbrir(caso.item_id)}
        >
          {caso.titulo}
        </Button>
        <p className="text-xs text-muted-foreground">
          {`Eval: ${ROTULO_SITUACAO_EVAL[caso.situacao_eval] ?? caso.situacao_eval}`}
        </p>
      </div>
      <div className="flex flex-wrap items-center gap-2 text-sm">
        <Badge variant={caso.gravidade === "critico" ? "danger" : "secondary"}>{caso.gravidade === "critico" ? "Crítico" : "Desejável"}</Badge>
        <Badge variant={VARIANTE_CURADORIA[caso.situacao_curadoria]}>{ROTULO_CURADORIA[caso.situacao_curadoria]}</Badge>
        <span title="Concordância com o juiz neste caso">{formatarTaxa(caso.concordancia.taxa)}</span>
        {caso.revisado ? <span className="text-xs text-muted-foreground">Revisado</span> : null}
      </div>
    </li>
  )
}

function ListaDeCasos({ casos, aoAbrirCaso }: { casos: readonly LinhaCaso[]; aoAbrirCaso: (itemId: string) => void }) {
  const [reprovados, setReprovados] = useState(false)
  const [semRevisao, setSemRevisao] = useState(false)
  const [situacao, setSituacao] = useState<string>(TODAS)

  const visiveis = casos.filter(
    (c) =>
      (!reprovados || c.situacao_eval === "reprovado") &&
      (!semRevisao || !c.revisado) &&
      (situacao === TODAS || c.situacao_curadoria === situacao),
  )
  const itensSituacao = [
    { value: TODAS, label: "Todas" },
    ...(Object.keys(ROTULO_CURADORIA) as SituacaoCuradoria[]).map((s) => ({ value: s, label: ROTULO_CURADORIA[s] })),
  ]

  return (
    <section role="region" aria-labelledby="eval-casos" className="flex flex-col gap-3">
      <h3 id="eval-casos" className="font-heading text-base font-semibold">
        Casos
      </h3>
      <div className="flex flex-wrap items-end gap-3">
        <Button variant={reprovados ? "default" : "outline"} aria-pressed={reprovados} onClick={() => setReprovados((v) => !v)}>
          Reprovados
        </Button>
        <Button variant={semRevisao ? "default" : "outline"} aria-pressed={semRevisao} onClick={() => setSemRevisao((v) => !v)}>
          Sem revisão
        </Button>
        <Campo label="Situação do caso" className="w-full sm:w-64">
          {(controle) => <SeletorCampo controle={controle} valor={situacao} itens={itensSituacao} aoMudar={setSituacao} />}
        </Campo>
      </div>
      {visiveis.length === 0 ? (
        <p className="text-sm text-muted-foreground">Nenhum caso com esse filtro</p>
      ) : (
        <ul className="flex flex-col gap-2">
          {visiveis.map((c) => (
            <LinhaDoCaso key={c.item_id} caso={c} aoAbrir={aoAbrirCaso} />
          ))}
        </ul>
      )}
    </section>
  )
}

function Fumaca({ itens, aoAbrir }: { itens: DetalheRodada["fumaca"]; aoAbrir: (itemId: string) => void }) {
  if (itens.length === 0) return null
  return (
    <section role="region" aria-labelledby="eval-fumaca" className="flex flex-col gap-3">
      <h3 id="eval-fumaca" className="font-heading text-base font-semibold">
        Fumaça
      </h3>
      <ul className="flex flex-col gap-2">
        {itens.map((f) => (
          <li key={f.item_id} aria-label={f.titulo} className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-border bg-card p-3">
            <span className="min-w-0 flex-1 text-sm">{f.titulo}</span>
            <Selo tom={f.aprovado ? "sucesso" : "perigo"}>{f.aprovado ? "Aprovada" : "Reprovada"}</Selo>
            <Button variant="outline" size="sm" aria-label={`Ver a conversa ${f.titulo}`} onClick={() => aoAbrir(f.item_id)}>
              Ver a conversa
            </Button>
          </li>
        ))}
      </ul>
    </section>
  )
}

/** Uma rodada: andamento, indicadores, quadro "Golden dataset pronto?", casos com filtros e a fumaça. */
export function Rodada({
  rodadaId,
  aoAbrirCaso,
  aoVoltar,
  intervaloMs = 4000,
}: {
  rodadaId: string
  aoAbrirCaso: (itemId: string) => void
  aoVoltar: () => void
  intervaloMs?: number
}) {
  const { status, dados, recarregar } = useRodada(rodadaId, intervaloMs)

  const voltar = (
    <Button variant="ghost" className="w-fit" onClick={aoVoltar}>
      <ArrowLeft aria-hidden="true" data-icon="inline-start" />
      Voltar às rodadas
    </Button>
  )

  if (status === "carregando") {
    return (
      <div className="flex flex-col gap-4" aria-busy="true" aria-label="Carregando rodada">
        {voltar}
        <Skeleton className="h-24" />
        <Skeleton className="h-48" />
      </div>
    )
  }
  if (status === "erro" || dados === null) {
    return (
      <div className="flex flex-col gap-4">
        {voltar}
        <EmptyState
          icon={FlaskConical}
          title="Não foi possível carregar a rodada"
          description="Verifique a conexão e tente de novo."
          action={<Button onClick={recarregar}>Tentar de novo</Button>}
        />
      </div>
    )
  }

  const { rodada, concordancia } = dados
  const ativa = emAndamento(rodada.situacao)
  const revisados = dados.casos.filter((c) => c.revisado).length
  const marcados = concordancia.concordo + concordancia.discordo

  return (
    <div className="flex flex-col gap-6">
      {voltar}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-3">
          <h2 className="font-heading text-lg font-semibold">{`Rodada de ${formatarDataHora(rodada.criada_em)}`}</h2>
          <Selo tom={TOM_RODADA[rodada.situacao]}>{ROTULO_RODADA[rodada.situacao]}</Selo>
        </div>
        <BotaoExportar />
      </div>
      {rodada.motivo ? <p className="text-sm text-danger">{rodada.motivo}</p> : null}
      {rodada.avisos.map((aviso, i) => (
        <p key={i} className="text-sm text-muted-foreground">
          {aviso}
        </p>
      ))}
      {ativa ? (
        rodada.total_itens === null ? (
          <p className="text-sm text-muted-foreground">Esperando o worker começar</p>
        ) : (
          <Progresso atual={rodada.itens_concluidos} total={rodada.total_itens} rotulo="Andamento da rodada" />
        )
      ) : null}

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <StatTile rotulo="Aprovados" valor={`${rodada.aprovados} de ${rodada.total_itens ?? rodada.itens_concluidos}`} />
        <StatTile rotulo="Custo" valor={formatarUsd(rodada.custo_usd)} />
        <StatTile rotulo="Concordância com o juiz" valor={concordancia.taxa === null ? null : formatarTaxa(concordancia.taxa)}>
          <p className="text-xs text-muted-foreground">
            {marcados === 0 ? "Nenhum critério marcado" : `${marcados} ${marcados === 1 ? "critério marcado" : "critérios marcados"}`}
          </p>
        </StatTile>
        <StatTile rotulo="Casos revisados" valor={dados.casos.length === 0 ? TRACO : `${revisados} de ${dados.casos.length}`} />
      </div>

      <QuadroGolden detalhe={dados} aoAbrirCaso={aoAbrirCaso} />
      {dados.casos.length > 0 ? <ListaDeCasos casos={dados.casos} aoAbrirCaso={aoAbrirCaso} /> : null}
      <Fumaca itens={dados.fumaca} aoAbrir={aoAbrirCaso} />
    </div>
  )
}
