// Parte pura do tema (sem React): o layout raiz, que é Server Component, importa `SCRIPT_TEMA` daqui.
// O hook `useTema` fica em `tema.ts` ("use client"), que reexporta tudo deste arquivo.

export type Tema = "claro" | "escuro"

/** `localStorage`; ausente = segue o sistema. */
export const CHAVE_TEMA = "equaitor:tema"

export const EVENTO_TEMA = "equaitor:tema-mudou"
export const CONSULTA_ESCURO = "(prefers-color-scheme: dark)"

/** Escolha salva vale mais que o sistema; valor ausente ou inválido segue o sistema. */
export function temaInicial(salvo: string | null, sistemaEscuro: boolean): Tema {
  if (salvo === "escuro" || salvo === "claro") return salvo
  return sistemaEscuro ? "escuro" : "claro"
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
export const SCRIPT_TEMA = `(function(){try{var s=null;try{s=localStorage.getItem(${JSON.stringify(CHAVE_TEMA)})}catch(e){}var d=s==="escuro"||(s!=="claro"&&typeof matchMedia==="function"&&matchMedia(${JSON.stringify(CONSULTA_ESCURO)}).matches);var r=document.documentElement;r.classList.toggle("dark",d);r.style.colorScheme=d?"dark":"light";r.dataset.tema=d?"escuro":"claro"}catch(e){}})()`
