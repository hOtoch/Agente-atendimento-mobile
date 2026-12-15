"use client"

import { useEffect, useState } from "react"

import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Campo } from "@/components/ui/campo"
import { Textarea } from "@/components/ui/textarea"
import { useToast } from "@/components/ui/toast"
import { errosDoCorpo, type Cliente } from "@/features/onboarding/grades"
import type { components } from "@/lib/api/schema"

import { CarregandoConfig, CartaoAjustes, ERRO_REDE } from "./followup-cartao"

type Perfil = components["schemas"]["PerfilSchema"]

const INDICACAO_MAX = 500

type Props = { cliente: Cliente; lojaId: string; onSalvo?: () => void }

/** Explicação do "?" (o título do painel a mostra ao lado do nome). */
export const AJUDA_INDICACAO =
  "Quando o cliente não decide a compra e não é um cliente em potencial, a IA apresenta este texto e pergunta se ele quer indicar alguém. As indicações ficam no cliente para o vendedor contatar; nada é enviado automaticamente ao indicado. Vazio = programa desligado."

/** Cartão antigo do programa de indicação, até a página de Ajustes trocar pelo painel. */
export function ProgramaIndicacao({ cliente, lojaId }: Props) {
  const [desligado, setDesligado] = useState(false)
  return (
    <CartaoAjustes
      titulo="Programa de indicação"
      descricao="Texto que a IA oferece a quem não vai comprar agora."
      ajuda={AJUDA_INDICACAO}
      acao={desligado ? <Badge variant="outline">Desligado</Badge> : null}
    >
      <CorpoIndicacao cliente={cliente} lojaId={lojaId} aoMudarDesligado={setDesligado} />
    </CartaoAjustes>
  )
}

/** Painel do ajuste (sem cartão nem título): o texto do programa e o Salvar. */
export function IndicacaoPainel({ cliente, lojaId, onSalvo }: Props) {
  return (
    <div className="flex flex-col gap-4">
      <CorpoIndicacao cliente={cliente} lojaId={lojaId} onSalvo={onSalvo} />
    </div>
  )
}

/**
 * Texto do programa de indicação da loja (campo do perfil). Vazio = desligado. Salva o perfil
 * inteiro com só esse campo alterado: o resto volta como veio da API.
 */
function CorpoIndicacao({
  cliente,
  lojaId,
  onSalvo,
  aoMudarDesligado,
}: Props & { aoMudarDesligado?: (desligado: boolean) => void }) {
  const toast = useToast()
  const [perfil, setPerfil] = useState<Perfil | null>(null)
  const [texto, setTexto] = useState("")
  const [erro, setErro] = useState<string | undefined>()
  const [falha, setFalha] = useState<string | null>(null)
  const [salvando, setSalvando] = useState(false)

  useEffect(() => {
    let ativo = true
    const erroCarga = "Não foi possível carregar o programa de indicação."
    cliente
      .GET("/lojas/{loja_id}/config/perfil", { params: { path: { loja_id: lojaId } } })
      .then(({ data, response }) => {
        if (!ativo) return
        if (!response.ok || !data) {
          setFalha(erroCarga)
          return
        }
        setPerfil(data)
        setTexto(data.programa_indicacao ?? "")
      })
      .catch(() => ativo && setFalha(erroCarga))
    return () => {
      ativo = false
    }
  }, [cliente, lojaId])

  const desligado = perfil !== null && (perfil.programa_indicacao ?? "").trim() === ""
  useEffect(() => {
    aoMudarDesligado?.(desligado)
  }, [desligado, aoMudarDesligado])

  async function salvar() {
    if (!perfil) return
    if (texto.trim().length > INDICACAO_MAX) {
      setErro(`No máximo ${INDICACAO_MAX} caracteres.`)
      return
    }
    setErro(undefined)
    setSalvando(true)
    try {
      const { response, error } = await cliente.PUT("/lojas/{loja_id}/config/perfil", {
        params: { path: { loja_id: lojaId } },
        body: { ...perfil, programa_indicacao: texto.trim() === "" ? null : texto.trim() },
      })
      if (response.ok) {
        setPerfil({ ...perfil, programa_indicacao: texto.trim() === "" ? null : texto.trim() })
        toast.sucesso("Programa de indicação: salvo.")
        onSalvo?.()
      } else {
        const campo = (errosDoCorpo(error) ?? []).find((e) => e.caminho === "programa_indicacao")
        setErro(campo?.mensagem ?? "Não foi possível salvar. Tente de novo.")
        toast.erro("Corrija o campo destacado e salve de novo.")
      }
    } catch {
      toast.erro(ERRO_REDE)
    } finally {
      setSalvando(false)
    }
  }

  return (
    <>
      {falha || perfil === null ? (
        <CarregandoConfig falha={falha} />
      ) : (
        <>
          <Campo label="Texto do programa" dica="Ex.: Indique um amigo e ganhe uma capinha." erro={erro}>
            {(p) => (
              <Textarea
                {...p}
                rows={3}
                value={texto}
                onChange={(e) => {
                  setTexto(e.target.value)
                  setErro(undefined)
                }}
              />
            )}
          </Campo>
          <div>
            <Button onClick={() => void salvar()} disabled={salvando}>
              {salvando ? "Salvando…" : "Salvar indicação"}
            </Button>
          </div>
        </>
      )}
    </>
  )
}
