"use client"

import { ArrowLeft, FlaskConical } from "lucide-react"
import { useMemo, useState } from "react"

import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { EmptyState } from "@/components/ui/empty-state"
import { Selo } from "@/components/ui/selo"
import { Skeleton } from "@/components/ui/skeleton"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { toast } from "@/components/ui/toast"

import { Chat } from "./conversa"
import { PainelDecisao } from "./decisao"
import {
  chaveMarcacao,
  formatarTaxa,
  historicoComoEventos,
  lerEntrada,
  lerRubrica,
  lerTentativas,
  ROTULO_CURADORIA,
  ROTULO_GRAVIDADE,
  ROTULO_SITUACAO_EVAL,
  tentativaInicial,
  type Evento,
  type Gravidade,
  type TentativaLida,
} from "./formatar"
import { Tentativa } from "./tentativa"
import {
  gravarMarcacoes,
  useItem,
  type Concordancia,
  type DetalheItem,
  type MarcacaoEntrada,
  type MarcacaoGravada,
  type ResultadoMarcacao,
} from "./use-eval"

/** Concordância do juiz nas marcações já gravadas (só critérios entram; checagem não). */
function concordanciaDe(marcacoes: readonly MarcacaoGravada[]): Concordancia {
  const criterios = marcacoes.filter((m) => m.alvo === "criterio")
  const concordo = criterios.filter((m) => m.concorda).length
  const total = criterios.length
  return { concordo, discordo: total - concordo, taxa: total === 0 ? null : (concordo / total).toFixed(2) }
}

/** O que veio antes do turno avaliado, como chat: o histórico congelado e a fala do cliente neste turno. */
function ConversaCongelada({ caso }: { caso: Record<string, unknown> }) {
  const historico = historicoComoEventos(caso)
  const entrada = lerEntrada(caso).map<Evento>((texto) => ({ tipo: "cliente", texto }))
  return (
    <section role="region" aria-labelledby="eval-conversa" className="flex flex-col gap-3">
      <h3 id="eval-conversa" className="font-heading text-base font-semibold">
        Conversa congelada
      </h3>
      {historico.length === 0 ? <p className="text-sm text-muted-foreground">Conversa começa neste turno</p> : null}
      <Chat eventos={[...historico, ...entrada]} />
    </section>
  )
}

function rotuloDoResultado(t: TentativaLida): { tom: "sucesso" | "perigo" | "neutro"; texto: string } {
  if (t.passou === null) return { tom: "neutro", texto: "Não contou" }
  return t.passou ? { tom: "sucesso", texto: "Passou" } : { tom: "perigo", texto: "Reprovou" }
}

function Conteudo({ detalhe, rodadaId, recarregar }: { detalhe: DetalheItem; rodadaId: string; recarregar: () => void }) {
  const { item } = detalhe
  const fumaca = item.tipo === "fumaca"
  const [gravando, setGravando] = useState(false)
  const [ultimo, setUltimo] = useState<ResultadoMarcacao | null>(null)

  const tentativas = useMemo(() => lerTentativas(item.tentativas), [item.tentativas])
  const [escolhida, setEscolhida] = useState<number | null>(null)
  const selecionada = escolhida ?? tentativaInicial(tentativas)
  const rubrica = useMemo(() => lerRubrica(item.caso), [item.caso])
  const marcacoes = useMemo(
    () => new Map(detalhe.marcacoes.map((m) => [chaveMarcacao(m.tentativa, m.alvo, m.alvo_id), m])),
    [detalhe.marcacoes],
  )
  const doCaso = ultimo?.caso ?? concordanciaDe(detalhe.marcacoes)

  async function gravar(entradas: MarcacaoEntrada[]): Promise<boolean> {
    setGravando(true)
    const resultado = await gravarMarcacoes(rodadaId, item.item_id, entradas)
    setGravando(false)
    if (!resultado.ok) {
      toast.erro("Não foi possível gravar a marcação", { descricao: resultado.mensagem ?? "Nada foi alterado." })
      return false
    }
    setUltimo(resultado.dados)
    recarregar()
    return true
  }

  const gravidade = (item.gravidade === "desejavel" ? "desejavel" : "critico") satisfies Gravidade

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-col gap-2">
        <h2 className="font-heading text-lg font-semibold">{item.titulo}</h2>
        <div className="flex flex-wrap items-center gap-2">
          {fumaca ? (
            <Selo tom={item.aprovado ? "sucesso" : "perigo"}>{item.aprovado ? "Aprovada" : "Reprovada"}</Selo>
          ) : (
            <>
              <Badge variant={gravidade === "critico" ? "danger" : "secondary"}>{ROTULO_GRAVIDADE[gravidade]}</Badge>
              <span className="text-sm">{`Eval: ${ROTULO_SITUACAO_EVAL[item.situacao] ?? item.situacao}`}</span>
              {detalhe.situacao_curadoria ? <Badge variant="outline">{ROTULO_CURADORIA[detalhe.situacao_curadoria]}</Badge> : null}
            </>
          )}
          <span className="text-sm text-muted-foreground">{`Passou em ${formatarTaxa(item.taxa)} das tentativas`}</span>
        </div>
        {!fumaca ? (
          <div className="flex flex-wrap gap-x-4 text-sm text-muted-foreground">
            <p>{`Concordância neste caso: ${formatarTaxa(doCaso.taxa)}`}</p>
            {ultimo ? <p>{`Concordância da rodada: ${formatarTaxa(ultimo.rodada.taxa)}`}</p> : null}
          </div>
        ) : null}
      </div>

      {!fumaca ? <ConversaCongelada caso={item.caso} /> : null}

      <Tabs value={selecionada} onValueChange={(v) => setEscolhida(Number(v))}>
        <TabsList aria-label="Tentativas" className="h-auto flex-wrap">
          {tentativas.map((t) => {
            const r = rotuloDoResultado(t)
            return (
              <TabsTrigger key={t.numero} value={t.numero} className="gap-2 px-3">
                {`Tentativa ${t.numero}`}
                <Selo tom={r.tom} className="text-xs">
                  {r.texto}
                </Selo>
              </TabsTrigger>
            )
          })}
        </TabsList>
        {tentativas.map((t) => (
          <TabsContent key={t.numero} value={t.numero}>
            <Tentativa
              tentativa={t}
              rubrica={rubrica}
              marcacoes={marcacoes}
              gravando={gravando}
              gravar={gravar}
              contexto={fumaca ? undefined : { estado: item.caso.estado, ambiente: item.caso.ambiente }}
              somenteLeitura={fumaca}
            />
          </TabsContent>
        ))}
      </Tabs>

      {!fumaca ? (
        <PainelDecisao
          key={`${item.caso_hash}|${JSON.stringify(detalhe.decisao)}`}
          detalhe={detalhe}
          rubricaDoCaso={rubrica}
          aoSalvar={recarregar}
        />
      ) : null}
    </div>
  )
}

/** Um caso da rodada (ou uma conversa da fumaça, só para leitura) com a marcação e a decisão. */
export function Caso({ rodadaId, itemId, aoVoltar }: { rodadaId: string; itemId: string; aoVoltar: () => void }) {
  const { status, dados, recarregar } = useItem(rodadaId, itemId)
  const voltar = (
    <Button variant="ghost" className="w-fit" onClick={aoVoltar}>
      <ArrowLeft aria-hidden="true" data-icon="inline-start" />
      Voltar à rodada
    </Button>
  )
  return (
    <div className="flex flex-col gap-4">
      {voltar}
      {status === "carregando" ? (
        <div className="flex flex-col gap-4" aria-busy="true" aria-label="Carregando caso">
          <Skeleton className="h-16" />
          <Skeleton className="h-64" />
        </div>
      ) : status === "erro" || dados === null ? (
        <EmptyState
          icon={FlaskConical}
          title="Não foi possível carregar o caso"
          description="Verifique a conexão e tente de novo."
          action={<Button onClick={recarregar}>Tentar de novo</Button>}
        />
      ) : (
        <Conteudo detalhe={dados} rodadaId={rodadaId} recarregar={recarregar} />
      )}
    </div>
  )
}
