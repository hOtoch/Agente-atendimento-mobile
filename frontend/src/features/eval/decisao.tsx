"use client"

import { Plus, Trash2 } from "lucide-react"
import { useState } from "react"

import { Button } from "@/components/ui/button"
import { Campo } from "@/components/ui/campo"
import { GrupoOpcoes } from "@/components/ui/grupo-opcoes"
import { Input } from "@/components/ui/input"
import { Textarea } from "@/components/ui/textarea"
import { toast } from "@/components/ui/toast"

import type { CriterioRubrica, Gravidade, SituacaoCaso } from "./formatar"
import { gravarDecisao, type DetalheItem } from "./use-eval"

type Linha = { chave: number; id: string; descricao: string; novo: boolean }

const SITUACOES = [
  { valor: "aprovado", rotulo: "Aprovado" },
  { valor: "ajustar", rotulo: "Ajustar" },
  { valor: "arquivado", rotulo: "Arquivado" },
]
const GRAVIDADES = [
  { valor: "critico", rotulo: "Crítico" },
  { valor: "desejavel", rotulo: "Desejável" },
]

const MENSAGEM_DO_MOTIVO: Record<string, string> = {
  rubrica_vazia: "A rubrica precisa de pelo menos um critério",
  id_repetido: "Dois critérios têm o mesmo id",
  criterio_sem_descricao: "Todo critério precisa de id e descrição",
}

/** Valida a rubrica editada; devolve a mensagem de erro ou `null`. */
function erroDaRubrica(linhas: readonly Linha[]): string | null {
  if (linhas.length === 0) return MENSAGEM_DO_MOTIVO.rubrica_vazia
  if (linhas.some((l) => l.id.trim() === "" || l.descricao.trim() === "")) return MENSAGEM_DO_MOTIVO.criterio_sem_descricao
  if (new Set(linhas.map((l) => l.id.trim())).size !== linhas.length) return MENSAGEM_DO_MOTIVO.id_repetido
  return null
}

function igual(a: readonly CriterioRubrica[], b: readonly CriterioRubrica[]): boolean {
  return a.length === b.length && a.every((x, i) => x.id === b[i].id && x.descricao === b[i].descricao)
}

/**
 * Painel de decisão de um caso: situação, gravidade, rubrica (editável) e comentário. Salva para o hash
 * que o admin viu. A decisão antiga de outro conteúdo (hash diferente) não preenche nada.
 */
export function PainelDecisao({
  detalhe,
  rubricaDoCaso,
  aoSalvar,
}: {
  detalhe: DetalheItem
  rubricaDoCaso: readonly CriterioRubrica[]
  aoSalvar: () => void
}) {
  const { item, decisao } = detalhe
  const vigente = decisao !== null && decisao.caso_hash === item.caso_hash ? decisao : null
  const rubricaInicial: readonly CriterioRubrica[] = vigente?.rubrica ?? rubricaDoCaso

  const [situacao, setSituacao] = useState<SituacaoCaso | null>(vigente?.situacao ?? null)
  const [gravidade, setGravidade] = useState<Gravidade>(
    vigente?.gravidade ?? (item.gravidade === "desejavel" ? "desejavel" : "critico"),
  )
  const [linhas, setLinhas] = useState<Linha[]>(() =>
    rubricaInicial.map((k, i) => ({ chave: i, id: k.id, descricao: k.descricao, novo: false })),
  )
  const [proximaChave, setProximaChave] = useState(rubricaInicial.length)
  const [comentario, setComentario] = useState(vigente?.comentario ?? "")
  const [erro, setErro] = useState<string | null>(null)
  const [salvando, setSalvando] = useState(false)

  const editar = (chave: number, campo: "id" | "descricao", valor: string) =>
    setLinhas((ls) => ls.map((l) => (l.chave === chave ? { ...l, [campo]: valor } : l)))

  function incluir() {
    setLinhas((ls) => [...ls, { chave: proximaChave, id: "", descricao: "", novo: true }])
    setProximaChave((c) => c + 1)
  }

  async function salvar() {
    if (situacao === null) {
      setErro("Escolha a situação do caso")
      return
    }
    const rubrica = linhas.map((l) => ({ id: l.id.trim(), descricao: l.descricao.trim() }))
    const mudou = !igual(rubrica, rubricaDoCaso)
    const problema = mudou ? erroDaRubrica(linhas) : null
    if (problema) {
      setErro(problema)
      return
    }
    setErro(null)
    setSalvando(true)
    const texto = comentario.trim()
    const resultado = await gravarDecisao(item.item_id, {
      caso_hash: item.caso_hash,
      situacao,
      gravidade,
      ...(mudou ? { rubrica } : {}),
      ...(texto ? { comentario: texto } : {}),
    })
    setSalvando(false)
    if (resultado.ok) {
      toast.sucesso("Decisão salva")
      aoSalvar()
    } else {
      const mensagem = resultado.motivo ? MENSAGEM_DO_MOTIVO[resultado.motivo] : undefined
      toast.erro("Não foi possível salvar a decisão", { descricao: mensagem ?? resultado.mensagem ?? "Nada foi alterado." })
    }
  }

  return (
    <section role="region" aria-labelledby="eval-decisao" className="flex flex-col gap-4 rounded-xl border border-border bg-card p-4">
      <h3 id="eval-decisao" className="font-heading text-base font-semibold">
        Decisão do caso
      </h3>
      <div className="flex flex-col gap-1">
        <span id="eval-situacao" className="text-sm font-medium">
          Situação
        </span>
        <GrupoOpcoes
          modo="unica"
          aria-labelledby="eval-situacao"
          opcoes={SITUACOES}
          valor={situacao}
          onChange={(v) => setSituacao(v as SituacaoCaso)}
        />
      </div>
      <div className="flex flex-col gap-1">
        <span id="eval-gravidade" className="text-sm font-medium">
          Gravidade
        </span>
        <GrupoOpcoes
          modo="unica"
          aria-labelledby="eval-gravidade"
          opcoes={GRAVIDADES}
          valor={gravidade}
          onChange={(v) => setGravidade(v as Gravidade)}
        />
      </div>

      <div className="flex flex-col gap-2">
        <span className="text-sm font-medium">Rubrica</span>
        <ul className="flex flex-col gap-2">
          {linhas.map((l, i) => {
            const nome = l.novo ? `novo ${linhas.slice(0, i + 1).filter((x) => x.novo).length}` : l.id
            return (
              <li key={l.chave} className="flex flex-col gap-2 rounded-lg border border-border p-3">
                <div className="flex items-center justify-between gap-2">
                  {l.novo ? (
                    <Input
                      aria-label={`Id do critério ${nome}`}
                      placeholder="id_do_criterio"
                      value={l.id}
                      onChange={(e) => editar(l.chave, "id", e.target.value)}
                    />
                  ) : (
                    <span className="font-mono text-sm">{l.id}</span>
                  )}
                  <Button variant="ghost" size="sm" aria-label={`Tirar o critério ${nome}`} onClick={() => setLinhas((ls) => ls.filter((x) => x.chave !== l.chave))}>
                    <Trash2 aria-hidden="true" data-icon="inline-start" />
                    Tirar
                  </Button>
                </div>
                <Textarea
                  aria-label={`Descrição ${l.novo ? "do critério" : "de"} ${nome}`}
                  value={l.descricao}
                  onChange={(e) => editar(l.chave, "descricao", e.target.value)}
                />
              </li>
            )
          })}
        </ul>
        <Button variant="outline" size="sm" className="w-fit" onClick={incluir}>
          <Plus aria-hidden="true" data-icon="inline-start" />
          Incluir critério
        </Button>
      </div>

      <Campo label="Comentário da decisão">
        {(controle) => <Textarea {...controle} value={comentario} onChange={(e) => setComentario(e.target.value)} />}
      </Campo>

      {erro ? (
        <p role="alert" className="text-sm text-danger">
          {erro}
        </p>
      ) : null}
      <Button className="w-fit" disabled={salvando} onClick={() => void salvar()}>
        Salvar decisão
      </Button>
    </section>
  )
}
