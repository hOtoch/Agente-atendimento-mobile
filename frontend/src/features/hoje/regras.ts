import { interpretarDono } from "@/features/inbox/regras";
import { somarValores } from "@/features/kanban/visual";
import type { CardLead, ColunaKanban } from "@/lib/api";
import { ETAPAS, type Etapa } from "@/lib/etapas";

/**
 * Regras puras da tela Hoje (spec 020): contagens sobre a lista de clientes do painel.
 * Nenhuma regra de negócio nova, só apresentação. Dia de hoje em America/Sao_Paulo.
 */

export type NumerosDoDia = {
  abertas: number;
  comIa: number;
  aguardando: number;
  fechadasHoje: number;
  somaFechadasHoje: string | null;
};

const FORMATO_DIA = new Intl.DateTimeFormat("en-CA", {
  timeZone: "America/Sao_Paulo",
  year: "numeric",
  month: "2-digit",
  day: "2-digit",
});

/** "AAAA-MM-DD" do instante em Brasília. */
function diaEmBrasilia(instante: Date): string {
  return FORMATO_DIA.format(instante);
}

function todos(colunas: ColunaKanban[]): CardLead[] {
  return colunas.flatMap((c) => c.leads);
}

function abertos(colunas: ColunaKanban[]): CardLead[] {
  return todos(colunas).filter((l) => l.etapa !== "venda_fechada");
}

function aguardandoVendedor(lead: CardLead): boolean {
  const dono = interpretarDono(lead.dono);
  return dono.tipo === "vendedor" && dono.vendedorId === null;
}

export function numerosDoDia(
  colunas: ColunaKanban[],
  agora: Date,
): NumerosDoDia {
  const abertas = abertos(colunas);
  const hoje = diaEmBrasilia(agora);
  const fechadas = todos(colunas).filter(
    (l) =>
      l.etapa === "venda_fechada" &&
      diaEmBrasilia(new Date(l.etapa_desde)) === hoje,
  );
  return {
    abertas: abertas.length,
    comIa: abertas.filter((l) => interpretarDono(l.dono).tipo === "ia").length,
    aguardando: abertas.filter(aguardandoVendedor).length,
    fechadasHoje: fechadas.length,
    somaFechadasHoje: somarValores(fechadas.map((l) => l.valor_estimado)),
  };
}

/** Clientes aguardando vendedor, o que espera há mais tempo primeiro. */
export function precisaDeVoce(colunas: ColunaKanban[]): CardLead[] {
  return todos(colunas)
    .filter((l) => l.etapa !== "venda_fechada" && aguardandoVendedor(l))
    .sort((a, b) => Date.parse(a.etapa_desde) - Date.parse(b.etapa_desde));
}

/** Quem atende agora, fora de Venda fechada: equipe = vendedor definido + aguardando. */
export function quemAtende(colunas: ColunaKanban[]): {
  ia: number;
  equipe: number;
} {
  const lista = abertos(colunas);
  const ia = lista.filter((l) => interpretarDono(l.dono).tipo === "ia").length;
  return { ia, equipe: lista.length - ia };
}

export function funil(
  colunas: ColunaKanban[],
): { etapa: Etapa; rotulo: string; total: number }[] {
  return ETAPAS.map((e) => ({
    etapa: e.valor,
    rotulo: e.rotulo,
    total: colunas.find((c) => c.etapa === e.valor)?.leads.length ?? 0,
  }));
}
