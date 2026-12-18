"use client"

import Link from "next/link"
import { useState } from "react"

import { AjudaCampo } from "@/components/ui/ajuda-campo"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { formatarData } from "@/features/configuracoes/erp"
import { DialogoConfirmacao } from "@/features/lojas/dialogo-confirmacao"

import { errosDoCorpo, type Cliente } from "./grades"

type Retorno = { tipo: "ok" | "aviso" | "erro"; texto: string; motivos: string[] }

const ERRO_PADRAO = "Não foi possível puxar as taxas do ERP"

/** Mensagem da API num 409 (`mensagem` do corpo ou a primeira de `erros`). */
function mensagemDaApi(corpo: unknown): string | null {
  if (typeof corpo === "object" && corpo !== null && "mensagem" in corpo) {
    const { mensagem } = corpo as { mensagem: unknown }
    if (typeof mensagem === "string" && mensagem) return mensagem
  }
  return errosDoCorpo(corpo)?.[0]?.mensagem ?? null
}

/**
 * Origem das taxas no topo da grade (spec 061): "Taxas do ERP" com a data da última atualização ou
 * "Taxas digitadas pela loja", os avisos da última leitura e, com o ERP conectado, o botão que puxa as taxas na hora.
 * O retorno do botão fica aqui mesmo, na aba; `aoPuxar` recarrega a grade quando a origem pode ter mudado.
 */
export function OrigemDasTaxas({
  origem,
  sincronizadasEm,
  erpConectado,
  avisos,
  cliente,
  lojaId,
  aoPuxar,
}: {
  origem: "erp" | "planilha"
  sincronizadasEm: string | null
  erpConectado: boolean
  avisos: string[]
  cliente: Cliente
  lojaId: string
  /** Chamado depois que as taxas do ERP foram aplicadas (recarregar a grade). */
  aoPuxar: () => void
}) {
  const [puxando, setPuxando] = useState(false)
  const [confirmando, setConfirmando] = useState(false)
  const [retorno, setRetorno] = useState<Retorno | null>(null)

  async function puxar() {
    setConfirmando(false)
    setPuxando(true)
    setRetorno(null)
    try {
      const r = await cliente.POST("/lojas/{loja_id}/config/taxas/puxar-erp", {
        params: { path: { loja_id: lojaId } },
      })
      if (!r.response.ok || !r.data) {
        setRetorno({ tipo: "erro", texto: mensagemDaApi(r.error) ?? ERRO_PADRAO, motivos: [] })
      } else if (r.data.status === "aplicado") {
        setRetorno({ tipo: "ok", texto: "Taxas atualizadas do ERP", motivos: [] })
        aoPuxar()
      } else if (r.data.status === "sem_taxas") {
        setRetorno({
          tipo: "aviso",
          texto: "O ERP não tem taxas de cartão cadastradas; vale a grade",
          motivos: [],
        })
        // sem taxas no ERP a grade volta a ser editável (com os mesmos valores)
        aoPuxar()
      } else {
        setRetorno({ tipo: "erro", texto: ERRO_PADRAO, motivos: r.data.avisos })
      }
    } catch {
      setRetorno({ tipo: "erro", texto: `${ERRO_PADRAO}. Verifique a conexão e tente de novo.`, motivos: [] })
    } finally {
      setPuxando(false)
    }
  }

  return (
    <div className="flex flex-col gap-2">
      <div className="flex flex-wrap items-center gap-2">
        <Badge variant={origem === "erp" ? "secondary" : "outline"}>
          {origem === "erp" ? "Taxas do ERP" : "Taxas digitadas pela loja"}
        </Badge>
        {origem === "erp" && sincronizadasEm ? (
          <span className="text-sm text-muted-foreground">
            Atualizadas em {formatarData(sincronizadasEm)}
          </span>
        ) : null}
      </div>
      {origem === "erp" ? (
        <>
          <AjudaCampo rotulo="Taxas do ERP">
            Para editar, desligue “Usar as taxas do cartão do ERP” em Ajustes.
          </AjudaCampo>
          <Link
            href="/configuracoes?ajuste=erp"
            className="text-sm font-medium text-primary underline-offset-4 hover:underline"
          >
            Abrir a conexão com o ERP
          </Link>
        </>
      ) : null}
      {avisos.length > 0 ? (
        <ul className="list-disc pl-5 text-sm text-muted-foreground">
          {avisos.map((aviso) => (
            <li key={aviso}>{aviso}</li>
          ))}
        </ul>
      ) : null}
      {erpConectado ? (
        <div>
          <Button
            variant="outline"
            disabled={puxando}
            onClick={() => (origem === "planilha" ? setConfirmando(true) : void puxar())}
          >
            {puxando ? "Puxando taxas…" : "Puxar taxas do ERP agora"}
          </Button>
        </div>
      ) : null}
      {retorno ? (
        <div
          role={retorno.tipo === "erro" ? "alert" : "status"}
          className={retorno.tipo === "erro" ? "flex flex-col gap-1 text-sm text-danger" : "flex flex-col gap-1 text-sm"}
        >
          <p>{retorno.texto}</p>
          {retorno.motivos.map((motivo) => (
            <p key={motivo}>{motivo}</p>
          ))}
        </div>
      ) : null}
      {confirmando ? (
        <DialogoConfirmacao
          titulo="Trocar pelas taxas do ERP?"
          descricao="As taxas da grade serão trocadas pelas do ERP."
          confirmar="Trocar pelas do ERP"
          enviando={false}
          onConfirmar={() => void puxar()}
          onFechar={() => setConfirmando(false)}
        />
      ) : null}
    </div>
  )
}
