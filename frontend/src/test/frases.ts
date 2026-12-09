import { expect } from "vitest";

/**
 * Contador de frases de apoio (DESIGN.md §5: no máximo uma frase de apoio visível por cartão).
 * Extraído de features/onboarding/textos.test.tsx (spec 019) para as telas da spec 020 reaproveitarem.
 * Apoio = dica, descrição do cartão e qualquer parágrafo de texto (erros e avisos de falha ficam de fora:
 * são resposta a uma ação, não explicação).
 */

/** Frases de um texto: terminam em ponto, interrogação ou exclamação seguidos de espaço ou do fim. "Ex.:" não conta. */
export function frases(texto: string): number {
  return texto
    .split(/[.!?…]+(?=\s|$)/)
    .filter((trecho) => /\p{L}{2}/u.test(trecho)).length;
}

function textoDeApoio(el: Element): string {
  return (el.textContent ?? "").trim();
}

const SELETOR_APOIO =
  "p, [data-slot=card-description], span.text-muted-foreground";

function apoioVisivel(raiz: ParentNode): Element[] {
  return [...raiz.querySelectorAll(SELETOR_APOIO)].filter(
    (el) =>
      !el.closest("[role=alert], [data-slot=ajuda-texto], .text-danger") &&
      textoDeApoio(el) !== "",
  );
}

export function conferirUmaFrasePorCartao(container: HTMLElement) {
  const problemas: string[] = [];
  for (const el of apoioVisivel(container)) {
    if (frases(textoDeApoio(el)) > 1)
      problemas.push(`mais de uma frase: "${textoDeApoio(el)}"`);
  }
  for (const cartao of container.querySelectorAll(
    "[data-slot=cartao-pergunta]",
  )) {
    const titulo = cartao.querySelector("h3")?.textContent ?? "(sem título)";
    const total = apoioVisivel(cartao).reduce(
      (soma, el) => soma + frases(textoDeApoio(el)),
      0,
    );
    if (total > 1)
      problemas.push(
        `cartão "${titulo}" tem ${total} frases de apoio visíveis`,
      );
  }
  expect(problemas).toEqual([]);
}
