"use client"

import { useState, type ReactNode } from "react"

import { AjudaCampo } from "@/components/ui/ajuda-campo"
import { CartaoPergunta } from "@/components/ui/cartao-pergunta"
import { GrupoOpcoes, type OpcaoGrupo } from "@/components/ui/grupo-opcoes"
import { mensagemDeErro } from "@/lib/api"

import type { Cliente } from "./grades"
import type { EstadoOnboarding, IdPasso } from "./passos"

type Modo = "planilha" | "preencher" | "reuniao"

/**
 * Taxas, Troca, Estoque e WhatsApp: o dono escolhe enviar a planilha, preencher na grade
 * ("conectar agora", no WhatsApp) ou deixar para a reunião. "Na reunião" completa a aba.
 * `PUT /onboarding/adiadas` recebe o conjunto inteiro de abas adiadas.
 */
export function AdiarReuniao({
  aba,
  estado,
  cliente,
  lojaId,
  aoAtualizar,
  planilha,
  preencher,
  rotuloPreencher = "Preencher na grade",
}: {
  aba: IdPasso
  estado: EstadoOnboarding
  cliente: Cliente
  lojaId: string
  /** Recebe o estado devolvido pela API depois de gravar. */
  aoAtualizar: (estado: EstadoOnboarding) => void
  /** Conteúdo de "enviar a planilha"; sem ele a opção não aparece (ex.: WhatsApp). */
  planilha?: ReactNode
  /** Conteúdo de "preencher" (a grade, ou a conexão do WhatsApp). */
  preencher: ReactNode
  rotuloPreencher?: string
}) {
  const [modo, setModo] = useState<Exclude<Modo, "reuniao">>("preencher")
  const [salvando, setSalvando] = useState(false)
  const [erro, setErro] = useState<string | null>(null)

  const adiadas = estado.abas.filter((a) => a.adiada).map((a) => a.aba)
  const adiada = adiadas.includes(aba)
  const atual: Modo = adiada ? "reuniao" : modo

  const opcoes: OpcaoGrupo[] = [
    ...(planilha ? [{ valor: "planilha", rotulo: "Enviar a planilha modelo" }] : []),
    { valor: "preencher", rotulo: rotuloPreencher },
    { valor: "reuniao", rotulo: "Vou ver isso na reunião" },
  ]

  async function gravar(abas: IdPasso[]) {
    setSalvando(true)
    setErro(null)
    try {
      const { data, error, response } = await cliente.PUT("/lojas/{loja_id}/onboarding/adiadas", {
        params: { path: { loja_id: lojaId } },
        body: { abas },
      })
      if (response.ok && data) {
        aoAtualizar(data)
        return true
      }
      const mensagem = mensagemDeErro(error)
      setErro(mensagem === "Erro inesperado." ? "Não foi possível salvar. Tente de novo." : mensagem)
    } catch {
      setErro("Não foi possível salvar. Verifique a conexão e tente de novo.")
    } finally {
      setSalvando(false)
    }
    return false
  }

  async function escolher(valor: string) {
    if (valor === "reuniao") {
      if (!adiada) await gravar([...adiadas, aba])
      return
    }
    const novo = valor as Exclude<Modo, "reuniao">
    if (adiada) {
      const ok = await gravar(adiadas.filter((a) => a !== aba))
      if (ok) setModo(novo)
      return
    }
    setModo(novo)
  }

  return (
    <div className="flex flex-col gap-4">
      <CartaoPergunta titulo="Como você prefere fazer isto?">
        {(p) => (
          <>
            <GrupoOpcoes
              {...p}
              modo="unica"
              opcoes={opcoes}
              valor={atual}
              desabilitado={salvando}
              onChange={(v) => void escolher(v)}
            />
            {erro ? (
              <p role="alert" className="text-sm text-danger">
                {erro}
              </p>
            ) : null}
          </>
        )}
      </CartaoPergunta>

      {adiada ? (
        <div className="flex flex-col gap-2 rounded-lg bg-muted px-3 py-2">
          <p className="text-sm text-muted-foreground">Combinado: vamos ver isso na reunião.</p>
          <AjudaCampo rotulo="Combinado para a reunião">
            Esta aba conta como completa e você pode mudar de ideia quando quiser.
          </AjudaCampo>
        </div>
      ) : atual === "planilha" && planilha ? (
        planilha
      ) : (
        preencher
      )}
    </div>
  )
}
