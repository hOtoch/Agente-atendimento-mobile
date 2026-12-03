"use client"

import { X } from "lucide-react"
import { useId, useRef, useState, type ChangeEvent } from "react"

import { Button } from "@/components/ui/button"
import { Checkbox } from "@/components/ui/checkbox"
import { GrupoOpcoes } from "@/components/ui/grupo-opcoes"
import { Input } from "@/components/ui/input"

import type { ConversaEscolhida, ErrosPerfil } from "./formulario"
import { lerTexto, participantesDoTxt } from "./participantes"
import { ARQUIVOS_MAX, TAMANHO_ARQUIVO_MAX } from "./rotulos"

/**
 * Envio opcional de conversas exportadas do WhatsApp (.txt): o arquivo é lido aqui só para listar
 * os participantes; nada sai do navegador antes do envio. O dono marca quem é a loja em cada
 * conversa e confirma o consentimento. Controlado (a aba do onboarding reaproveita).
 */
export function EnvioConversas({
  conversas,
  onChange,
  consentimento,
  onConsentimentoChange,
  erros,
  desabilitado,
}: {
  conversas: ConversaEscolhida[]
  onChange: (conversas: ConversaEscolhida[]) => void
  consentimento: boolean
  onConsentimentoChange: (marcado: boolean) => void
  erros?: Pick<ErrosPerfil, "conversas" | "porConversa" | "consentimento">
  desabilitado?: boolean
}) {
  const base = useId()
  const [avisos, setAvisos] = useState<string[]>([])
  const [lendo, setLendo] = useState(false)
  const proximoId = useRef(0)

  async function escolher(e: ChangeEvent<HTMLInputElement>) {
    const entrada = e.target
    const escolhidos = Array.from(entrada.files ?? [])
    entrada.value = ""
    if (escolhidos.length === 0) return
    setLendo(true)
    const novos: ConversaEscolhida[] = []
    const mensagens: string[] = []
    for (const arquivo of escolhidos) {
      if (conversas.length + novos.length >= ARQUIVOS_MAX) {
        mensagens.push(`Envie no máximo ${ARQUIVOS_MAX} conversas: ${arquivo.name} ficou de fora.`)
        continue
      }
      if (!arquivo.name.toLowerCase().endsWith(".txt")) {
        mensagens.push(`${arquivo.name}: envie o arquivo .txt exportado do WhatsApp.`)
        continue
      }
      if (arquivo.size > TAMANHO_ARQUIVO_MAX) {
        mensagens.push(`${arquivo.name}: arquivo maior que 1 MB.`)
        continue
      }
      let participantes: string[] = []
      try {
        participantes = participantesDoTxt(await lerTexto(arquivo))
      } catch {
        participantes = []
      }
      if (participantes.length === 0) {
        mensagens.push(`${arquivo.name}: não parece uma exportação do WhatsApp (conversa sem mensagens).`)
        continue
      }
      novos.push({
        id: `${base}-conversa-${proximoId.current++}`,
        arquivo,
        participantes,
        loja: null,
      })
    }
    setAvisos(mensagens)
    setLendo(false)
    if (novos.length > 0) onChange([...conversas, ...novos])
  }

  function marcarLoja(id: string, loja: string) {
    onChange(conversas.map((c) => (c.id === id ? { ...c, loja } : c)))
  }

  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-col gap-1">
        <label htmlFor={`${base}-arquivos`} className="text-sm font-medium">
          Escolher conversas (.txt)
        </label>
        <Input
          id={`${base}-arquivos`}
          type="file"
          multiple
          accept=".txt,text/plain"
          disabled={desabilitado || lendo || conversas.length >= ARQUIVOS_MAX}
          onChange={(e) => void escolher(e)}
          aria-describedby={`${base}-ajuda`}
        />
        <p id={`${base}-ajuda`} className="text-sm text-muted-foreground">
          Até {ARQUIVOS_MAX} arquivos de 1 MB, exportados do WhatsApp sem mídia. Prefira vendas completas.
        </p>
      </div>

      {erros?.conversas ? <p className="text-sm text-danger">{erros.conversas}</p> : null}
      {avisos.length > 0 ? (
        <ul className="flex flex-col gap-1 text-sm text-danger">
          {avisos.map((a) => (
            <li key={a}>{a}</li>
          ))}
        </ul>
      ) : null}

      {conversas.map((c, i) => (
        <div
          key={c.id}
          className="flex flex-col gap-2 rounded-lg border border-border p-3"
          data-slot="conversa-escolhida"
        >
          <div className="flex items-center justify-between gap-2">
            <p id={`${c.id}-titulo`} className="min-w-0 text-sm font-medium break-words">
              Quem é a loja em {c.arquivo.name}?
            </p>
            <Button
              type="button"
              variant="ghost"
              size="icon"
              aria-label={`Remover ${c.arquivo.name}`}
              disabled={desabilitado}
              onClick={() => onChange(conversas.filter((x) => x.id !== c.id))}
            >
              <X aria-hidden />
            </Button>
          </div>
          <GrupoOpcoes
            aria-labelledby={`${c.id}-titulo`}
            modo="unica"
            desabilitado={desabilitado}
            opcoes={c.participantes.map((p) => ({ valor: p, rotulo: p }))}
            valor={c.loja}
            onChange={(v) => marcarLoja(c.id, v)}
            erro={erros?.porConversa[i]}
          />
        </div>
      ))}

      {conversas.length > 0 ? (
        <Checkbox
          rotulo="Tenho autorização para compartilhar estas conversas e sei que telefones, valores e nomes de clientes são removidos antes da leitura."
          descricao="Os arquivos são apagados assim que a leitura termina; só o perfil fica guardado."
          checked={consentimento}
          disabled={desabilitado}
          onCheckedChange={onConsentimentoChange}
          aria-invalid={erros?.consentimento ? true : undefined}
        />
      ) : null}
      {erros?.consentimento ? <p className="text-sm text-danger">{erros.consentimento}</p> : null}
    </div>
  )
}
