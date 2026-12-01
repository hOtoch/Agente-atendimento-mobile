// Sem "use client": o layout (servidor) importa SCRIPT_TEMA daqui; só os componentes de cliente usam o hook.
import { useCallback, useLayoutEffect, useSyncExternalStore } from "react"

export type Tema = "claro" | "escuro"

/** `localStorage`; ausente = segue o sistema. */
export const CHAVE_TEMA = "equaitor:tema"

const EVENTO_TEMA = "equaitor:tema-mudou"
const CONSULTA_ESCURO = "(prefers-color-scheme: dark)"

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

function lerSalvo(): string | null {
  try {
    return localStorage.getItem(CHAVE_TEMA)
  } catch {
    return null
  }
}

function sistemaEscuro(): boolean {
  try {
    return typeof window.matchMedia === "function" && window.matchMedia(CONSULTA_ESCURO).matches
  } catch {
    return false
  }
}

function assinar(aviso: () => void): () => void {
  window.addEventListener(EVENTO_TEMA, aviso)
  return () => window.removeEventListener(EVENTO_TEMA, aviso)
}

function temaAtual(): Tema {
  return document.documentElement.classList.contains("dark") ? "escuro" : "claro"
}

/**
 * Tema da página. A fonte da verdade é o `<html>` (o `SCRIPT_TEMA` já o ajustou antes da pintura);
 * o storage só guarda a escolha explícita. Com o storage bloqueado, segue o sistema e alterna em memória.
 */
export function useTema(): { tema: Tema; alternar: () => void } {
  const tema = useSyncExternalStore<Tema>(assinar, temaAtual, () => "claro")

  // Sem o script (testes) ou depois do remonte do modo dev, que limpa os atributos do <html>.
  useLayoutEffect(() => {
    if (!document.documentElement.dataset.tema) {
      aplicarTema(temaInicial(lerSalvo(), sistemaEscuro()))
    }
  }, [])

  const alternar = useCallback(() => {
    const proximo: Tema = temaAtual() === "escuro" ? "claro" : "escuro"
    aplicarTema(proximo)
    try {
      localStorage.setItem(CHAVE_TEMA, proximo)
    } catch {
      // storage bloqueado: a escolha vale só até recarregar.
    }
  }, [])

  return { tema, alternar }
}

/**
 * Script inline do `<head>`: roda durante o parse, antes da primeira pintura, e evita o piscar do tema errado.
 * Mantém a mesma regra de `temaInicial`.
 */
export const SCRIPT_TEMA = `(function(){try{var s=null;try{s=localStorage.getItem(${JSON.stringify(CHAVE_TEMA)})}catch(e){}var d=s==="escuro"||(s!=="claro"&&typeof matchMedia==="function"&&matchMedia(${JSON.stringify(CONSULTA_ESCURO)}).matches);var r=document.documentElement;r.classList.toggle("dark",d);r.style.colorScheme=d?"dark":"light";r.dataset.tema=d?"escuro":"claro"}catch(e){}})()`
