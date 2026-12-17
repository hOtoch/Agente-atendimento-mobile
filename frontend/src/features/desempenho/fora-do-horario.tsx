import Link from "next/link"

import { buttonVariants } from "@/components/ui/button"
import { FaixaDestaque } from "@/components/ui/faixa-destaque"
import { StatTile } from "@/components/ui/stat-tile"
import type { Metricas } from "@/lib/api"
import { cn } from "@/lib/utils"

import { TRACO, formatarDuracao, formatarHoras, formatarInteiro, formatarPercentual } from "./formatar"
import { variacaoDoIndicador, type Sentido } from "./indicadores"

type ForaDoHorarioDados = NonNullable<Metricas["fora_do_horario"]>
type Indicador = ForaDoHorarioDados["conversas"]

const TITULO = "Enquanto sua loja estava fechada"
const AJUSTE_HORARIO = "/configuracoes?ajuste=horario-loja"
const SEM_MEDICAO = "sem medição no período"

// texto-longo-ok: explicação do "?", não fica à vista
const AJUDA =
  "Conta as conversas em que a IA respondeu fora do horário cadastrado da loja. A grade atual vale para todo o período."

function Tile({
  rotulo,
  valor,
  ind,
  sentido,
  dica,
}: {
  rotulo: string
  valor: string | null
  ind: Indicador
  sentido: Sentido
  dica?: string
}) {
  return (
    <StatTile
      rotulo={rotulo}
      dica={dica}
      dicaSemValor={SEM_MEDICAO}
      valor={valor}
      variacao={variacaoDoIndicador(sentido, ind.variacao_pct)}
    />
  )
}

/** Número do indicador formatado, ou `null` (o tile mostra "—") quando não há base. */
function como(ind: Indicador, formatar: (v: number) => string): string | null {
  return ind.valor === null ? null : formatar(ind.valor)
}

function Convite() {
  return (
    <FaixaDestaque
      titulo={TITULO}
      descricao="Quantos clientes a IA atendeu com a loja fechada."
      ajuda={AJUDA}
      acao={
        <Link href={AJUSTE_HORARIO} className={cn(buttonVariants({ variant: "default" }))}>
          Cadastrar horário da loja
        </Link>
      }
    >
      <p className="text-sm">Cadastre o horário da sua loja para ver o ganho da IA.</p>
    </FaixaDestaque>
  )
}

/**
 * Faixa de destaque do topo do Desempenho: o que a IA fez com a loja fechada (conversas, vendas, espera
 * evitada). `dados` nulo = a loja ainda não cadastrou o horário; a faixa vira um convite.
 */
export function ForaDoHorario({ dados }: { dados: ForaDoHorarioDados | null }) {
  if (dados === null) return <Convite />

  const conversas = dados.conversas.valor ?? 0
  const vendas = formatarInteiro(dados.acordos.valor)
  const taxa = dados.taxa_conversao.valor === null ? TRACO : formatarPercentual(dados.taxa_conversao.valor)

  return (
    <FaixaDestaque
      titulo={TITULO}
      descricao="Conversas atendidas pela IA fora do horário da loja."
      ajuda={AJUDA}
      destaque={{
        valor: formatarInteiro(conversas),
        rotulo: "conversas atendidas fora do horário",
        variacao: variacaoDoIndicador("maior-melhor", dados.conversas.variacao_pct),
      }}
    >
      <div className="flex flex-col gap-3">
        {conversas === 0 ? (
          <p className="text-sm text-muted-foreground">Nenhum cliente escreveu com a loja fechada neste período</p>
        ) : null}
        <div className="grid grid-cols-2 gap-3 lg:grid-cols-5">
          <Tile
            rotulo="Viraram venda"
            valor={`${vendas} (${taxa})`}
            ind={dados.acordos}
            sentido="maior-melhor"
            dica="Acordos fechados nessas conversas e o % sobre o total."
          />
          <Tile
            rotulo="Das conversas atendidas"
            valor={como(dados.fatia, formatarPercentual)}
            ind={dados.fatia}
            sentido="maior-melhor"
            dica="Parte das conversas do período com a loja fechada."
          />
          <Tile
            rotulo="Espera evitada"
            valor={como(dados.espera_media_ms, formatarHoras)}
            ind={dados.espera_media_ms}
            sentido="maior-melhor"
            dica="Espera média do cliente até a loja abrir."
          />
          <Tile
            rotulo="Resposta da IA"
            valor={como(dados.tempo_resposta_media_ms, formatarDuracao)}
            ind={dados.tempo_resposta_media_ms}
            sentido="menor-melhor"
            dica="Tempo médio da IA para responder, com a loja fechada."
          />
          <Tile
            rotulo="Prontos para o vendedor"
            valor={formatarInteiro(dados.prontos_vendedor.valor)}
            ind={dados.prontos_vendedor}
            sentido="maior-melhor"
            dica="Clientes que a IA deixou prontos para o vendedor."
          />
        </div>
      </div>
    </FaixaDestaque>
  )
}
