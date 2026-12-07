"use client"

import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { useSessao } from "@/lib/sessao"

/** Seletor de loja do admin, no topo do menu. Lojista não vê (a loja dele é fixa). */
export function SeletorLoja() {
  const { admin, lojaId, lojasDoAdmin, escolherLoja } = useSessao()
  if (!admin) return null

  const itens = lojasDoAdmin.map((l) => ({ value: l.id, label: l.nome }))
  return (
    <Select value={lojaId} items={itens} disabled={itens.length === 0} onValueChange={(v) => escolherLoja(String(v))}>
      <SelectTrigger aria-label="Loja" className="mt-1 w-full">
        <SelectValue placeholder="Escolher loja" />
      </SelectTrigger>
      <SelectContent>
        {itens.map((i) => (
          <SelectItem key={i.value} value={i.value}>
            {i.label}
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
  )
}
