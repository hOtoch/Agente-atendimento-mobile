"use client"

import { AjudaCampo } from "@/components/ui/ajuda-campo"
import { Button } from "@/components/ui/button"
import { Campo } from "@/components/ui/campo"
import { Input } from "@/components/ui/input"
import { Textarea } from "@/components/ui/textarea"

import {
  ETAPAS_FOLLOWUP,
  ETAPAS_TEXTO,
  type ChaveEtapa,
  type ChaveTexto,
  type DetalhesFollowup,
  type ErrosFollowup,
} from "./followup"

export type CampoSimples = Exclude<
  keyof DetalhesFollowup,
  "horas" | "textos"
>

/** Os 12 ajustes finos do follow-up (prazos, tentativas, horário, textos e recontato). */
export function FollowupDetalhes({
  detalhes,
  erros,
  salvando,
  aoAlterar,
  aoAlterarHoras,
  aoAlterarTexto,
  aoSalvar,
}: {
  detalhes: DetalhesFollowup
  erros: ErrosFollowup
  salvando: boolean
  aoAlterar: (campo: CampoSimples, valor: string) => void
  aoAlterarHoras: (chave: ChaveEtapa, valor: string) => void
  aoAlterarTexto: (chave: ChaveTexto, valor: string) => void
  aoSalvar: () => void
}) {
  const numero = (
    campo: CampoSimples,
    rotulo: string,
    dica?: string,
    tipo: "number" | "time" = "number",
    minimo = 1,
    ajuda?: string,
  ) => (
    <Campo label={rotulo} dica={dica} ajuda={ajuda} erro={erros[campo]}>
      {(p) => (
        <Input
          {...p}
          type={tipo}
          inputMode={tipo === "number" ? "numeric" : undefined}
          min={tipo === "number" ? minimo : undefined}
          value={detalhes[campo]}
          onChange={(e) => aoAlterar(campo, e.target.value)}
        />
      )}
    </Campo>
  )

  return (
    <>
      <fieldset className="flex flex-col gap-2">
        <legend className="text-sm font-medium">Horas parado até o primeiro follow-up</legend>
        <p className="text-xs text-muted-foreground">Vazio = sem follow-up naquela etapa.</p>
        <div className="grid gap-4 sm:grid-cols-3">
          {ETAPAS_FOLLOWUP.map(({ chave, rotulo }) => (
            <Campo key={chave} label={`${rotulo} (horas)`}>
              {(p) => (
                <Input
                  {...p}
                  type="number"
                  inputMode="numeric"
                  min={1}
                  aria-invalid={erros.horas_por_etapa ? true : undefined}
                  value={detalhes.horas[chave]}
                  onChange={(e) => aoAlterarHoras(chave, e.target.value)}
                />
              )}
            </Campo>
          ))}
        </div>
        {erros.horas_por_etapa ? <p className="text-xs text-danger">{erros.horas_por_etapa}</p> : null}
      </fieldset>
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {numero("max_tentativas", "Máximo de tentativas", "De 1 a 5 por cliente.")}
        {numero("intervalo_horas", "Intervalo entre tentativas (horas)")}
        {numero("max_dias_parado", "Parar após (dias parado)", "Cliente parado há mais que isso não recebe.")}
        {numero("hora_inicio", "Início do horário comercial", "Horário de Brasília.", "time")}
        {numero("hora_fim", "Fim do horário comercial", undefined, "time")}
      </div>
      <fieldset className="flex flex-col gap-3">
        <legend className="text-sm font-medium">Mensagens da sequência</legend>
        <p className="text-xs text-muted-foreground">Vazio: a IA redige no tom da loja.</p>
        <AjudaCampo rotulo="Mensagens da sequência">
          Opcional. Preenchido, a IA envia exatamente este texto naquela etapa; vazio, ela redige sozinha, no
          tom da loja.
        </AjudaCampo>
        {ETAPAS_TEXTO.map(({ chave, rotulo }) => (
          <Campo key={chave} label={rotulo} erro={erros[`textos_etapas.${chave}`]}>
            {(p) => (
              <Textarea
                {...p}
                rows={2}
                value={detalhes.textos[chave]}
                onChange={(e) => aoAlterarTexto(chave, e.target.value)}
              />
            )}
          </Campo>
        ))}
      </fieldset>
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {numero(
          "recontato_antecedencia_dias",
          "Avisar do recontato com antecedência (dias)",
          "Para compra distante ou data combinada.",
          "number",
          0,
          "Compra distante ou data combinada: a IA procura o cliente esse tanto de dias antes.",
        )}
      </div>
      <div>
        <Button onClick={aoSalvar} disabled={salvando}>
          {salvando ? "Salvando…" : "Salvar detalhes"}
        </Button>
      </div>
    </>
  )
}
