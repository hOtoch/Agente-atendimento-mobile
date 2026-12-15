"use client"

import { useEffect, useState } from "react"

import { BlocoLeitura } from "@/components/ui/bloco-leitura"
import { Button } from "@/components/ui/button"
import { Campo } from "@/components/ui/campo"
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog"
import { Skeleton } from "@/components/ui/skeleton"
import { Textarea } from "@/components/ui/textarea"
import { api } from "@/lib/api"
import type { components } from "@/lib/api/schema"
import type { LojaAdmin } from "@/lib/sessao"

import { executar } from "./operacao"
import { formatarData } from "./rotulos"

type EmUso = components["schemas"]["VersaoPerfilSchema"]

type Carga =
  | { estado: "carregando" }
  | { estado: "erro" }
  | { estado: "pronto"; emUso: EmUso | null }

const SEM_PERFIL = "Esta loja não tem perfil em uso."

/**
 * Derrubar o perfil de atendimento em uso de uma loja: mostra a versão (quem enviou, o aceite e o texto
 * que a IA recebe) e pede o motivo, obrigatório. A loja volta ao perfil anterior ou ao padrão da Power,
 * e o lojista vê o motivo na tela dele.
 */
export function DialogoDerrubarPerfil({
  loja,
  onConcluir,
  onFechar,
}: {
  loja: LojaAdmin
  onConcluir: () => void
  onFechar: () => void
}) {
  const [carga, setCarga] = useState<Carga>({ estado: "carregando" })
  const [motivo, setMotivo] = useState("")
  const [erro, setErro] = useState<string | null>(null)
  const [enviando, setEnviando] = useState(false)

  const [tentativa, setTentativa] = useState(0)

  useEffect(() => {
    let vigente = true
    void executar(() => api.GET("/admin/lojas/{id}/perfil", { params: { path: { id: loja.id } } })).then((r) => {
      if (!vigente) return
      if (r.ok) setCarga({ estado: "pronto", emUso: r.dados })
      else if (r.erro.codigo === "sem_perfil_em_uso") setCarga({ estado: "pronto", emUso: null })
      else setCarga({ estado: "erro" })
    })
    return () => {
      vigente = false
    }
  }, [loja.id, tentativa])

  function tentarDeNovo() {
    setCarga({ estado: "carregando" })
    setTentativa((t) => t + 1)
  }

  const motivoLimpo = motivo.trim()

  async function derrubar() {
    if (!motivoLimpo) return
    setEnviando(true)
    setErro(null)
    const r = await executar(() =>
      api.POST("/admin/lojas/{id}/perfil/recusar", {
        params: { path: { id: loja.id } },
        body: { motivo: motivoLimpo },
      }),
    )
    setEnviando(false)
    if (r.ok) return onConcluir()
    setErro(r.erro.codigo === "sem_perfil_em_uso" ? SEM_PERFIL : r.erro.mensagem)
  }

  const emUso = carga.estado === "pronto" ? carga.emUso : null

  return (
    <Dialog open onOpenChange={(aberto) => (aberto ? undefined : onFechar())}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{`Derrubar perfil: ${loja.nome}`}</DialogTitle>
          <DialogDescription>A loja volta ao perfil anterior ou ao padrão da Power.</DialogDescription>
        </DialogHeader>

        {carga.estado === "carregando" ? <Skeleton aria-label="Carregando perfil" className="h-20 w-full" /> : null}

        {carga.estado === "erro" ? (
          <div className="flex flex-col items-start gap-2">
            <p role="alert" className="text-sm text-danger">
              Não foi possível carregar o perfil.
            </p>
            <Button variant="outline" size="sm" onClick={tentarDeNovo}>
              Tentar de novo
            </Button>
          </div>
        ) : null}

        {carga.estado === "pronto" && !emUso ? <p className="text-sm text-muted-foreground">{SEM_PERFIL}</p> : null}

        {emUso ? (
          <div className="flex flex-col gap-3 text-sm">
            <div className="flex flex-col gap-1">
              <p className="font-medium">{`Versão ${emUso.numero}`}</p>
              <p>
                {emUso.enviado_por_email ? `Enviado por ${emUso.enviado_por_email}` : "Enviado por usuário não identificado"}
                {` em ${formatarData(emUso.criado_em)}`}
              </p>
              <p>
                {emUso.aceite_em
                  ? `Aceite em ${formatarData(emUso.aceite_em)}`
                  : "Sem aceite (versão anterior à regra)"}
              </p>
            </div>
            {emUso.texto_prompt ? (
              <BlocoLeitura titulo="Texto que a IA recebe">{emUso.texto_prompt}</BlocoLeitura>
            ) : null}
            <Campo label="Motivo" dica="O lojista vê este motivo no painel.">
              {(c) => (
                <Textarea {...c} maxLength={500} value={motivo} onChange={(e) => setMotivo(e.target.value)} />
              )}
            </Campo>
          </div>
        ) : null}

        {erro ? (
          <p role="alert" className="text-sm text-danger">
            {erro}
          </p>
        ) : null}

        {emUso ? (
          <DialogFooter>
            <Button variant="outline" disabled={enviando} onClick={onFechar}>
              Cancelar
            </Button>
            <Button variant="destructive" disabled={enviando || !motivoLimpo} onClick={() => void derrubar()}>
              Derrubar perfil
            </Button>
          </DialogFooter>
        ) : null}
      </DialogContent>
    </Dialog>
  )
}
