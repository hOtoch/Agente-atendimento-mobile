"use client"

import { useState, type ReactNode } from "react"

import { BlocoLeitura } from "@/components/ui/bloco-leitura"
import { Button } from "@/components/ui/button"
import { Expansivel } from "@/components/ui/expansivel"
import { Selo } from "@/components/ui/selo"
import { Textarea } from "@/components/ui/textarea"

import { Bloco, Chat } from "./conversa"
import {
  alvosDaTentativa,
  chaveMarcacao,
  checagemReprovada,
  checagensParaMarcar,
  json,
  type AlvoMarcacao,
  type Checagem,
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

function SeloDaChecagem({ c }: { c: Checagem }) {
  return c.aplicavel ? (
    <Selo tom={c.passou ? "sucesso" : "perigo"}>{c.passou ? "Passou" : "Falhou"}</Selo>
  ) : (
    <span className="text-xs text-muted-foreground">Não se aplica</span>
  )
}

/** O que a tela mostra do caso nos detalhes técnicos (a fumaça não tem). */
export type ContextoDoCaso = { estado: unknown; ambiente: unknown }

/**
 * Uma tentativa da IA, como o fim da conversa: a resposta avaliada (falas e ferramentas), o veredito junto
 * dela (critérios do juiz, ou as checagens quando não há critério) e, fechados, os detalhes técnicos.
 * Com `somenteLeitura` (fumaça) mostra a conversa inteira, sem botões.
 */
export function Tentativa({
  tentativa,
  rubrica,
  marcacoes,
  gravando,
  gravar,
  contexto,
  somenteLeitura = false,
}: {
  tentativa: TentativaLida
  rubrica: readonly CriterioRubrica[]
  marcacoes: ReadonlyMap<string, MarcacaoGravada>
  gravando: boolean
  gravar: Gravar
  contexto?: ContextoDoCaso
  somenteLeitura?: boolean
}) {
  const n = tentativa.numero
  const alvos = alvosDaTentativa(tentativa)
  const marcacaoDe = (alvo: AlvoMarcacao, id: string) => marcacoes.get(chaveMarcacao(n, alvo, id))
  const reprovadas = tentativa.checagens.filter(checagemReprovada)
  const paraMarcar = checagensParaMarcar(tentativa)
  const semResposta = tentativa.erro !== null || tentativa.naoExecutado !== null
  const temTextoDaIa = tentativa.eventos.some((e) => e.tipo === "agente" && e.texto.trim() !== "")
  const juizRodou = tentativa.juiz !== null && !tentativa.juiz.indisponivel
  const mostraDetalhes = tentativa.checagens.length > 0 || contexto !== undefined

  return (
    <section role="region" aria-label={`Tentativa ${n}`} className="flex flex-col gap-4 rounded-xl border border-border bg-card p-4">
      {!somenteLeitura && alvos.length > 0 ? (
        <div className="flex justify-end">
          <Button
            size="sm"
            variant="outline"
            disabled={gravando}
            onClick={() => void gravar(alvos.map((a) => ({ tentativa: n, ...a, concorda: true })))}
          >
            Concordo com tudo
          </Button>
        </div>
      ) : null}

      {tentativa.erro ? <p className="text-sm text-danger">{`Erro de execução: ${tentativa.erro}`}</p> : null}
      {tentativa.naoExecutado ? <p className="text-sm text-muted-foreground">{`Não executada: ${tentativa.naoExecutado}`}</p> : null}

      {somenteLeitura ? (
        <Bloco titulo="Conversa">
          {tentativa.eventos.length > 0 ? (
            <Chat eventos={tentativa.eventos} />
          ) : (
            <p className="text-sm text-muted-foreground">Sem conversa registrada</p>
          )}
        </Bloco>
      ) : !semResposta ? (
        <Bloco titulo="Resposta avaliada">
          <Chat eventos={tentativa.eventos} comCliente={false} />
          {!temTextoDaIa ? <p className="text-sm text-muted-foreground">Sem texto nesta resposta</p> : null}
        </Bloco>
      ) : null}

      {!somenteLeitura && !semResposta ? (
        <Bloco titulo="Veredito">
          {tentativa.juiz === null ? (
            <p className="text-sm text-muted-foreground">
              {reprovadas.length > 0
                ? "O juiz não rodou: a checagem reprovou"
                : "Este caso não tem critério do juiz: confira as checagens de código"}
            </p>
          ) : tentativa.juiz.indisponivel ? (
            <p className="text-sm text-muted-foreground">
              {reprovadas.length > 0 ? "Juiz indisponível" : "Juiz indisponível: confira as checagens de código"}
            </p>
          ) : null}
          {juizRodou || paraMarcar.length > 0 ? (
            <ul className="flex flex-col gap-2">
              {tentativa.juiz?.indisponivel === false
                ? tentativa.juiz.criterios.map((k) => (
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
                  ))
                : null}
              {paraMarcar.map((c) => (
                <Item key={c.nome} rotulo={`Checagem ${c.nome}`}>
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-mono text-sm">{c.nome}</span>
                    <SeloDaChecagem c={c} />
                  </div>
                  {c.motivo ? <p className="text-sm">{c.motivo}</p> : null}
                  <Marcador
                    tentativa={n}
                    alvo="checagem"
                    alvoId={c.nome}
                    marcacao={marcacaoDe("checagem", c.nome)}
                    gravando={gravando}
                    gravar={gravar}
                  />
                </Item>
              ))}
            </ul>
          ) : null}
        </Bloco>
      ) : null}

      {mostraDetalhes ? (
        <Expansivel titulo="Detalhes técnicos">
          {tentativa.checagens.length > 0 ? (
            <Bloco titulo="Checagens de código">
              <ul className="flex flex-col gap-2">
                {tentativa.checagens.map((c) => (
                  <Item key={c.nome} rotulo={`Detalhe da checagem ${c.nome}`}>
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-mono text-sm">{c.nome}</span>
                      <SeloDaChecagem c={c} />
                    </div>
                    {c.motivo ? <p className="text-sm">{c.motivo}</p> : null}
                  </Item>
                ))}
              </ul>
            </Bloco>
          ) : null}
          {contexto ? (
            <>
              <BlocoLeitura titulo="Ficha e estado">{json(contexto.estado ?? {})}</BlocoLeitura>
              <BlocoLeitura titulo="Ambiente">{json(contexto.ambiente ?? {})}</BlocoLeitura>
            </>
          ) : null}
        </Expansivel>
      ) : null}
    </section>
  )
}
