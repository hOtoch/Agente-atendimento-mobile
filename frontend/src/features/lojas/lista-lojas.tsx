"use client"

import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Selo } from "@/components/ui/selo"
import type { LojaAdmin } from "@/lib/sessao"

import { formatarData, ROTULO_SITUACAO, VARIANTE_SITUACAO } from "./rotulos"

export type AcaoLoja = "abrir" | "liberar" | "suspender" | "redefinir" | "perfil"

function LinhaLoja({ loja, onAcao }: { loja: LojaAdmin; onAcao: (acao: AcaoLoja, loja: LojaAdmin) => void }) {
  return (
    <li aria-label={loja.nome} className="flex flex-col gap-3 rounded-lg border border-border bg-card p-4">
      <div className="flex flex-wrap items-start justify-between gap-x-4 gap-y-2">
        <div className="min-w-0">
          <h2 className="font-heading text-base font-semibold text-foreground">{loja.nome}</h2>
          <p className="break-all text-sm text-muted-foreground">
            {loja.email_dono ?? "Sem login de dono"}
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Badge variant={VARIANTE_SITUACAO[loja.situacao]}>{ROTULO_SITUACAO[loja.situacao]}</Badge>
          {loja.perfil_em_uso ? <Badge variant="secondary">{`Perfil em uso (v${loja.perfil_em_uso})`}</Badge> : null}
        </div>
      </div>
      {loja.situacao === "liberado" && loja.ia_pausada ? <Selo tom="aviso">IA desligada pela loja</Selo> : null}
      {loja.erp_atencao ? <Selo tom="aviso">ERP pede atenção</Selo> : null}
      <p className="text-sm text-muted-foreground">
        {loja.enviado_em ? `Onboarding enviado em ${formatarData(loja.enviado_em)}` : "Onboarding não enviado"}
      </p>
      <div className="flex flex-wrap gap-2">
        <Button size="sm" onClick={() => onAcao("abrir", loja)}>
          Abrir
        </Button>
        {loja.situacao === "liberado" ? (
          <Button size="sm" variant="outline" onClick={() => onAcao("suspender", loja)}>
            Suspender IA
          </Button>
        ) : (
          <Button size="sm" variant="outline" onClick={() => onAcao("liberar", loja)}>
            Liberar IA
          </Button>
        )}
        {loja.email_dono ? (
          <Button size="sm" variant="outline" onClick={() => onAcao("redefinir", loja)}>
            Redefinir senha
          </Button>
        ) : null}
        {loja.perfil_em_uso ? (
          <Button size="sm" variant="outline" onClick={() => onAcao("perfil", loja)}>
            Derrubar perfil
          </Button>
        ) : null}
      </div>
    </li>
  )
}

export function ListaLojas({
  lojas,
  onAcao,
}: {
  lojas: LojaAdmin[]
  onAcao: (acao: AcaoLoja, loja: LojaAdmin) => void
}) {
  return (
    <ul aria-label="Lojas" className="flex flex-col gap-3">
      {lojas.map((loja) => (
        <LinhaLoja key={loja.id} loja={loja} onAcao={onAcao} />
      ))}
    </ul>
  )
}
