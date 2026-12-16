import type { EstadoErp } from "./erp"

/** Tom do estado no bloco da grade (bolinha + palavra); a mesma união do `BlocoAjuste`. */
export type TomEstado = "neutro" | "ok" | "atencao" | "erro"

/** O que o bloco de um ajuste mostra de relance. */
export type Resumo = { estado: string; tom: TomEstado }

export function resumoHorario(modo: "24h" | "proprio"): Resumo {
  return { estado: modo === "24h" ? "24h" : "Horário próprio", tom: "neutro" }
}

export function resumoFollowup(ativo: boolean): Resumo {
  return ativo ? { estado: "Ligado", tom: "ok" } : { estado: "Desligado", tom: "neutro" }
}

export function resumoRetorno(minutos: number, nuncaVolta: boolean): Resumo {
  if (nuncaVolta) return { estado: "Não volta sozinha", tom: "atencao" }
  return { estado: `Volta em ${minutos} min`, tom: "neutro" }
}

/** Texto vazio (ou só espaços) = programa desligado. */
export function resumoIndicacao(texto: string | null): Resumo {
  return (texto ?? "").trim() === "" ? { estado: "Desligado", tom: "neutro" } : { estado: "Ligado", tom: "ok" }
}

export function resumoRegras(qtd: number): Resumo {
  if (qtd <= 0) return { estado: "Nenhuma", tom: "neutro" }
  return { estado: qtd === 1 ? "1 regra" : `${qtd} regras`, tom: "neutro" }
}

/** Comandos do cliente (/reset e /ia) são só para testes: ligados pedem atenção em produção. */
export function resumoComandos(ligados: boolean): Resumo {
  return ligados ? { estado: "Ligados", tom: "atencao" } : { estado: "Desligados", tom: "neutro" }
}

const TOM_DO_SELO: Record<EstadoErp["tom"], TomEstado> = {
  sucesso: "ok",
  aviso: "atencao",
  perigo: "erro",
  neutro: "neutro",
}

/** O estado do ERP é o mesmo selo de hoje (`estadoDoErp`), com o tom traduzido. */
export function resumoErp(estado: EstadoErp): Resumo {
  return { estado: estado.rotulo, tom: TOM_DO_SELO[estado.tom] }
}

/** Equipe e acessos: quantos vendedores ativos já têm login. Todos com acesso = ok; faltando = atenção. */
export function resumoAcessos(comAcesso: number, total: number): Resumo {
  if (total <= 0) return { estado: "Sem vendedores", tom: "neutro" }
  const estado = `${comAcesso} de ${total} ${total === 1 ? "vendedor" : "vendedores"} com acesso`
  return { estado, tom: comAcesso >= total ? "ok" : "atencao" }
}
