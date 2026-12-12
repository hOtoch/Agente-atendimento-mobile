import { useState } from "react"

import { Button } from "@/components/ui/button"
import { Campo } from "@/components/ui/campo"
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { EmptyState } from "@/components/ui/empty-state"
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from "@/components/ui/sheet"
import { Skeleton } from "@/components/ui/skeleton"
import { Textarea } from "@/components/ui/textarea"
import { toast } from "@/components/ui/toast"

import { AVISO_LIMITE, LIMITE_REGRAS, TAMANHO_MAX_REGRA } from "./formatar"
import {
  apagarRegra,
  criarRegra,
  editarRegra,
  useRegras,
  type Gravacao,
  type RegraEquipe,
} from "./use-apontamentos-admin"

/** Uma regra: o texto com Editar e Apagar, ou o campo de edição com Salvar e Cancelar. */
function LinhaDaRegra({
  numero,
  regra,
  editando,
  ocupado,
  aoEditar,
  aoCancelar,
  aoSalvar,
  aoApagar,
}: {
  numero: number
  regra: RegraEquipe
  editando: boolean
  ocupado: boolean
  aoEditar: () => void
  aoCancelar: () => void
  aoSalvar: (texto: string) => Promise<boolean>
  aoApagar: () => void
}) {
  const [texto, setTexto] = useState(regra.texto)
  if (editando) {
    return (
      <li className="flex flex-col gap-2 rounded-lg border border-border p-3">
        <Campo label="Editar regra" dica={`${texto.length} de ${TAMANHO_MAX_REGRA} caracteres`}>
          {(c) => <Textarea {...c} value={texto} maxLength={TAMANHO_MAX_REGRA} rows={3} onChange={(e) => setTexto(e.target.value)} />}
        </Campo>
        <div className="flex gap-2">
          <Button size="sm" disabled={ocupado || texto.trim() === ""} onClick={() => void aoSalvar(texto)}>
            Salvar
          </Button>
          <Button size="sm" variant="outline" disabled={ocupado} onClick={aoCancelar}>
            Cancelar
          </Button>
        </div>
      </li>
    )
  }
  return (
    <li className="flex flex-col gap-2 rounded-lg border border-border p-3">
      <p className="text-sm whitespace-pre-wrap">{regra.texto}</p>
      <div className="flex gap-2">
        <Button size="xs" variant="outline" disabled={ocupado} aria-label={`Editar regra ${numero}`} onClick={aoEditar}>
          Editar
        </Button>
        <Button size="xs" variant="outline" disabled={ocupado} aria-label={`Apagar regra ${numero}`} onClick={aoApagar}>
          Apagar
        </Button>
      </div>
    </li>
  )
}

/**
 * Gaveta com as regras de uma loja: listar, criar, editar e apagar (até 30 regras de até 300 caracteres).
 * O servidor confere os limites; a tela avisa antes e mostra o erro dele se a gravação falhar.
 */
export function EditorRegras({ lojaId, lojaNome, aoFechar }: { lojaId: string | null; lojaNome: string; aoFechar: () => void }) {
  const regras = useRegras(lojaId)
  const [nova, setNova] = useState("")
  const [editando, setEditando] = useState<string | null>(null)
  const [apagando, setApagando] = useState<RegraEquipe | null>(null)
  const [ocupado, setOcupado] = useState(false)
  const [erro, setErro] = useState<string | null>(null)

  const lista = regras.dados ?? []
  const cheia = lista.length >= LIMITE_REGRAS

  async function gravar(chamada: () => Promise<Gravacao>, aoGravar: () => void) {
    setOcupado(true)
    setErro(null)
    const r = await chamada()
    setOcupado(false)
    if (!r.ok) {
      setErro(r.erro)
      return false
    }
    aoGravar()
    regras.recarregar()
    return true
  }

  return (
    <Sheet open={lojaId !== null} onOpenChange={(aberto) => (aberto ? undefined : aoFechar())}>
      <SheetContent className="w-full gap-0 overflow-y-auto sm:max-w-xl">
        <SheetHeader>
          <SheetTitle>Regras da loja</SheetTitle>
          <SheetDescription>{lojaNome}</SheetDescription>
        </SheetHeader>
        <div className="flex flex-col gap-4 p-4 pt-0">
          {regras.status === "carregando" ? (
            <Skeleton aria-label="Carregando regras" className="h-32" />
          ) : regras.status === "erro" || regras.dados === null ? (
            <EmptyState
              title="Não foi possível carregar as regras"
              description="Verifique a conexão e tente de novo."
              action={<Button onClick={regras.recarregar}>Tentar de novo</Button>}
            />
          ) : (
            <>
              <p className="text-sm text-muted-foreground">{`${lista.length} de ${LIMITE_REGRAS} regras`}</p>
              {lista.length === 0 ? (
                <EmptyState title="Nenhuma regra nesta loja" description="A IA segue só o padrão da plataforma." />
              ) : (
                <ul aria-label="Regras" className="flex flex-col gap-2">
                  {lista.map((r, i) => (
                    <LinhaDaRegra
                      key={`${r.id}|${r.texto}`}
                      numero={i + 1}
                      regra={r}
                      editando={editando === r.id}
                      ocupado={ocupado}
                      aoEditar={() => setEditando(r.id)}
                      aoCancelar={() => setEditando(null)}
                      aoSalvar={(texto) =>
                        gravar(() => editarRegra(lojaId!, r.id, texto.trim()), () => {
                          setEditando(null)
                          toast.sucesso("Regra salva")
                        })
                      }
                      aoApagar={() => setApagando(r)}
                    />
                  ))}
                </ul>
              )}
              {cheia ? <p className="text-sm text-muted-foreground">{AVISO_LIMITE}</p> : null}
              <Campo label="Nova regra" dica={`${nova.length} de ${TAMANHO_MAX_REGRA} caracteres`}>
                {(c) => (
                  <Textarea {...c} value={nova} maxLength={TAMANHO_MAX_REGRA} rows={3} onChange={(e) => setNova(e.target.value)} />
                )}
              </Campo>
              {erro ? (
                <p role="alert" className="text-sm text-danger">
                  {erro}
                </p>
              ) : null}
              <div>
                <Button
                  disabled={ocupado || cheia || nova.trim() === ""}
                  onClick={() =>
                    void gravar(() => criarRegra(lojaId!, nova.trim()), () => {
                      setNova("")
                      toast.sucesso("Regra criada")
                    })
                  }
                >
                  Adicionar regra
                </Button>
              </div>
            </>
          )}
        </div>
      </SheetContent>
      <Dialog open={apagando !== null} onOpenChange={(aberto) => (aberto ? undefined : setApagando(null))}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Apagar esta regra?</DialogTitle>
            <DialogDescription>A IA deixa de segui-la na próxima mensagem.</DialogDescription>
          </DialogHeader>
          {apagando ? <p className="rounded-lg bg-muted px-3 py-2 text-sm">{apagando.texto}</p> : null}
          <DialogFooter>
            <Button variant="outline" disabled={ocupado} onClick={() => setApagando(null)}>
              Cancelar
            </Button>
            <Button
              variant="destructive"
              disabled={ocupado}
              onClick={() =>
                void gravar(() => apagarRegra(lojaId!, apagando!.id), () => {
                  setApagando(null)
                  toast.sucesso("Regra apagada")
                })
              }
            >
              Apagar
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </Sheet>
  )
}
