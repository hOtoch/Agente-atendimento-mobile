"use client"

import { useState, type ReactNode } from "react"

import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Selo } from "@/components/ui/selo"
import { Textarea } from "@/components/ui/textarea"

import { Bloco, Eventos } from "./conversa"
import {
  alvosDaTentativa,
  chaveMarcacao,
  type AlvoMarcacao,
  type CriterioRubrica,
  type TentativaLida,
} from "./formatar"
import type { MarcacaoEntrada, MarcacaoGravada } from "./use-eval"

export type Gravar = (marcacoes: MarcacaoEntrada[]) => Promise<boolean>

/** Concordo / Discordo de um alvo. Discordar abre o campo de comentário (opcional) antes de gravar. */
function Marcador({
  tentativa,
  alvo,
  alvoId,
  marcacao,
  gravando,
  gravar,
}: {
  tentativa: number
  alvo: AlvoMarcacao
  alvoId: string
  marcacao: MarcacaoGravada | undefined
  gravando: boolean
  gravar: Gravar
}) {
  const [discordando, setDiscordando] = useState(false)
  const [comentario, setComentario] = useState(marcacao?.comentario ?? "")
  const base = { tentativa, alvo, alvo_id: alvoId }

  async function concordar() {
    setDiscordando(false)
    await gravar([{ ...base, concorda: true }])
  }
  async function registrarDiscordancia() {
    const texto = comentario.trim()
    const ok = await gravar([{ ...base, concorda: false, ...(texto ? { comentario: texto } : {}) }])
    if (ok) setDiscordando(false)
  }

  return (
    <div className="flex flex-col gap-2">
      <div className="flex flex-wrap items-center gap-2">
        <Button
          size="sm"
          variant={marcacao?.concorda === true ? "default" : "outline"}
          aria-pressed={marcacao?.concorda === true}
          disabled={gravando}
          onClick={() => void concordar()}
        >
          Concordo
        </Button>
        <Button
          size="sm"
          variant={marcacao?.concorda === false ? "destructive" : "outline"}
          aria-pressed={marcacao?.concorda === false}
          disabled={gravando}
          onClick={() => setDiscordando(true)}
        >
          Discordo
        </Button>
      </div>
      {discordando ? (
        <div className="flex flex-col gap-2">
          <Textarea aria-label="Comentário (opcional)" value={comentario} onChange={(e) => setComentario(e.target.value)} />
          <div className="flex gap-2">
            <Button size="sm" disabled={gravando} onClick={() => void registrarDiscordancia()}>
              Registrar discordância
            </Button>
            <Button size="sm" variant="ghost" onClick={() => setDiscordando(false)}>
              Cancelar
            </Button>
          </div>
        </div>
      ) : null}
      {marcacao ? (
        <>
          {marcacao.comentario ? <p className="text-sm">{marcacao.comentario}</p> : null}
          <p className="text-xs text-muted-foreground">{`Marcado por ${marcacao.admin_nome ?? "um admin"}`}</p>
        </>
      ) : null}
    </div>
  )
}

function Item({ rotulo, children }: { rotulo: string; children: ReactNode }) {
  return (
    <li aria-label={rotulo} className="flex flex-col gap-2 rounded-lg border border-border p-3">
      {children}
    </li>
  )
}

/**
 * Uma tentativa da IA: a resposta (texto e ferramentas), as checagens de código e os critérios do juiz.
 * Com `somenteLeitura` (fumaça) mostra a conversa inteira e as checagens, sem botões.
 */
export function Tentativa({
  tentativa,
  rubrica,
  marcacoes,
  gravando,
  gravar,
  somenteLeitura = false,
}: {
  tentativa: TentativaLida
  rubrica: readonly CriterioRubrica[]
  marcacoes: ReadonlyMap<string, MarcacaoGravada>
  gravando: boolean
  gravar: Gravar
  somenteLeitura?: boolean
}) {
  const n = tentativa.numero
  const alvos = alvosDaTentativa(tentativa)
  const marcacaoDe = (alvo: AlvoMarcacao, id: string) => marcacoes.get(chaveMarcacao(n, alvo, id))
  const reprovouChecagem = tentativa.checagens.some((c) => c.aplicavel && !c.passou)
  const resultado =
    tentativa.passou === null
      ? { variante: "secondary", texto: "Não contou" }
      : tentativa.passou
        ? { variante: "success", texto: "Passou" }
        : { variante: "danger", texto: "Reprovou" }

  return (
    <section role="region" aria-label={`Tentativa ${n}`} className="flex flex-col gap-4 rounded-xl border border-border bg-card p-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <h3 className="font-heading text-base font-semibold">{`Tentativa ${n}`}</h3>
          <Badge variant={resultado.variante as "secondary" | "success" | "danger"}>{resultado.texto}</Badge>
        </div>
        {!somenteLeitura && alvos.length > 0 ? (
          <Button
            size="sm"
            variant="outline"
            disabled={gravando}
            onClick={() => void gravar(alvos.map((a) => ({ tentativa: n, ...a, concorda: true })))}
          >
            Concordo com tudo
          </Button>
        ) : null}
      </div>

      {tentativa.erro ? <p className="text-sm text-danger">{`Erro de execução: ${tentativa.erro}`}</p> : null}
      {tentativa.naoExecutado ? <p className="text-sm text-muted-foreground">{`Não executada: ${tentativa.naoExecutado}`}</p> : null}

      <Bloco titulo={somenteLeitura ? "Conversa" : "Resposta da IA"}>
        <Eventos eventos={tentativa.eventos} comCliente={somenteLeitura} />
      </Bloco>

      {tentativa.checagens.length > 0 ? (
        <Bloco titulo="Checagens de código">
          <ul className="flex flex-col gap-2">
            {tentativa.checagens.map((c) => (
              <Item key={c.nome} rotulo={`Checagem ${c.nome}`}>
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-mono text-sm">{c.nome}</span>
                  {c.aplicavel ? (
                    <Selo tom={c.passou ? "sucesso" : "perigo"}>{c.passou ? "Passou" : "Falhou"}</Selo>
                  ) : (
                    <span className="text-xs text-muted-foreground">Não se aplica</span>
                  )}
                </div>
                {c.motivo ? <p className="text-sm">{c.motivo}</p> : null}
                {!somenteLeitura && c.aplicavel ? (
                  <Marcador
                    tentativa={n}
                    alvo="checagem"
                    alvoId={c.nome}
                    marcacao={marcacaoDe("checagem", c.nome)}
                    gravando={gravando}
                    gravar={gravar}
                  />
                ) : null}
              </Item>
            ))}
          </ul>
        </Bloco>
      ) : null}

      {!somenteLeitura ? (
        <Bloco titulo="Juiz">
          {tentativa.juiz === null ? (
            <p className="text-sm text-muted-foreground">
              {reprovouChecagem ? "O juiz não rodou: a checagem reprovou" : "O juiz não rodou nesta tentativa"}
            </p>
          ) : tentativa.juiz.indisponivel ? (
            <p className="text-sm text-muted-foreground">Juiz indisponível</p>
          ) : (
            <ul className="flex flex-col gap-2">
              {tentativa.juiz.criterios.map((k) => (
                <Item key={k.id} rotulo={`Critério ${k.id}`}>
                  <span className="font-mono text-sm">{k.id}</span>
                  {rubrica.find((r) => r.id === k.id)?.descricao ? (
                    <p className="text-sm">{rubrica.find((r) => r.id === k.id)?.descricao}</p>
                  ) : null}
                  <Selo tom={k.aprovado ? "sucesso" : "perigo"}>{k.aprovado ? "Juiz: aprovou" : "Juiz: reprovou"}</Selo>
                  {k.motivo ? <p className="text-sm text-muted-foreground">{k.motivo}</p> : null}
                  <Marcador
                    tentativa={n}
                    alvo="criterio"
                    alvoId={k.id}
                    marcacao={marcacaoDe("criterio", k.id)}
                    gravando={gravando}
                    gravar={gravar}
                  />
                </Item>
              ))}
            </ul>
          )}
        </Bloco>
      ) : null}
    </section>
  )
}
