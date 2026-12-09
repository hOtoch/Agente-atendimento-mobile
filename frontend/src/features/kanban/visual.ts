import type { CardLead } from "@/lib/api";
import type { Etapa } from "@/lib/etapas";

import { interpretarDono } from "@/features/inbox/regras";

/**
 * Regras puras do visual do Quadro (spec 020): urgência do cartão, soma por coluna,
 * lado da IA e da equipe e canal do cliente. Sem IO e sem `float` no dinheiro.
 */

export type Urgencia = "alta" | "normal" | "ok";

/** Cliente aguardando vendedor há tantos minutos (ou mais) vira urgência alta. */
export const MINUTOS_URGENCIA = 5;

export function urgencia(lead: CardLead, agora: Date): Urgencia {
  if (lead.etapa === "venda_fechada") return "ok";
  const dono = interpretarDono(lead.dono);
  if (dono.tipo !== "vendedor" || dono.vendedorId !== null) return "normal";
  const minutos = (agora.getTime() - Date.parse(lead.etapa_desde)) / 60_000;
  return minutos >= MINUTOS_URGENCIA ? "alta" : "normal";
}

/** "5180.00" -> 518000. Valor que não é decimal positivo vira null (fica fora da soma). */
export function emCentavos(valor: string | null): number | null {
  if (valor === null) return null;
  const m = /^\s*(\d+)(?:\.(\d+))?\s*$/.exec(valor);
  if (!m) return null;
  const fracao = (m[2] ?? "").padEnd(3, "0");
  const centavos = Number(m[1]) * 100 + Number(fracao.slice(0, 2));
  return fracao[2] >= "5" ? centavos + 1 : centavos;
}

/** 774900 -> "7749.00" (centavos inteiros, 2 casas). */
export function deCentavos(centavos: number): string {
  const inteiro = Math.floor(centavos / 100);
  return `${inteiro}.${String(centavos % 100).padStart(2, "0")}`;
}

/** Soma decimal em centavos inteiros; null quando nenhum valor é válido. */
export function somarValores(valores: (string | null)[]): string | null {
  let total = 0;
  let algum = false;
  for (const v of valores) {
    const c = emCentavos(v);
    if (c === null) continue;
    total += c;
    algum = true;
  }
  return algum ? deCentavos(total) : null;
}

export function somaDaColuna(leads: CardLead[]): string | null {
  return somarValores(leads.map((l) => l.valor_estimado));
}

/** As colunas à esquerda da linha do eixo são da IA; as da direita, da equipe. */
export const ETAPAS_DA_IA: Etapa[] = [
  "novo_contato",
  "interesse_identificado",
  "interesse_qualificado",
];
export const ETAPAS_DA_EQUIPE: Etapa[] = ["com_o_vendedor", "venda_fechada"];

export type CanalDoLead = {
  id: "whatsapp" | "web" | "instagram" | "outro";
  rotulo: string;
};

/** `lead.canal` chega como `whatsapp`, `webchat` ou `instagram` (o chat web é o simulador da loja). */
export function canalDoLead(canal: string): CanalDoLead {
  switch (canal) {
    case "whatsapp":
      return { id: "whatsapp", rotulo: "WhatsApp" };
    case "webchat":
    case "web":
      return { id: "web", rotulo: "Chat web" };
    case "instagram":
      return { id: "instagram", rotulo: "Instagram" };
    default:
      return { id: "outro", rotulo: "Outro canal" };
  }
}
