// Parte pura do tema (sem React): o layout raiz, que é Server Component, importa `SCRIPT_TEMA` daqui.
// O hook `useTema` fica em `tema.ts` ("use client"), que reexporta tudo deste arquivo.

export type Tema = "claro" | "escuro"

/** `localStorage`; ausente = escuro (o padrão do painel). */
export const CHAVE_TEMA = "equaitor:tema"

export const EVENTO_TEMA = "equaitor:tema-mudou"

/** Escolha salva vale; sem escolha (ou valor inválido), escuro. */
export function temaInicial(salvo: string | null): Tema {
  return salvo === "claro" ? "claro" : "escuro"
}

/** Classe `.dark` no `<html>`; o `data-tema` marca que o tema já foi resolvido nesta página. */
export function aplicarTema(tema: Tema): void {
  const raiz = document.documentElement
  raiz.classList.toggle("dark", tema === "escuro")
  raiz.style.colorScheme = tema === "escuro" ? "dark" : "light"
  raiz.dataset.tema = tema
  window.dispatchEvent(new Event(EVENTO_TEMA))
}

/**
 * Script inline do `<head>`: roda durante o parse, antes da primeira pintura, e evita o piscar do tema errado.
 * Mantém a mesma regra de `temaInicial`.
 */
export const SCRIPT_TEMA = `(function(){try{var s=null;try{s=localStorage.getItem(${JSON.stringify(CHAVE_TEMA)})}catch(e){}var d=s!=="claro";var r=document.documentElement;r.classList.toggle("dark",d);r.style.colorScheme=d?"dark":"light";r.dataset.tema=d?"escuro":"claro"}catch(e){}})()`
