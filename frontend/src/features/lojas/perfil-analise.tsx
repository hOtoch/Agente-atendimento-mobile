"use client"

import { useEffect, useState } from "react"

import { Button } from "@/components/ui/button"
import { Campo } from "@/components/ui/campo"
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { Skeleton } from "@/components/ui/skeleton"
import { Textarea } from "@/components/ui/textarea"
import { api } from "@/lib/api"
import type { components } from "@/lib/api/schema"
import type { LojaAdmin } from "@/lib/sessao"

import { DialogoConfirmacao } from "./dialogo-confirmacao"
import { executar } from "./operacao"

type EmAnalise = NonNullable<components["schemas"]["PerfilAdminSchema"]["em_analise"]>

type Carga = { estado: "carregando" } | { estado: "erro" } | { estado: "pronto"; emAnalise: EmAnalise | null }

type Etapa = "ver" | "recusar" | "forcar"

/**
 * Perfil de atendimento em análise de uma loja: tentativas e falha do teste automático, aprovar (se o teste
 * não aprovou, `aprovacao_bloqueada` pede a confirmação extra e repete com `forcar`) e recusar com motivo.
 */
export function DialogoPerfil({
  loja,
  onConcluir,
  onFechar,
}: {
  loja: LojaAdmin
  onConcluir: () => void
  onFechar: () => void
}) {
  const [carga, setCarga] = useState<Carga>({ estado: "carregando" })
  const [etapa, setEtapa] = useState<Etapa>("ver")
  const [casos, setCasos] = useState<string[]>([])
  const [motivo, setMotivo] = useState("")
  const [erroMotivo, setErroMotivo] = useState<string | undefined>()
  const [erro, setErro] = useState<string | null>(null)
  const [enviando, setEnviando] = useState(false)

  const [tentativa, setTentativa] = useState(0)

  useEffect(() => {
    let vigente = true
    void executar(() => api.GET("/admin/lojas/{id}/perfil", { params: { path: { id: loja.id } } })).then((r) => {
      if (vigente) setCarga(r.ok ? { estado: "pronto", emAnalise: r.dados.em_analise } : { estado: "erro" })
    })
    return () => {
      vigente = false
    }
  }, [loja.id, tentativa])

  function tentarDeNovo() {
    setCarga({ estado: "carregando" })
    setTentativa((t) => t + 1)
  }

  async function aprovar(forcar: boolean) {
    setEnviando(true)
    setErro(null)
    const r = await executar(() =>
      api.POST("/admin/lojas/{id}/perfil/aprovar", { params: { path: { id: loja.id } }, body: { forcar } }),
    )
    setEnviando(false)
    if (r.ok) return onConcluir()
    if (r.erro.codigo === "aprovacao_bloqueada" && !forcar) {
      setCasos(r.erro.casos)
      setEtapa("forcar")
      return
    }
    setErro(r.erro.mensagem)
  }

  async function recusar() {
    const motivoLimpo = motivo.trim()
    if (!motivoLimpo) {
      setErroMotivo("Informe o motivo da recusa")
      return
    }
    setErroMotivo(undefined)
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
    setErro(r.erro.mensagem)
  }

  if (etapa === "forcar") {
    return (
      <DialogoConfirmacao
        titulo="Aprovar mesmo assim?"
        descricao={
          casos.length > 0
            ? `O teste automático não aprovou esta versão (casos: ${casos.join(", ")}). Ela passa a valer para os clientes da ${loja.nome}.`
            : `O teste automático não aprovou esta versão. Ela passa a valer para os clientes da ${loja.nome}.`
        }
        confirmar="Aprovar mesmo assim"
        erro={erro}
        enviando={enviando}
        onConfirmar={() => void aprovar(true)}
        onFechar={() => {
          setErro(null)
          setEtapa("ver")
        }}
      />
    )
  }

  const emAnalise = carga.estado === "pronto" ? carga.emAnalise : null

  return (
    <Dialog open onOpenChange={(aberto) => (aberto ? undefined : onFechar())}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{`Perfil em análise: ${loja.nome}`}</DialogTitle>
          <DialogDescription>
            O perfil de atendimento que o lojista enviou e o teste automático não aprovou sozinho.
          </DialogDescription>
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

        {carga.estado === "pronto" && !emAnalise ? (
          <p className="text-sm text-muted-foreground">Nenhuma versão em análise</p>
        ) : null}

        {emAnalise ? (
          <div className="flex flex-col gap-2 text-sm">
            <p className="font-medium">{`Versão ${emAnalise.versao}`}</p>
            <p>{`Tentativas do teste: ${emAnalise.tentativas}`}</p>
            {!emAnalise.testado ? (
              <p className="text-muted-foreground">Ainda sem resultado do teste automático.</p>
            ) : null}
            {emAnalise.falha ? <p>{`Falha: ${emAnalise.falha}`}</p> : null}
          </div>
        ) : null}

        {emAnalise && etapa === "recusar" ? (
          <Campo label="Motivo da recusa" erro={erroMotivo} dica="O lojista vê este motivo no painel.">
            {(c) => (
              <Textarea {...c} maxLength={500} value={motivo} onChange={(e) => setMotivo(e.target.value)} />
            )}
          </Campo>
        ) : null}

        {erro ? (
          <p role="alert" className="text-sm text-danger">
            {erro}
          </p>
        ) : null}

        {emAnalise ? (
          <DialogFooter>
            {etapa === "recusar" ? (
              <>
                <Button variant="outline" disabled={enviando} onClick={() => setEtapa("ver")}>
                  Voltar
                </Button>
                <Button variant="destructive" disabled={enviando} onClick={() => void recusar()}>
                  Confirmar recusa
                </Button>
              </>
            ) : (
              <>
                <Button
                  variant="outline"
                  disabled={enviando}
                  onClick={() => {
                    setErro(null)
                    setEtapa("recusar")
                  }}
                >
                  Recusar
                </Button>
                <Button disabled={enviando} onClick={() => void aprovar(false)}>
                  Aprovar
                </Button>
              </>
            )}
          </DialogFooter>
        ) : null}
      </DialogContent>
    </Dialog>
  )
}
