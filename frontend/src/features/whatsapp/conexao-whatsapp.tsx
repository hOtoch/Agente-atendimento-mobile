"use client"

import { useState } from "react"

import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { CartaoPergunta } from "@/components/ui/cartao-pergunta"
import { Skeleton } from "@/components/ui/skeleton"
import { DialogoConfirmacao } from "@/features/lojas/dialogo-confirmacao"
import type { Cliente } from "@/features/onboarding/grades"
import type { EstadoConexao } from "@/lib/api"

import { formatarNumeroWhatsapp } from "./numero"
import { useConexaoWhatsapp } from "./use-conexao-whatsapp"

const ROTULO: Record<EstadoConexao, { texto: string; variante: "success" | "warning" | "danger" }> = {
  conectado: { texto: "Conectado", variante: "success" },
  conectando: { texto: "Conectando", variante: "warning" },
  desconectado: { texto: "Desconectado", variante: "danger" },
  inexistente: { texto: "Desconectado", variante: "danger" },
}

const ERRO_DESVINCULAR = "Não foi possível desvincular agora. Verifique se o serviço do WhatsApp está no ar e tente de novo."

/** A API devolve `data:image/png;base64,...`; aceita também o base64 cru sem duplicar o prefixo. */
function origemDoQr(qr: string): string {
  return qr.startsWith("data:") ? qr : `data:image/png;base64,${qr}`
}

/**
 * A conexão do WhatsApp da loja: situação, QR Code (aparece sozinho, se renova e pausa em 2 min), o número
 * conectado e o Desvincular. Usada no onboarding e em Ajustes; gerente e admin geral agem igual.
 * `onMudou` avisa quando a conexão mudou (conectou ou desvinculou), para quem mostra um resumo recarregar.
 */
export function ConexaoWhatsapp({
  cliente,
  lojaId,
  onMudou,
}: {
  cliente: Cliente
  lojaId: string
  onMudou?: () => void
}) {
  const conexao = useConexaoWhatsapp(cliente, lojaId, onMudou)
  const { estado, numero, qr, qrExpirou, indisponivel, ocupado } = conexao
  const [confirmando, setConfirmando] = useState(false)
  const [erroDesvincular, setErroDesvincular] = useState<string | null>(null)

  const rotulo = estado ? ROTULO[estado] : null
  const gerando = estado === "conectando" && qr === null && !qrExpirou && !indisponivel
  const podeConectar = estado !== null && estado !== "conectado" && estado !== "conectando" && qr === null && !qrExpirou && !indisponivel

  function abrirConfirmacao() {
    setErroDesvincular(null)
    setConfirmando(true)
  }

  async function confirmarDesvincular() {
    setErroDesvincular(null)
    if (await conexao.desvincular()) setConfirmando(false)
    else setErroDesvincular(ERRO_DESVINCULAR)
  }

  return (
    <div className="flex flex-col gap-4">
      <CartaoPergunta titulo="Situação da conexão">
        <div className="flex items-center gap-2">
          {rotulo ? <Badge variant={rotulo.variante}>{rotulo.texto}</Badge> : !indisponivel && <Skeleton className="h-5 w-24" />}
        </div>
        {indisponivel && (
          <div role="alert" className="flex flex-col items-start gap-2 text-sm text-danger">
            <p>Evolution indisponível. Verifique se o serviço do WhatsApp está no ar e tente de novo.</p>
            <Button variant="outline" size="sm" onClick={() => void conexao.conectar()} disabled={ocupado}>
              Tentar de novo
            </Button>
          </div>
        )}
      </CartaoPergunta>

      <CartaoPergunta
        titulo="Conectar o WhatsApp da loja"
        ajuda={qr ? "O QR Code se renova sozinho a cada 20 segundos." : undefined}
      >
        {estado === "conectado" ? (
          <>
            <p className="text-sm">
              {numero ? `Conectado: ${formatarNumeroWhatsapp(numero)}` : "WhatsApp conectado: as conversas já chegam."}
            </p>
            <div>
              <Button variant="outline" onClick={abrirConfirmacao} disabled={ocupado}>
                Desvincular
              </Button>
            </div>
          </>
        ) : (
          <>
            {qr ? (
              <div className="flex justify-center">
                {/* eslint-disable-next-line @next/next/no-img-element -- QR em data URI vindo da API */}
                <img
                  src={origemDoQr(qr)}
                  alt="QR Code para conectar o WhatsApp da loja"
                  className="size-64 rounded-lg border border-border bg-background p-2"
                />
              </div>
            ) : gerando ? (
              <p className="text-sm text-muted-foreground">Gerando o QR Code…</p>
            ) : null}
            {qr && <p className="text-sm text-muted-foreground">No celular, abra Aparelhos conectados no WhatsApp.</p>}
            {qrExpirou && !indisponivel && (
              <>
                <p className="text-sm text-muted-foreground">O QR Code expirou.</p>
                <div>
                  <Button onClick={() => void conexao.conectar()} disabled={ocupado}>
                    Gerar novo QR
                  </Button>
                </div>
              </>
            )}
            {podeConectar && (
              <div>
                <Button onClick={() => void conexao.conectar()} disabled={ocupado}>
                  Conectar
                </Button>
              </div>
            )}
          </>
        )}
      </CartaoPergunta>

      {confirmando && (
        <DialogoConfirmacao
          titulo="Desvincular o WhatsApp?"
          descricao={
            <>
              {numero ? `O número ${formatarNumeroWhatsapp(numero)} será desvinculado. ` : null}A loja para de receber as
              conversas do WhatsApp até conectar de novo. As conversas já recebidas ficam no painel.
            </>
          }
          confirmar="Desvincular"
          destrutivo
          erro={erroDesvincular}
          enviando={ocupado}
          onConfirmar={() => void confirmarDesvincular()}
          onFechar={() => setConfirmando(false)}
        />
      )}
    </div>
  )
}
